"""
candidate_collector.py
========================
Deterministic execution: ProviderRequestCollection -> CandidateCollection.

Executes ProviderRouter's plan concurrently, normalizes every provider's
native response shape into one AssetCandidate schema, deduplicates across
providers, and reports execution telemetry. Zero reasoning, zero ranking,
zero query building, zero LLM calls.

Provider HTTP calls are NOT reimplemented here — they are injected as
`provider_fetchers`, reusing existing working fetch methods (e.g. from
AssetSelector) so no provider logic is duplicated.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional

from .provider_router import ProviderRequest, ProviderRequestCollection

__all__ = ["AssetCandidate", "CandidateCollection", "CandidateCollector", "normalize_raw_asset"]

logger = logging.getLogger(__name__)

ProviderFetcher = Callable[[str, str], Awaitable[List[Dict[str, Any]]]]  # (query, asset_type) -> raw dicts

_PER_REQUEST_TIMEOUT = 6.0
_MAX_RETRIES = 1


@dataclass
class AssetCandidate:
    asset_id: str
    provider: str
    asset_type: str
    media_type: str = ""
    title: str = ""
    description: str = ""
    author: str = ""
    license: str = ""
    width: int = 0
    height: int = 0
    duration: float = 0.0
    thumbnail: str = ""
    preview: str = ""
    download_url: str = ""
    tags: List[str] = field(default_factory=list)
    language: str = "en"
    metadata: Dict[str, Any] = field(default_factory=dict)
    provider_score: float = 0.0
    contributing_providers: List[str] = field(default_factory=list)  # dedup provenance


@dataclass
class CandidateCollection:
    candidates: List[AssetCandidate] = field(default_factory=list)
    errors: List[Dict[str, str]] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)


# NEW — module-level, dependency-free. This is the single source of truth
# for provider-shape -> AssetCandidate normalization. Used by CandidateCollector
# internally AND by Shadow Mode (or any other caller) needing to normalize
# already-fetched raw assets without going through provider execution.
def normalize_raw_asset(
    raw: Dict[str, Any],
    provider: str,
    asset_type: str,
    modality: str = "",
    priority: int = 0,
    source_query: str = "",
) -> AssetCandidate:
    url = raw.get("url") or raw.get("download_url") or ""
    stable_id = raw.get("id") or raw.get("asset_id")
    asset_id = f"{provider}_{stable_id}" if stable_id else CandidateCollector._fingerprint(url)

    return AssetCandidate(
        asset_id=asset_id,
        provider=provider,
        asset_type=raw.get("type") or asset_type,
        media_type=raw.get("media_type", raw.get("type", "")),
        title=raw.get("title", ""),
        description=raw.get("description", ""),
        author=raw.get("author") or raw.get("photographer", ""),
        license=raw.get("license", ""),
        width=int(raw.get("width", 0) or 0),
        height=int(raw.get("height", 0) or 0),
        duration=float(raw.get("duration", 0.0) or 0.0),
        thumbnail=raw.get("thumbnail", url),
        preview=raw.get("preview", url),
        download_url=url,
        tags=CandidateCollector._as_list(raw.get("tags")),
        language=raw.get("language", "en"),
        metadata={"modality": modality, "priority": priority,
                  "source_query": source_query, "filename": raw.get("filename", "")},
        provider_score=float(raw.get("score", 0.0) or 0.0),
        contributing_providers=[provider],
    )


class CandidateCollector:
    """Pure execution + normalization. No decisions about quality."""

    def __init__(self, provider_fetchers: Dict[str, ProviderFetcher]):
        self.provider_fetchers = provider_fetchers  # DI seam — real fetchers or test mocks

    async def collect(self, requests: ProviderRequestCollection) -> CandidateCollection:
        start = time.monotonic()
        errors: List[Dict[str, str]] = []
        per_provider_counts: Dict[str, int] = {}

        tasks = [self._execute_one(req) for req in requests.requests]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        raw_candidates: List[AssetCandidate] = []
        for req, result in zip(requests.requests, results):
            if isinstance(result, Exception):
                errors.append({
                    "provider": req.provider,
                    "query": req.query,
                    "error": str(result) or repr(result),
                })
                continue
            raw_candidates.extend(result)
            per_provider_counts[req.provider] = per_provider_counts.get(req.provider, 0) + len(result)

        deduped = self._deduplicate(raw_candidates)

        return CandidateCollection(
            candidates=deduped,
            errors=errors,
            metrics={
                "total_requests": len(requests.requests),
                "total_raw_candidates": len(raw_candidates),
                "total_deduped_candidates": len(deduped),
                "per_provider_counts": per_provider_counts,
                "duration_ms": round((time.monotonic() - start) * 1000, 1),
                "error_count": len(errors),
            },
        )

    async def _execute_one(self, request: ProviderRequest) -> List[AssetCandidate]:
        fetcher = self.provider_fetchers.get(request.provider)
        if fetcher is None:
            return []

        last_error: Optional[Exception] = None
        for attempt in range(_MAX_RETRIES + 1):
            try:
                raw = await asyncio.wait_for(
                    fetcher(request.query, request.asset_type),
                    timeout=_PER_REQUEST_TIMEOUT,
                )
                raw = (raw or [])[:request.expected_result_count]
                return [self._normalize(r, request) for r in raw]
            except Exception as exc:
                last_error = exc
                logger.debug("[CandidateCollector] %s attempt %d failed: %s",
                             request.provider, attempt, exc)
                continue
        if last_error:
            raise last_error
        return []

    def _normalize(self, raw: Dict[str, Any], request: ProviderRequest) -> AssetCandidate:
        """Every provider's native shape -> one AssetCandidate schema.
        Thin wrapper over the module-level normalize_raw_asset() -- kept as a
        method only so existing internal call sites/signatures don't change."""
        return normalize_raw_asset(
            raw, provider=request.provider, asset_type=request.asset_type,
            modality=request.modality, priority=request.priority, source_query=request.query,
        )

    @staticmethod
    def _as_list(tags: Any) -> List[str]:
        if isinstance(tags, list):
            return tags
        if isinstance(tags, str) and tags:
            return [t.strip() for t in tags.split(",") if t.strip()]
        return []

    @staticmethod
    def _fingerprint(url: str) -> str:
        return "fp_" + hashlib.md5((url or "").split("?")[0].encode()).hexdigest()[:16]

    def _deduplicate(self, candidates: List[AssetCandidate]) -> List[AssetCandidate]:
        """Stable-id/fingerprint-based dedup across providers. Preserves all
        contributing providers on the surviving candidate; never drops
        provenance, never re-ranks."""
        seen: Dict[str, AssetCandidate] = {}
        order: List[str] = []

        for cand in candidates:
            key = self._identity_key(cand)
            if key in seen:
                existing = seen[key]
                if cand.provider not in existing.contributing_providers:
                    existing.contributing_providers.append(cand.provider)
                continue
            seen[key] = cand
            order.append(key)

        return [seen[k] for k in order]

    @staticmethod
    def _identity_key(cand: AssetCandidate) -> str:
        if cand.download_url:
            return cand.download_url.split("?")[0]
        return cand.asset_id