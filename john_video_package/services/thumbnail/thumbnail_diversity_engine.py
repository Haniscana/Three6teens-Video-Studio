# thumbnail_diversity_engine.py
"""
Thumbnail Diversity Engine — Thin Orchestration Layer
========================================================

Architectural role
-------------------
Gives callers a single, typed entry point for semantic diversity decisions,
delegating entirely to the existing production diversity infrastructure:

    ThumbnailReuseCache.record()               — log a used image
    ThumbnailReuseCache.compute_reuse_penalty() — weighted similarity penalty
    ThumbnailReuseCache.is_hard_blocked()       — hard exclusion check
    classify_visual_archetype()                 — archetype classification
    _topic_sim()                                 — Jaccard topic similarity

None of that algorithm is reimplemented here. `ThumbnailReuseCache` already
does exactly what a "thumbnail_diversity_engine" was specified to do —
semantic diversity via archetype + perceptual hash + topic similarity, not
naive URL deduplication. This module's only job is to return a typed
`DiversityProfile` instead of forcing every caller to read raw penalty
floats and bool flags off the cache directly, and to give the diversity
subsystem its own clean import path independent of where the cache happens
to live today.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

try:
    from .semantic_intelligence_patch import ThumbnailReuseCache, classify_visual_archetype, _img_hash
except ImportError:
    from semantic_intelligence_patch import (  # type: ignore
        ThumbnailReuseCache,
        classify_visual_archetype,
        _img_hash,
    )

try:
    from .thumbnail_models import DiversityProfile
except ImportError:
    from thumbnail_models import DiversityProfile  # type: ignore


class ThumbnailDiversityEngine:
    """
    Single production API for semantic thumbnail-image diversity.

    Dependency injection
    ---------------------
    Pass an existing `ThumbnailReuseCache` instance (e.g. one already shared
    with other parts of the pipeline) to keep the reuse history unified.
    Omit it to get a fresh cache using ThumbnailReuseCache's own defaults
    (and optional `workspace`, forwarded through unchanged).
    """

    def __init__(
        self,
        cache: Optional[ThumbnailReuseCache] = None,
        workspace: Any = None,
    ) -> None:
        self._cache = cache or ThumbnailReuseCache(workspace=workspace)

    def evaluate(self, image: Dict[str, Any], topic: str, niche: str) -> DiversityProfile:
        """
        Score a candidate image for semantic-reuse risk without recording it.
        Call this before selecting an image; call `record_usage` after.
        """
        penalty = self._cache.compute_reuse_penalty(image, topic, niche)
        blocked = self._cache.is_hard_blocked(image)
        archetype = classify_visual_archetype(image)
        return DiversityProfile(
            visual_archetype=archetype,
            reuse_penalty=penalty,
            is_hard_blocked=blocked,
            image_hash=_img_hash(image),
            evaluated_topic=topic,
            evaluated_niche=niche,
        )

    def record_usage(self, image: Dict[str, Any], topic: str, niche: str) -> None:
        """Call after a thumbnail image is actually selected/rendered."""
        self._cache.record(image, topic, niche)

    def is_blocked(self, image: Dict[str, Any]) -> bool:
        """Fast hard-block check without computing the full penalty."""
        return self._cache.is_hard_blocked(image)
