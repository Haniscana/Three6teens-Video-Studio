"""
query_synthesizer.py
=====================
Deterministic bridge: VisualDirection -> SearchPlan.

Performs ZERO reasoning. No LLM calls. No narration inspection. Trusts
SceneDirector's output completely and only reshapes already-decided
educational intent into multiple provider-agnostic retrieval strategies.

Consumed by (future): ProviderRouter.
Produces: scene_data["search_plan"], read by nothing yet (shadow mode).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Dict, Optional

from .scene_director import VisualDirection

__all__ = ["SearchStrategy", "SearchPlan", "QuerySynthesizer"]

# Structural mapping only (modality name -> generic strategy shapes it implies).
# Not a content/keyword dictionary — no subject matter, no per-domain terms.
_MODALITY_STRATEGY_TYPES: Dict[str, List[str]] = {
    "live_footage": ["subject_first", "action_first", "environment_first"],
    "diagram": ["diagram", "educational"],
    "medical_illustration": ["anatomical", "illustration"],
    "medical_animation": ["anatomical", "animation"],
    "scientific_animation": ["scientific", "animation"],
    "microscopy": ["microscopy", "scientific"],
    "cgi": ["animation", "illustration"],
    "infographic": ["diagram", "educational"],
    "map": ["environment_first", "historical"],
    "historical_artwork": ["historical", "symbolic"],
    "symbolic_imagery": ["symbolic", "educational"],
    "technical_illustration": ["illustration", "diagram"],
}

# Structural label per strategy type, used only to phrase the concept generically
# (e.g. "diagram" -> "diagram of {concept}"). Universal across domains.
_STRATEGY_LABELS: Dict[str, str] = {
    "diagram": "diagram of {c}",
    "anatomical": "anatomical depiction of {c}",
    "illustration": "illustration of {c}",
    "animation": "animated depiction of {c}",
    "scientific": "scientific visualization of {c}",
    "microscopy": "microscopic view of {c}",
    "historical": "historical depiction of {c}",
    "symbolic": "symbolic representation of {c}",
    "educational": "educational visual explaining {c}",
}

_ASSET_TYPE_BY_MODALITY: Dict[str, str] = {
    "live_footage": "video",
    "diagram": "image", "infographic": "image", "map": "image",
    "medical_illustration": "image", "technical_illustration": "image",
    "symbolic_imagery": "image", "historical_artwork": "image",
    "medical_animation": "video", "scientific_animation": "video", "cgi": "video",
    "microscopy": "image",
}


_FIXED_ASSET_TYPE_BY_STRATEGY_TYPE: Dict[str, str] = {
    "diagram": "image",
    "historical": "image",
    "microscopy": "image",
    "symbolic": "image",
    "animation": "video",
}

@dataclass
class SearchStrategy:
    strategy_type: str
    phrases: List[str] = field(default_factory=list)
    modality_hint: str = "live_footage"
    expected_asset_type: str = "any"
    negative_terms: List[str] = field(default_factory=list)
    priority: int = 5          # lower = higher priority
    confidence: float = 0.5


@dataclass
class SearchPlan:
    strategies: List[SearchStrategy] = field(default_factory=list)
    preferred_modalities: List[str] = field(default_factory=list)
    negative_terms: List[str] = field(default_factory=list)
    priority: int = 0
    confidence: float = 0.0
    expected_asset_types: List[str] = field(default_factory=list)
    metadata: Dict = field(default_factory=dict)

# A/C — mirrors STATIC_VISUAL_SOURCE_POLICY's static-structural modalities
# (the subset of intelligent_orchestrator.py's _STATIC_STRUCTURAL_MODALITIES
# reachable via this file's own modality vocabulary). These never get a
# competing video strategy — legitimate static-only content is preserved.
_STATIC_ONLY_MODALITIES = {
    "diagram", "technical_illustration",
    "infographic", "map", "microscopy",
}


def _competing_modality_strategy(
    strategies: List[SearchStrategy],
    visual_modality: str,
    negative_terms: List[str],
    confidence: float,
) -> Optional[SearchStrategy]:
    """
    Dual-modality candidate supply. Adds ONE low-priority strategy for the
    asset type not already represented, so downstream scoring can genuinely
    compare a video candidate against an image candidate instead of only
    ever seeing whichever single asset type the generated strategies happen
    to carry. Reuses the highest-priority existing strategy's own
    scene-grounded phrases verbatim — never a generic/unrelated query.

    The dominant type is read from the actual `expected_asset_type` values
    already present on `strategies`, not from `visual_modality` string
    matching against `_ASSET_TYPE_BY_MODALITY` — that dict only recognizes a
    fixed, small vocabulary of modality names, while
    VisualDirection.visual_modality's vocabulary is broader, so relying on
    it silently failed to widen strategies for any modality string it didn't
    happen to list.

    Returns None when:
      - there are no strategies to derive phrases/priority from
      - the modality is genuinely static-only (diagram/illustration/etc.)
      - the present strategies are already mixed (video and image both present)
      - the present strategies are unrestricted ("any") with no other
        concrete type to establish a dominant type against — we do not
        invent a video-vs-image preference out of nothing
    """
    if not strategies:
        return None
    if visual_modality in _STATIC_ONLY_MODALITIES:
        return None

    present_types = {s.expected_asset_type for s in strategies}
    if "video" in present_types and "image" in present_types:
        return None  # already mixed — nothing to add

    concrete_types = present_types - {"any"}
    if len(concrete_types) != 1:
        # Either everything present is "any" (no dominant type to compete
        # against) or more than one concrete type is already present in some
        # unanticipated combination — don't guess either way.
        return None

    dominant_type = next(iter(concrete_types))
    competing_type = "video" if dominant_type == "image" else "image"

    donor = min(strategies, key=lambda s: s.priority)
    return SearchStrategy(
        strategy_type=f"{donor.strategy_type}_competing_modality",
        phrases=list(donor.phrases),
        modality_hint=competing_type,
        expected_asset_type=competing_type,
        negative_terms=negative_terms,
        priority=max((s.priority for s in strategies), default=50) + 40,
        confidence=confidence,
    )


class QuerySynthesizer:
    """Pure, deterministic. No I/O, no LLM, no provider knowledge."""

    def synthesize(self, direction: VisualDirection) -> SearchPlan:
        concept = direction.primary_concept or direction.teaching_objective or ""
        if not concept:
            return self._empty_plan(direction)

        strategies: List[SearchStrategy] = []
        seen_phrase_sets = set()

        def _add(strategy_type: str, phrases: List[str], modality: str, priority: int):
            phrases = [p.strip() for p in phrases if p and p.strip()]
            if not phrases:
                return
            key = (strategy_type, tuple(sorted(set(phrases))))
            if key in seen_phrase_sets:
                return
            seen_phrase_sets.add(key)
            # Strategy semantic type wins when it structurally fixes the asset
            # type (diagram/historical/microscopy/symbolic/animation); only
            # genuinely modality-dependent strategy types fall through to the
            # scene-level visual_modality, as before.
            _expected = _FIXED_ASSET_TYPE_BY_STRATEGY_TYPE.get(strategy_type) \
                        or _ASSET_TYPE_BY_MODALITY.get(modality, "any")
            strategies.append(SearchStrategy(
                strategy_type=strategy_type,
                phrases=phrases[:4],
                modality_hint=modality,
                expected_asset_type=_expected,
                negative_terms=list(direction.avoid_terms),
                priority=priority,
                confidence=direction.confidence,
            ))

        # subject / action / environment strategies (from structured fields, not narration)
        if direction.preferred_subjects:
            _add("subject_first",
                 [f"{s} {concept}".strip() for s in direction.preferred_subjects],
                 direction.visual_modality, priority=1)
        if direction.preferred_actions:
            _add("action_first",
                 [f"{concept} {a}".strip() for a in direction.preferred_actions],
                 direction.visual_modality, priority=2)
        if direction.preferred_environment:
            _add("environment_first",
                 [f"{concept} in {direction.preferred_environment}"],
                 direction.visual_modality, priority=2)

        # modality-derived strategies (diagram/anatomical/scientific/etc.)
        modality_types = _MODALITY_STRATEGY_TYPES.get(direction.visual_modality, ["educational"])
        supporting = direction.supporting_concepts[:2]
        for i, stype in enumerate(modality_types):
            label = _STRATEGY_LABELS.get(stype)
            phrases = [label.format(c=concept)] if label else [concept]
            phrases += [label.format(c=sc) for sc in supporting] if label else supporting
            _add(stype, phrases, direction.visual_modality, priority=3 + i)

        # educational strategy — always present if intent/objective exists
        if direction.educational_intent or direction.teaching_objective:
            _add("educational",
                 [direction.educational_intent or direction.teaching_objective, concept],
                 direction.visual_modality, priority=3)

        # P1.2 / B5-A3 — deterministic ontology supplementation. IntentRefiner's
        # `subject`/`condition` (direction.ontology_intent) are the existing,
        # already-resolved precise entity terms for the scene — reused here
        # rather than introducing a new heuristic (see scene_director.IntentRefiner).
        # They must never override or outrank `concept`'s own strategies, so this
        # is an additive strategy alongside the concept-bearing ones (priority
        # tier below subject/action/environment_first), not a replacement for
        # them. Each term is emitted as its own standalone precise phrase (e.g.
        # "glomerulus", not "{concept} glomerulus") so the retrieval query is
        # exact rather than diluted by the longer descriptive concept text.
        #
        # priority=3 places this strategy alongside the modality-derived and
        # educational strategies — i.e. inside the *early* query set that reaches
        # providers in the first retrieval round — while still ranked behind
        # subject_first (1) and action/environment_first (2), so a genuine
        # structured subject/action/environment field still wins first pick.
        # It was previously priority=6, below every LLM-derived strategy, which
        # pushed canonical anatomical terms (e.g. "nephron", "renal corpuscle",
        # "glomerulus") out of the first retrieval queries even when SceneDirector
        # had already resolved them.
        #
        # `required_terms` and `ontology_candidates` are deliberately left unused
        # here: required_terms is exactly {subject, condition, system}
        # (scene_director.IntentRefiner._required_terms), so it carries no
        # information beyond subject/condition already used below; system alone
        # is too generic to phrase as a retrieval term. ontology_candidates is a
        # fuzzy ranked list, not precise enough to add without keyword-stuffing
        # the query. For non-medical/unresolved scenes, IntentRefiner leaves
        # subject/condition as None (they're only ever populated by matching
        # against the medical ontology vocab), so this strategy naturally adds
        # nothing and never injects medical terminology into non-medical scenes.
        #
        # NOTE: a canonical term is no longer dropped just because it appears as
        # a substring of `concept`/supporting_concepts. That check was unreliable
        # (e.g. concept "...glomeruli" vs. subject "glomerulus" is a different
        # word form, so the substring test missed the very overlap it was meant
        # to detect) and, independent of that, the concept mentioning the term in
        # prose is not the same as the term existing as its own explicit,
        # standalone query — `_add()`'s own phrase-set dedup already prevents an
        # exact duplicate strategy from being appended.
        _oi = direction.ontology_intent or {}
        _det_terms: List[str] = []
        for _det_t in (_oi.get("subject"), _oi.get("condition")):
            _det_t = (_det_t or "").strip()
            if not _det_t or _det_t in _det_terms:
                continue
            _det_terms.append(_det_t)
        if _det_terms:
            _add("deterministic_supplement",
                 list(_det_terms),
                 direction.visual_modality, priority=3)

        # fallback semantic — lowest priority, built only from SceneDirector's own
        # search_hints (already descriptive concepts, not re-derived from narration)
        if direction.search_hints:
            _add("fallback_semantic", list(direction.search_hints),
                 direction.visual_modality, priority=99)
        else:
            _add("fallback_semantic", [concept], direction.visual_modality, priority=99)

        # Reuse SceneDirector's existing deterministic ontology signal (set by
        # IntentRefiner regardless of whether the LLM call succeeded) to admit
        # images alongside whatever video-oriented strategies the scene-level
        # visual_modality produced. Narrow on purpose: only the hard "diagram"
        # keyword signal widens the pool — "clinical"/"general" scenes (incl.
        # ordinary cinematic scenes and genuine live-footage medical scenes)
        # are untouched, so video-only selection still works normally there.
        #
        # This must add a real, routeable SearchStrategy, not just patch the
        # aggregate expected_asset_types list. ProviderRouter routes per-strategy
        # (strategy.expected_asset_type + strategy.modality_hint) and never reads
        # the aggregate list, so a widening that only touches the aggregate list
        # is invisible to it and no image-capable provider (e.g. Wikimedia) is
        # ever requested. Idempotent: skipped if a routeable image strategy
        # already exists (e.g. the modality-derived loop above already added one
        # for a genuinely image-oriented visual_modality).
        _pre_widen_types = {s.expected_asset_type for s in strategies}
        if direction.ontology_intent.get("modality") == "diagram" \
                and "image" not in _pre_widen_types:
            _add("diagram",
                 [_STRATEGY_LABELS["diagram"].format(c=concept)] +
                 [_STRATEGY_LABELS["diagram"].format(c=sc) for sc in supporting],
                 "diagram", priority=50)

        _competing = _competing_modality_strategy(
            strategies, direction.visual_modality,
            list(direction.avoid_terms), direction.confidence,
        )
        if _competing is not None:
            strategies.append(_competing)

        strategies.sort(key=lambda s: s.priority)

        preferred_modalities = list(dict.fromkeys(
            [direction.visual_modality] + [
                s.modality_hint for s in strategies if s.modality_hint != direction.visual_modality
            ]
        ))
        expected_asset_types = list(dict.fromkeys(s.expected_asset_type for s in strategies))

        return SearchPlan(
            strategies=strategies,
            preferred_modalities=preferred_modalities,
            negative_terms=list(direction.avoid_terms),
            priority=strategies[0].priority if strategies else 5,
            confidence=direction.confidence,
            expected_asset_types=expected_asset_types,
            metadata={
                "primary_concept": concept,
                "abstraction_level": direction.abstraction_level,
                "continuity_tags": list(direction.continuity_tags),
                "source": direction.source,
            },
        )

    def _empty_plan(self, direction: VisualDirection) -> SearchPlan:
        """No usable concept from SceneDirector — minimal fallback strategy(ies) only."""
        _fallback_type = _ASSET_TYPE_BY_MODALITY.get(direction.visual_modality, "any")
        _strategies = [SearchStrategy(
            strategy_type="fallback_semantic",
            phrases=list(direction.search_hints) or ["general educational visual"],
            modality_hint=direction.visual_modality,
            expected_asset_type=_fallback_type,
            negative_terms=list(direction.avoid_terms),
            priority=99,
            confidence=0.0,
        )]
        # Same deterministic-signal widening as synthesize() — total SceneDirector
        # failure still runs IntentRefiner (it doesn't depend on the LLM call), so
        # a "diagram"-keyword scene shouldn't lose image eligibility just because
        # the LLM call itself failed. Must add a real, routeable strategy (not just
        # widen the aggregate list) — see synthesize() for why: ProviderRouter routes
        # per-strategy and never reads the aggregate expected_asset_types. Idempotent:
        # skipped if the single fallback strategy is already image-typed.
        if direction.ontology_intent.get("modality") == "diagram" and _fallback_type != "image":
            _strategies.append(SearchStrategy(
                strategy_type="diagram",
                phrases=[_STRATEGY_LABELS["diagram"].format(
                    c=direction.primary_concept or "general educational visual")],
                modality_hint="diagram",
                expected_asset_type=_FIXED_ASSET_TYPE_BY_STRATEGY_TYPE["diagram"],
                negative_terms=list(direction.avoid_terms),
                priority=99,
                confidence=0.0,
            ))
        _competing = _competing_modality_strategy(
            _strategies, direction.visual_modality,
            list(direction.avoid_terms), 0.0,
        )
        if _competing is not None:
            _strategies.append(_competing)

        _expected_types = list(dict.fromkeys(s.expected_asset_type for s in _strategies))
        return SearchPlan(
            strategies=_strategies,
            preferred_modalities=list(dict.fromkeys(
                [direction.visual_modality] + [s.modality_hint for s in _strategies]
            )),
            negative_terms=list(direction.avoid_terms),
            priority=99,
            confidence=0.0,
            expected_asset_types=_expected_types,
            metadata={"source": direction.source},

        )
