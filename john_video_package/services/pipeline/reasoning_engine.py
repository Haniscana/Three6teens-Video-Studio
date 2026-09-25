"""
reasoning_engine.py
=====================
Provider-agnostic LLM execution infrastructure.

Zero visual/scene knowledge. Zero orchestration. Its only job: given a
system+user prompt, pick a reasoning provider by policy, execute the call,
fail over across providers, optionally validate output, and return a
uniform ReasoningResponse — with basic telemetry.

Callers (SceneDirector and future reasoning modules) depend ONLY on:
    reasoning_engine.reason(system_prompt, user_prompt, ...)
They never talk to Groq/Gemini/OpenRouter/SambaNova/Cerebras/Ollama directly.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

import aiohttp

__all__ = ["ProviderConfig", "ReasoningResponse", "ReasoningEngine"]

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Provider configuration — the ONLY place provider wiring lives. All of these
# expose (or closely emulate) an OpenAI-style /chat/completions endpoint, so
# one call path serves all of them.
# ---------------------------------------------------------------------------

@dataclass
class ProviderConfig:
    name: str
    base_url: str
    api_key_env: Optional[str]     # None => no key required (local Ollama)
    models: List[str]              # BOOTSTRAP ONLY — see _ModelRegistry below.
                                    # Not authoritative: used only (a) before the
                                    # first successful live discovery and (b) as
                                    # an emergency fallback if discovery itself
                                    # fails. Never edit this list to "fix" a dead
                                    # model — that recreates the maintenance
                                    # problem this registry exists to solve.
    requires_key: bool = True


# NOTE: every `models=[...]` list below is bootstrap/emergency-fallback data,
# not the source of truth — see ProviderConfig.models and _ModelRegistry.
# Production model selection is computed live per request from each
# provider's /models catalog (same architecture as the script engine's
# _LLMModelRegistry in three6teens_script_agent.py). A stale or dead ID here
# can no longer block a newly discovered model, and correcting one is
# cosmetic, not a fix — so these are intentionally left as a single small,
# recently-known-good entry per provider rather than chased/expanded.
def _default_providers() -> Dict[str, ProviderConfig]:
    return {
        "groq": ProviderConfig(
            name="groq", base_url="https://api.groq.com/openai/v1",
            api_key_env="GROQ_API_KEY",
            models=["llama-3.3-70b-versatile"],
        ),
        "gemini": ProviderConfig(
            name="gemini", base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            api_key_env="GEMINI_API_KEY",
            models=["gemini-2.5-flash"],
        ),
        "openrouter": ProviderConfig(
            name="openrouter", base_url="https://openrouter.ai/api/v1",
            api_key_env="OPENROUTER_API_KEY",
            models=["meta-llama/llama-3.3-70b-instruct:free"],
        ),
        "sambanova": ProviderConfig(
            name="sambanova", base_url="https://api.sambanova.ai/v1",
            api_key_env="SAMBANOVA_API_KEY",
            models=["Meta-Llama-3.3-70B-Instruct"],
        ),
        "cerebras": ProviderConfig(
            name="cerebras", base_url="https://api.cerebras.ai/v1",
            api_key_env="CEREBRAS_API_KEY",
            models=["gpt-oss-120b"],
        ),
        "ollama": ProviderConfig(
            name="ollama", base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
            api_key_env=None, models=[os.getenv("OLLAMA_MODEL", "llama3.1")],
            requires_key=False,
        ),
    }


# Named policies — provider ORDER only. Never per-domain/per-topic branching;
# that would just relocate the old dictionary-driven logic one layer down.
_POLICIES: Dict[str, List[str]] = {
    "quality_first": ["groq", "gemini", "openrouter", "sambanova", "cerebras", "ollama"],
    "cost_first": ["cerebras", "groq", "sambanova", "openrouter", "gemini", "ollama"],
    "offline_only": ["ollama"],
}


class ProviderHTTPError(Exception):
    """Carries the HTTP status code so failures can be classified downstream."""
    def __init__(self, status_code: int, message: str = ""):
        self.status_code = status_code
        super().__init__(message or f"HTTP {status_code}")


# Status codes that mean "this model/provider combo will not start working
# again on its own within this process" (bad/retired model name, invalid
# key, no such route) vs. codes that mean "try again later" (rate limit).
_PERMANENT_STATUS_CODES = frozenset({400, 401, 402, 403, 404})
_PERMANENT_COOLDOWN_SECONDS = 3600.0   # effectively "for the rest of this run"
_RATE_LIMIT_COOLDOWN_SECONDS = 45.0    # 429 — retry after a short backoff
_TRANSIENT_HTTP_COOLDOWN_SECONDS = 30.0  # unclassified non-2xx (5xx, etc.) — short backoff
# 402 added: previously unclassified, so a billing-required model (e.g. the
# Cerebras gpt-oss-120b 402) was retried on every single request forever.
# Same class of bug existed for any other unclassified non-2xx (5xx server
# errors, etc.) — see _TRANSIENT_HTTP_COOLDOWN_SECONDS below.


class _ModelRegistry:
    """In-memory live-discovery + health registry, shared across providers.

    Adapts the persistent registry already proven in the script engine
    (three6teens_script_agent.py:_LLMModelRegistry) to ReasoningEngine's
    simpler per-process lifetime: discovery state (what a provider's catalog
    currently lists) is tracked separately from health state (whether we've
    actually gotten a good response from it), and a provider's static
    bootstrap list is demoted to a tie-breaker/emergency-fallback rather than
    the source of truth. Replaces ReasoningEngine's old flat `_cooldowns`
    dict — cooldown is now per (provider, model) state inside this registry.
    """

    _DISCOVERY_TTL = 3600.0
    _MAX_CANDIDATES = 5

    def __init__(self):
        self._providers: Dict[str, Dict[str, Dict]] = {}
        self._last_discovery_attempt: Dict[str, float] = {}
        self._locks: Dict[str, asyncio.Lock] = {}

    def lock_for(self, provider: str) -> asyncio.Lock:
        return self._locks.setdefault(provider, asyncio.Lock())

    def discovery_due(self, provider: str) -> bool:
        return (time.monotonic() - self._last_discovery_attempt.get(provider, -1e9)) >= self._DISCOVERY_TTL

    def _rec(self, provider: str, model_id: str) -> Dict:
        return self._providers.setdefault(provider, {}).setdefault(model_id, {
            "currently_discovered": False, "last_verified": None,
            "last_success": None, "success_count": 0, "cooldown_until": 0.0,
        })

    def record_discovery(self, provider: str, model_ids: List[str]) -> None:
        self._last_discovery_attempt[provider] = time.monotonic()
        discovered = set(model_ids)
        for mid in discovered:
            self._rec(provider, mid)["currently_discovered"] = True
        # A model previously seen live but absent from this refresh loses
        # "currently discovered" status without losing its success history —
        # it can come back automatically if it reappears in a later catalog.
        for mid, r in self._providers.get(provider, {}).items():
            if mid not in discovered:
                r["currently_discovered"] = False
        logger.info("[ReasoningEngine] discovery provider=%s discovered=%d", provider, len(discovered))

    def record_discovery_failure(self, provider: str) -> None:
        self._last_discovery_attempt[provider] = time.monotonic()

    def record_success(self, provider: str, model_id: str) -> None:
        r = self._rec(provider, model_id)
        now = time.monotonic()
        r["last_success"] = now
        r["last_verified"] = now
        r["success_count"] += 1
        r["cooldown_until"] = 0.0

    def set_cooldown(self, provider: str, model_id: str, seconds: float) -> None:
        self._rec(provider, model_id)["cooldown_until"] = time.monotonic() + seconds

    def is_blocked(self, provider: str, model_id: str, now: float) -> bool:
        r = self._providers.get(provider, {}).get(model_id)
        return bool(r) and r.get("cooldown_until", 0.0) > now

    def ranked(self, provider: str, bootstrap: List[str]) -> List[str]:
        """1) eligible (not cooling down), 2) tier: live-discovered+verified >
        live-discovered-unverified > historically-verified > bootstrap-only,
        3) recent success, then success count, 4) bootstrap order / id as
        deterministic tie-break. Capped so one request has a bounded number
        of fallback attempts regardless of catalog size."""
        now = time.monotonic()
        recs = self._providers.get(provider, {})
        static_rank = {m: i for i, m in enumerate(bootstrap)}
        candidate_ids = set(bootstrap) | set(recs.keys())
        eligible = [m for m in candidate_ids if not self.is_blocked(provider, m, now)]
        _NON_CHAT = ("orpheus", "guard", "safeguard", "whisper", "tts", "embed", "aqa",
                     "antigravity", "deep-research", "imagen", "veo", "lyria",
                     "moderation", "rerank", "transcribe", "audio", "allam")
        eligible = [m for m in eligible if not any(b in m.lower() for b in _NON_CHAT)] or eligible

        def tier(mid: str) -> int:
            r = recs.get(mid)
            if not r:
                return 3
            if r["currently_discovered"] and r["last_verified"]:
                return 0
            if r["currently_discovered"]:
                return 1
            if r["last_verified"]:
                return 2
            return 3

        import re as _re
        _KNOWN_GOOD = _re.compile(r"gpt-oss|llama-3\.3|gemini-[\w.]+-flash", _re.I)
        _KG_EXCLUDE = ("image", "live", "native-audio")

        def _known_good(mid: str) -> bool:
            low = mid.lower()
            return bool(_KNOWN_GOOD.search(low)) and not any(x in low for x in _KG_EXCLUDE)

        def sort_key(mid: str):
            r = recs.get(mid, {})
            t = tier(mid)
            if t in (1, 3) and _known_good(mid):
                t = 0.5  # known-good chat family outranks unverified, below live-verified
            return (t, -(r.get("last_success") or 0.0),
                    -(r.get("success_count") or 0), static_rank.get(mid, 999), mid)

        eligible.sort(key=sort_key)
        ordered = eligible[: self._MAX_CANDIDATES]
        if ordered:
            logger.info("[ReasoningEngine] provider=%s ranked=%s", provider, ordered)
        return ordered


def _classify_failure(exc: Exception) -> str:
    """Classify only from actual exception types / HTTP status — no inference."""
    if isinstance(exc, ProviderHTTPError):
        return f"HTTP {exc.status_code}"
    dns_error = getattr(aiohttp, "ClientConnectorDNSError", None)
    if dns_error and isinstance(exc, dns_error):
        return "DNS failure"
    if isinstance(exc, aiohttp.ServerTimeoutError):
        return "read timeout"
    if isinstance(exc, aiohttp.ClientConnectorError):
        return "connection refused"
    if isinstance(exc, aiohttp.ClientOSError):
        return "socket unavailable"
    if isinstance(exc, asyncio.TimeoutError):
        return "connect timeout"
    if isinstance(exc, (ValueError, KeyError, TypeError)):
        return f"malformed response ({type(exc).__name__})"
    return f"unexpected exception ({type(exc).__name__})"


@dataclass
class ReasoningResponse:
    success: bool
    text: str = ""
    provider_used: str = ""
    model_used: str = ""
    latency_ms: float = 0.0
    attempts: int = 0
    error: Optional[str] = None


class ReasoningEngine:
    """Small, provider-agnostic reasoning executor. No scene/video knowledge."""

    def __init__(
        self,
        policy: Optional[str] = None,
        providers: Optional[Dict[str, ProviderConfig]] = None,
        telemetry_sink: Optional[Callable[[Dict], None]] = None,
    ):
        self.providers = providers or _default_providers()          # DI seam for tests
        self.policy_name = policy or os.getenv("REASONING_POLICY", "quality_first")
        self.policy = _POLICIES.get(self.policy_name, _POLICIES["quality_first"])
        self.telemetry_sink = telemetry_sink or self._default_telemetry  # DI seam for tests
        # Live discovery + cooldown/health state, shared across all provider
        # attempts for the lifetime of this engine instance — see
        # _ModelRegistry above. Replaces the old flat provider:model
        # cooldown dict.
        self._registry = _ModelRegistry()

    async def reason(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 500,
        temperature: float = 0.3,
        timeout: float = 8.0,
        validate: Optional[Callable[[str], bool]] = None,
    ) -> ReasoningResponse:
        """
        Try providers in policy order, one HTTP attempt per model per
        provider. Structured-output retry semantics (e.g. "reprompt if JSON
        invalid") belong to the caller, which knows its own schema — this
        engine only knows pass/fail via the optional `validate` callback.
        """
        start = time.monotonic()
        attempts = 0
        failure_log: List[Dict] = []  # diagnostics only — never affects control flow
        skipped_providers: List[str] = []  # PATCH: track configless skips so a
                                            # total-wipeout run is never silently
                                            # unlogged (see _log_failure_summary)

        for provider_name in self.policy:
            cfg = self.providers.get(provider_name)
            if not cfg:
                continue
            api_key = os.getenv(cfg.api_key_env) if cfg.api_key_env else "local"
            if cfg.requires_key and not api_key:
                skipped_providers.append(f"{provider_name} (no {cfg.api_key_env} set)")
                continue  # not configured — skip the call, but no longer silent

            await self._ensure_discovered(cfg, api_key)
            candidates = self._registry.ranked(cfg.name, cfg.models)

            for model in candidates:
                attempts += 1
                attempt_start = time.monotonic()
                classification: Optional[str] = None
                try:
                    text = await self._call(cfg, model, api_key, system_prompt, user_prompt,
                                             max_tokens, temperature, timeout)
                    if text and (validate is None or validate(text)):
                        self._registry.record_success(cfg.name, model)
                        response = ReasoningResponse(
                            success=True, text=text, provider_used=cfg.name,
                            model_used=model, latency_ms=(time.monotonic() - start) * 1000,
                            attempts=attempts,
                        )
                        self._emit_telemetry(response)
                        if failure_log:
                            logger.info(
                                "[ReasoningEngine] succeeded on attempt %d after %d prior failure(s) (%.1fms elapsed)",
                                attempts, len(failure_log), (time.monotonic() - start) * 1000,
                            )
                        return response
                    classification = "empty response" if not text else "validation failed"
                except Exception as exc:
                    classification = _classify_failure(exc)
                    _cooldown_seconds = None
                    if isinstance(exc, ProviderHTTPError):
                        if exc.status_code in _PERMANENT_STATUS_CODES:
                            _cooldown_seconds = _PERMANENT_COOLDOWN_SECONDS
                        elif exc.status_code == 429:
                            _cooldown_seconds = _RATE_LIMIT_COOLDOWN_SECONDS
                        else:
                            # PATCH: any other non-2xx (5xx server errors, etc.)
                            # was previously left unclassified for cooldown —
                            # same failure class as the 402 bug above, just for
                            # transient server-side errors instead of billing.
                            _cooldown_seconds = _TRANSIENT_HTTP_COOLDOWN_SECONDS
                    if _cooldown_seconds is not None:
                        self._registry.set_cooldown(cfg.name, model, _cooldown_seconds)
                        logger.info(
                            "[ReasoningEngine] %s:%s cooling down for %.0fs (%s)",
                            cfg.name, model, _cooldown_seconds, classification,
                        )

                elapsed_ms = (time.monotonic() - attempt_start) * 1000
                failure_log.append({
                    "provider": cfg.name, "model": model, "attempt": attempts,
                    "elapsed_ms": round(elapsed_ms, 1), "classification": classification,
                })
                logger.warning(
                    "[ReasoningEngine] attempt %d %s/%s failed after %.1fms: %s",
                    attempts, cfg.name, model, elapsed_ms, classification,
                )
                continue

        response = ReasoningResponse(
            success=False, error="all providers exhausted",
            latency_ms=(time.monotonic() - start) * 1000, attempts=attempts,
        )
        self._emit_telemetry(response)
        self._log_failure_summary(failure_log, attempts, skipped_providers)
        return response

    async def _ensure_discovered(self, cfg: ProviderConfig, api_key: Optional[str]) -> None:
        """TTL-gated, lock-protected live-catalog refresh. Cheap no-op unless
        the TTL has expired; concurrent callers collapse onto one in-flight
        refresh. Mirrors the script engine's _ensure_discovered/discovery
        adapters, but collapsed into one implementation since every provider
        here already exposes (or emulates) an OpenAI-style /models route."""
        if not self._registry.discovery_due(cfg.name):
            return
        lock = self._registry.lock_for(cfg.name)
        if lock.locked():
            return
        async with lock:
            if not self._registry.discovery_due(cfg.name):
                return
            try:
                ids = await self._fetch_model_ids(cfg, api_key)
            except Exception as e:
                self._registry.record_discovery_failure(cfg.name)
                logger.info("[ReasoningEngine] discovery failed provider=%s: %s",
                            cfg.name, _classify_failure(e))
                return
            if ids:
                self._registry.record_discovery(cfg.name, ids)
            else:
                self._registry.record_discovery_failure(cfg.name)

    async def _fetch_model_ids(self, cfg: ProviderConfig, api_key: Optional[str]) -> List[str]:
        """GET {base_url}/models — one implementation for all providers, since
        capability/eligibility quirks (Groq's `active` flag, OpenRouter's
        free-tier convention) are filtered on the returned ids here, not by
        forking a separate discovery code path per provider.

        Ollama is the one exception: it also exposes an OpenAI-compat
        /v1/models route, but its native /api/tags route is the one that has
        actually been verified live against the local systemd service, so
        discovery for that provider is delegated to _fetch_ollama_model_ids."""
        if cfg.name == "ollama":
            return await self._fetch_ollama_model_ids(cfg)
        headers = {}
        if cfg.requires_key and api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{cfg.base_url}/models", headers=headers,
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                if resp.status != 200:
                    raise ProviderHTTPError(resp.status)
                data = await resp.json()
        ids = []
        for m in data.get("data", []):
            mid = m.get("id", "")
            if not mid:
                continue
            if cfg.name == "groq" and m.get("active") is False:
                continue  # Groq's catalog explicitly flags inactive models
            if cfg.name == "openrouter" and not mid.endswith(":free"):
                continue  # preserve the existing free-tier-only constraint
            ids.append(mid)
        return ids

    async def _fetch_ollama_model_ids(self, cfg: ProviderConfig) -> List[str]:
        """GET {root}/api/tags — Ollama's native discovery route. No auth,
        local-only. cfg.base_url is normally .../v1 (used for chat calls via
        the OpenAI-compat route), so strip that suffix to reach /api/tags on
        the same host."""
        root = cfg.base_url[:-3] if cfg.base_url.endswith("/v1") else cfg.base_url
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{root}/api/tags", timeout=aiohttp.ClientTimeout(total=5),
            ) as resp:
                if resp.status != 200:
                    raise ProviderHTTPError(resp.status)
                data = await resp.json()
        return [m.get("name", "") for m in data.get("models", []) if m.get("name")]

    async def _call(self, cfg, model, api_key, system_prompt, user_prompt,
                     max_tokens, temperature, timeout) -> Optional[str]:
        headers = {"Content-Type": "application/json"}
        if cfg.requires_key:
            headers["Authorization"] = f"Bearer {api_key}"
        payload = {
            "model": model, "max_tokens": max_tokens, "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{cfg.base_url}/chat/completions", json=payload, headers=headers,
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp:
                if resp.status != 200:
                    raise ProviderHTTPError(resp.status)
                data = await resp.json()
                return data["choices"][0]["message"]["content"].strip()

    def _log_failure_summary(self, failure_log: List[Dict], attempts: int,
                              skipped_providers: Optional[List[str]] = None) -> None:
        """Diagnostics only — does not affect provider order, retries, or fallback.

        PATCH: previously returned silently whenever failure_log was empty —
        which is exactly what happened when EVERY provider was skipped for
        missing config (no API keys set at all). That total-wipeout case now
        still produces a summary instead of vanishing with zero diagnostic
        output.
        """
        skipped_providers = skipped_providers or []
        if not failure_log and not skipped_providers:
            return
        lines = ["ReasoningEngine Summary", ""]
        if skipped_providers:
            lines.append("Skipped (not configured):")
            for s in skipped_providers:
                lines.append(f"  {s}")
            lines.append("")
        seen_providers: List[str] = []
        by_provider: Dict[str, List[Dict]] = {}
        for entry in failure_log:
            by_provider.setdefault(entry["provider"], [])
            if entry["provider"] not in seen_providers:
                seen_providers.append(entry["provider"])
            by_provider[entry["provider"]].append(entry)

        for provider in seen_providers:
            lines.append(provider.capitalize())
            for entry in by_provider[provider]:
                lines.append(f"  {entry['model']} → {entry['classification']}")
            lines.append("")

        lines.append(f"Attempts: {attempts}")
        lines.append("")
        lines.append("Winner: none")
        logger.warning("[ReasoningEngine] %s", "\n".join(lines))

    def _emit_telemetry(self, response: ReasoningResponse) -> None:
        try:
            self.telemetry_sink({
                "success": response.success, "provider": response.provider_used,
                "model": response.model_used, "latency_ms": round(response.latency_ms, 1),
                "attempts": response.attempts, "error": response.error,
            })
        except Exception:
            pass  # telemetry must never break reasoning

    @staticmethod
    def _default_telemetry(event: Dict) -> None:
        logger.info("[ReasoningEngine] %s", event)