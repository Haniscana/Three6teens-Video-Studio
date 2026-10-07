# john_video_package/services/content/three6teens_script_agent.py
"""
Three6Teens Script Agent  ·  Viral Content Generation Engine
═══════════════════════════════════════════════════════════════
Primary API : Groq        (free — console.groq.com)
Fallback API: OpenRouter  (free tier — openrouter.ai)

pip install groq openai

Output keys
───────────
result["script"]          → full script with [VISUAL] cues
result["clean_script"]    → TTS-ready narration
result["hooks"]           → list[str]  — 5 viral hooks
result["shorts"]          → list[str]  — 3 standalone Shorts clips
result["titles"]          → list[str]  — 5 curiosity-driven titles
result["title"]           → str        — best single title (titles[0])
result["description"]     → str        — YouTube description with chapters
result["tags"]            → list[str]
result["thumbnail_text"]  → list[str]  — 3 conflict-driven options
"""

import os
import re
import json
import random
import logging
import asyncio
import time
import tempfile
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

try:
    from groq import Groq
    _GROQ_OK = True
except ImportError:
    _GROQ_OK = False

try:
    from openai import OpenAI as _OpenAI
    _OR_OK = True
except ImportError:
    _OR_OK = False

try:
    import cerebras.cloud.sdk as _cerebras_sdk
    _CEREBRAS_OK = True
except ImportError:
    _CEREBRAS_OK = False

_SAMBANOVA_OK = _OR_OK  # SambaNova uses OpenAI-compatible client

try:
    import google.generativeai as _genai
    _GEMINI_OK = True
except ImportError:
    _GEMINI_OK = False

SCRIPT_PROVIDER_ORDER = [
    "groq",
    "cerebras",
    "sambanova",
    "gemini",
    "cloudflare",
    "openrouter",
    "ollama",   # local fallback — tried only after every cloud option is exhausted
]

# Keep each provider attempt bounded so a stalled cloud SDK cannot prevent the
# existing fallback chain (including the local Ollama fallback) from running.
# Groq already has the same effective 60-second asyncio envelope below.
_LLM_REQUEST_TIMEOUT_SECONDS = 60.0


# ── Unified LLM discovery/health registry ───────────────────────────────────
# Single source of truth for per-(provider, model) discovery + cooldown +
# quarantine + success/failure state, shared across all five providers.
# Replaces the previous five parallel _quarantined_* sets, five *_cooldown
# dicts, and the _provider_health / _429_count dicts. Provider-level
# account/auth holds (401/402/403) now live here too, as provider-level
# rather than per-model state, so a billing issue no longer quarantines
# every model in that provider's candidate list.

_FAILURE_MODEL_UNAVAILABLE  = "MODEL_UNAVAILABLE"        # 404 / 410
_FAILURE_AUTH               = "AUTHENTICATION_FAILURE"   # 401
_FAILURE_ACCESS_DENIED      = "ACCESS_DENIED"             # 403
_FAILURE_ACCOUNT_QUOTA      = "ACCOUNT_QUOTA_OR_BILLING"  # 402
_FAILURE_TERMS_REQUIRED     = "ACCESS_TERMS_REQUIRED"      # 400, org must accept model terms
_FAILURE_BAD_REQUEST        = "BAD_REQUEST_PARAMS"         # 400, our request params (e.g. max_tokens)
_FAILURE_RATE_LIMITED       = "RATE_LIMITED"               # 429
_FAILURE_REQUEST_TOO_LARGE  = "REQUEST_TOO_LARGE"           # 413
_FAILURE_PROVIDER_TRANSIENT = "PROVIDER_TRANSIENT_FAILURE" # 5xx
_FAILURE_NETWORK_TRANSIENT  = "NETWORK_TRANSIENT_FAILURE"  # timeout/network
_FAILURE_APP_INCOMPATIBLE   = "APPLICATION_INCOMPATIBLE"   # HTTP 200, unusable body
_FAILURE_UNKNOWN            = "UNKNOWN"
_FAILURE_OUTPUT_TOO_LONG    = "OUTPUT_TOO_LONG"             # content-validation failure,
                                                             # not a transport error — the call
                                                             # succeeded (HTTP 200) but the model
                                                             # pathologically over-generated past
                                                             # the duration-derived hard ceiling


class _ApplicationIncompatibleError(Exception):
    """HTTP transport succeeded but the response body was missing/None/
    unparseable. Kept as its own exception type so this failure mode is
    never misclassified as a generic/unexplained provider error — this is
    the direct fix for the historical
    "'NoneType' object is not subscriptable" failure class."""


def _classify_llm_error(exc: Exception) -> str:
    """Normalize a provider exception into a shared failure classification.
    Prefers structured status-code attributes (OpenAI-compatible SDKs expose
    .status_code on APIStatusError) and falls back to defensive substring
    matching only when no structured signal is available."""
    if isinstance(exc, _ApplicationIncompatibleError):
        return _FAILURE_APP_INCOMPATIBLE

    status = None
    for attr in ("status_code", "http_status", "code"):
        v = getattr(exc, attr, None)
        if isinstance(v, int):
            status = v
            break
    err = str(exc).lower()

    if status == 404 or any(k in err for k in (
            "no endpoints found", "model_decommissioned", "model not found", "does not exist")):
        return _FAILURE_MODEL_UNAVAILABLE
    if status == 410 or "410" in err or " gone" in err:
        return _FAILURE_MODEL_UNAVAILABLE
    if status == 413 or any(k in err for k in (
            "413", "payload too large", "request entity too large",
            "reduce your message size", "too large for model")):
        return _FAILURE_REQUEST_TOO_LARGE
    # 400s are ambiguous — the model exists and is reachable, but the
    # specific request was rejected. This is distinct from deprecation
    # (404/410) and must not be lumped into UNKNOWN: a terms-acceptance
    # gate needs org-admin action (long, model-specific quarantine) while
    # a bad request parameter (e.g. max_tokens over the model's limit) is
    # our own construction error, not evidence the model is unusable.
    if status == 400 or "400" in err:
        if any(k in err for k in ("terms acceptance", "requires terms", "accept the terms")):
            return _FAILURE_TERMS_REQUIRED
        if any(k in err for k in ("max_tokens", "max_completion_tokens", "context_window", "context length")):
            return _FAILURE_BAD_REQUEST
    if status == 401 or any(k in err for k in ("401", "invalid api key", "authentication", "unauthorized")):
        return _FAILURE_AUTH
    if status == 403 or any(k in err for k in ("403", "forbidden", "permission")):
        return _FAILURE_ACCESS_DENIED
    if status == 402 or any(k in err for k in (
            "402", "insufficient_quota", "billing", "quota exceeded", "payment required")):
        return _FAILURE_ACCOUNT_QUOTA
    if status == 429 or any(k in err for k in (
            "429", "rate_limit", "rate limit", "too many requests", "resource_exhausted")):
        return _FAILURE_RATE_LIMITED
    if (status is not None and 500 <= status < 600) or any(k in err for k in (
            "502", "503", "504", "service unavailable", "overloaded", "capacity",
            "upstream", "provider returned error")):
        return _FAILURE_PROVIDER_TRANSIENT
    if any(k in err for k in ("timeout", "timed out", "connection", "network", "remote end closed")):
        return _FAILURE_NETWORK_TRANSIENT
    return _FAILURE_UNKNOWN

_THINK_OPEN_RE = re.compile(r"<think(?:ing)?>", re.I)
_THINK_CLOSE_RE = re.compile(r"</think(?:ing)?>", re.I)
_THINK_BLOCK_RE = re.compile(r"<think(?:ing)?>.*?</think(?:ing)?>", re.I | re.S)


def _strip_reasoning(text):
    """Remove leaked chain-of-thought. Unclosed <think> = ran out mid-thought -> unusable."""
    if not text:
        return text
    t = _THINK_BLOCK_RE.sub("", text)
    if _THINK_CLOSE_RE.search(t):  # closer without opener
        t = _THINK_CLOSE_RE.split(t)[-1]
    if _THINK_OPEN_RE.search(t):
        return ""
    return t.strip()


_UNSUITABLE_NAME_RE = re.compile(r"guard|safeguard|safety|whisper|orpheus|tts|embed|rerank|coder", re.I)
_MODEL_SIZE_RE = re.compile(r"(?<![a-z0-9.])(\d+(?:\.\d+)?)b(?![a-z0-9])", re.I)


def _is_unsuitable_model(model_id: str) -> bool:
    """Non-chat / specialist / tiny (<=4B) models that cannot write a narration script."""
    mid = model_id or ""
    if _UNSUITABLE_NAME_RE.search(mid):
        return True
    sizes = [float(s) for s in _MODEL_SIZE_RE.findall(mid)]
    return bool(sizes) and min(sizes) <= 4.0



def _extract_choice_content(resp) -> str:
    """Shared OpenAI-compatible response validator (Groq / Cerebras /
    SambaNova / OpenRouter all use this shape). Raises
    _ApplicationIncompatibleError rather than letting a bare
    AttributeError/TypeError/IndexError escape as an unexplained failure."""
    try:
        choices = getattr(resp, "choices", None)
        if not choices:
            raise _ApplicationIncompatibleError("no choices in response")
        content = choices[0].message.content
    except _ApplicationIncompatibleError:
        raise
    except Exception as e:
        raise _ApplicationIncompatibleError(f"unparseable response structure: {e}") from e
    _fr = getattr(choices[0], "finish_reason", None)
    _cu = getattr(resp, "usage", None)
    logger.info(
        "[LLM USAGE] finish=%s completion_tokens=%s reasoning_tokens=%s",
        _fr, getattr(_cu, "completion_tokens", None),
        getattr(getattr(_cu, "completion_tokens_details", None), "reasoning_tokens", None),
    )
    if not content:
        _ch = choices[0]
        _u = getattr(resp, "usage", None)
        _rt = getattr(getattr(_u, "completion_tokens_details", None), "reasoning_tokens", None)
        _rl = len(getattr(_ch.message, "reasoning", None) or "")
        raise _ApplicationIncompatibleError(
            f"empty/None content (finish_reason={getattr(_ch, 'finish_reason', None)} "
            f"reasoning_tokens={_rt} reasoning_chars={_rl} "
            f"completion_tokens={getattr(_u, 'completion_tokens', None)})")
    return content


