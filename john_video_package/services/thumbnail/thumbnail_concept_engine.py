# thumbnail_concept_engine.py
"""
Thumbnail Concept Engine — Thin Orchestration Layer
=====================================================

Architectural role
-------------------
This module owns *one responsibility*: give callers a single production API
for "topic -> scored thumbnail concepts" so they don't need to know about, or
manually wire together, the three existing production components that
already implement this logic:

    NicheDetector.detect()              — domain/niche classification
    HookEngine.generate_hooks()         — emotion-driven curiosity hooks
    ThumbnailStrategy.generate_concepts() — deterministic concept generation
    ScoringEngine.score_concept()       — CTR-driven concept scoring

It does NOT reimplement any of that logic. Every line of actual reasoning
(keyword scoring, hook templates, concept seeding, scoring weights) stays in
`professional_thumbnail_engine.py`. This file is a call-sequence + dependency
injection wrapper, mirroring exactly the steps already executed inside
`ProfessionalThumbnailEngine.generate_thumbnails()` (steps 1-3 and 5).

Honest scope note
------------------
The original Batch-1 spec also mentioned "identify hero subject" / "identify
supporting subject(s)" as concept-engine responsibilities. No existing
component computes that today (NicheDetector/HookEngine/ThumbnailStrategy
reason about niche + emotion + hook text, not subject hierarchy), and it
was not called out as one of the genuine gaps to fill. Rather than fabricate
a subject-extraction heuristic with no grounding, this engine exposes only
the metadata that already naturally arises from the existing reasoning
chain (niche, emotion, hook, position, color, score). If hero/supporting
subject identification is needed, that's new logic requiring its own
explicit design pass — flagging rather than guessing.
"""

from __future__ import annotations

from typing import Dict, List, Optional

try:
    from john_video_package.services.video.professional_thumbnail_engine import (
        CTROptimizer,
        HookEngine,
        NicheDetector,
        ScoringEngine,
        ThumbnailConcept,
        ThumbnailStrategy,
    )
except ImportError:
    from ..video.professional_thumbnail_engine import (  # type: ignore
        CTROptimizer,
        HookEngine,
        NicheDetector,
        ScoringEngine,
        ThumbnailConcept,
        ThumbnailStrategy,
    )


class ThumbnailConceptEngine:
    """
    Single production API: topic -> List[ThumbnailConcept], scored.

    Dependency injection
    ---------------------
    `ctr_optimizer` is optional. Pass an existing `CTROptimizer` instance to
    get adaptive-bonus scoring identical to what `ProfessionalThumbnailEngine`
    produces. Omit it to get pure base-score concepts (stateless, no disk
    I/O, no persistence) — useful for callers that just want deterministic
    concept candidates without touching the CTR-history store.
    """

    def __init__(self, ctr_optimizer: Optional[CTROptimizer] = None) -> None:
        self._ctr_optimizer = ctr_optimizer

    def detect_niche(self, topic: str, script: str = "") -> str:
        """Delegates to NicheDetector. Exposed separately since callers
        (e.g. SearchPlanner, ThumbnailDiversityEngine) need the same niche
        value to stay consistent across the pipeline."""
        return NicheDetector.detect(topic, script)

    def generate(
        self,
        topic: str,
        script: str = "",
        niche: Optional[str] = None,
        count: int = 3,
        external_hooks: Optional[List[Dict[str, str]]] = None,
    ) -> List[ThumbnailConcept]:
        """
        Produce `count` scored ThumbnailConcept objects for `topic`.

        Mirrors ProfessionalThumbnailEngine.generate_thumbnails() steps
        1-3 + 5 exactly, without the image-fetch/compose/log steps (4, 6, 7)
        that belong to rendering, not concept generation.
        """
        topic = topic.strip()
        if not topic:
            raise ValueError("ThumbnailConceptEngine.generate: 'topic' must be non-empty")
        count = max(1, min(count, 5))

        detected_niche = niche or self.detect_niche(topic, script)

        if external_hooks:
            hooks = HookEngine.validate_external_hooks(external_hooks)[:count]
        else:
            hooks = HookEngine.generate_hooks(topic, detected_niche, count=count)

        if not hooks:
            return []

        concepts = ThumbnailStrategy.generate_concepts(topic, detected_niche, hooks, count=count)

        for concept in concepts:
            bonus = (
                self._ctr_optimizer.get_adaptive_bonus(concept, detected_niche)
                if self._ctr_optimizer is not None
                else 0.0
            )
            ScoringEngine.score_concept(concept, detected_niche, bonus)

        return concepts