class _LLMModelRegistry:
    """Persistent, provider-agnostic model discovery + health registry.

    Discovery state (what a provider currently advertises) is tracked
    separately from health state (whether the application has actually
    validated the model): a model can be discovered+unverified, discovered
    +verified, or historically-verified-but-no-longer-discovered — these
    stay distinguishable rather than collapsing into one boolean.

    Survives process restarts via atomic JSON writes and tolerates a
    missing/corrupted file (never blocks startup).
    """

    _SCHEMA_VERSION = 1
    _DISCOVERY_TTL = {
        "groq": 3600, "cerebras": 3600, "sambanova": 3600,
        "gemini": 3600, "cloudflare": 3600, "openrouter": 1800,
        "ollama": 300,  # local catalog — cheap to re-check, and can change often
    }
    _MAX_CANDIDATES = 5  # bounds fallback attempts per provider per request

    def __init__(self, path: Optional[Path] = None):
        self._path = Path(
            os.getenv("LLM_MODEL_REGISTRY_PATH", "")
            or str(path or (Path(__file__).resolve().parent / ".llm_model_registry.json"))
        )
        self._data: Dict = {"version": self._SCHEMA_VERSION, "providers": {}, "discovery_meta": {}}
        self._dirty = False
        self._discovery_locks: Dict[str, asyncio.Lock] = {}
        self._load()

    # ── persistence ──────────────────────────────────────────────────────
    def _load(self):
        try:
            if self._path.exists():
                raw = json.loads(self._path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and isinstance(raw.get("providers"), dict):
                    self._data["providers"] = raw.get("providers", {})
                    self._data["discovery_meta"] = raw.get("discovery_meta", {})
                    logger.info(
                        "[LLM REGISTRY] loaded path=%s providers=%d",
                        self._path, len(self._data["providers"]),
                    )
        except Exception as e:
            # A corrupted/stale registry must never prevent startup.
            logger.warning(
                "[LLM REGISTRY] load_failed path=%s reason=%s — starting with empty registry",
                self._path, e,
            )
            self._data = {"version": self._SCHEMA_VERSION, "providers": {}, "discovery_meta": {}}

    def flush(self):
        """Explicit save point — called once per generate() call rather than
        once per record update, to avoid a disk write on every attempt."""
        if not self._dirty:
            return
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_path = tempfile.mkstemp(prefix=".llm_registry_", dir=str(self._path.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(self._data, f)
                os.replace(tmp_path, self._path)
            finally:
                if os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass
            self._dirty = False
        except Exception as e:
            logger.warning("[LLM REGISTRY] save_failed path=%s reason=%s", self._path, e)

    # ── record access ────────────────────────────────────────────────────
    _RECORD_DEFAULTS = {
        "discovery_source": None, "discovered_at": None, "currently_discovered": False,
        "capabilities": {}, "last_verified": None, "last_success": None,
        "last_failure": None, "success_count": 0, "failure_count": 0,
        "failure_class": None, "failure_reason": None,
        "cooldown_until": 0.0, "quarantine_until": 0.0, "latency": None,
    }

    def _rec(self, provider: str, model_id: str) -> Dict:
        p = self._data["providers"].setdefault(provider, {})
        r = p.get(model_id)
        if r is None:
            r = dict(self._RECORD_DEFAULTS)
            p[model_id] = r
        else:
            # Backward-compatible loading: a record loaded from an older
            # registry schema/version may be missing fields this version
            # expects. Backfill rather than KeyError downstream.
            for k, v in self._RECORD_DEFAULTS.items():
                r.setdefault(k, v)
        return r

    def lock_for(self, provider: str) -> asyncio.Lock:
        lk = self._discovery_locks.get(provider)
        if lk is None:
            lk = asyncio.Lock()
            self._discovery_locks[provider] = lk
        return lk

    def discovery_due(self, provider: str) -> bool:
        meta = self._data["discovery_meta"].get(provider, {})
        ttl = self._DISCOVERY_TTL.get(provider, 3600)
        return (time.time() - meta.get("last_attempt", 0.0)) >= ttl

    def record_discovery(self, provider: str, candidates: List[Dict], source: str = "live"):
        now = time.time()
        discovered_ids = set()
        for c in candidates:
            mid = c["model_id"]
            discovered_ids.add(mid)
            r = self._rec(provider, mid)
            r["discovery_source"] = source
            r["discovered_at"] = now
            r["currently_discovered"] = True
            if c.get("capabilities"):
                r["capabilities"] = c["capabilities"]
        # A model previously seen live but absent from this refresh loses
        # "currently discovered" status without erasing its history — it
        # can be revived automatically if it reappears in a future catalog.
        for mid, r in self._data["providers"].get(provider, {}).items():
            if mid not in discovered_ids and r.get("discovery_source") == "live":
                r["currently_discovered"] = False
        meta = self._data["discovery_meta"].setdefault(provider, {})
        meta["last_attempt"] = now
        meta["last_success"] = now
        self._dirty = True
        logger.info("[LLM DISCOVERY] provider=%s discovered=%d source=%s", provider, len(discovered_ids), source)

    def record_discovery_failure(self, provider: str, reason: str):
        self._data["discovery_meta"].setdefault(provider, {})["last_attempt"] = time.time()
        self._dirty = True
        logger.warning(
            "[LLM DISCOVERY] provider=%s failed reason=%s — using cached/bootstrap candidates",
            provider, str(reason)[:160],
        )

    def record_success(self, provider: str, model_id: str, latency: Optional[float] = None):
        r = self._rec(provider, model_id)
        now = time.time()
        r["last_success"] = now
        r["last_verified"] = now
        r["success_count"] = r.get("success_count", 0) + 1
        r["failure_class"] = None
        r["failure_reason"] = None
        r["latency"] = latency
        self._dirty = True
        logger.info("[LLM HEALTH] provider=%s model=%s status=healthy", provider, model_id)

    def record_failure(self, provider: str, model_id: str, failure_class: str, reason: str = ""):
        r = self._rec(provider, model_id)
        now = time.time()
        r["last_failure"] = now
        r["failure_count"] = r.get("failure_count", 0) + 1
        r["failure_class"] = failure_class
        r["failure_reason"] = str(reason)[:200]

        if failure_class == _FAILURE_MODEL_UNAVAILABLE:
            r["quarantine_until"] = now + 6 * 3600  # long recheck interval, not permanent
            logger.warning(
                "[LLM HEALTH] provider=%s model=%s status=quarantined reason=%s",
                provider, model_id, failure_class,
            )
        elif failure_class == _FAILURE_TERMS_REQUIRED:
            # Needs org-admin action on the provider's dashboard — not a
            # deprecated model, so kept out of MODEL_UNAVAILABLE. Long
            # quarantine since this won't resolve on its own.
            r["quarantine_until"] = now + 12 * 3600
            logger.warning(
                "[LLM HEALTH] provider=%s model=%s status=quarantined reason=%s",
                provider, model_id, failure_class,
            )
        elif failure_class == _FAILURE_BAD_REQUEST:
            # Our request params were rejected (e.g. max_tokens exceeded
            # a limit not caught by discovered capabilities). Short
            # cooldown only — the model itself may be fine once the
            # request is corrected, so don't treat it as unusable.
            r["cooldown_until"] = now + 60
        elif failure_class == _FAILURE_REQUEST_TOO_LARGE:
            # Request-size mismatch (HTTP 413). The caller retries the same
            # model once with a reduced max_tokens before this is even
            # recorded a second time, so a single occurrence is likely just
            # our sizing heuristic being off — short cooldown so the model
            # stays eligible. Repeated occurrences mean this model's real
            # ceiling is structurally smaller than we think — quarantine it
            # longer so it stops absorbing retry budget on every call.
            if r["failure_count"] >= 3:
                r["quarantine_until"] = now + 1800
            else:
                r["cooldown_until"] = now + 60
        elif failure_class == _FAILURE_RATE_LIMITED:
            r["cooldown_until"] = now + 45
            logger.warning(
                "[LLM COOLDOWN] provider=%s model=%s reason=429 until=%.0f",
                provider, model_id, r["cooldown_until"],
            )
        elif failure_class in (_FAILURE_PROVIDER_TRANSIENT, _FAILURE_NETWORK_TRANSIENT):
            r["cooldown_until"] = now + 30
        elif failure_class == _FAILURE_APP_INCOMPATIBLE:
            # One bad response is a short cooldown; a model that keeps
            # returning unusable bodies earns a longer, revalidatable
            # quarantine rather than permanent removal.
            if r["failure_count"] >= 3:
                r["quarantine_until"] = now + 3600
            else:
                r["cooldown_until"] = now + 120
        # AUTHENTICATION_FAILURE / ACCESS_DENIED / ACCOUNT_QUOTA_OR_BILLING are
        # provider/account-level, not model-level — deliberately no per-model
        # cooldown/quarantine here; see set_provider_hold().
        self._dirty = True

    def set_provider_hold(self, provider: str, seconds: float, reason: str):
        meta = self._data["discovery_meta"].setdefault(provider, {})
        meta["provider_hold_until"] = time.time() + seconds
        meta["provider_hold_reason"] = reason
        self._dirty = True
        logger.warning(
            "[LLM ACCOUNT] provider=%s status=hold reason=%s until=%.0f",
            provider, reason, meta["provider_hold_until"],
        )

    def provider_hold_active(self, provider: str) -> bool:
        meta = self._data["discovery_meta"].get(provider, {})
        return time.time() < meta.get("provider_hold_until", 0.0)

    def increment_429(self, provider: str) -> int:
        meta = self._data["discovery_meta"].setdefault(provider, {})
        meta["consecutive_429"] = meta.get("consecutive_429", 0) + 1
        self._dirty = True
        return meta["consecutive_429"]

    def reset_429(self, provider: str):
        meta = self._data["discovery_meta"].setdefault(provider, {})
        if meta.get("consecutive_429"):
            meta["consecutive_429"] = 0
            self._dirty = True

    def capability_max_tokens(self, provider: str, model_id: str) -> Optional[int]:
        """Discovered per-model completion-token ceiling, if the provider's
        catalog exposes one. Distinct from context_window: a model's total
        context can vastly exceed what it accepts in max_tokens for a single
        completion (e.g. Groq's allam-2-7b: large context_window, 4096
        max_completion_tokens) and conflating the two produces invalid
        requests."""
        r = self._data["providers"].get(provider, {}).get(model_id)
        if not r:
            return None
        caps = r.get("capabilities") or {}
        v = caps.get("max_completion_tokens")
        return v if isinstance(v, int) and v > 0 else None

    def is_blocked(self, provider: str, model_id: str, now: float) -> bool:
        r = self._data["providers"].get(provider, {}).get(model_id)
        if not r:
            return False
        return r.get("cooldown_until", 0.0) > now or r.get("quarantine_until", 0.0) > now

    def ranked(
            self, provider: str, static_bootstrap: List[str],
            now: Optional[float] = None, restrict_to: Optional[set] = None,
    ) -> List[str]:
        """Evidence-based candidate ordering:
          1. eligible (not cooling down / quarantined)
          2. tier: live-discovered+verified > live-discovered-unverified
             > historically-verified > static-bootstrap-only
          3. recent success recency, then total success count
          4. deterministic tie-break: static-list order, then alphabetical
        Capped at _MAX_CANDIDATES so a single request has a bounded number
        of fallback attempts regardless of how large the discovered pool is.
        `restrict_to`, when given, scopes candidates to a task-specific
        allowlist (e.g. the metadata-generation OpenRouter model subset)
        while still drawing health/ranking evidence from the registry.
        """
        now = now or time.time()
        provider_recs = self._data["providers"].get(provider, {})
        static_rank = {m: i for i, m in enumerate(static_bootstrap)}

        candidate_ids = set(static_bootstrap) | set(provider_recs.keys())
        if restrict_to is not None:
            candidate_ids &= set(restrict_to)
        eligible = [m for m in candidate_ids
                    if not self.is_blocked(provider, m, now) and not _is_unsuitable_model(m)]

        def tier(mid: str) -> int:
            r = provider_recs.get(mid)
            if not r:
                return 3  # never discovered live, never verified
            if r.get("currently_discovered") and r.get("last_verified"):
                return 0
            if r.get("currently_discovered"):
                return 1
            if r.get("last_verified"):
                return 2
            return 3

        def sort_key(mid: str):
            r = provider_recs.get(mid, {})
            latency = r.get("latency")
            # Latency is one ranking factor among otherwise-eligible models,
            # not the primary one: it only breaks ties within the same tier
            # after recency/success-count, and a model with no recorded
            # latency yet must not be penalized ahead of a slower verified
            # one, hence the neutral (non-infinite) fallback.
            latency_key = latency if isinstance(latency, (int, float)) else 0.0
            return (
                tier(mid),
                -(r.get("last_success") or 0.0),
                -(r.get("success_count") or 0),
                latency_key,
                static_rank.get(mid, 999),
                mid,
            )

        eligible.sort(key=sort_key)
        ordered = eligible[: self._MAX_CANDIDATES]
        if ordered:
            logger.info("[LLM SELECT] provider=%s ranked=%s", provider, ordered)
        return ordered


# ── Tone / keyword detection ───────────────────────────────────────────────────
_MEDICAL_KEYWORDS = {
    "disease","syndrome","infection","virus","bacteria","cancer","diabetes",
    "hypertension","eclampsia","preeclampsia","pregnancy","symptom","treatment",
    "diagnosis","medication","surgery","herpes","anemia","malaria","tuberculosis",
    "stroke","heart","kidney","liver","lung","blood","immune","vaccine","therapy",
    "clinical","patient","doctor","nurse","hospital","medical","health","placenta",
    "praevia","uterus","cervix","ovary","fallopian","prenatal","obstetric",
    "pancreas","spleen","bladder","colon","bowel","intestine","appendix",
}
_SPIRITUAL_KEYWORDS = {
    "god","jesus","christ","bible","faith","prayer","holy","spirit",
    "transfiguration","resurrection","gospel","sermon","church","worship",
    "salvation","grace","scripture","heaven","blessing","miracle","spiritual",
    "soul","divine","prophet","apostle","angel","mosque","quran","buddhist",
    "meditation","dharma","karma","enlightenment",
}


def detect_tone(topic: str) -> str:
    tl = topic.lower()
    m = sum(1 for kw in _MEDICAL_KEYWORDS   if kw in tl)
    s = sum(1 for kw in _SPIRITUAL_KEYWORDS if kw in tl)
    if m >= s and m > 0:
        return "medical_serious"
    if s > 0:
        return "spiritual_inspirational"
    return "general_informative"


# ── System prompts ─────────────────────────────────────────────────────────────
_SYSTEM_PROMPTS = {
    "medical_serious": """\
You are a medical educator and master storyteller creating viral YouTube scripts for a health education channel.
Tone     : professional, evidence-based, clear, safety-conscious — yet deeply human and engaging.
Language : define every medical term in plain English immediately after using it.
Style    : conversational yet authoritative — like a knowledgeable friend who happens to be a doctor.
Narrative: Lead with a hook that creates urgency. Build curiosity. Deliver payoff. Close with action.
REQUIRED : Every script MUST include one common medical myth, its correction, and one actionable takeaway.
REQUIRED : End with a clear call-to-action AND a one-sentence medical disclaimer.""",

    "spiritual_inspirational": """\
You are a thoughtful content creator writing viral YouTube scripts on spiritual and faith topics.
Tone     : warm, reflective, uplifting, reverent — yet gripping from the very first line.
Style    : storytelling first — open with a question or vivid scene that pulls the viewer in.
Narrative: Create wonder. Build tension between doubt and faith. Deliver revelation. Invite reflection.
REQUIRED : Every script MUST include one common spiritual misconception and its truth.
REQUIRED : End with an invitation to reflect AND a community call-to-action.""",

    "general_informative": """\
You are an educational content creator writing viral YouTube scripts on any topic.
Tone     : neutral, clear, engaging, friendly — with the energy of a great podcast host.
Style    : fact-driven storytelling with real examples, surprising revelations, and practical takeaways.
Narrative: Hook hard. Open a loop. Deliver value. Close the loop. Leave them wanting more.
MYTH RULE: Only inject a myth correction if the topic is educational, scientific, medical, or
           psychological AND a genuine widespread misconception exists. Do NOT force a myth into
           relationship, lifestyle, sports, spiritual, or entertainment scripts where none fits naturally.
REQUIRED : End with a clear takeaway summary AND a subscribe call-to-action.""",
}

_METADATA_SYSTEM = """\
You are a YouTube SEO and viral content specialist with a proven track record of generating millions of views.
Generate concise, optimised, curiosity-driven metadata that compels clicks.
Be direct — no preamble, no explanation, just the formatted output.
CRITICAL: The user's original topic is the primary title. You may refine or sharpen it, but NEVER replace it with a generic viral template (no "The Truth About", "Shocking Reality", "Doctors Hate This")."""

_HOOKS_SYSTEM = """\
You are a viral content strategist specialising in YouTube hooks.
Your hooks stop scrollers cold. They use emotional triggers: curiosity, fear, doubt, surprise.
Every hook speaks directly to "you" (the viewer). Every hook is under 15 words.
Output only the hooks — no numbering, no explanation, no punctuation beyond the hook itself."""

_SHORTS_SYSTEM = """\
You are a YouTube Shorts specialist. You extract or write standalone 15–30 second clips from long-form scripts.
Each clip must open with a hook, stand completely alone (no context needed), and deliver one sharp insight.
Write for spoken delivery. Be punchy. Be clear. Be impossible to scroll past."""

# Scene-query generation (BLOCK 1) is handled outside this
# suffix and out of the main narration call entirely — see
# `_SCENE_QUERY_SYSTEM` and `_generate_scene_queries_for_script()` below.
#
# Root cause of the original bug: BLOCK 1 (scene queries) and BLOCK 2
# (visual metadata) were both requested inside the SAME single completion
# as the narration script. For longer scripts (e.g. 900-word target), the
# combined output (narration + a large per-sentence query JSON array +
# a metadata object) could exceed the available output tokens, causing the
# scene-query JSON to be cut off mid-string. The truncated JSON was then
# "recovered" by salvaging whatever inner arrays parsed before the cutoff
# point, and that partial list was accepted and logged as if it were the
# complete result — with no check against how many sentences actually
# needed scene queries.
#
# scene queries are now generated in their own dedicated LLM call
# AFTER the final narration text is known (post word-count retry), sized
# to the actual number of narration sentences, and validated for
# completeness (exact array-count match) with retries on truncation.
# This suffix now only asks for BLOCK 2 (visual metadata), which is a
# small, roughly fixed-size JSON object and not a per-sentence structure,
# so it is far less prone to truncation.
_VISUAL_META_SUFFIX = """

---
## VISUAL METADATA GENERATION (append AFTER the script)
After completing the full narration script above, append a single JSON
object with visual planning metadata. Scene-by-scene visual search
queries are generated in a SEPARATE step and must NOT be included here.

This metadata is for the visual pipeline only — it MUST NOT appear inside
the narration. The narration text must remain completely clean.

Output format:
===VISUAL_META_JSON===
{
  "visual_queries": ["query 1", "query 2", "query 3"],
  "scene_type": "medical|historical|educational|spiritual|general|sports|relationship",
  "visual_bias": "video|image|mixed",
  "avoid_domains": ["list of domain strings to penalise"],
  "prefers_diagrams": true|false,
  "historical_mode": true|false,
  "educational_mode": true|false,
  "emotional_context": "neutral|tense|hopeful|serious|inspirational",
  "domain_tags": ["tag1", "tag2"],
  "hooks": ["hook 1", "hook 2", "hook 3", "hook 4", "hook 5"],
  "titles": ["title 1", "title 2", "title 3", "title 4", "title 5"],
  "description": "full YouTube description text",
  "seo_tags": ["tag1", "tag2", "tag3", "tag4", "tag5"],
  "topic_dna": "3-6 word core theme classifier for this topic",
  "thumbnail_text": ["OPTION 1", "OPTION 2", "OPTION 3"]
}
===END_VISUAL_META===

Rules for BLOCK 2:
- visual_queries: 3–8 stock search terms that best represent the whole video.
- scene_type: single string matching one of the listed categories.
- visual_bias: "video" if footage best; "image" if diagrams/stills best; "mixed" otherwise.
- avoid_domains: list ONLY domains genuinely irrelevant/harmful to this topic.
  Examples: medical topic → ["sports","ocean"]; sports topic → ["surgery","hospital"];
  historical topic → ["modern_city","skyscrapers","electronics"].
  Leave empty [] if no domains need exclusion.
- prefers_diagrams: true for medical, anatomical, educational, science content.
- historical_mode: true for ancient history, biblical, archaeological topics.
- educational_mode: true for science, health, how-things-work content.
- emotional_context: overall emotional register of the narration.
- domain_tags: 2–6 short lowercase tags (e.g. "neurology", "ancient_egypt").
- hooks: exactly 5 hooks, each under 15 words, using curiosity/fear/doubt/surprise, speaking to "you".
- titles: exactly 5 titles, each ≤60 characters, curiosity-driven, no "The Truth About" / "Shocking Reality" templates.
- description: structured as hook paragraph, then chapter markers (0:00 - Chapter Title), then 3-5  takeaways, then CTA, then hashtags.
- seo_tags: 10-15 tags mixing primary keywords, long-tail phrases, and beginner queries. No filler like "video" or "youtube".
- topic_dna: a short internal classifier string, not shown to viewers.
- - thumbnail_text: exactly 3 ALL-CAPS options, 3-6 words each. Each must name something specific that THIS script actually covers, use only facts and numbers the script states, and take a different angle. Never invent statistics, diagnoses, outcomes or urgency the script does not support. No unsupported sensational medical claims. No generic filler ("COMPLETE GUIDE", "THE TRUTH ABOUT"). Must NOT reuse the first words of any title you write.
Return every key in the schema. Never omit keys. If uncertain, return [] or "" instead.
No explanations. No markdown code fences.
===END_VISUAL_META===
"""


def _merge_scene_suffix(base_system: str, tone: str) -> str:
    """Append visual-metadata (BLOCK 2 only) instructions to the system prompt.
     scene queries (formerly BLOCK 1) are no longer requested here —
    see _SCENE_QUERY_SYSTEM and _generate_scene_queries_for_script()."""
    return base_system + _VISUAL_META_SUFFIX


# ── Dedicated scene-query system prompt (separated call) ────────────────────
# Used ONLY by Three6TeensScriptAgent._generate_scene_queries_for_script().
# Kept isolated from narration/metadata generation so its output size scales
# with (and is validated against) the actual number of narration sentences,
# instead of competing with narration + metadata for the same token budget.
_SCENE_QUERY_SYSTEM = """\
You are a senior visual director for documentary stock footage.
You will be given a numbered list of narration sentences from a finished
script. For EACH sentence, produce 5–12 distinct, visually filmable queries.

Rules:
- Each query must describe a concrete visual that could be filmed or animated.
- NEVER output vague concepts or generic stock descriptions
  (e.g. "doctor in hospital corridor", "patient walking", "nurse smiling").
- ALWAYS prefer, in this order: animations > anatomical diagrams >
  microscopic/physiological visuals > surgical footage > real clinical footage.
- Convert emotional tone into visual contrast — NOT emotional wording.

OUTPUT FORMAT (MANDATORY):
Return ONLY a single top-level JSON array. It must contain EXACTLY one inner
array per narration sentence given, in the same order as the sentences.
Each inner array holds 5–12 query strings.
Shape: [["q1","q2","q3","q4","q5"], ["q1","q2",...], ...]
No markdown code fences. No explanations. No text before or after the JSON.
Do not skip, merge, or split sentences — the inner-array count MUST equal
the number of sentences given.
"""

# ── Audience instructions ──────────────────────────────────────────────────────
_AUDIENCE = {
    "general":       "Write for a general adult audience. Use everyday language. Define technical terms immediately.",
    "students":      "Write for students aged 14–25. Engaging, relatable, slightly informal. Vary sentence rhythm.",
    "professionals": "Write for subject-matter experts. Use technical terminology freely. Be concise and evidence-based.",
    "beginners":     "Write for complete beginners. Zero jargon — explain every term right away. Keep it simple and warm.",
}

# ── Duration → word count ──────────────────────────────────────────────────────
_DURATION_WORDS = {
    "1":150, "2":300, "3":450, "4":600, "5":750, "6":900,
    "7":1050, "8":1200, "9":1350, "10":1500, "12":1800, "15":2250,
    "20":3000, "25":3625, "30":4350,
}

def _DURATION_WORDS_lookup(duration: str) -> int:
    """
    Resolve duration string → target word count.
    Handles: '15 sec', '20s', '45 sec', '90 sec', '1 min', '5 min', '30 min', '180 sec'.
    """
    _WORDS_PER_MINUTE = 145
    _d = duration.lower().strip()

    # Explicit seconds patterns: '15 sec', '20s', '45seconds', '90 sec' etc.
    _sec_m = re.search(r"(\d+)\s*s(?:ec(?:onds?)?)?(?!\s*min|\w)", _d)
    if _sec_m:
        _secs = int(_sec_m.group(1))
        return max(25, int(_secs / 60 * _WORDS_PER_MINUTE))

    # Minute patterns: '5 min', '30 min', '5 minutes' etc.
    _min_m = re.search(r"(\d+)\s*min", _d)
    if _min_m:
        _mins = int(_min_m.group(1))
        # Clamp to supported range
        _mins = max(1, min(_mins, 30))
        return _DURATION_WORDS.get(str(_mins), max(25, int(_mins * _WORDS_PER_MINUTE)))

    # Bare integer — treat as minutes (legacy behaviour)
    _bare = re.search(r"^(\d+)$", _d)
    if _bare:
        _v = int(_bare.group(1))
        # If looks like seconds (unlikely to be 180+ min video)
        if _v > 60:
            return max(25, int(_v / 60 * _WORDS_PER_MINUTE))
        return _DURATION_WORDS.get(str(_v), max(25, int(_v * _WORDS_PER_MINUTE)))

    # Final fallback — grab first number, assume minutes
    _m = re.search(r"(\d+)", _d)
    return _DURATION_WORDS.get(_m.group(1), 750) if _m else 750

_RANGE_MAP = {
    "1-2 minutes":"1 min","2-3 minutes":"2 min","3-4 minutes":"3 min",
    "4-5 minutes":"4 min","5-10 minutes":"5 min",
    "short":"2 min","medium":"5 min","long":"10 min",
}

# ── Word budget → token budget ──────────────────────────────────────────────
# REVISED (Phase 1 correction pass — see review below). floor/soft_ceil are
# UNCHANGED from the original tuning (short-form 0.70x-1.40x, long-form
# 0.80x-1.20x) — that acceptance-window logic was already working and is
# preserved as-is per the "don't touch working tuning" instruction.
#
# hard_ceil is DECOUPLED from a target-relative multiplier (the previous
# formula added a flat +20% of TARGET on top of soft_ceil, which compounded
# differently per branch: short-form landed at 1.60x target, long-form at
# 1.40x target — an opaque, inconsistent stack that a reviewer correctly
# flagged as too loose, e.g. 240 words tolerated for a 150-word/60-second
# target). The revised formula expresses the hard-ceiling margin as words
# ABOVE the already-tuned soft_ceil, not as a further ratio-of-target:
#   hard_ceil = soft_ceil + max(20, 10% of target_words)
# The 10%-of-target term keeps the margin proportionate for longer videos
# (long-form: soft 1.20x -> hard ~1.30x-1.32x, materially tighter than the
# old 1.40x). The 20-word floor exists ONLY to stop tiny short-form targets
# (30-sec clips can be as low as ~70 words) from being hard-rejected by
# ordinary few-word variance around the soft boundary — the existing
# comments elsewhere in this file already document that short-form output
# has unusually large natural fluctuation, so a fixed minimum margin
# preserves that established tolerance instead of rejecting it away.
_TOKENS_PER_WORD          = 1.6   # ~1.5 tokens/word measured on representative
                                   # spoken-narration prose (chars/4 heuristic);
                                   # 1.6 keeps a small margin against truncation —
                                   # see the documented BLOCK-1/BLOCK-2 truncation
                                   # bug this file already fixed once (comment
                                   # above _METADATA_SYSTEM) for why under-sizing
                                   # max_tokens is the more expensive failure mode
_VISUAL_META_TOKEN_BUDGET = 650   # BLOCK 2 JSON (visual_queries, scene_type,
                                   # hooks, titles, description w/ chapters+CTA,
                                   # seo_tags, etc.) IS generated in this same
                                   # completion (see _VISUAL_META_SUFFIX / STEP 4
                                   # of _generate_script_only) so this token cost
                                   # is real, not double-counted — a maximal
                                   # realistic instance of the schema measured
                                   # ~594 tokens (chars/4) end-to-end; 650 keeps
                                   # ~10% headroom without restoring the
                                   # unjustified flat 700
_TOKEN_SAFETY_MARGIN      = 100
_MAX_TOKENS_CEILING       = 12000  # sane upper bound so a malformed/huge duration
                                    # string can never request an unbounded budget
_HARD_CEIL_MIN_MARGIN     = 20    # floor-word margin above soft_ceil, see above
_HARD_CEIL_MARGIN_RATIO   = 0.10  # proportional margin above soft_ceil, see above
_MAX_RECOVERY_ATTEMPTS    = 2     # extra untried-provider attempts before the template fallback


def _script_word_budget(duration: str, target_words: int, include_scene_queries: bool = True) -> Dict:
    """Returns {floor, soft_ceil, hard_ceil, max_tokens} for a script generation
    call. See module comment above for the soft-vs-hard rationale."""
    try:
        _d = duration.lower()
        _sec_m = re.search(r"(\d+)\s*s(?:ec(?:onds?)?)?(?!\s*min|\w)", _d)
        _min_m = re.search(r"(\d+)\s*min", _d)
        if _sec_m:
            _dur_secs = int(_sec_m.group(1))
        elif _min_m:
            _dur_secs = int(_min_m.group(1)) * 60
        else:
            _dur_secs = target_words / 145 * 60  # back-derive
    except Exception:
        _dur_secs = target_words / 145 * 60

    if _dur_secs <= 60:
        floor     = int(target_words * 0.70)
        soft_ceil = int(target_words * 1.40)
    else:
        floor     = int(target_words * 0.80)
        soft_ceil = int(target_words * 1.20)

    # Single proportional acceptance ceiling = target * (class ratio + 10%), with no
    # absolute-word floor. A script at or below it is accepted exactly as generated;
    # above it is rejected into the existing retry/recovery path. soft_ceil is set
    # equal to hard_ceil so the former retry-and-maybe-replace band between them is gone.
    hard_ceil = soft_ceil + int(target_words * _HARD_CEIL_MARGIN_RATIO)
    soft_ceil = hard_ceil

    max_tokens = int(hard_ceil * _TOKENS_PER_WORD) + _TOKEN_SAFETY_MARGIN
    if include_scene_queries:
        max_tokens += _VISUAL_META_TOKEN_BUDGET
    max_tokens = min(max_tokens, _MAX_TOKENS_CEILING)

    return {
        "floor": floor, "soft_ceil": soft_ceil,
        "hard_ceil": hard_ceil, "max_tokens": max_tokens,
    }


class Three6TeensScriptAgent:
    """
    Viral Content Generation Engine for YouTube health & education channels.

    Generates a full content package per topic:
      • Main script (narration + visual cues)
      • TTS-ready clean script
      • 5 viral hooks
      • 3 standalone Shorts clips
      • 5 curiosity-driven titles
      • Full YouTube description with chapters
      • SEO tags
      • 3 conflict-driven thumbnail options

    Usage
    ─────
    result = await agent.generate(
        "placenta praevia",
        duration="5 min",
        audience="pregnant women",
        tone="medical_serious",
        mode="youtube",          # "youtube" (default) or "tts"
    )

    result["clean_script"]    # TTS-ready narration
    result["hooks"]           # list[str] — 5 viral hooks
    result["shorts"]          # list[str] — 3 Shorts clips
    result["titles"]          # list[str] — 5 titles
    result["title"]           # str       — best title
    result["description"]     # str       — with chapters
    result["tags"]            # list[str]
    result["thumbnail_text"]  # list[str]
    """

    # NOTE: these lists are no longer the authoritative candidate source.
    # They now serve only as (a) bootstrap candidates before the first
    # successful live discovery, and (b) an emergency fallback if a
    # discovery call itself fails. Actual eligibility/ranking is computed
    # by self._registry (_LLMModelRegistry) from live per-provider catalogs.
    # Kept intentionally small/current, but a stale entry here is no longer
    # able to permanently block a newly discovered model, nor does removing
    # a dead entry here do anything but tidy the bootstrap set.
    _GROQ_MODELS = [
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-120b",
    ]
    # Groq's /v1/models discovery returns the account's ENTIRE model
    # catalog (chat models, language-specialist models, even TTS models),
    # and ranked()'s ordering is purely health/latency/recency-based with no
    # capability or task-fit awareness. A never-tried model defaults to
    # latency_key=0.0, which sorts ahead of a proven model with a real
    # recorded latency — so an unsuited model (e.g. allam-2-7b, a 7B
    # Arabic-specialist model; canopylabs/orpheus-arabic-saudi, a TTS voice
    # model) can become the top-ranked "chat completion" candidate and
    # produce degenerate output that still happens to satisfy the word-count
    # validators. Restrict Groq candidates to this vetted set regardless of
    # what live discovery finds.
    _GROQ_ALLOWED_MODELS = {
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-120b",
    }
    _CEREBRAS_MODELS = [
        "gpt-oss-120b",
    ]
    _SAMBANOVA_MODELS = [
        "Meta-Llama-3.3-70B-Instruct",
    ]
    _GEMINI_MODELS = [
        "gemini-2.5-flash",
    ]
    _CLOUDFLARE_MODELS = [
        "@cf/meta/llama-3.1-8b-instruct",
    ]
    _OR_MODELS = [
        "meta-llama/llama-3.3-70b-instruct:free",  # still live — keep, longest-running free Llama
        "poolside/laguna-m.1:free",  # live — flagship coding-capable, 256K ctx
        "nvidia/nemotron-3-ultra-550b-a55b:free",  # live — large reasoning MoE, 1M ctx
        "cohere/north-mini-code:free",  # live — 256K ctx
        "poolside/laguna-xs-2.1:free",  # live — smaller/faster fallback
    ]
    _OR_MODELS_METADATA = [
        "meta-llama/llama-3.3-70b-instruct:free",
        "poolside/laguna-m.1:free",
        "cohere/north-mini-code:free",
    ]

    _hook_pool_general = [
        "Most people have never questioned what they know about {topic}.",
        "What actually happens inside the body with {topic}?",
        "{topic} is more complex than you've been told.",
        "The part of {topic} nobody explains clearly.",
        "Why common advice about {topic} keeps failing people.",
        "One thing about {topic} that changes everything.",
        "Stop misreading the signs of {topic}.",
        "{topic} — the mechanism most people miss.",
        "Is everything you know about {topic} actually wrong?",
        "What doctors see first when they think about {topic}.",
    ]
    _hook_pool_medical = [
        "Your body is sending signals about {topic} you may be ignoring.",
        "The biology of {topic} explained in plain language.",
        "Why {topic} is misdiagnosed more often than you'd expect.",
        "Understanding {topic} could change how you protect yourself.",
        "Most people wait too long to address {topic} — here's why.",
        "{topic}: what actually happens inside the body.",
        "The hidden mechanism behind {topic}, explained simply.",
        "Doctors explain {topic} differently than the internet does.",
        "What {topic} looks like before symptoms become obvious.",
        "Why managing {topic} is harder than the headlines suggest.",
    ]

    def __init__(self, groq_api_key=None, openrouter_api_key=None):
        self._groq_client = None
        self._or_client = None
        self._cerebras_client = None
        self._sambanova_client = None
        self._gemini_client = None
        self._cloudflare_client = None
        self._last_result: Optional[Dict] = None

        # Unified discovery/health registry — single source of truth for
        # per-model cooldown/quarantine/success state across all five
        # providers, plus provider-level account/auth holds (401/402/403).
        # Replaces the previous five parallel quarantine sets, five cooldown
        # dicts, and the _provider_health / _429_count dicts.
        self._registry = _LLMModelRegistry()
        self._last_success_provider: Optional[str] = None
        # best-effort model tracking (for scene-query logging) — set by
        # the provider _call_* methods right before a successful return.
        self._last_success_model: Optional[str] = None
        # explicit completeness flag for the dedicated scene-query call —
        # None = not yet run this generation, True = exact sentence-count match,
        # False = exhausted retries without a complete match (partial/None result).
        self._scene_queries_complete: Optional[bool] = None
        # _run_metadata_complete is reset at the top of each generate() call
        self._run_metadata_complete: bool = False
        # instance-level (not class-level) last-success and hook cooldown tracking
        self._or_last_success: Optional[str] = None
        self._used_hook_sigs: set = set()

        # ── Groq ──────────────────────────────────────────────────────────────
        key = groq_api_key or os.getenv("GROQ_API_KEY", "")
        if key and _GROQ_OK:
            try:
                self._groq_client = Groq(api_key=key)
                logger.info(" Groq client ready (primary)")
            except Exception as e:
                logger.warning("Groq init failed: %s", e)

        # ── Cerebras — deferred client creation until first use ───────────────
        # Store the key only; create the client on the first _call_cerebras() call.
        # Avoids TCP/SSL warmup cost (~5-8s) at startup when Groq is healthy.
        self._cerebras_api_key = os.getenv("CEREBRAS_API_KEY", "")
        if not _CEREBRAS_OK:
            logger.warning(" Cerebras SDK not installed — skipping")
            self._cerebras_api_key = ""
        elif not self._cerebras_api_key:
            logger.debug(" CEREBRAS_API_KEY not set — Cerebras unavailable")
        else:
            logger.info(" Cerebras deferred (client created on first use)")

        # ── SambaNova — deferred client creation until first use ──────────────
        # Store the key only; create the client on the first _call_sambanova() call.
        self._sambanova_api_key = os.getenv("SAMBANOVA_API_KEY", "")
        if self._sambanova_api_key and _SAMBANOVA_OK:
            logger.info(" SambaNova deferred (client created on first use)")

        # ── Gemini — deferred client creation until first use ─────────────────
        # Store the key only; create the client on the first _call_gemini() call.
        self._gemini_api_key = (
            os.getenv("GEMINI_API_KEY", "").strip()
            or os.getenv("GOOGLE_API_KEY", "").strip()
            or os.getenv("GOOGLE_AI_API_KEY", "").strip()
        )
        if self._gemini_api_key and _GEMINI_OK:
            logger.info(" Gemini deferred (client created on first use)")

        # ── Cloudflare Workers AI — deferred client creation until first use ──
        # Uses Workers AI's OpenAI-compatible endpoint, so it reuses the same
        # `openai` SDK client as SambaNova/OpenRouter rather than a new
        # transport — only the base_url/model-id shape differs. Both
        # CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN are required; either
        # missing simply leaves Cloudflare unavailable, same as any other
        # optional provider.
        self._cloudflare_account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
        self._cloudflare_api_key = os.getenv("CLOUDFLARE_API_TOKEN", "")
        if self._cloudflare_account_id and self._cloudflare_api_key and _OR_OK:
            logger.info(" Cloudflare Workers AI deferred (client created on first use)")
        else:
            self._cloudflare_account_id = ""
            self._cloudflare_api_key = ""

        # ── OpenRouter — deferred client creation until first use ─────────────
        # Store the key only; create the client on the first _call_openrouter() call.
        self._openrouter_api_key = openrouter_api_key or os.getenv("OPENROUTER_API_KEY", "")
        if self._openrouter_api_key and _OR_OK:
            logger.info(" OpenRouter deferred (client created on first use)")

        # ── Ollama — local fallback, HTTP-only, no SDK client/key ─────────────
        # Talks to the already-running systemd-managed `ollama serve` over
        # plain HTTP. No model ID is configured here — see _discover_ollama,
        # which is the only source of Ollama model identities.
        self._ollama_base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
        logger.info(" Ollama local fallback configured base_url=%s", self._ollama_base_url)

        _has_fallback = any([
            self._cerebras_api_key and _CEREBRAS_OK,
            self._sambanova_api_key and _SAMBANOVA_OK,
            self._gemini_api_key and _GEMINI_OK,
            self._cloudflare_account_id and self._cloudflare_api_key and _OR_OK,
            self._openrouter_api_key and _OR_OK,
        ])
        if not self._groq_client and not _has_fallback:
            logger.warning(" No API client configured — template fallback will be used.")

    # ── Public API ─────────────────────────────────────────────────────────────

    async def generate(
            self,
            topic: str,
            duration: str = "5 min",
            tone: str = "auto",
            audience: str = "general",
            outline: str = "",
            custom_instructions: str = "",
            mode: str = "youtube",  # "youtube" | "tts"
            **kwargs,
    ) -> Dict:
        """
        Generate a full viral content package.

        Parameters
        ──────────
        topic               : subject of the video
        duration            : e.g. "5 min", "8 min", "short", "medium"
        tone                : "auto" | "medical_serious" | "spiritual_inspirational" | "general_informative"
        audience            : "general" | "students" | "professionals" | "beginners" | free-text
        outline             : optional content guide (treated as flexible reference, not rigid rule)
        custom_instructions : any extra prompt instructions
        mode                : "youtube" (full paragraphs, emotional) | "tts" (cleaner pacing)
        """
        # reset per-run state at the start of every generate() call
        self._run_metadata_complete = False
        self._scene_queries: Optional[List[List[str]]] = None
        self._scene_queries_complete: Optional[bool] = None
        self._visual_meta: Optional[Dict] = None

        duration = _RANGE_MAP.get(duration.strip(), duration)
        if tone == "auto":
            tone = detect_tone(topic)

        target_words = self._duration_to_words(duration)
        audience_text = _AUDIENCE.get(audience, f"Write specifically for: {audience}.")

        # Token economy and hard-reject ceiling.
        _budget = _script_word_budget(duration, target_words, include_scene_queries=True)
        _RETRY_FLOOR = _budget["floor"]
        _RETRY_CEIL = _budget["soft_ceil"]
        _HARD_CEIL = _budget["hard_ceil"]
        _max_tokens = _budget["max_tokens"]
        _RISK_HIGH = int(target_words * 1.15)
        _RISK_MEDIUM = int(target_words * 1.10)

        logger.info(
            " Generating | topic='%s' | %s (~%d words) | tone=%s | audience=%s | mode=%s | "
            "floor=%d soft_ceil=%d hard_ceil=%d max_tokens=%d",
            topic, duration, target_words, tone, audience, mode,
            _RETRY_FLOOR, _RETRY_CEIL, _HARD_CEIL, _max_tokens,
        )

        # ── STEP 2: Generate main script ───────────────────────────────────────
        script_raw = await self._generate_script_only(
            topic, duration, target_words, tone,
            audience_text, outline, custom_instructions, mode=mode,
            include_scene_queries=True,
            max_tokens=_max_tokens,
        )
        _tried_providers = {self._last_success_provider} if self._last_success_provider else set()

        actual_words = len(script_raw.split())

        if actual_words > _HARD_CEIL:
            needs_retry = True
            _risk = "hard_reject"
            _hard_reject = True
            logger.warning(
                "[LLM] script_length=REJECTED words=%d hard_ceil=%d target=%d — "
                "OUTPUT_TOO_LONG, not used downstream",
                actual_words, _HARD_CEIL, target_words,
            )
            if self._last_success_provider:
                self._registry.record_failure(
                    self._last_success_provider,
                    getattr(self, "_last_success_model", None) or "unknown",
                    _FAILURE_OUTPUT_TOO_LONG,
                    f"actual_words={actual_words} hard_ceil={_HARD_CEIL} target={target_words}",
                )
        else:
            _hard_reject = False
            if actual_words >= _RETRY_FLOOR and actual_words <= _RETRY_CEIL:
                needs_retry = False
                if actual_words > _RISK_HIGH:
                    _risk = "medium"
                elif actual_words > _RISK_MEDIUM:
                    _risk = "low"
                else:
                    _risk = "none"
            elif actual_words < _RETRY_FLOOR:
                needs_retry = True
                _risk = "none"
            else:  # between soft_ceil and hard_ceil — tolerated, but flagged
                needs_retry = True
                _risk = "high"

        _pct = actual_words / max(target_words, 1) * 100
        logger.info(
            "[LLM] target_words=%d actual_words=%d pct=%.1f%% retry=%s duration_risk=%s",
            target_words, actual_words, _pct, needs_retry, _risk,
        )

        if needs_retry:
            if actual_words > _RETRY_CEIL:
                logger.warning(
                    "[LLM] Script TOO LONG (%d words, soft_ceil=%d hard_ceil=%d) — retrying CONCISE",
                    actual_words, _RETRY_CEIL, _HARD_CEIL,
                )
                length_instruction = (
                    f"Your previous script was {actual_words} words — catastrophically long "
                    f"(hard ceiling {_RETRY_CEIL}). Rewrite CONCISELY. Target: {target_words} words. "
                    f"Keep storytelling and educational depth. Cut repetition and filler only."
                )
            else:
                logger.warning(
                    "[LLM] Script TOO SHORT (%d words, floor=%d) — retrying EXPAND",
                    actual_words, _RETRY_FLOOR,
                )
                length_instruction = (
                    f"Your previous script was only {actual_words} words — too short "
                    f"(minimum {_RETRY_FLOOR}). Expand each section with examples, analogies, "
                    f"and deeper explanations. Target: {target_words} words. "
                    f"Preserve documentary quality and emotional flow."
                )

            # Use a small pre-retry cooldown to avoid an immediate Groq 429 burst.
            if self._last_success_provider == "groq":
                logger.info("[LLM] pre-retry cooldown=4s (groq burst prevention)")
                await asyncio.sleep(4)

            retry_raw = await self._generate_script_only(
                topic, duration, target_words, tone, audience_text,
                outline, custom_instructions, mode,
                extra_instruction=length_instruction,
                include_scene_queries=True,
                is_retry=True,
                max_tokens=_max_tokens,
            )
            if self._last_success_provider:
                _tried_providers.add(self._last_success_provider)

            if retry_raw:
                retry_words = len(retry_raw.split())
                retry_over_hard = retry_words > _HARD_CEIL

                if retry_over_hard and self._last_success_provider:
                    self._registry.record_failure(
                        self._last_success_provider,
                        getattr(self, "_last_success_model", None) or "unknown",
                        _FAILURE_OUTPUT_TOO_LONG,
                        f"retry actual_words={retry_words} hard_ceil={_HARD_CEIL} target={target_words}",
                    )

                # Retry acceptance with floor enforcement.
                if actual_words < _RETRY_FLOOR and retry_words >= _RETRY_FLOOR and not retry_over_hard:
                    script_raw = retry_raw
                    logger.info("[LLM] Retry accepted (expanded): %d words", retry_words)
                elif actual_words > _RETRY_CEIL and retry_words < actual_words and not retry_over_hard:
                    script_raw = retry_raw
                    logger.info("[LLM] Retry accepted (compressed): %d words", retry_words)
                elif retry_over_hard:
                    # Retry still over the ceiling: before the template fallback, try up to
                    # _MAX_RECOVERY_ATTEMPTS providers not yet used for this script. The first
                    # script inside [floor, ceiling] is accepted exactly as generated.
                    script_raw = None
                    for _n in range(_MAX_RECOVERY_ATTEMPTS):
                        _extra_raw = await self._generate_script_only(
                            topic, duration, target_words, tone, audience_text,
                            outline, custom_instructions, mode,
                            extra_instruction=length_instruction,
                            include_scene_queries=True,
                            is_retry=True,
                            max_tokens=_max_tokens,
                            exclude_providers=_tried_providers,
                        )
                        _extra_provider = self._last_success_provider
                        if not _extra_raw or not _extra_provider or _extra_provider in _tried_providers:
                            break  # no untried provider answered - chain exhausted
                        _tried_providers.add(_extra_provider)
                        _extra_words = len(_extra_raw.split())
                        if _RETRY_FLOOR <= _extra_words <= _RETRY_CEIL:
                            script_raw = _extra_raw
                            logger.info(
                                "[LLM] Recovery attempt %d accepted (provider=%s): %d words",
                                _n + 1, _extra_provider, _extra_words,
                            )
                            break
                        if _extra_words > _HARD_CEIL:
                            self._registry.record_failure(
                                _extra_provider,
                                getattr(self, "_last_success_model", None) or "unknown",
                                _FAILURE_OUTPUT_TOO_LONG,
                                f"recovery actual_words={_extra_words} hard_ceil={_HARD_CEIL} target={target_words}",
                            )
                    if script_raw is None:
                        script_raw = self._fallback_script(topic, duration)
                        logger.warning(
                            "[LLM] Hard-reject recovery: retry and %d recovery attempt(s) over/outside "
                            "window (retry=%d words, hard_ceil=%d) - using deterministic template fallback",
                            _MAX_RECOVERY_ATTEMPTS, retry_words, _HARD_CEIL,
                        )
                elif actual_words < _RETRY_FLOOR:
                    # retry ran but still below floor — use deterministic fallback
                    script_raw = self._fallback_script(topic, duration)
                    logger.warning(
                        "[LLM] Short-reject recovery: retry still under floor "
                        "(%d words, floor=%d) — using deterministic template fallback",
                        retry_words, _RETRY_FLOOR,
                    )
                elif _hard_reject:
                    # retry ran but still over hard_ceil — use deterministic fallback
                    script_raw = self._fallback_script(topic, duration)
                    logger.warning(
                        "[LLM] Hard-reject recovery: retry also exceeded hard_ceil "
                        "(%d words, hard_ceil=%d) — using deterministic template fallback",
                        retry_words, _HARD_CEIL,
                    )
                else:
                    logger.warning(
                        "[LLM] Retry did not improve length (%d → %d) — keeping original",
                        actual_words, retry_words,
                    )
            elif _hard_reject or actual_words < _RETRY_FLOOR:
                # no retry output AND original was rejected (too long or too short)
                script_raw = self._fallback_script(topic, duration)
                logger.warning(
                    "[LLM] %s recovery (no retry output): using deterministic template fallback",
                    "Hard-reject" if _hard_reject else "Short-reject",
                )

        clean_script = self._strip_visual_cues(script_raw)
        logger.info(
            " Script done | words=%d (target=%d)",
            len(clean_script.split()), target_words,
        )

        # ── STEP 2b: Generate scene queries ────────────────────────────────────────
        self._scene_queries = await self._generate_scene_queries_for_script(clean_script, tone)
        _scene_queries = self._scene_queries
        logger.info(
            " Scene queries done | sentences_with_queries=%d complete=%s",
            len(_scene_queries or []), self._scene_queries_complete,
        )

        # ── STEP 3: Extract Shorts from script ────────────────────────────────
        shorts = await self.extract_shorts(clean_script, topic, tone)

        # ── STEP 4: Collect hooks ─────────────────────────────────────────────
        _vm_hooks = (getattr(self, "_visual_meta", None) or {}).get("hooks")
        if _vm_hooks and isinstance(_vm_hooks, list) and len(_vm_hooks) >= 3:
            logger.info(
                "[LLM_CACHE] using_cached_metadata=True skipped_provider_call=%s (hooks)",
                self._last_success_provider,
            )
            hooks = _vm_hooks[:5]
            while len(hooks) < 5:
                hooks += self._fallback_hooks(topic)
            hooks = hooks[:5]
        else:
            hooks = await self._generate_hooks(topic, tone)

        # ── STEP 5: Generate metadata ──────────────────────────────────────────
        _vm = getattr(self, "_visual_meta", None) or {}
        _cached_meta = None
        if _vm.get("seo_tags") and _vm.get("topic_dna"):
            logger.info(
                "[LLM_CACHE] using_cached_metadata=True skipped_provider_call=%s",
                self._last_success_provider,
            )
            _cached_meta = {
                "titles": _vm.get("titles") or self._fallback_titles(topic),
                "title": (_vm.get("titles") or self._fallback_titles(topic))[0],
                "description": _vm.get("description") or self._fallback_description(topic),
                "tags": _vm.get("seo_tags") or self._fallback_tags(topic),
                "thumbnail_text": _vm.get("thumbnail_text") or self._fallback_thumbnail(topic),
            }
        if _cached_meta:
            meta = _cached_meta
            self._run_metadata_complete = True
        else:
            _preview_words = clean_script.split()[:250]
            _safe_preview = " ".join(_preview_words)
            meta = await self._generate_metadata(topic, _safe_preview, tone)
            if meta:
                self._run_metadata_complete = True

        # Build domain_hint from topic_classifier.
        _domain_hint = {}
        try:
            from topic_classifier import classify_topic as _classify_topic
        except ImportError:
            try:
                from .topic_classifier import classify_topic as _classify_topic
            except ImportError:
                _classify_topic = None
        if _classify_topic is not None:
            try:
                _tc = _classify_topic(topic, clean_script[:1500], hooks or [])
                _domain_hint = {
                    "domain": _tc.get("domain", "general"),
                    "subdomain": _tc.get("subdomain"),
                }
            except Exception as _e:
                logger.debug("domain_hint classification failed: %s", _e)

        result = {
            "topic": topic,
            "duration": duration,
            "tone_used": tone,
            "audience": audience,
            "mode": mode,
            "script": script_raw,  # with [VISUAL] cues
            "clean_script": clean_script,  # TTS-ready
            "hooks": hooks,  # list[str] — 5 viral hooks
            "shorts": shorts,  # list[str] — 3 Shorts clips
            "titles": meta["titles"],  # list[str] — 5 titles
            "title": meta["title"],  # str — best title
            "description": meta["description"],
            "tags": meta["tags"],
            "thumbnail_text": meta["thumbnail_text"],
            "domain_hint": _domain_hint,
            "scene_queries": _scene_queries,
            "scene_queries_complete": self._scene_queries_complete,
            "visual_meta": getattr(self, "_visual_meta", None),
        }

        self._last_result = result
        return result
    # ── Hook generation ────────────────────────────────────────────────────────

    async def generate_hooks(self, topic: str, tone: str = "auto") -> List[str]:
        """
        Public method: generate 5 viral hooks for a topic.

        Each hook is under 15 words and uses emotional triggers
        (curiosity, fear, doubt, surprise) aimed directly at "you".
        """
        if tone == "auto":
            tone = detect_tone(topic)
        return await self._generate_hooks(topic, tone)

    async def _generate_hooks(self, topic: str, tone: str) -> List[str]:
        """Internal hook generator. Returns list[str] with 5 hooks."""
        # Stagger metadata calls on Groq to avoid burst 429s.
        if self._last_success_provider == "groq":
            await asyncio.sleep(2)

        prompt = f"""Topic: "{topic}"
Tone: {tone.replace("_", " ")}

Write exactly 5 hooks for this YouTube video.
Rules:
- Each hook must be under 15 words
- Use emotional triggers: curiosity, fear, doubt, or surprise
- Speak directly to the viewer using "you" or "your"
- Do NOT number them
- Do NOT add labels or explanations
- Each hook on its own line

Output only the 5 hooks, one per line."""

        raw = await self._call_api(_HOOKS_SYSTEM, prompt, max_tokens=400)
        if not raw:
            return self._fallback_hooks(topic)

        hooks = [
            line.strip().lstrip("-•*·").strip()
            for line in raw.splitlines()
            if line.strip() and len(line.strip().split()) <= 20
        ]
        hooks = [h for h in hooks if h][:5]

        while len(hooks) < 5:
            hooks += self._fallback_hooks(topic)
        return hooks[:5]

    # ── Shorts extraction ──────────────────────────────────────────────────────

    async def extract_shorts(
        self, script: str, topic: str, tone: str = "auto"
    ) -> List[str]:
        """
        Extract or generate 3 standalone YouTube Shorts clips from a script.

        Each clip:
          • 15–30 seconds of spoken content (~40–75 words)
          • Opens with a hook
          • Stands completely alone — no context required
          • Delivers one sharp, complete insight
        """
        if tone == "auto":
            tone = detect_tone(topic)

        preview = script[:3000]
        prompt = f"""Topic: "{topic}"
Tone: {tone.replace("_", " ")}

Here is the long-form script (excerpt):
---
{preview}
---

Extract or write 3 standalone YouTube Shorts clips from this content.

Rules for each clip:
- 40–75 words (15–30 seconds of spoken delivery)
- Must open with a hook (curiosity, fear, surprise, or doubt)
- Must stand completely alone — no "as I mentioned" or "earlier in this video"
- Must deliver one complete, punchy insight
- Speak directly to the viewer ("you", "your")
- Vary the sentence length naturally — mix short punches with fuller sentences

Format your response EXACTLY like this (use the separators):

CLIP 1:
[clip text here]

CLIP 2:
[clip text here]

CLIP 3:
[clip text here]"""

        raw = await self._call_api(_SHORTS_SYSTEM, prompt, max_tokens=800)
        if not raw:
            return self._fallback_shorts(topic)

        return self._parse_shorts(raw, topic)

    def _parse_shorts(self, raw: str, topic: str) -> List[str]:
        clips: List[str] = []
        current_lines: List[str] = []
        in_clip = False

        for line in raw.splitlines():
            stripped = line.strip()
            if re.match(r"^CLIP\s*\d+\s*:?$", stripped, re.IGNORECASE):
                if current_lines:
                    clips.append("\n".join(current_lines).strip())
                    current_lines = []
                in_clip = True
            elif in_clip and stripped:
                current_lines.append(stripped)

        if current_lines:
            clips.append("\n".join(current_lines).strip())

        clips = [c for c in clips if c][:3]
        while len(clips) < 3:
            clips += self._fallback_shorts(topic)
        return clips[:3]

    # ── Script-only prompt ────────────────────────────────────────────────────

    async def _generate_script_only(
            self,
            topic: str,
            duration: str,
            target_words: int,
            tone: str,
            audience_text: str,
            outline: str,
            custom_instructions: str,
            mode: str = "youtube",
            extra_instruction: str = "",
            include_scene_queries: bool = True,
            is_retry: bool = False,
            max_tokens: int = 8000,
            exclude_providers: Optional[set] = None,
    ) -> str:
        """
        Generate main script. When include_scene_queries=True the LLM also
        appends visual METADATA (BLOCK 2 only) in the same call.

        `max_tokens` PATCH (Phase 1 — token economy): caller-supplied,
        duration-derived budget (see _script_word_budget). The 8000 default
        is kept only as a defensive fallback for any future caller that
        doesn't compute a budget — normal callers (generate()) always pass
        an explicit value sized to the request.

         scene queries (formerly BLOCK 1) are no longer requested or
        parsed here — they are generated by a separate, dedicated call
        (_generate_scene_queries_for_script) after the final accepted
        narration is known. See the comment above _VISUAL_META_SUFFIX.

        Returns the raw script text; visual metadata is stored on
        self._visual_meta. self._scene_queries is reset to None here and
        populated later by generate().
        """
        self._scene_queries = None   # reset per call
        self._visual_meta   = None   # reset per call

        mode_instruction = (
            "Write in a natural, conversational spoken style. "
            "Use paragraph breaks between ideas. Avoid lists or headers."
            if mode == "youtube"
            else "Write for TTS. Use short punchy sentences. Avoid lists or brackets."
        )
        outline_text = (
            f"\n\nContent outline to follow (treat as flexible guide):\n{outline}"
            if outline else ""
        )
        extra_text = (
            f"\n\nADDITIONAL INSTRUCTION: {extra_instruction}"
            if extra_instruction else ""
        )
        custom_text = (
            f"\n\nCustom instructions: {custom_instructions}"
            if custom_instructions else ""
        )

        system = _SYSTEM_PROMPTS.get(tone, _SYSTEM_PROMPTS["general_informative"])

        # Append scene director suffix only when queries are wanted (saves tokens on retries)
        if include_scene_queries:
            system = _merge_scene_suffix(system, tone)

        # prompt word-count range now matches the actual acceptance window (±15%)
        # instead of an impossible ±15-word band that always triggered retries.
        if target_words <= 90:  # short-form — wide band
            prompt_min = int(target_words * 0.70)
            prompt_max = int(target_words * 1.40)
        else:
            prompt_min = int(target_words * 0.85)
            prompt_max = int(target_words * 1.15)

        length_instruction = (
            f"══════════════════════════════════════════════════════════════════\n"
            f"STRICT LENGTH REQUIREMENT (THIS IS MANDATORY - NO RETRIES):\n"
            f"- Target: EXACTLY {target_words} words\n"
            f"- Acceptable range: {prompt_min} to {prompt_max} words\n"
            f"- This is a {duration} video\n"
            f"- Do NOT write less than {prompt_min} words\n"
            f"- Do NOT write more than {prompt_max} words\n"
            f"- Exceeding {prompt_max} words is an INVALID response — HARD STOP before that.\n"
            f"- Write concisely. Every sentence must add value.\n"
            f"OUTPUT FORMAT (MANDATORY):\n"
            f"- Output ONLY the finished narration text — nothing else.\n"
            f"- No headings, no titles, no scene labels, no markdown, no bullet lists.\n"
            f"- No notes, no apologies, no explanations, no meta-commentary about the task.\n"
            f"- End the narration naturally; do not trail off or add closing remarks about length.\n"
            f"- Write concisely. Every sentence must add value.\n"
            f"══════════════════════════════════════════════════════════════════"
        )

        user = (
            f"Create a YouTube script about: {topic}\n"
            f"Duration: {duration}\n"
            f"AUDIENCE: {audience_text}\n"
            f"{mode_instruction}\n"
            f"OUTLINE: {outline_text if outline else 'No specific outline — write naturally.'}\n"
            f"{custom_text if custom_instructions else ''}\n"
            f"{extra_text if extra_instruction else ''}\n\n"
            f"{length_instruction}\n\n"
            f"Now write the script:"
        )

        # ── STEP 1: call the LLM ───────────────────────────────────────────────
        # sanity floor so a near-empty/refusal-style completion
        # (e.g. Groq returning a handful of words for a multi-minute
        # script) is treated as a provider failure and retried on the
        # next candidate, instead of being accepted as this model's
        # "success". Deliberately lenient (well under prompt_min) — this
        # only catches pathological cases; the real floor/retry/fallback
        # logic in generate() still governs acceptable length.
        raw = await self._call_api(
            system, user, max_tokens=max_tokens, deprioritize_last=is_retry,
            min_words=max(10, int(prompt_min * 0.3)),
            exclude=exclude_providers,
        )
        if not raw:
            logger.warning("[LLM] template fallback last resort — all providers failed")
            raw = self._fallback_script(topic, duration)
            return raw

        # ── STEP 2: split script from JSON blocks FIRST, then optionally trim script part only ──
        # Do not count or trim the JSON payload as part of the narration word count.
        # Scene queries (BLOCK 1) are no longer requested in this call; the only
        # JSON block that can appear here now is BLOCK 2 (visual metadata), marked by
        # "===VISUAL_META_JSON===". The old "===SCENE_QUERIES_JSON===" marker is still
        # checked defensively in case any cached/legacy prompt still emits it, so a stray
        # response never gets counted as narration word count.
        _split_marker = None
        if include_scene_queries:
            if "===VISUAL_META_JSON===" in raw:
                _split_marker = "===VISUAL_META_JSON==="
            elif "===SCENE_QUERIES_JSON===" in raw:  # legacy/defensive
                _split_marker = "===SCENE_QUERIES_JSON==="

        if _split_marker:
            _script_only_part = raw.split(_split_marker, 1)[0].strip()
            _json_tail = raw[len(_script_only_part):]  # preserve full JSON tail untouched
        else:
            _script_only_part = raw
            _json_tail = ""

        actual_words = len(_script_only_part.split())
        if actual_words > target_words + 25:
            logger.info(
                " Duration targeting | target=%d actual=%d — no local trim, validator decides",
                target_words, actual_words,
            )

        # Reassemble: trimmed script + untouched JSON blocks
        raw = _script_only_part + ("\n\n" + _json_tail.lstrip() if _json_tail else "")

        # ── STEP 3: log word-count status ─────────────────────────────────────
        raw_words = len(raw.split())
        _inner_floor = int(target_words * 0.80)
        _inner_ceil  = int(target_words * 1.20)
        if raw_words < _inner_floor:
            logger.info(
                "[LLM] script_length=short words=%d target=%d floor=%d — outer validator will decide",
                raw_words, target_words, _inner_floor,
            )
        elif raw_words > _inner_ceil:
            logger.info(
                "[LLM] script_length=long words=%d target=%d ceil=%d — outer validator will decide",
                raw_words, target_words, _inner_ceil,
            )
        else:
            logger.info(
                "[LLM] script_length=ok words=%d target=%d pct=%.1f%%",
                raw_words, target_words, raw_words / max(target_words, 1) * 100,
            )

        # ── STEP 4: extract BLOCK 2 (visual meta) ──────────────────────────────
        # BLOCK 1 (scene queries) is no longer generated or parsed here.
        # It is now generated by a dedicated, isolated call — see
        # _generate_scene_queries_for_script() — invoked by generate() once the
        # FINAL accepted narration text is known. This both frees the full
        # token budget in this call for narration + metadata, and lets the
        # scene-query call be sized and validated against the actual number
        # of narration sentences.
        if include_scene_queries and "===VISUAL_META_JSON===" in raw:
            parts = raw.split("===VISUAL_META_JSON===", 1)
            script_part = parts[0].strip()
            _meta_raw = parts[1]
            if "===END_VISUAL_META===" in _meta_raw:
                _meta_raw = _meta_raw.split("===END_VISUAL_META===")[0]
            _meta_raw = re.sub(r"```[a-z]*\n?", "", _meta_raw).strip()
            try:
                _parsed_meta = json.loads(_meta_raw)
                if isinstance(_parsed_meta, dict):
                    self._visual_meta = _parsed_meta
                    logger.info(
                        " Visual metadata parsed inline: scene_type=%s "
                        "visual_bias=%s prefers_diagrams=%s avoid_domains=%s",
                        _parsed_meta.get("scene_type"),
                        _parsed_meta.get("visual_bias"),
                        _parsed_meta.get("prefers_diagrams"),
                        _parsed_meta.get("avoid_domains"),
                    )
            except Exception as _me:
                logger.warning(" Visual metadata JSON parse failed: %s", _me)

            return script_part

        # Legacy/defensive: if a response somehow still contains the old
        # SCENE_QUERIES_JSON marker (e.g. a cached/legacy prompt path), strip
        # it out of the returned script text rather than treating it as
        # narration — but do NOT parse it as the scene-query result; the
        # dedicated call in generate() is the single source of truth for
        # scene queries.
        if include_scene_queries and "===SCENE_QUERIES_JSON===" in raw:
            script_part = raw.split("===SCENE_QUERIES_JSON===", 1)[0].strip()
            logger.warning(
                " Legacy SCENE_QUERIES_JSON marker seen in script call — "
                "ignored; scene queries are generated separately"
            )
            return script_part

        return raw

    @staticmethod
    def _trim_to_target(script: str, target_words: int) -> str:
        """
         trim from the end of the script at sentence boundaries only.
        Never cuts mid-sentence. Trims at most 12 % of target; preserves trailing CTA/disclaimer.
        """
        import re as _re_trim
        words = script.split()
        actual = len(words)
        if actual <= target_words:
            return script

        max_trim = int(target_words * 0.12)
        excess = actual - target_words
        to_remove = min(excess, max_trim)
        if to_remove <= 0:
            return script

        # Target: drop `to_remove` words from the end, but only at a sentence boundary.
        keep_target = actual - to_remove
        sentences = _re_trim.split(r'(?<=[.!?])\s+', script.strip())

        rebuilt: list = []
        wcount = 0
        for sent in sentences:
            swc = len(sent.split())
            # Allow up to 3 % over keep_target if it means keeping a complete sentence
            if wcount + swc > int(keep_target * 1.03):
                break
            rebuilt.append(sent)
            wcount += swc

        # Only accept if the sentence-trim kept at least 88 % of target
        if rebuilt and wcount >= int(target_words * 0.88):
            result = " ".join(rebuilt)
            logger.debug(
                "[_trim_to_target] sentence-boundary trim: %d → %d words (target=%d)",
                actual, wcount, target_words,
            )
            return result

        # Sentence split produced nothing useful — fall back to original word slice (last resort)
        logger.warning(
            "[_trim_to_target] sentence split failed (rebuilt=%d words) — using word slice",
            wcount,
        )
        return " ".join(words[:actual - to_remove])

    def _parse_scene_queries(self, json_text: str) -> Optional[List[List[str]]]:
        """Safely parse the scene queries JSON block from the LLM response."""
        json_text = re.sub(r"```[a-z]*\n?", "", json_text).strip()
        try:
            data = json.loads(json_text)
            if isinstance(data, list):
                result = []
                for item in data:
                    if isinstance(item, list):
                        result.append([str(q) for q in item])
                    elif isinstance(item, str):
                        result.append([item])
                return result if result else None
        except Exception as e:
            logger.warning(
                " Scene query JSON parse failed: %s — attempting partial recovery", e
            )

        # Partial recovery for truncated or malformed JSON.
        # Top-level shape is always [ ["q1","q2",...], ["q1",...], ... ] —
        # one inner array per narration sentence. A single truncated or
        # malformed inner array (e.g. an unterminated string from an LLM
        # response cut off mid-generation) previously discarded every
        # sentence's queries. Instead, scan string/escape-aware bracket
        # depth to isolate each inner array and parse it independently,
        # salvaging every inner array up to the first one that fails —
        # that point is where the truncation/corruption begins.
        recovered: List[List[str]] = []
        depth = 0
        start = None
        in_string = False
        escape = False
        for i, ch in enumerate(json_text):
            if in_string:
                if escape:
                    escape = False
                elif ch == '\\':
                    escape = True
                elif ch == '"':
                    in_string = False
                continue
            if ch == '"':
                in_string = True
            elif ch == '[':
                if depth == 1:
                    start = i
                depth += 1
            elif ch == ']':
                depth -= 1
                if depth == 1 and start is not None:
                    chunk = json_text[start:i + 1]
                    try:
                        item = json.loads(chunk)
                        if isinstance(item, list):
                            recovered.append([str(q) for q in item])
                    except Exception:
                        # First unparsable inner array — stop; keep
                        # everything recovered before this point.
                        break
                    start = None
                elif depth == 0:
                    break

        if recovered:
            logger.warning(
                " Scene query recovery: salvaged %d inner array(s) before parse failure",
                len(recovered),
            )
            return recovered

        return None

    def _parse_scene_queries_strict(
            self, json_text: str, expected_count: int,
    ) -> Tuple[Optional[List[List[str]]], bool]:
        """
        Parse scene-query JSON and explicitly report whether it is COMPLETE.

        "Complete" means the parsed/recovered result contains EXACTLY
        `expected_count` inner arrays — one per narration sentence. This is
        the completeness check that was previously missing: a truncated
        response that recovered 8 inner arrays out of (say) 30 narration
        sentences was being logged and used as if it were the full set.
        Callers MUST check the returned bool and retry rather than accept
        a result where it is False.
        """
        result = self._parse_scene_queries(json_text)
        if result is None:
            return None, False
        return result, len(result) == expected_count

    @staticmethod
    def _split_narration_sentences(script: str) -> List[str]:
        """Split narration into sentences using the same sentence-boundary
        rule used elsewhere in this module. Used to determine exactly how
        many scene-query inner arrays are expected."""
        raw = re.split(r'(?<=[.!?])\s+', script.strip())
        return [s.strip() for s in raw if s.strip()]

    _SCENE_QUERY_MAX_RETRIES = 2  # total attempts = 1 initial + this many retries (per batch)
    # A single request asking a weak/small model to hold a large nested JSON
    # array together (all N sentences at once) is exactly what produced the
    # observed failures: truncation/syntax slips on a 9-sentence request that
    # a 4–5 sentence request handles reliably. Batching trades one large,
    # fragile call for several small, independently-retryable ones — a batch
    # that fails only costs a redo of that batch, not the whole script.
    _SCENE_QUERY_BATCH_SIZE = 4

    async def _generate_scene_query_batch(
            self, batch_sentences: List[str], batch_index: int, total_batches: int,
    ) -> Tuple[Optional[List[List[str]]], bool]:
        """Generate + validate scene queries for ONE batch of sentences.
        Returns (result, complete) using the same strict exact-count
        completeness contract as the full-script path, just scoped to
        len(batch_sentences) instead of the whole script."""
        expected = len(batch_sentences)
        numbered = "\n".join(f"{i + 1}. {s}" for i, s in enumerate(batch_sentences))
        est_tokens = min(4000, max(900, expected * 260))

        user = (
            f"Narration sentences (exactly {expected}, numbered in order):\n"
            f"{numbered}\n\n"
            f"Return a single top-level JSON array with EXACTLY {expected} inner "
            f"arrays — one per sentence listed above, in the same order. Each "
            f"inner array must contain 5 to 12 visual search query strings for "
            f"that sentence. Output ONLY the JSON array."
        )

        total_attempts = self._SCENE_QUERY_MAX_RETRIES + 1
        best_result: Optional[List[List[str]]] = None
        best_count = -1
        _seen: Dict = {"best": None, "count": -1}

        def _validate(text: str) -> bool:
            _p, _ok = self._parse_scene_queries_strict(text, expected)
            _n = len(_p) if _p else 0
            if _n > _seen["count"]:
                _seen["best"], _seen["count"] = _p, _n
            return _ok

        for attempt in range(1, total_attempts + 1):
            raw = await self._call_api(
                _SCENE_QUERY_SYSTEM, user, max_tokens=est_tokens,
                deprioritize_last=(attempt > 1), validator=_validate,
            )
            provider_used = self._last_success_provider if raw else None
            model_used = getattr(self, "_last_success_model", None) if raw else None

            if not raw:
                logger.warning(
                    " [SceneQueries] batch=%d/%d attempt=%d/%d provider=none — no response "
                    "(expected=%d sentences)",
                    batch_index, total_batches, attempt, total_attempts, expected,
                )
                if attempt < total_attempts:
                    continue
                break

            parsed, complete = self._parse_scene_queries_strict(raw, expected)
            got = len(parsed) if parsed else 0

            logger.info(
                "[SceneQueries] batch=%d/%d attempt=%d/%d provider=%s model=%s expected=%d got=%d complete=%s",
                batch_index, total_batches, attempt, total_attempts,
                provider_used, model_used, expected, got, complete,
            )

            if complete:
                return parsed, True

            if got > best_count:
                best_result, best_count = parsed, got

            if attempt < total_attempts:
                logger.warning(
                    " [SceneQueries] batch=%d/%d incomplete (got=%d expected=%d) — retrying (%d/%d)",
                    batch_index, total_batches, got, expected, attempt + 1, total_attempts,
                )

        if _seen["count"] > best_count:
            best_result, best_count = _seen["best"], _seen["count"]
        logger.warning(
            " [SceneQueries] batch=%d/%d exhausted %d attempt(s) — expected=%d best_recovered=%d",
            batch_index, total_batches, total_attempts, expected, max(best_count, 0),
        )
        return best_result, False

    async def _generate_scene_queries_for_script(
            self, script_text: str, tone: str = "",
    ) -> Optional[List[List[str]]]:
        """
        Dedicated, isolated LLM call(s) for scene-query generation.

        PATCH (separates BLOCK 1 from the main narration call — see the
        comment above `_VISUAL_META_SUFFIX`): this runs AFTER the final
        accepted narration text is known. Sentences are processed in small
        independently-retried batches (`_SCENE_QUERY_BATCH_SIZE`) rather
        than one large request — this is what actually fixes completeness:
        each batch is small enough that a weak/small model reliably
        produces valid, complete JSON for it, and a batch that fails only
        costs a retry of that batch, not the whole script. The overall
        contract is unchanged and still enforced exactly: the returned list
        has one inner array per narration sentence, and
        `self._scene_queries_complete` is True iff EVERY sentence has a
        valid inner array (N expected == N valid).
        """
        sentences = self._split_narration_sentences(script_text)
        expected = len(sentences)
        if expected == 0:
            logger.warning(" Scene query generation skipped: no narration sentences found")
            self._scene_queries_complete = False
            return None

        batch_size = self._SCENE_QUERY_BATCH_SIZE
        batches = [sentences[i:i + batch_size] for i in range(0, expected, batch_size)]
        total_batches = len(batches)

        final_result: List[Optional[List[str]]] = [None] * expected
        all_complete = True
        incomplete_sentence_indices: List[int] = []

        offset = 0
        for b_idx, batch in enumerate(batches, start=1):
            result, complete = await self._generate_scene_query_batch(batch, b_idx, total_batches)
            n = len(batch)
            if result:
                for i, inner in enumerate(result[:n]):
                    final_result[offset + i] = inner
            if not complete:
                all_complete = False
                # Record exactly which sentence indices in THIS batch never
                # got a valid inner array, rather than only knowing the
                # batch as a whole failed — this is what makes the
                # completeness check exact rather than approximate.
                got_n = len(result) if result else 0
                for i in range(n):
                    if i >= got_n or final_result[offset + i] is None:
                        incomplete_sentence_indices.append(offset + i)
            offset += n

        got_total = sum(1 for r in final_result if r)
        logger.info(
            "[SceneQueries] script_total expected=%d got=%d complete=%s batches=%d",
            expected, got_total, all_complete, total_batches,
        )

        if all_complete:
            self._scene_queries_complete = True
            # mypy/runtime: every slot is guaranteed non-None here
            return [r for r in final_result if r is not None]

        logger.warning(
            " [SceneQueries] incomplete after batched generation — expected=%d got=%d "
            "missing_sentence_indices=%s",
            expected, got_total, incomplete_sentence_indices,
        )
        self._scene_queries_complete = False
        # Return whatever was actually validated, with genuinely missing
        # slots as empty lists — never fabricated content, and never
        # silently dropped from the positional mapping downstream code
        # relies on (index i must still correspond to sentence i).
        return [r if r is not None else [] for r in final_result]

    # ── Metadata prompt ────────────────────────────────────────────────────────

    async def _generate_metadata(self, topic: str, script_preview: str, tone: str) -> Dict:
        """Generate titles, description, tags, thumbnail — separate lightweight call."""
        # Stagger metadata calls on Groq to avoid burst 429s.
        if self._last_success_provider == "groq":
            await asyncio.sleep(2)

        prompt = f"""Topic: "{topic}"
    Tone: {tone.replace("_", " ")}
    Script preview (first 800 chars): {script_preview}

    Generate YouTube metadata in EXACTLY this format — no extra text before or after:

    TITLES:
    (5 separate lines, each ≤60 characters.
    Rules: curiosity-driven, include a number or power word where natural,
    speak to "you", NO all-caps, NO "The Truth About", NO "Shocking Reality" templates.
    At least one title must contain a specific keyword from the topic.)

    DESCRIPTION:
    (Full YouTube description structured as:
      LINE 1-2: Hook paragraph — emotionally engaging, keyword-rich, based on the opening of the script.
      LINE 3+:  VIDEO CHAPTERS (one per line, format: 0:00 - Chapter Title, use searchable titles, not "Scene 1")
      Then:     3–5 bullet-point key takeaways starting with
      Then:     CTA — subscribe, comment invitation
      Finally:  Disclaimer if medical or spiritual topic
      Finally:  3–5 relevant #hashtags)

    TAGS: tag1, tag2, tag3, tag4, tag5, tag6, tag7, tag8, tag9, tag10, tag11, tag12, tag13, tag14, tag15
    (15 tags total. Mix: primary keywords, long-tail phrases, problem-aware searches,
    beginner queries. No spam. No repetition. No generic filler like "video" or "youtube".)

    THUMBNAIL:
    Rules: ALL-CAPS. 3–6 words. Each option must name something SPECIFIC that the topic and script actually cover (a symptom, organ, mechanism, concept, or a number the script states). Be truthful: use only facts and numbers supported by the script. Do NOT invent statistics, diagnoses, outcomes, timelines or urgency the script does not state, and avoid unsupported sensational medical claims. Do NOT copy or reuse the first words of any title above; use different wording. NO generic filler ("COMPLETE GUIDE", "EVERYTHING YOU NEED TO KNOW", "THE TRUTH ABOUT", "SHOCKING REALITY", "MYTH VS TRUTH"). Each option must take a different angle. The examples show format only; never reuse their words.
    Option 1: (the specific subject plus a concrete count or fact from the script — e.g. "3 RISKS OF SKIPPING SLEEP")
    Option 2: (a specific question or contrast the script answers — e.g. "WHAT SALT REALLY DOES")
    Option 3: (a curiosity gap on a specific noun the script explains — e.g. "THE ROLE OF YOUR LIVER")"""

        raw = await self._call_api_with_models(
            _METADATA_SYSTEM, prompt, max_tokens=1800,
            or_models=self._OR_MODELS_METADATA,
            validator=lambda t: bool(re.search(
                r"(?im)^\s*(TITLES?|DESCRIPTION|TAGS|THUMBNAIL):", t,
            )),
        )
        if not raw:
            return self._fallback_metadata(topic)
        return self._parse_metadata(raw, topic)

    def _parse_metadata(self, raw: str, topic: str) -> Dict:
        titles      = []
        description = []
        tags        = []
        thumbnail   = []
        current     = None

        for line in raw.splitlines():
            s = line.strip()

            if s.upper().startswith("TITLES:"):
                current = "titles"
                inline = s.split(":", 1)[1].strip()
                if inline:
                    titles.append(inline[:60])
            elif s.upper().startswith("TITLE:"):
                # backward-compat: single TITLE: line
                t = s.split(":", 1)[1].strip().strip('"').strip("'")
                if t:
                    titles.append(t[:60])
                current = None
            elif s.upper().startswith("DESCRIPTION:"):
                current = "desc"
            elif s.upper().startswith("TAGS:"):
                raw_tags = s.split(":", 1)[1].strip()
                tags = [t.strip().lstrip("#") for t in raw_tags.split(",") if t.strip()]
                current = "tags_done"
            elif s.upper().startswith("THUMBNAIL:"):
                current = "thumb"
            elif current == "titles" and s:
                # Could be numbered: "1. Title text" or just plain
                clean_title = re.sub(r"^\d+[.\-\)]\s*", "", s).strip().strip('"').strip("'")
                if clean_title:
                    titles.append(clean_title[:60])
                if len(titles) >= 5:
                    current = None
            elif current == "desc":
                description.append(line)
            elif current == "thumb" and s:
                clean = re.sub(r"^Option\s*\d+[:.\-]?\s*", "", s).strip()
                if clean:
                    thumbnail.append(clean)

        if not tags:
            tags = self._fallback_tags(topic)

        # Ensure we have at least one title
        if not titles:
            titles = self._fallback_titles(topic)
        while len(titles) < 5:
            titles += self._fallback_titles(topic)
        titles = titles[:5]

        best_title = titles[0][:60]

        if not thumbnail:
            thumbnail = self._fallback_thumbnail(topic)

        desc_text = "\n".join(description).strip()
        if not desc_text:
            desc_text = self._fallback_description(topic)

        return {
            "titles":         titles,
            "title":          best_title,
            "description":    desc_text,
            "tags":           tags[:10],
            "thumbnail_text": thumbnail[:3],
        }

    def _fallback_metadata(self, topic: str) -> Dict:
        titles = self._fallback_titles(topic)
        return {
            "titles":         titles,
            "title":          titles[0],
            "description":    self._fallback_description(topic),
            "tags":           self._fallback_tags(topic),
            "thumbnail_text": self._fallback_thumbnail(topic),
        }

    # ── API calls ──────────────────────────────────────────────────────────────

    async def _call_api(self, system: str, user: str, max_tokens: int = 8000,
                        deprioritize_last: bool = False,
                        or_restrict: Optional[List[str]] = None,
                        min_words: int = 0,
                        exclude: Optional[set] = None,
                        validator: Optional[Callable[[str], bool]] = None) -> Optional[str]:
        """Strict sequential provider chain — NO concurrent execution.
        Candidate models per provider now come from the unified discovery/
        health registry (self._registry) rather than static lists alone.
        `or_restrict` scopes OpenRouter to a task-specific candidate subset
        (e.g. metadata generation) while still using registry health/ranking."""
        _preferred = self._last_success_provider
        _providers = list(SCRIPT_PROVIDER_ORDER)
        # Ollama is deliberately excluded from the "sticky last-success"
        # reordering below: it must never be promoted ahead of a cloud
        # provider just because it happened to answer last request — it
        # stays pinned at the end of SCRIPT_PROVIDER_ORDER regardless.
        if _preferred and _preferred in _providers and _preferred != "ollama":
            _providers.remove(_preferred)
            if deprioritize_last:
                _providers.append(_preferred)
            else:
                _providers.insert(0, _preferred)

        for _provider in _providers:
            text: Optional[str] = None

            if exclude and _provider in exclude:
                continue  # already used for this script - never ping-pong back

            if self._registry.provider_hold_active(_provider):
                logger.debug("[LLM ACCOUNT] provider=%s status=hold — skipping", _provider)
                continue

            if _provider == "groq" and self._groq_client:
                logger.info("[LLM] switching_provider=groq")
                text = await self._call_groq(system, user, max_tokens)

            elif _provider == "cerebras" and getattr(self, "_cerebras_api_key", ""):
                logger.info("[LLM] switching_provider=cerebras")
                text = await self._call_cerebras(system, user, max_tokens)

            elif _provider == "sambanova" and getattr(self, "_sambanova_api_key", ""):
                logger.info("[LLM] switching_provider=sambanova")
                text = await self._call_sambanova(system, user, max_tokens)

            elif _provider == "gemini" and getattr(self, "_gemini_api_key", ""):
                logger.info("[LLM] switching_provider=gemini")
                text = await self._call_gemini(system, user, max_tokens)

            elif _provider == "cloudflare" and getattr(self, "_cloudflare_api_key", ""):
                logger.info("[LLM] switching_provider=cloudflare")
                text = await self._call_cloudflare(system, user, max_tokens)

            elif _provider == "openrouter" and getattr(self, "_openrouter_api_key", ""):
                logger.info("[LLM] switching_provider=openrouter")
                text = await self._call_openrouter(
                    system, user, min(max_tokens, 4096), restrict_models=or_restrict,
                    validator=validator,
                )

            elif _provider == "ollama":
                # No API key / client gate — this is a local HTTP endpoint,
                # always attempted last. Unreachability is handled inside
                # _call_ollama and never raises here.
                logger.info("[LLM] switching_provider=ollama")
                text = await self._call_ollama(system, user, min(max_tokens, 4096))

            else:
                continue

            text = _strip_reasoning(text) if text else text
            if text:
            # min_words gate — narration-only word count, JSON
                # metadata tail (visual meta / legacy scene queries) is
                # stripped before counting so an appended JSON block can't
                # mask a suspiciously short (e.g. refusal-style) narration.
                _check_text = text.split("===VISUAL_META_JSON===", 1)[0]
                _check_text = _check_text.split("===SCENE_QUERIES_JSON===", 1)[0]
                if min_words and len(_check_text.split()) < min_words:
                    logger.warning(
                        "[LLM FAILURE] provider_failed=%s reason=suspiciously_short "
                        "words=%d min_words=%d — trying next provider",
                        _provider, len(_check_text.split()), min_words,
                    )
                else:
                    self._last_success_provider = _provider
                    logger.info("[LLM SUCCESS] provider_success=%s", _provider)
                    self._registry.flush()
                    return text
            else:
                logger.warning("[LLM FAILURE] provider_failed=%s", _provider)

        logger.warning("[LLM FINAL FALLBACK] all_providers_failed — using template fallback")
        self._registry.flush()
        return None

    async def _call_api_with_models(
            self,
            system: str,
            user: str,
            max_tokens: int = 1800,
            or_models: Optional[List[str]] = None,
            validator: Optional[Callable[[str], bool]] = None,
    ) -> Optional[str]:
        """Call API with an optional OpenRouter task-specific model
        restriction (e.g. metadata generation's smaller candidate set).
        Passed through as a registry allowlist rather than mutating
        self._OR_MODELS, so it composes correctly with live discovery
        instead of silently widening/narrowing the discovered pool."""
        return await self._call_api(
            system, user, max_tokens, or_restrict=or_models, validator=validator,
        )

    # ── Live discovery adapters ───────────────────────────────────────────────
    # Each adapter does ONLY provider-specific catalog querying + metadata
    # normalization. No health logic, no ranking, no fallback chain lives
    # here — normalized candidates feed self._registry, which owns all of
    # that. Discovery is cheap (a catalog listing call), never a generation
    # probe, and is TTL-gated by _ensure_discovered() below.

    async def _discover_groq(self) -> List[Dict]:
        if not self._groq_client:
            return []
        loop = asyncio.get_running_loop()

        def _sync():
            return self._groq_client.models.list()

        resp = await asyncio.wait_for(loop.run_in_executor(None, _sync), timeout=10)
        out = []
        for m in (getattr(resp, "data", None) or []):
            if getattr(m, "active", True) is False:
                continue  # Groq's catalog explicitly flags inactive models
            out.append({
                "model_id": m.id,
                "capabilities": {
                    "context_window": getattr(m, "context_window", None),
                    "max_completion_tokens": getattr(m, "max_completion_tokens", None),
                },
            })
        return out

    async def _discover_cerebras(self) -> List[Dict]:
        if self._cerebras_client is None:
            if not (getattr(self, "_cerebras_api_key", "") and _CEREBRAS_OK):
                return []
            try:
                self._cerebras_client = _cerebras_sdk.Cerebras(
                    api_key=self._cerebras_api_key,
                    timeout=_LLM_REQUEST_TIMEOUT_SECONDS,
                    max_retries=0,
                )
            except Exception:
                return []
        loop = asyncio.get_running_loop()

        def _sync():
            return self._cerebras_client.models.list()

        resp = await asyncio.wait_for(loop.run_in_executor(None, _sync), timeout=10)
        # Cerebras' catalog is thin (id/object/owned_by only) — presence in
        # the list is the only discovery-time signal; capability/compat
        # evidence comes from actual application requests, not the catalog.
        return [{"model_id": m.id, "capabilities": {}} for m in (getattr(resp, "data", None) or [])]

    async def _discover_sambanova(self) -> List[Dict]:
        if self._sambanova_client is None:
            if not (getattr(self, "_sambanova_api_key", "") and _SAMBANOVA_OK):
                return []
            try:
                self._sambanova_client = _OpenAI(
                    base_url="https://api.sambanova.ai/v1",
                    api_key=self._sambanova_api_key,
                    max_retries=0,
                    timeout=_LLM_REQUEST_TIMEOUT_SECONDS,
                )
            except Exception:
                return []
        loop = asyncio.get_running_loop()

        def _sync():
            return self._sambanova_client.models.list()

        resp = await asyncio.wait_for(loop.run_in_executor(None, _sync), timeout=10)
        out = []
        for m in (getattr(resp, "data", None) or []):
            out.append({
                "model_id": m.id,
                "capabilities": {"context_length": getattr(m, "context_length", None)},
            })
        return out

    async def _discover_gemini(self) -> List[Dict]:
        if self._gemini_client is None:
            if not (getattr(self, "_gemini_api_key", "") and _GEMINI_OK):
                return []
            try:
                _genai.configure(api_key=self._gemini_api_key)
                self._gemini_client = _genai
            except Exception:
                return []
        loop = asyncio.get_running_loop()

        def _sync():
            return list(self._gemini_client.list_models())

        models = await asyncio.wait_for(loop.run_in_executor(None, _sync), timeout=10)
        out = []
        for m in models:
            methods = getattr(m, "supported_generation_methods", None) or []
            if "generateContent" not in methods:
                continue  # embedding/tuning-only models are not candidates here
            name = getattr(m, "name", "") or ""
            model_id = name.split("/")[-1] if name else ""
            if not model_id:
                continue
            out.append({"model_id": model_id, "capabilities": {}})
        return out

    async def _discover_cloudflare(self) -> List[Dict]:
        """GET /accounts/{account_id}/ai/models/search — official Workers AI
        model-search endpoint, filtered server-side to the text-generation
        task so this doesn't pull the full multi-modal catalog (image,
        embedding, speech, etc.) into ranking."""
        if not (getattr(self, "_cloudflare_account_id", "") and getattr(self, "_cloudflare_api_key", "")):
            return []
        import urllib.request
        import urllib.parse

        loop = asyncio.get_running_loop()
        qs = urllib.parse.urlencode({"task": "Text Generation", "per_page": 50})
        url = (
            f"https://api.cloudflare.com/client/v4/accounts/"
            f"{self._cloudflare_account_id}/ai/models/search?{qs}"
        )

        def _sync():
            req = urllib.request.Request(
                url,
                headers={"Authorization": f"Bearer {self._cloudflare_api_key}"},
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.loads(resp.read().decode("utf-8"))

        data = await asyncio.wait_for(loop.run_in_executor(None, _sync), timeout=12)
        out = []
        for m in (data.get("result") or []):
            mid = m.get("name") or m.get("id") or ""
            if not mid:
                continue
            out.append({
                "model_id": mid,
                "capabilities": {"description": m.get("description")},
            })
        return out

    async def _discover_openrouter(self) -> List[Dict]:
        # Public catalog endpoint, no auth required — usable even before an
        # OpenRouter client/key exists.
        import urllib.request

        loop = asyncio.get_running_loop()

        def _sync():
            req = urllib.request.Request(
                "https://openrouter.ai/api/v1/models",
                headers={"User-Agent": "three6teens-script-agent"},
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.loads(resp.read().decode("utf-8"))

        data = await asyncio.wait_for(loop.run_in_executor(None, _sync), timeout=12)
        out = []
        for m in data.get("data", []):
            mid = m.get("id", "")
            if not mid.endswith(":free"):
                continue  # preserve the existing free-tier-only constraint
            out.append({
                "model_id": mid,
                "capabilities": {
                    "context_length": m.get("context_length"),
                    "supported_parameters": m.get("supported_parameters"),
                },
            })
        return out

    async def _discover_ollama(self) -> List[Dict]:
        """GET {base}/api/tags — Ollama's native catalog route (confirmed
        live against the local systemd-managed service), not the OpenAI-
        compat /v1/models path used elsewhere. Local-only, no auth. This is
        the ONLY source of Ollama model identities — nothing is hard-coded."""
        import urllib.request

        loop = asyncio.get_running_loop()

        def _sync():
            req = urllib.request.Request(f"{self._ollama_base_url}/api/tags")
            with urllib.request.urlopen(req, timeout=5) as resp:
                return json.loads(resp.read().decode("utf-8"))

        data = await asyncio.wait_for(loop.run_in_executor(None, _sync), timeout=6)
        out = []
        for m in data.get("models", []):
            mid = m.get("name") or m.get("model") or ""
            if not mid:
                continue
            details = m.get("details", {}) or {}
            out.append({
                "model_id": mid,
                "capabilities": {
                    "parameter_size": details.get("parameter_size"),
                    "family": details.get("family"),
                    "quantization_level": details.get("quantization_level"),
                },
            })
        return out

    async def _ensure_discovered(self, provider: str):
        """TTL-gated, lock-protected discovery refresh. Safe to call before
        every provider attempt: a no-op unless the TTL has expired, and
        concurrent callers collapse onto a single in-flight refresh rather
        than firing N simultaneous catalog requests."""
        if not self._registry.discovery_due(provider):
            return
        lock = self._registry.lock_for(provider)
        if lock.locked():
            return  # a refresh is already in flight — don't pile on
        async with lock:
            if not self._registry.discovery_due(provider):
                return  # someone else finished it while we waited
            adapter = {
                "groq": self._discover_groq,
                "cerebras": self._discover_cerebras,
                "sambanova": self._discover_sambanova,
                "gemini": self._discover_gemini,
                "cloudflare": self._discover_cloudflare,
                "openrouter": self._discover_openrouter,
                "ollama": self._discover_ollama,
            }.get(provider)
            if adapter is None:
                return
            try:
                candidates = await adapter()
            except Exception as e:
                self._registry.record_discovery_failure(provider, str(e))
                return
            if candidates:
                self._registry.record_discovery(provider, candidates, source="live")
            else:
                self._registry.record_discovery_failure(provider, "empty_or_unavailable")

    # ── API calls ──────────────────────────────────────────────────────────────

    async def _call_groq(self, system: str, user: str, max_tokens: int) -> Optional[str]:
        loop = asyncio.get_running_loop()
        await self._ensure_discovered("groq")
        candidates = self._registry.ranked(
            "groq", self._GROQ_MODELS, restrict_to=self._GROQ_ALLOWED_MODELS,
        )
        if not candidates:
            logger.warning("[LLM FAILURE] provider=groq no_eligible_models (all blocked/quarantined in registry)")

        for model in candidates:
            cap = self._registry.capability_max_tokens("groq", model)
            effective_mt = min(max_tokens, cap) if cap else max_tokens
            if cap and effective_mt < max_tokens:
                logger.info(
                    "[LLM] provider=groq model=%s max_tokens clamped %d→%d (discovered cap)",
                    model, max_tokens, effective_mt,
                )

            # bounded same-model retry for HTTP 413 (request too
            # large). One retry only — this is not a general retry loop,
            # it exists solely to recover from an oversized max_tokens
            # request before falling through to the next model/provider.
            retried_413 = False
            while True:
                try:
                    def _sync(m=model, mt=effective_mt):
                        resp = self._groq_client.chat.completions.create(
                            model=m,
                            messages=[
                                {"role": "system", "content": system},
                                {"role": "user",   "content": user},
                            ],
                            temperature=0.82,
                            max_tokens=mt + (2048 if "gpt-oss" in m else 0),
                            timeout=45,
                            extra_body=(
                                {"reasoning_effort": "low", "include_reasoning": False}
                                if "gpt-oss" in m else None
                            ),
                        )
                        return _extract_choice_content(resp)

                    _t0 = time.time()
                    try:
                        text = await asyncio.wait_for(
                            loop.run_in_executor(None, _sync),
                            timeout=60,
                        )
                    except asyncio.TimeoutError:
                        logger.warning("[LLM] provider=groq model=%s TIMEOUT — skipping", model)
                        self._registry.record_failure("groq", model, _FAILURE_NETWORK_TRANSIENT, "timeout")
                        break  # next model

                    logger.info("[LLM SUCCESS] provider=groq model=%s", model)
                    self._registry.record_success("groq", model, latency=time.time() - _t0)
                    self._registry.reset_429("groq")
                    self._last_success_model = model  # telemetry for scene-query logging
                    return text

                except Exception as e:
                    fc = _classify_llm_error(e)
                    self._registry.record_failure("groq", model, fc, str(e))

                    if fc == _FAILURE_REQUEST_TOO_LARGE and not retried_413:
                        retried_413 = True
                        new_mt = max(256, effective_mt // 2)
                        logger.warning(
                            "[LLM] provider=groq model=%s HTTP 413 payload_too_large — "
                            "retrying same model max_tokens %d→%d",
                            model, effective_mt, new_mt,
                        )
                        effective_mt = new_mt
                        continue  # retry same model, reduced max_tokens

                    if fc in (_FAILURE_AUTH, _FAILURE_ACCESS_DENIED, _FAILURE_ACCOUNT_QUOTA):
                        self._registry.set_provider_hold(
                            "groq", 300 if fc == _FAILURE_ACCOUNT_QUOTA else 600, fc,
                        )
                        return None
                    if fc == _FAILURE_RATE_LIMITED:
                        n = self._registry.increment_429("groq")
                        if n >= 4:
                            self._registry.set_provider_hold("groq", random.randint(120, 300), "repeated_429")
                            return None
                    else:
                        self._registry.reset_429("groq")
                    logger.warning(
                        "[LLM FAILURE] provider=groq model=%s class=%s reason=%s", model, fc, str(e)[:160],
                    )
                    break  # next model

        return None

    async def _call_cerebras(self, system: str, user: str, max_tokens: int) -> Optional[str]:
        if self._cerebras_client is None and getattr(self, "_cerebras_api_key", "") and _CEREBRAS_OK:
            try:
                self._cerebras_client = _cerebras_sdk.Cerebras(
                    api_key=self._cerebras_api_key,
                    timeout=_LLM_REQUEST_TIMEOUT_SECONDS,
                    max_retries=0,
                )
                logger.info(" Cerebras client created (deferred init)")
            except Exception as _ce:
                logger.warning(" Cerebras deferred init failed: %s", _ce)
                self._registry.set_provider_hold("cerebras", 300, "init_failed")
                return None
        if self._cerebras_client is None:
            logger.debug("⏸ Cerebras client not initialized — skipping")
            return None

        # Live discovery replaces the previous one-shot startup probe: a
        # model absent from the catalog is simply not in the ranked
        # candidate list below, no separate probe call needed.
        await self._ensure_discovered("cerebras")
        candidates = self._registry.ranked("cerebras", self._CEREBRAS_MODELS)

        loop = asyncio.get_running_loop()
        for model in candidates:
            try:
                logger.info("[LLM] provider=cerebras model=%s", model)

                def _sync(m=model, mt=max_tokens):
                    resp = self._cerebras_client.chat.completions.create(
                        model=m,
                        messages=[
                            {"role": "system", "content": system},
                            {"role": "user",   "content": user},
                        ],
                        max_completion_tokens=mt,
                    )
                    return _extract_choice_content(resp)

                _t0 = time.time()
                text = await asyncio.wait_for(
                    loop.run_in_executor(None, _sync),
                    timeout=_LLM_REQUEST_TIMEOUT_SECONDS,
                )
                logger.info("[LLM SUCCESS] provider=cerebras model=%s", model)
                self._registry.record_success("cerebras", model, latency=time.time() - _t0)
                self._registry.reset_429("cerebras")
                self._last_success_model = model  # telemetry for scene-query logging
                return text
            except Exception as e:
                fc = _classify_llm_error(e)
                self._registry.record_failure("cerebras", model, fc, str(e))
                if fc in (_FAILURE_AUTH, _FAILURE_ACCESS_DENIED, _FAILURE_ACCOUNT_QUOTA):
                    self._registry.set_provider_hold(
                        "cerebras", 300 if fc == _FAILURE_ACCOUNT_QUOTA else 600, fc,
                    )
                    return None
                if fc == _FAILURE_RATE_LIMITED:
                    n = self._registry.increment_429("cerebras")
                    if n >= 4:
                        self._registry.set_provider_hold("cerebras", random.randint(120, 300), "repeated_429")
                        return None
                else:
                    self._registry.reset_429("cerebras")
                logger.warning(
                    "[LLM FAILURE] provider=cerebras model=%s class=%s reason=%s", model, fc, str(e)[:160],
                )
        return None

    async def _call_sambanova(self, system: str, user: str, max_tokens: int) -> Optional[str]:
        if self._sambanova_client is None and getattr(self, "_sambanova_api_key", "") and _SAMBANOVA_OK:
            try:
                self._sambanova_client = _OpenAI(
                    base_url="https://api.sambanova.ai/v1",
                    api_key=self._sambanova_api_key,
                    max_retries=0,
                    timeout=_LLM_REQUEST_TIMEOUT_SECONDS,
                )
                logger.info(" SambaNova client created (deferred init)")
            except Exception as _sne:
                logger.warning("SambaNova deferred init failed: %s", _sne)
                self._registry.set_provider_hold("sambanova", 300, "init_failed")
                return None
        if self._sambanova_client is None:
            return None

        # Live discovery replaces the previous lazy startup probe.
        await self._ensure_discovered("sambanova")
        candidates = self._registry.ranked("sambanova", self._SAMBANOVA_MODELS)

        loop = asyncio.get_running_loop()
        for model in candidates:
            try:
                logger.info("[LLM] provider=sambanova model=%s", model)

                def _sync(m=model, mt=max_tokens):
                    resp = self._sambanova_client.chat.completions.create(
                        model=m,
                        messages=[
                            {"role": "system", "content": system},
                            {"role": "user",   "content": user},
                        ],
                        max_tokens=mt,
                    )
                    return _extract_choice_content(resp)

                _t0 = time.time()
                text = await asyncio.wait_for(
                    loop.run_in_executor(None, _sync),
                    timeout=_LLM_REQUEST_TIMEOUT_SECONDS,
                )
                logger.info("[LLM SUCCESS] provider=sambanova model=%s", model)
                self._registry.record_success("sambanova", model, latency=time.time() - _t0)
                self._registry.reset_429("sambanova")
                self._last_success_model = model  # telemetry for scene-query logging
                return text
            except Exception as e:
                fc = _classify_llm_error(e)
                self._registry.record_failure("sambanova", model, fc, str(e))
                if fc in (_FAILURE_AUTH, _FAILURE_ACCESS_DENIED, _FAILURE_ACCOUNT_QUOTA):
                    self._registry.set_provider_hold(
                        "sambanova", 300 if fc == _FAILURE_ACCOUNT_QUOTA else 600, fc,
                    )
                    return None
                if fc == _FAILURE_RATE_LIMITED:
                    # Mirrors groq/cerebras: several discovered models
                    # returning 429 back-to-back is provider-wide evidence,
                    # not proof any single model is bad — escalate to a
                    # provider hold instead of burning through the whole
                    # candidate list on every request.
                    n = self._registry.increment_429("sambanova")
                    if n >= 4:
                        self._registry.set_provider_hold("sambanova", random.randint(120, 300), "repeated_429")
                        return None
                else:
                    self._registry.reset_429("sambanova")
                logger.warning(
                    "[LLM FAILURE] provider=sambanova model=%s class=%s reason=%s", model, fc, str(e)[:160],
                )
        return None

    async def _call_gemini(self, system: str, user: str, max_tokens: int) -> Optional[str]:
        if self._gemini_client is None and getattr(self, "_gemini_api_key", "") and _GEMINI_OK:
            try:
                _genai.configure(api_key=self._gemini_api_key)
                self._gemini_client = _genai
                logger.info(" Gemini client created (deferred init)")
            except Exception as _ge:
                logger.warning("Gemini deferred init failed: %s", _ge)
                self._registry.set_provider_hold("gemini", 300, "init_failed")
                return None
        if self._gemini_client is None:
            return None

        await self._ensure_discovered("gemini")
        candidates = self._registry.ranked("gemini", self._GEMINI_MODELS)

        loop = asyncio.get_running_loop()
        for model in candidates:
            try:
                logger.info("[LLM] provider=gemini model=%s", model)

                def _sync(m=model, mt=max_tokens, s=system, u=user):
                    _model_obj = self._gemini_client.GenerativeModel(
                        model_name=m,
                        system_instruction=s,
                    )
                    resp = _model_obj.generate_content(
                        u,
                        generation_config={"max_output_tokens": mt + 4096, "temperature": 0.82},
                    )
                    try:
                        _um = getattr(resp, "usage_metadata", None)
                        logger.info(
                            "[LLM GEMINI] model=%s finish=%s out_tok=%s total_tok=%s max=%d",
                            m, resp.candidates[0].finish_reason,
                            getattr(_um, "candidates_token_count", None),
                            getattr(_um, "total_token_count", None), mt,
                        )
                    except Exception:
                        pass
                    text = getattr(resp, "text", None)
                    if not text:
                        # Gemini's SDK shape differs from the OpenAI-style
                        # response object, so it gets its own equivalent of
                        # _extract_choice_content rather than reusing it.
                        raise _ApplicationIncompatibleError("empty/None Gemini response text")
                    return text

                _t0 = time.time()
                text = await asyncio.wait_for(
                    loop.run_in_executor(None, _sync),
                    timeout=_LLM_REQUEST_TIMEOUT_SECONDS,
                )
                logger.info("[LLM SUCCESS] provider=gemini model=%s", model)
                self._registry.record_success("gemini", model, latency=time.time() - _t0)
                self._registry.reset_429("gemini")
                self._last_success_model = model  # telemetry for scene-query logging
                return text
            except Exception as e:
                fc = _classify_llm_error(e)
                self._registry.record_failure("gemini", model, fc, str(e))
                if fc in (_FAILURE_AUTH, _FAILURE_ACCESS_DENIED, _FAILURE_ACCOUNT_QUOTA):
                    self._registry.set_provider_hold(
                        "gemini", 300 if fc == _FAILURE_ACCOUNT_QUOTA else 600, fc,
                    )
                    return None
                if fc == _FAILURE_RATE_LIMITED:
                    n = self._registry.increment_429("gemini")
                    if n >= 4:
                        self._registry.set_provider_hold("gemini", random.randint(120, 300), "repeated_429")
                        return None
                else:
                    self._registry.reset_429("gemini")
                logger.warning(
                    "[LLM FAILURE] provider=gemini model=%s class=%s reason=%s", model, fc, str(e)[:160],
                )
        return None

    async def _call_cloudflare(self, system: str, user: str, max_tokens: int) -> Optional[str]:
        """Workers AI OpenAI-compatible endpoint — same `openai` SDK client
        shape as SambaNova, just pointed at Cloudflare's base_url/model-id
        format, so it reuses _extract_choice_content and the existing
        response path rather than a Cloudflare-specific parser."""
        if self._cloudflare_client is None and getattr(self, "_cloudflare_api_key", "") and _OR_OK:
            try:
                self._cloudflare_client = _OpenAI(
                    base_url=f"https://api.cloudflare.com/client/v4/accounts/{self._cloudflare_account_id}/ai/v1",
                    api_key=self._cloudflare_api_key,
                    max_retries=0,
                    timeout=_LLM_REQUEST_TIMEOUT_SECONDS,
                )
                logger.info(" Cloudflare Workers AI client created (deferred init)")
            except Exception as _cfe:
                logger.warning("Cloudflare deferred init failed: %s", _cfe)
                self._registry.set_provider_hold("cloudflare", 300, "init_failed")
                return None
        if self._cloudflare_client is None:
            return None

        await self._ensure_discovered("cloudflare")
        candidates = self._registry.ranked("cloudflare", self._CLOUDFLARE_MODELS)

        loop = asyncio.get_running_loop()
        for model in candidates:
            try:
                logger.info("[LLM] provider=cloudflare model=%s", model)

                def _sync(m=model, mt=max_tokens):
                    resp = self._cloudflare_client.chat.completions.create(
                        model=m,
                        messages=[
                            {"role": "system", "content": system},
                            {"role": "user",   "content": user},
                        ],
                        max_tokens=mt,
                    )
                    return _extract_choice_content(resp)

                _t0 = time.time()
                text = await asyncio.wait_for(
                    loop.run_in_executor(None, _sync),
                    timeout=_LLM_REQUEST_TIMEOUT_SECONDS,
                )
                logger.info("[LLM SUCCESS] provider=cloudflare model=%s", model)
                self._registry.record_success("cloudflare", model, latency=time.time() - _t0)
                self._registry.reset_429("cloudflare")
                self._last_success_model = model  # telemetry for scene-query logging
                return text
            except Exception as e:
                fc = _classify_llm_error(e)
                self._registry.record_failure("cloudflare", model, fc, str(e))
                if fc in (_FAILURE_AUTH, _FAILURE_ACCESS_DENIED, _FAILURE_ACCOUNT_QUOTA):
                    self._registry.set_provider_hold(
                        "cloudflare", 300 if fc == _FAILURE_ACCOUNT_QUOTA else 600, fc,
                    )
                    return None
                if fc == _FAILURE_RATE_LIMITED:
                    n = self._registry.increment_429("cloudflare")
                    if n >= 4:
                        self._registry.set_provider_hold("cloudflare", random.randint(120, 300), "repeated_429")
                        return None
                else:
                    self._registry.reset_429("cloudflare")
                logger.warning(
                    "[LLM FAILURE] provider=cloudflare model=%s class=%s reason=%s", model, fc, str(e)[:160],
                )
        return None

    async def _call_openrouter(
            self, system: str, user: str, max_tokens: int,
            restrict_models: Optional[List[str]] = None,
            validator: Optional[Callable[[str], bool]] = None,
    ) -> Optional[str]:
        if self._registry.provider_hold_active("openrouter"):
            logger.debug("⏸ OpenRouter on account hold — skipping")
            return None

        if self._or_client is None and getattr(self, "_openrouter_api_key", "") and _OR_OK:
            try:
                self._or_client = _OpenAI(
                    base_url="https://openrouter.ai/api/v1",
                    api_key=self._openrouter_api_key,
                    max_retries=0,
                    timeout=_LLM_REQUEST_TIMEOUT_SECONDS,
                    default_headers={
                        "HTTP-Referer": "https://github.com/three6teens",
                        "X-Title": "Three6Teens Script Agent",
                    },
                )
                logger.info(" OpenRouter client created (deferred init)")
            except Exception as _ore:
                logger.warning("OpenRouter deferred init failed: %s", _ore)
                self._registry.set_provider_hold("openrouter", 300, "init_failed")
                return None
        if self._or_client is None:
            return None

        await self._ensure_discovered("openrouter")
        # Registry ranking already prefers the most-recently-successful
        # model (via last_success recency), so the previous manual
        # "reorder to put last-success first" step is now redundant.
        candidates = self._registry.ranked(
            "openrouter", self._OR_MODELS,
            restrict_to=set(restrict_models) if restrict_models else None,
        )

        loop = asyncio.get_running_loop()
        for model in candidates:
            logger.info("[LLM] switching OpenRouter model=%s", model)
            try:
                _or_attempts = 2  # retry once on provider errors
                _text = None
                _finish = None       # finish_reason of the returned completion
                _rlen = None         # message.reasoning length, only if the SDK exposes it
                _last_exc: Optional[Exception] = None
                _t0 = time.time()

                for _or_attempt in range(_or_attempts):
                    def _sync(m=model, mt=max_tokens):
                        resp = self._or_client.chat.completions.create(
                            model=m,
                            messages=[
                                {"role": "system", "content": system},
                                {"role": "user",   "content": user},
                            ],
                            temperature=0.82,
                            max_tokens=mt,
                        )
                        try:
                            _c = _extract_choice_content(resp)
                        except _ApplicationIncompatibleError:
                            try:
                                _fr = resp.choices[0].finish_reason
                            except Exception:
                                _fr = None
                            logger.warning(
                                "[LLM OR] model=%s finish_reason=%s content=unusable", m, _fr,
                            )
                            raise
                        _fr = _rl = None
                        try:
                            _ch = resp.choices[0]
                            _fr = getattr(_ch, "finish_reason", None)
                            _rs = getattr(_ch.message, "reasoning", None)
                            if isinstance(_rs, str):
                                _rl = len(_rs)  # length only — never the reasoning text
                        except Exception:
                            pass
                        return _c, _fr, _rl

                    try:
                        _text, _finish, _rlen = await asyncio.wait_for(
                            loop.run_in_executor(None, _sync),
                            timeout=_LLM_REQUEST_TIMEOUT_SECONDS,
                        )
                    except asyncio.TimeoutError:
                        # Wall-clock timeout: classified NETWORK_TRANSIENT by the outer
                        # handler; go straight to the next model, no same-model retry.
                        _last_exc = asyncio.TimeoutError(
                            f"wall-clock timeout after {_LLM_REQUEST_TIMEOUT_SECONDS:.0f}s"
                        )
                        _text = None
                        break
                    except Exception as _inner_e:
                        _last_exc = _inner_e
                        _text = None
                        if _classify_llm_error(_inner_e) not in (
                                _FAILURE_PROVIDER_TRANSIENT,
                                _FAILURE_NETWORK_TRANSIENT,
                                _FAILURE_RATE_LIMITED,
                        ):
                            break  # not worth re-sending to the same model
                    if _text:
                        break
                    if _or_attempt < _or_attempts - 1:
                        await asyncio.sleep(3)

                if _text:
                    _preview = "".join(
                        c for c in " ".join(_text.split()) if c.isprintable()
                    )[:80]
                    logger.info(
                        "[LLM OR] model=%s finish_reason=%s chars=%d%s preview=%r",
                        model, _finish, len(_text),
                        f" reasoning_chars={_rlen}" if _rlen is not None else "",
                        _preview,
                    )
                    self._registry.reset_429("openrouter")
                    self._last_success_model = model  # telemetry for scene-query logging
                    if _finish == "length":
                        # Truncated output: hand the text to the caller (which validates
                        # it), but do not record the model as healthy / promote it.
                        logger.warning(
                            "[LLM FAILURE] provider=openrouter model=%s class=%s "
                            "reason=finish_reason=length — content returned, model not promoted",
                            model, _FAILURE_APP_INCOMPATIBLE,
                        )
                        self._registry.record_failure(
                            "openrouter", model, _FAILURE_APP_INCOMPATIBLE,
                            "finish_reason=length (truncated output)",
                        )
                        if validator is not None and not validator(_text):
                            continue  # already attributed above; try next candidate
                        return _text
                    if validator is not None and not validator(_text):
                        logger.warning(
                            "[LLM FAILURE] provider=openrouter model=%s class=%s "
                            "reason=task_validation_failed — trying next model",
                            model, _FAILURE_APP_INCOMPATIBLE,
                        )
                        self._registry.record_failure(
                            "openrouter", model, _FAILURE_APP_INCOMPATIBLE,
                            "task validation failed (HTTP 200, invalid task output)",
                        )
                        continue
                    logger.info("[LLM SUCCESS] provider=openrouter model=%s", model)
                    self._registry.record_success("openrouter", model, latency=time.time() - _t0)
                    self._or_last_success = model
                    return _text

                if _last_exc is not None:
                    raise _last_exc

            except Exception as e:
                fc = (_FAILURE_NETWORK_TRANSIENT if isinstance(e, asyncio.TimeoutError)
                      else _classify_llm_error(e))
                self._registry.record_failure("openrouter", model, fc, str(e))
                if fc in (_FAILURE_AUTH, _FAILURE_ACCESS_DENIED, _FAILURE_ACCOUNT_QUOTA):
                    self._registry.set_provider_hold(
                        "openrouter", 300 if fc == _FAILURE_ACCOUNT_QUOTA else 600, fc,
                    )
                    return None
                if fc == _FAILURE_RATE_LIMITED:
                    n = self._registry.increment_429("openrouter")
                    if n >= 4:
                        self._registry.set_provider_hold("openrouter", random.randint(120, 300), "repeated_429")
                        return None
                else:
                    self._registry.reset_429("openrouter")
                logger.warning(
                    "[LLM FAILURE] provider=openrouter model=%s class=%s reason=%s", model, fc, str(e)[:160],
                )

        return None

    async def _call_ollama(self, system: str, user: str, max_tokens: int) -> Optional[str]:
        """Local fallback via Ollama's native HTTP API — no SDK client, no
        API key, no hard-coded model ID. Candidates come solely from live
        /api/tags discovery (_discover_ollama) run through the same
        discovery/ranking registry every cloud provider uses.

        This is the last entry in SCRIPT_PROVIDER_ORDER: it is only reached
        once every cloud provider/model in the ranked pool has failed for
        this call. A dead/unreachable local server fails this one function
        and falls through to the existing template fallback in
        _generate_script_only — it never raises out of here."""
        if self._registry.provider_hold_active("ollama"):
            logger.debug("[LLM ACCOUNT] provider=ollama status=hold — skipping")
            return None

        await self._ensure_discovered("ollama")
        candidates = self._registry.ranked("ollama", [])  # discovery-only, no static bootstrap
        if not candidates:
            logger.info("[LLM DISCOVERY] provider=ollama discovered_models=0 — skipping")
            return None

        import urllib.error
        import urllib.request

        loop = asyncio.get_running_loop()
        for model in candidates:
            try:
                logger.info("[LLM] provider=ollama model=%s", model)

                def _sync(m=model):
                    payload = json.dumps({
                        "model": m,
                        "messages": [
                            {"role": "system", "content": system},
                            {"role": "user", "content": user},
                        ],
                        "stream": False,
                        "options": {"num_predict": max_tokens},
                    }).encode("utf-8")
                    req = urllib.request.Request(
                        f"{self._ollama_base_url}/api/chat", data=payload,
                        headers={"Content-Type": "application/json"}, method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=90) as resp:
                        body = json.loads(resp.read().decode("utf-8"))
                    content = (body.get("message") or {}).get("content")
                    if not content:
                        raise _ApplicationIncompatibleError("empty/None content")
                    return content.strip()

                _t0 = time.time()
                text = await asyncio.wait_for(loop.run_in_executor(None, _sync), timeout=95)
                logger.info("[LLM SUCCESS] provider=ollama model=%s", model)
                self._registry.record_success("ollama", model, latency=time.time() - _t0)
                self._last_success_model = model  # telemetry for scene-query logging
                return text
            except Exception as e:
                fc = _classify_llm_error(e)
                self._registry.record_failure("ollama", model, fc, str(e))
                if fc == _FAILURE_NETWORK_TRANSIENT:
                    # Connection refused / timeout — the local server itself
                    # is the problem, not this model. Short hold so we don't
                    # keep hammering a dead process for the rest of this
                    # request's candidate list.
                    self._registry.set_provider_hold("ollama", 60, fc)
                    logger.warning("[LLM FAILURE] provider=ollama unreachable — holding 60s")
                    return None
                logger.warning(
                    "[LLM FAILURE] provider=ollama model=%s class=%s reason=%s", model, fc, str(e)[:160],
                )
        return None

    # ── Backward-compatible public wrappers ────────────────────────────────────

    async def generate_script(
        self,
        topic:               str,
        duration:            str = "5 min",
        style:               str = "auto",
        tone:                str = None,
        audience:            str = "general",
        outline:             str = "",
        custom_instructions: str = "",
        mode:                str = "youtube",
        **kwargs,
    ) -> str:
        """
        Backward-compatible wrapper. Returns clean_script string.
        Full package available via get_last_metadata().
        """
        resolved_tone = tone if (tone and tone != "auto") else style
        result = await self.generate(
            topic=topic, duration=duration, tone=resolved_tone,
            audience=audience, outline=outline,
            custom_instructions=custom_instructions,
            mode=mode,
        )
        self._last_result = result
        return result["clean_script"]

    def get_last_metadata(self) -> Optional[Dict]:
        """Return the full result dict from the most recent generate() call."""
        return self._last_result

    def get_status(self) -> Dict:
        now = time.time()
        registry_summary = {}
        for provider in SCRIPT_PROVIDER_ORDER:
            recs = self._registry._data["providers"].get(provider, {})
            registry_summary[provider] = {
                "known_models": len(recs),
                "eligible_now": sum(1 for m in recs if not self._registry.is_blocked(provider, m, now)),
                "account_hold": self._registry.provider_hold_active(provider),
            }
        return {
            "groq_available":       self._groq_client is not None,
            "openrouter_available": self._or_client   is not None,
            "ready": self._groq_client is not None or self._or_client is not None,
            "registry": registry_summary,
        }

    # ── Save to disk ───────────────────────────────────────────────────────────

    def save_script(self, result: Dict, scripts_dir: Optional[Path] = None) -> Path:
        if scripts_dir is None:
            scripts_dir = Path.cwd() / "scripts"
        scripts_dir.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^a-z0-9]+", "_", result["topic"].lower()).strip("_")[:40]
        path = scripts_dir / f"{slug}_generated.txt"

        # Format shorts block
        shorts_lines = []
        for i, clip in enumerate(result.get("shorts", []), 1):
            shorts_lines += [
                f"── SHORT CLIP {i} ──────────────────────────────────────────────────",
                clip, "",
            ]

        lines = [
            "=" * 70,
            f"TOPIC    : {result['topic']}",
            f"DURATION : {result['duration']}",
            f"TONE     : {result['tone_used']}",
            f"AUDIENCE : {result.get('audience', 'general')}",
            f"MODE     : {result.get('mode', 'youtube')}",
            "=" * 70, "",
            "── VIRAL HOOKS ─────────────────────────────────────────────────────",
            *[f"  {i+1}. {h}" for i, h in enumerate(result.get("hooks", []))], "",
            "── SCRIPT ──────────────────────────────────────────────────────────",
            result["script"], "",
            "── YOUTUBE TITLES ──────────────────────────────────────────────────",
            *[f"  {i+1}. {t}" for i, t in enumerate(result.get("titles", [result.get("title","")]))], "",
            "── DESCRIPTION ─────────────────────────────────────────────────────",
            result["description"], "",
            "── TAGS ────────────────────────────────────────────────────────────",
            ", ".join(result["tags"]), "",
            "── THUMBNAIL TEXT ──────────────────────────────────────────────────",
            *[f"  • {t}" for t in result["thumbnail_text"]], "",
            *shorts_lines,
        ]
        path.write_text("\n".join(lines), encoding="utf-8")
        logger.info(" Script saved → %s", path)
        return path

    # ── Static helpers ─────────────────────────────────────────────────────────

    @staticmethod
    def _strip_visual_cues(script: str) -> str:
        text = re.sub(r"\[VISUAL:[^\]]*\]", "", script)
        text = re.sub(r"\[SECTION:[^\]]*\]", "", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        # strip LLM chatter ("Okay, here is a 48 word script…", "(Word count: 48)")
        _junk = set("-=*_#~ ")
        _pre = re.compile(r"^\W*(?:ok(?:ay)?|sure|certainly|of course|absolutely|alright|great|here(?:'s|\s+is|\s+are)|below\s+is)\b[^\n]{0,200}?\b(?:script|narration|voice-?over)\b", re.I)
        _post = re.compile(r"^\W*(?:word\s*count|note\s*:|let me know|i hope|feel free|this script)", re.I)
        # standalone wrapper/heading line ("Start Script", "**End of Script**", "[Narration]:", "Voice-over")
        # — whole line only, optional markdown/bracket/colon decoration; sentences are never matched.
        _wrap = re.compile(
            r"^[\s\W_]*(?:(?:start|begin|end)(?:\s+of)?(?:\s+the)?\s+(?:script|narration|voice-?\s?over)"
            r"|narration|voice-?\s?over)[\s\W_]*$", re.I)
        ln = text.strip().split("\n")
        while ln:
            s = ln[0].strip()
            if not s or set(s) <= _junk or _wrap.match(s):
                ln.pop(0)
            elif _pre.match(s):
                ln.pop(0)
                if ":" in s and s.split(":", 1)[1].strip():
                    ln.insert(0, s.split(":", 1)[1].strip())
            else:
                break
        while ln and (not ln[-1].strip() or set(ln[-1].strip()) <= _junk or _post.match(ln[-1].strip()) or _wrap.match(ln[-1].strip())):
            ln.pop()
        text = "\n".join(ln).strip()
        if len(text) > 1 and text[0] == text[-1] and text[0] in "\"'“":
            text = text[1:-1].strip()
        return text

    @staticmethod
    def _duration_to_words(duration: str) -> int:
        return _DURATION_WORDS_lookup(duration)

    @staticmethod
    def _fallback_script_text(topic: str, duration: str) -> str:
        """
        Duration-proportional fallback used ONLY when both Groq and OpenRouter fail.
        Builds a real structured script that fills the target word count.
        """
        target_words = Three6TeensScriptAgent._duration_to_words(duration)

        # Core sections — each ~100-120 words
        sections = [
            # HOOK
            (
                f"Have you ever wondered what most people get completely wrong about {topic}? "
                f"Stick around, because what you're about to hear might surprise you. "
                f"There's a side to {topic} that rarely gets discussed openly, and today "
                f"we're going to change that. This isn't the same recycled information you've "
                f"seen everywhere else. This is the honest, evidence-based breakdown that "
                f"actually helps you understand what's going on — and what you can do about it."
            ),
            # OPEN LOOP
            (
                f"Before we get into it, I want to raise a question that most people never "
                f"stop to ask: why do so many people misunderstand {topic}? "
                f"We'll come back to the answer — and it's not what you'd expect. "
                f"But first, let's establish some important foundations, because without "
                f"understanding the basics, the deeper insights won't land the way they should. "
                f"Pay close attention here — this part changes how you see everything that follows."
            ),
            # MYTH + CORRECTION
            (
                f"Here's the most common myth about {topic}: that it's simple, predictable, "
                f"and fully understood. The reality is the opposite. "
                f"Experts who have studied {topic} for years continue to find new layers "
                f"of complexity that challenge earlier assumptions. "
                f"The correction isn't that {topic} is impossible to understand — "
                f"it's that the popular oversimplification actively gets in the way. "
                f"Once you replace the myth with the accurate picture, things start to make "
                f"a lot more sense."
            ),
            # CORE EXPLANATION
            (
                f"So what is {topic}, really? At its core, {topic} involves a set of "
                f"interconnected factors that influence each other in ways that aren't always "
                f"obvious. Think of it like a system — pull one thread and other things shift. "
                f"This is why surface-level approaches often fail. "
                f"To actually understand {topic}, you need to see how its components relate, "
                f"not just memorise isolated facts. "
                f"Research consistently shows that people who grasp this systemic view make "
                f"significantly better decisions than those who don't."
            ),
            # DEEPER DIVE
            (
                f"Let's go deeper. One of the most important things to understand about "
                f"{topic} is the role that context plays. The same factors can produce "
                f"completely different outcomes depending on the surrounding circumstances. "
                f"This is counterintuitive for most people, who expect straightforward "
                f"cause-and-effect. But the evidence consistently shows context is decisive. "
                f"This also explains why generic advice about {topic} so often fails — "
                f"it strips away the context that makes the difference."
            ),
            # REAL-WORLD APPLICATION
            (
                f"So how does this play out in real life? When we look at cases where people "
                f"successfully navigated {topic}, a few patterns stand out repeatedly. "
                f"First, they took time to understand their specific situation rather than "
                f"applying a one-size-fits-all approach. "
                f"Second, they consulted credible sources and updated their understanding "
                f"as new information emerged. "
                f"Third — and this is the one most people skip — they acted on what they "
                f"learned instead of just collecting information without following through."
            ),
            # WARNING / RISK ALERT
            (
                f"Here's a risk that doesn't get enough attention when it comes to {topic}: "
                f"inaction. The cost of waiting — of assuming things will sort themselves out "
                f"or that the issue doesn't apply to you — is consistently underestimated. "
                f"The data on this is clear. Early engagement with {topic} produces far better "
                f"outcomes than delayed response. "
                f"If there's one thing to take away from this section, it's that the time to "
                f"learn and act on {topic} is now, not after circumstances force your hand."
            ),
            # REVEAL / PAYOFF
            (
                f"Remember the question I raised at the start — why do so many people "
                f"misunderstand {topic}? Here's the answer: because the accurate version "
                f"is more complex than the comfortable shorthand, and complexity is harder "
                f"to share in a headline. "
                f"But you've stayed with it, and now you have the fuller picture. "
                f"That's a genuine advantage — not in a vague, motivational sense, "
                f"but in the practical sense that accurate understanding leads to better choices, "
                f"and better choices lead to better outcomes."
            ),
            # ACTIONABLE TAKEAWAY
            (
                f"Here's the one thing you can do right now about {topic}: "
                f"write down the single most important thing you learned today and "
                f"identify one concrete step you can take in the next 48 hours based on it. "
                f"Don't let this stay in the category of interesting information you heard once. "
                f"The gap between knowing and doing is where most progress gets lost. "
                f"One specific action, taken today, builds a habit of engagement that compounds "
                f"over time into a genuinely different level of understanding and capability."
            ),
            # CTA
            (
                f"If this breakdown of {topic} gave you something useful, consider sharing it "
                f"with someone who would benefit from hearing it — that's how good information "
                f"actually spreads. "
                f"Subscribe if you want more content like this: honest, research-grounded, "
                f"and designed to give you a real advantage rather than just fill your time. "
                f"Leave a comment below with your biggest takeaway from today — "
                f"I read every one, and your questions shape what we cover next. "
                f"Thank you for watching, and we'll see you in the next video."
            ),
        ]

        # Repeat sections as needed until target word count is met
        script_parts = []
        word_count = 0
        section_idx = 0
        while word_count < target_words:
            section = sections[section_idx % len(sections)]
            script_parts.append(section)
            word_count += len(section.split())
            section_idx += 1
            # Safety: stop after 3 full passes to avoid infinite loop
            if section_idx >= len(sections) * 3:
                break

        result = "\n\n".join(script_parts)
        # Trim to approximately target_words (±5%)
        # the word-slice block with:
        words = result.split()
        _hard_ceil = int(target_words * 1.05)
        if len(words) > _hard_ceil:
            # Trim at the last sentence boundary that keeps us under the ceiling.
            _sents = re.split(r'(?<=[.!?])\s+', result.strip())
            _rebuilt2, _wc2 = [], 0
            for _s in _sents:
                _sw = len(_s.split())
                if _wc2 + _sw > _hard_ceil:
                    break
                _rebuilt2.append(_s)
                _wc2 += _sw
            if _rebuilt2:
                result = " ".join(_rebuilt2)
            # else: keep result as-is (no sentence boundary found — acceptable edge case)

        return result

    @staticmethod
    def _fallback_script(topic: str, duration: str) -> str:
        """Alias for _fallback_script_text — fixes _fallbacck_script typo crashes."""
        return Three6TeensScriptAgent._fallback_script_text(topic, duration)

    def _fallback_hooks(self, topic: str) -> List[str]:
        # was @classmethod using cls._used_hook_sigs, but
        # _used_hook_sigs is only ever initialized on the instance
        # (see __init__), never as a class attribute — every call raised
        # AttributeError: 'Three6TeensScriptAgent' object has no attribute
        # '_used_hook_sigs', which was itself swallowed further up the
        # stack and surfaced as "falling back to default script template".
        # Now an instance method operating on self._used_hook_sigs, which
        # matches __init__ and every existing call site (all called via
        # self._fallback_hooks(...)).
        tone = detect_tone(topic)
        pool = self._hook_pool_medical if tone == "medical_serious" else self._hook_pool_general
        filled = [h.replace("{topic}", topic) for h in pool]

        selected, seen_local = [], set()
        # prefer unused hooks first (cooldown)
        for h in filled:
            sig = re.sub(r"[^\w]", "", h.lower())[:40]
            if sig not in self._used_hook_sigs and sig not in seen_local:
                selected.append(h)
                seen_local.add(sig)
                self._used_hook_sigs.add(sig)
            if len(selected) == 5:
                break

        # if cooldown exhausted, reset and refill
        if len(selected) < 5:
            self._used_hook_sigs.clear()
            for h in filled:
                sig = re.sub(r"[^\w]", "", h.lower())[:40]
                if sig not in seen_local:
                    selected.append(h)
                    seen_local.add(sig)
                if len(selected) == 5:
                    break

        return selected[:5]

    @staticmethod
    def _fallback_shorts(topic: str) -> List[str]:
        return [
            (
                f"Here's what nobody tells you about {topic}. "
                f"Most people assume it's harmless — but the reality is far more serious than that. "
                f"If you've been ignoring the signs, now is the time to pay attention."
            ),
            (
                f"Did you know that the most common belief about {topic} is actually a myth? "
                f"Doctors see this misconception every single day. "
                f"And correcting it could make a real difference in your life."
            ),
            (
                f"One thing you can do right now about {topic}: "
                f"Stop waiting for symptoms to force your hand. "
                f"Prevention is always cheaper, easier, and less painful than treatment."
            ),
        ]

    @staticmethod
    def _fallback_titles(topic: str) -> List[str]:
        # preserve original topic as primary title candidate
        _raw_topic = topic.strip()
        _topic_title = _raw_topic[:60]

        short = topic.title()[:30]
        tone = detect_tone(topic)

        if tone == "medical_serious":
            candidates = [
                _topic_title,
                f"{short} Symptoms You Should Not Ignore"[:60],
                f"{short} Explained Simply for Everyone"[:60],
                f"Understanding {short}: What You Need to Know"[:60],
                f"The Biology of {short} — A Clear Breakdown"[:60],
                f"{short}: Causes, Signs, and What to Do"[:60],
            ]
        else:
            candidates = [
                _topic_title,
                f"{short}: What Most People Get Wrong"[:60],
                f"Everything You Need to Know About {short}"[:60],
                f"Understanding {short} — A Simple Guide"[:60],
                f"{short} Explained: The Facts Behind the Myths"[:60],
                f"Why {short} Matters More Than You Think"[:60],
            ]
        return candidates[:5]

    @staticmethod
    def _fallback_description(topic: str) -> str:
        return (
            f" Everything You Need to Know: {topic}\n\n"
            f"Most people get this wrong. In this video, we break down the truth.\n\n"
            f"⏱ VIDEO CHAPTERS:\n"
            f"0:00 - Introduction\n"
            f"1:00 - The Myth\n"
            f"2:30 - The Truth\n"
            f"4:00 - What You Should Do\n"
            f"5:00 - Key Takeaway\n\n"
            f" Subscribe for more honest health content!\n\n"
            f" This video is for educational purposes only. "
            f"Always consult a qualified medical professional.\n\n"
            f"#{re.sub(r'[^a-zA-Z0-9]', '', topic.title())} #Health #Education"
        )

    @staticmethod
    def _fallback_tags(topic: str) -> List[str]:
        words = [w.lower() for w in topic.split() if len(w) > 3]
        return (words + ["health", "education", "guide", "explained", "tips", "awareness"])[:8]

    @staticmethod
    def _fallback_thumbnail(topic: str) -> List[str]:
        words = topic.upper().split()
        short = " ".join(words[:2])
        return [
            f"{short} MYTH vs TRUTH",
            f"THEY LIED ABOUT {words[0]}",
            f"STOP IGNORING {words[0]}",
        ]