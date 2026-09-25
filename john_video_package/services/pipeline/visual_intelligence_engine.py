"""
visual_intelligence_engine.py
==============================
Stage 3 extension point. Consumes one authoritative MediaDecision (Stage 2)
and the same-type candidate pool already fetched/validated by the existing
pipeline, and selects the single best visual asset of that type.

Zero retrieval. Zero fetching. Zero scoring implementation. This module
defines the *interface* only — analyzers, filters, and controllers plug in
later without touching intelligent_orchestrator.py again.
"""

from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable
import asyncio
import time

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class VisualCandidate:
    """One same-type candidate from the pool MediaDecision already committed to."""
    asset_id: str
    url: str
    provider: str
    media_type: str                       # "image" | "video" — must equal MediaDecision.final_choice
    # Common metadata — optional, populated opportunistically by whatever
    # collected the candidate. Absence of a field must never be treated as
    # a hard failure by analyzers/filters; it just means "unknown."
    width: Optional[int] = None
    height: Optional[int] = None
    duration: Optional[float] = None      # seconds, video only
    fps: Optional[float] = None           # video only
    aspect_ratio: Optional[float] = None
    file_size: Optional[int] = None       # bytes
    resolution: Optional[str] = None      # e.g. "1920x1080" — convenience label, not authoritative
    license: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict)   # original asset dict, untouched


@dataclass
class DimensionScore:
    """One analyzer's opinion on one candidate."""
    dimension: str                        # e.g. "semantic", "emotional", "composition"
    score: float                          # normalized 0.0–1.0
    reason: str = ""
    analyzer_name: str = ""


@dataclass
class CandidateScore:
    """
    Scoring breakdown for one candidate. Kept separate from DimensionScore
    (per-analyzer opinions) so the aggregation step — however it eventually
    combines dimensions, applies diversity penalties, or boosts favored
    providers — has a stable, inspectable shape without hiding the math
    behind a single opaque number.
    """
    raw_score: float = 0.0                # unweighted aggregate of dimension scores
    weighted_score: float = 0.0           # after per-dimension weighting
    penalties: float = 0.0                # e.g. diversity/reuse/quality penalties, positive magnitude
    bonuses: float = 0.0                  # e.g. freshness/provider-trust bonuses, positive magnitude
    provider_trust_bonus: float = 0.0     # explicit diagnostic separation
    diversity_bonus: float = 0.0          # positive candidate-level diversity contribution
    diversity_penalties: float = 0.0      # candidate-level diversity penalties
    diversity_components: Dict[str, Any] = field(default_factory=dict)

    @property
    def diversity_net(self) -> float:
        return self.diversity_bonus - self.diversity_penalties

    @property
    def final(self) -> float:
        """Convenience total. Selection logic may use this or recompute its own."""
        return self.weighted_score - self.penalties + self.bonuses


@dataclass
class VisualAssessment:
    """Aggregated per-candidate result across all analyzers."""
    candidate: VisualCandidate
    dimension_scores: List[DimensionScore] = field(default_factory=list)
    score: CandidateScore = field(default_factory=CandidateScore)
    disqualified: bool = False
    disqualify_reason: Optional[str] = None


@dataclass
class VisualSelectionContext:
    """Everything an analyzer may need — read-only, assembled by the engine."""
    scene_id: int
    scene_text: str
    topic: str
    media_decision: Any                   # MediaDecision from Stage 2 (final_choice already fixed)
    primary_concept: Optional[str] = None
    supporting_concepts: List[str] = field(default_factory=list)
    tone: Optional[str] = None
    domain: Optional[str] = None          # e.g. "medical", "spiritual", "historical"
    previous_scene_summary: str = ""
    next_scene_summary: str = ""


@dataclass
class VisualTrace:
    """
    Structured, purely diagnostic record of how a selection happened.
    Never consulted by selection logic itself — safe to log, drop, or
    extend without risk of accidentally feeding back into ranking.
    """
    filters_applied: List[str] = field(default_factory=list)
    filtered_out: Dict[str, str] = field(default_factory=dict)     # asset_id -> reject reason
    analyzers_run: List[str] = field(default_factory=list)
    analyzer_durations_ms: Dict[str, float] = field(default_factory=dict)
    diversity_adjustments: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


@dataclass
class VisualSelection:
    """Final output — what the Downloader consumes."""
    scene_id: int
    chosen: Optional[VisualCandidate]
    assessments: List[VisualAssessment] = field(default_factory=list)
    ranked: List[VisualCandidate] = field(default_factory=list)   # full ranked order, winner first
    engine_confidence: float = 0.0
    fallback_used: bool = False
    fallback_reason: Optional[str] = None
    selection_reason: str = ""            # short natural-language "why this one won"
    winning_dimensions: List[str] = field(default_factory=list)   # which dimensions drove the win
    trace: VisualTrace = field(default_factory=VisualTrace)


# ---------------------------------------------------------------------------
# Plug-in interfaces (Protocols — future Stage 3 modules implement these)
# ---------------------------------------------------------------------------

@runtime_checkable
class VisualFilter(Protocol):
    """
    Hard pass/fail validation — watermark detection, corrupted media,
    duplicate rejection, NSFW filtering, medical realism validation,
    licensing restrictions. Unlike VisualAnalyzer, a filter never scores;
    it only accepts or rejects. Filters run before analyzers so scoring
    never wastes effort on a candidate that was always going to be dropped.
    """
    name: str

    async def check(
        self, candidate: VisualCandidate, context: VisualSelectionContext
    ) -> bool:
        """Return True to keep the candidate, False to reject it."""
        ...

    async def reason(
        self, candidate: VisualCandidate, context: VisualSelectionContext
    ) -> Optional[str]:
        """Optional human-readable rejection reason, used only when check() returns False."""
        ...


@runtime_checkable
class VisualAnalyzer(Protocol):
    """Common shape for every pluggable analyzer (semantic, emotional, symbolic, etc.)."""
    name: str
    # Lower runs first. Analyzers with equal priority run in registration
    # order — execution order is always stable and reproducible, never
    # dependent on async scheduling.
    priority: int

    async def analyze(
        self, candidate: VisualCandidate, context: VisualSelectionContext
    ) -> DimensionScore: ...


@runtime_checkable
class VisualLifecycle(Protocol):
    """
    Optional companion to VisualFilter/VisualAnalyzer for components backed
    by GPU models, VLMs, or other large/expensive services. Implementing
    this is opt-in — the engine checks for these methods via hasattr rather
    than requiring every analyzer/filter to implement them, so today's
    stateless analyzers stay exactly as simple as VisualAnalyzer alone.
    """
    async def initialize(self) -> None: ...
    async def shutdown(self) -> None: ...


@runtime_checkable
class DiversityController(Protocol):
    """Penalizes/boosts candidates based on prior selections (session/run history)."""
    async def adjust(
        self, assessments: List[VisualAssessment], context: VisualSelectionContext
    ) -> List[VisualAssessment]: ...


@runtime_checkable
class ContextMemory(Protocol):
    """Read/write store of prior scene selections, for continuity and diversity analyzers."""
    async def recall(self, context: VisualSelectionContext) -> Dict[str, Any]: ...
    async def remember(self, selection: VisualSelection, context: VisualSelectionContext) -> None: ...


@runtime_checkable
class RetrievalFeedback(Protocol):
    """Post-hoc signal (e.g. download success, visual validity) fed back for learning."""
    async def record_outcome(
        self, selection: VisualSelection, success: bool, detail: Optional[str] = None
    ) -> None: ...


@dataclass(frozen=True)
class FeedbackRecord:
    """One immutable record of a post-selection outcome."""
    scene_id: int
    asset_id: Optional[str]
    provider: Optional[str]
    media_type: Optional[str]
    success: bool
    detail: Optional[str] = None


class DefaultRetrievalFeedback(RetrievalFeedback):
    """
    Deterministic, in-memory RetrievalFeedback implementation. Records each
    selection outcome (download success/failure, optional reason) as an
    insertion-ordered history for the lifetime of this instance, and
    exposes read-only statistics helpers. No persistence, no networking,
    no learning — a passive log only.
    """

    def __init__(self) -> None:
        self._history: List[FeedbackRecord] = []

    async def record_outcome(
        self, selection: VisualSelection, success: bool, detail: Optional[str] = None
    ) -> None:
        candidate = selection.chosen
        self._history.append(FeedbackRecord(
            scene_id=selection.scene_id,
            asset_id=candidate.asset_id if candidate else None,
            provider=candidate.provider if candidate else None,
            media_type=candidate.media_type if candidate else None,
            success=success,
            detail=detail,
        ))

    # -- statistics helpers --------------------------------------------------

    def history(self) -> tuple:
        """Read-only snapshot of every recorded outcome, insertion order."""
        return tuple(self._history)

    def total(self) -> int:
        return len(self._history)

    def success_count(self) -> int:
        return sum(1 for r in self._history if r.success)

    def failure_count(self) -> int:
        return sum(1 for r in self._history if not r.success)

    def success_rate(self) -> float:
        if not self._history:
            return 0.0
        return self.success_count() / len(self._history)

    def failures(self) -> tuple:
        return tuple(r for r in self._history if not r.success)

    def provider_success_rate(self, provider: str) -> float:
        relevant = [r for r in self._history if r.provider == provider]
        if not relevant:
            return 0.0
        return sum(1 for r in relevant if r.success) / len(relevant)

    def reset(self) -> None:
        """Clears recorded history. Deterministic tests can call this between runs."""
        self._history = []


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class VisualIntelligenceEngine:
    """
    Composes registered filters and analyzers to pick the best candidate of
    the type MediaDecision already fixed. Does not decide image vs. video —
    that remains Stage 2's job. This engine only filters and ranks within
    one type.
    """

    def __init__(
        self,
        analyzers: Optional[List[VisualAnalyzer]] = None,
        filters: Optional[List[VisualFilter]] = None,
        diversity_controller: Optional[DiversityController] = None,
        memory: Optional[ContextMemory] = None,
        feedback: Optional[RetrievalFeedback] = None,
        weights: Optional[Dict[str, float]] = None,   # per-dimension weight, e.g. {"semantic": 0.4, ...}
    ) -> None:
        self._analyzers: List[VisualAnalyzer] = sorted(analyzers or [], key=lambda a: a.priority)
        self._filters: List[VisualFilter] = list(filters or [])
        self.diversity_controller = diversity_controller
        self.memory = memory
        self.feedback = feedback
        # `weights` is arbitrary per-dimension overrides supplied by the
        # caller; routed through AggregatorWeights.overrides so any
        # dimension name (present or future) is accepted without this
        # engine needing to know AggregatorWeights' concrete field names.
        self._aggregator = ScoreAggregator(AggregatorWeights(overrides=dict(weights or {})))

    def register_analyzer(self, analyzer: VisualAnalyzer) -> None:
        """Analyzers are executed in ascending `priority` order (stable sort)."""
        self._analyzers.append(analyzer)
        self._analyzers.sort(key=lambda a: a.priority)

    def register_filter(self, visual_filter: VisualFilter) -> None:
        self._filters.append(visual_filter)

    async def select(
        self,
        candidates: List[VisualCandidate],
        context: VisualSelectionContext,
    ) -> VisualSelection:
        """
        Runs all registered filters over `candidates` (all of
        context.media_decision.final_choice type) to drop hard failures,
        then runs all registered analyzers — in ascending `priority` order —
        over the survivors, aggregates into VisualAssessment per candidate,
        applies diversity adjustment, and returns the single VisualSelection
        for the Downloader, including the full ranked order for diagnostics.
        """
        trace = VisualTrace()

        # Finding F fix: DefaultVisualFilter._seen_asset_ids (and any other
        # filter's per-run state) is documented as scoped to a single
        # select() call — call reset() between runs to avoid cross-run
        # leakage. The engine instance persists across scenes, and nothing
        # was calling reset() between them, so an asset merely ASSESSED in
        # an earlier scene's select() stayed in _seen_asset_ids and could
        # be wrongly flagged duplicate_asset in a later scene. select()
        # is the unit of work, so it owns clearing filter state at entry.
        # Guarded getattr: only filters that expose reset() are touched;
        # this does not alter filter behavior otherwise.
        for _vf in self._filters:
            _reset_fn = getattr(_vf, "reset", None)
            if callable(_reset_fn):
                _reset_fn()

        def _upstream_score(candidate: "VisualCandidate"):
            raw = candidate.raw or {}
            if "_final_score" in raw:
                return raw["_final_score"]
            if "_score" in raw:
                return raw["_score"]
            return "UNAVAILABLE"

        logger.info(
            "[VIE_INPUT] count=%d candidates=%s",
            len(candidates),
            [
                {
                    "provider": c.provider,
                    "asset_id": c.asset_id,
                    "score": _upstream_score(c),
                    "url": (c.url or "")[:60],
                }
                for c in candidates
            ],
        )

        if not candidates:
            return await self._finalize(
                VisualSelection(
                    scene_id=context.scene_id,
                    chosen=None,
                    fallback_used=True,
                    fallback_reason="no_candidates",
                    selection_reason="No candidates were supplied for this scene.",
                    trace=trace,
                ),
                context,
            )

        survivors = await self._run_filters(candidates, context, trace)

        _provider_by_id = {c.asset_id: c.provider for c in candidates}
        logger.info(
            "[VIE_FILTER] input=%d survived=%d rejected=%d",
            len(candidates), len(survivors), len(candidates) - len(survivors),
        )
        for _aid, _reason in trace.filtered_out.items():
            logger.info(
                "[VIE_FILTER_REJECT] provider=%s asset_id=%s reason=%s",
                _provider_by_id.get(_aid, "UNAVAILABLE"), _aid, _reason or "UNAVAILABLE",
            )

        if not survivors:
            return await self._finalize(
                VisualSelection(
                    scene_id=context.scene_id,
                    chosen=None,
                    fallback_used=True,
                    fallback_reason="all_candidates_rejected",
                    selection_reason="Every candidate was rejected by filtering.",
                    trace=trace,
                ),
                context,
            )

        assessments = await self._run_analyzers(survivors, context, trace)
        assessments = [self._aggregator.aggregate(a, trace) for a in assessments]

        for _a in assessments:
            _dims = {d.dimension: d.score for d in _a.dimension_scores}
            logger.info(
                "[VIE_ASSESSMENT] provider=%s asset_id=%s dimensions=%s final=%s",
                _a.candidate.provider, _a.candidate.asset_id, _dims, _a.score.final,
            )

        assessments = await self._apply_diversity(assessments, context, trace)

        # Semantic floor for winning: semantic < 0.05 cannot win while any candidate
        # at/above the floor exists. Stable partition keeps diversity ranking in each group.
        def _sem(_a):
            return next((d.score for d in _a.dimension_scores if d.dimension == "semantic"), None)

        _above = [a for a in assessments if _sem(a) is None or _sem(a) >= 0.05]
        if _above and len(_above) < len(assessments):
            _above_ids = {id(a) for a in _above}
            assessments = _above + [a for a in assessments if id(a) not in _above_ids]
            logger.info("[VIE_SEMANTIC_FLOOR] demoted=%d below semantic<0.05", len(assessments) - len(_above))

        for _rank, _a in enumerate(assessments, start=1):
            _provider_trust_score = next(
                (dimension.score for dimension in _a.dimension_scores if dimension.dimension == "provider_trust"),
                None,
            )
            logger.info(
                "[VIE_FINAL] rank=%d provider=%s asset_id=%s upstream_score=%s "
                "vie_score=%s diversity_adjustment=%s provider_trust_bonus=%s "
                "provider_trust_score=%s "
                "diversity_bonus=%s diversity_penalties=%s diversity_net=%s "
                "semantic_readiness=%s tag_novelty=%s orientation_novelty=%s "
                "aspect_novelty=%s metadata_novelty=%s metadata_components_available=%s",
                _rank, _a.candidate.provider, _a.candidate.asset_id,
                _upstream_score(_a.candidate), _a.score.final,
                _a.score.diversity_net, _a.score.provider_trust_bonus,
                _provider_trust_score,
                _a.score.diversity_bonus, _a.score.diversity_penalties,
                _a.score.diversity_net,
                _a.score.diversity_components.get("semantic_readiness"),
                _a.score.diversity_components.get("tag_novelty"),
                _a.score.diversity_components.get("orientation_novelty"),
                _a.score.diversity_components.get("aspect_novelty"),
                _a.score.diversity_components.get("metadata_novelty"),
                _a.score.diversity_components.get("metadata_components_available"),
            )

        winner = assessments[0] if assessments else None

        if winner is not None:
            _input_order = [c.asset_id for c in candidates]
            try:
                _upstream_rank = _input_order.index(winner.candidate.asset_id) + 1
            except ValueError:
                _upstream_rank = "UNAVAILABLE"
            logger.info(
                "[VIE_WINNER] provider=%s asset_id=%s upstream_rank=%s upstream_score=%s "
                "vie_rank=1 vie_score=%s modality=%s candidate_count=%d",
                winner.candidate.provider, winner.candidate.asset_id, _upstream_rank,
                _upstream_score(winner.candidate), winner.score.final,
                winner.candidate.media_type, len(candidates),
            )
        else:
            logger.info(
                "[VIE_WINNER] provider=UNAVAILABLE asset_id=UNAVAILABLE "
                "upstream_rank=UNAVAILABLE upstream_score=UNAVAILABLE "
                "vie_rank=UNAVAILABLE vie_score=UNAVAILABLE modality=UNAVAILABLE "
                "candidate_count=%d",
                len(candidates),
            )

        selection = VisualSelection(
            scene_id=context.scene_id,
            chosen=winner.candidate if winner else None,
            assessments=assessments,
            ranked=[a.candidate for a in assessments],
            engine_confidence=winner.score.final if winner else 0.0,
            fallback_used=winner is None,
            fallback_reason=None if winner else "no_assessments_survived_scoring",
            selection_reason=self._selection_reason(winner, len(assessments)),
            winning_dimensions=self._winning_dimensions(winner),
            trace=trace,
        )
        return await self._finalize(selection, context)

    async def record_outcome(
        self, selection: VisualSelection, success: bool, detail: Optional[str] = None
    ) -> None:
        """Forwards to the registered RetrievalFeedback, if any. No-op otherwise."""
        if self.feedback is None:
            return
        try:
            await self.feedback.record_outcome(selection, success, detail)
        except Exception:
            pass  # feedback is best-effort; never breaks the caller

    # -- helpers -------------------------------------------------------------

    async def _run_filters(
        self,
        candidates: List[VisualCandidate],
        context: VisualSelectionContext,
        trace: VisualTrace,
    ) -> List[VisualCandidate]:
        trace.filters_applied = [f.name for f in self._filters]
        required_type = getattr(context.media_decision, "final_choice", None)

        survivors: List[VisualCandidate] = []
        for candidate in candidates:
            # Defensive, read-only respect of Stage 2's authoritative
            # decision — never alters MediaDecision, only refuses to
            # consider a candidate of the wrong type.
            if required_type and candidate.media_type != required_type:
                trace.filtered_out[candidate.asset_id] = "media_type_mismatch"
                continue

            rejected_by: Optional[str] = None
            for visual_filter in self._filters:
                try:
                    accepted = await visual_filter.check(candidate, context)
                except Exception as exc:
                    trace.notes.append(f"filter {visual_filter.name} raised {exc!r}; candidate kept")
                    continue
                if not accepted:
                    try:
                        reason = await visual_filter.reason(candidate, context)
                    except Exception:
                        reason = None
                    rejected_by = reason or f"rejected_by_{visual_filter.name}"
                    break

            if rejected_by:
                trace.filtered_out[candidate.asset_id] = rejected_by
            else:
                survivors.append(candidate)

        return survivors

    async def _run_analyzers(
            self,
            candidates: List[VisualCandidate],
            context: VisualSelectionContext,
            trace: VisualTrace,
    ) -> List[VisualAssessment]:
        trace.analyzers_run = [a.name for a in self._analyzers]
        assessments: List[VisualAssessment] = []

        async def _run_one(analyzer: VisualAnalyzer, candidate: VisualCandidate):
            start = time.monotonic()
            try:
                result: Any = await analyzer.analyze(candidate, context)
            except Exception as exc:
                result = exc
            elapsed_ms = (time.monotonic() - start) * 1000.0
            return analyzer, result, elapsed_ms

        for candidate in candidates:
            # self._analyzers is priority-sorted; gather() preserves the
            # order of the awaitables passed to it, so `outcomes` already
            # comes back in priority order even though execution is
            # concurrent. We still key by analyzer identity below rather
            # than trust list position, so ordering stays deterministic
            # even if that gather guarantee is ever relied on incorrectly.
            outcomes = await asyncio.gather(
                *(_run_one(analyzer, candidate) for analyzer in self._analyzers),
                return_exceptions=True,
            )

            by_analyzer: Dict[str, tuple] = {}
            for outcome in outcomes:
                if isinstance(outcome, Exception):
                    # Only reachable if _run_one itself failed to return
                    # (e.g. cancellation) — analyzer.analyze() exceptions
                    # are already caught inside _run_one.
                    trace.notes.append(
                        f"analyzer task failed on {candidate.asset_id}: {outcome!r}"
                    )
                    continue
                analyzer, result, elapsed_ms = outcome
                by_analyzer[analyzer.name] = (result, elapsed_ms)

            dimension_scores: List[DimensionScore] = []
            for analyzer in self._analyzers:  # deterministic priority order
                entry = by_analyzer.get(analyzer.name)
                if entry is None:
                    continue
                result, elapsed_ms = entry
                trace.analyzer_durations_ms[analyzer.name] = (
                        trace.analyzer_durations_ms.get(analyzer.name, 0.0) + elapsed_ms
                )
                if isinstance(result, Exception):
                    trace.notes.append(
                        f"analyzer {analyzer.name} failed on {candidate.asset_id}: {result!r}"
                    )
                    continue
                dimension_scores.append(result)

            assessments.append(VisualAssessment(candidate=candidate, dimension_scores=dimension_scores))

        return assessments

    async def _apply_diversity(
        self,
        assessments: List[VisualAssessment],
        context: VisualSelectionContext,
        trace: VisualTrace,
    ) -> List[VisualAssessment]:
        if self.diversity_controller is None:
            return sorted(assessments, key=lambda a: a.score.final, reverse=True)
        try:
            adjusted = await self.diversity_controller.adjust(assessments, context)
            trace.diversity_adjustments.append("diversity_controller applied")
            return adjusted
        except Exception as exc:
            trace.notes.append(f"diversity_controller raised {exc!r}; ranking by raw score instead")
            return sorted(assessments, key=lambda a: a.score.final, reverse=True)

    def _selection_reason(self, winner: Optional[VisualAssessment], candidate_count: int) -> str:
        if winner is None:
            return "No candidate survived scoring."
        return f"Top-ranked candidate ({winner.score.final:.3f}) among {candidate_count} eligible candidates."

    def _winning_dimensions(self, winner: Optional[VisualAssessment]) -> List[str]:
        if winner is None:
            return []
        ranked = sorted(winner.dimension_scores, key=lambda d: d.score, reverse=True)
        return [d.dimension for d in ranked[:3]]

    async def _finalize(
            self, selection: VisualSelection, context: VisualSelectionContext
    ) -> VisualSelection:
        """
        Returns `selection` unchanged. Finding B fix: this no longer writes
        to ContextMemory here — doing so at the end of select() records
        VIE's PRELIMINARY winner before the orchestrator's downstream
        download/validation has had a chance to reject it and fall through
        to a different candidate, corrupting future diversity decisions
        with an asset that was never actually used. The single authoritative
        ContextMemory write now happens via commit_actual_selection(),
        called by the orchestrator once the real outcome for the scene is
        known.
        """
        return selection

    async def commit_actual_selection(
            self,
            selection: VisualSelection,
            context: VisualSelectionContext,
            actual_candidate: Optional[VisualCandidate] = None,
    ) -> None:
        """
        The single authoritative ContextMemory write for one select() call.
        Callers (the orchestrator) must invoke this only once download/
        validation has confirmed which candidate was actually used for the
        scene — NOT immediately after select() returns, since select()'s
        preliminary `selection.chosen` can still be rejected downstream.

        `actual_candidate`, when supplied and different from
        `selection.chosen`, overrides it for this write only — `selection`
        itself is left unmodified (a shallow dataclass copy is written to
        memory instead), so callers holding a reference to the original
        `selection` (e.g. for logging/telemetry) are unaffected.
        """
        if self.memory is None:
            return
        _to_remember = selection
        if actual_candidate is not None and actual_candidate is not selection.chosen:
            _to_remember = replace(selection, chosen=actual_candidate)
        try:
            await self.memory.remember(_to_remember, context)
        except Exception as exc:
            selection.trace.notes.append(f"memory.remember raised {exc!r}")


@dataclass(frozen=True)
class SemanticWeights:
    """Immutable weight configuration for SemanticAnalyzer dimensions.
    Values are relative, not required to sum to 1.0 — the analyzer
    normalizes by total weight actually applied per candidate.
    """
    primary_concept: float = 0.28
    supporting_concepts: float = 0.18
    topic: float = 0.12
    domain: float = 0.10
    keyword_overlap: float = 0.14
    scene_specificity: float = 0.10
    context_consistency: float = 0.05
    metadata_completeness: float = 0.03


class SemanticAnalyzer(VisualAnalyzer):
    """
    Scores how well a VisualCandidate semantically matches the current
    scene — primary/supporting concept alignment, topic and domain fit,
    keyword overlap, scene specificity, and continuity with neighboring
    scenes. Deterministic, stateless, no I/O.
    """

    name: str = "semantic"
    priority: int = 10

    def __init__(self, weights: Optional[SemanticWeights] = None) -> None:
        self.weights = weights or SemanticWeights()

    async def analyze(
        self, candidate: VisualCandidate, context: VisualSelectionContext
    ) -> DimensionScore:
        blob = self._text_blob(candidate)
        tokens = self._tokenize(blob)

        dims: Dict[str, float] = {
            "primary_concept": self._score_primary(tokens, blob, context),
            "supporting_concepts": self._score_supporting(tokens, blob, context),
            "topic": self._score_topic(tokens, context),
            "domain": self._score_domain(tokens, blob, context),
            "keyword_overlap": self._score_keywords(tokens, context),
            "scene_specificity": self._score_scene_specificity(tokens, context),
            "context_consistency": self._score_context(tokens, context),
            "metadata_completeness": self._score_metadata(candidate),
        }

        score = self._normalize(dims)
        reason = self._build_reason(dims, context)

        return DimensionScore(
            dimension="semantic",
            score=score,
            reason=reason,
            analyzer_name=self.name,
        )

    # -- helpers -----------------------------------------------------------

    def _text_blob(self, candidate: VisualCandidate) -> str:
        """Concatenates every available text-bearing field into one lowercase blob."""
        parts: List[str] = list(candidate.tags)
        for key in ("title", "description", "alt", "caption", "query"):
            val = candidate.raw.get(key)
            if isinstance(val, str):
                parts.append(val)
        if candidate.url:
            parts.append(candidate.url)
        return " ".join(parts).lower()

    def _tokenize(self, text: str) -> set:
        return {w for w in text.replace("-", " ").replace("_", " ").split() if len(w) > 2}

    def _overlap(self, terms: List[str], tokens: set, blob: str) -> float:
        """Fraction of `terms` found in `tokens`/`blob`. Empty terms -> 0.0 (no signal)."""
        terms = [t.lower() for t in terms if t]
        if not terms:
            return 0.0
        hits = sum(1 for t in terms if t in tokens or t in blob)
        return hits / len(terms)

    def _score_primary(self, tokens: set, blob: str, context: VisualSelectionContext) -> float:
        if not context.primary_concept:
            return 0.0
        return self._overlap(context.primary_concept.split(), tokens, blob)

    def _score_supporting(self, tokens: set, blob: str, context: VisualSelectionContext) -> float:
        if not context.supporting_concepts:
            return 0.0
        matched = sum(
            1 for c in context.supporting_concepts
            if self._overlap(c.split(), tokens, blob) > 0.0
        )
        return matched / len(context.supporting_concepts)

    def _score_topic(self, tokens: set, context: VisualSelectionContext) -> float:
        if not context.topic:
            return 0.0
        return self._overlap(context.topic.split(), tokens, "")

    def _score_domain(self, tokens: set, blob: str, context: VisualSelectionContext) -> float:
        if not context.domain:
            return 0.0
        return 1.0 if context.domain.lower() in tokens or context.domain.lower() in blob else 0.0

    def _score_keywords(self, tokens: set, context: VisualSelectionContext) -> float:
        query_terms = self._tokenize(context.scene_text or "")
        if not query_terms or not tokens:
            return 0.0
        return len(query_terms & tokens) / len(query_terms)

    def _score_scene_specificity(self, tokens: set, context: VisualSelectionContext) -> float:
        """Rewards candidates whose metadata is dense with scene-specific
        terms rather than generic ones — approximated by overlap ratio
        relative to candidate token count (fewer, more targeted tags score higher)."""
        query_terms = self._tokenize(context.scene_text or "")
        if not query_terms or not tokens:
            return 0.0
        overlap = query_terms & tokens
        if not overlap:
            return 0.0
        return len(overlap) / max(len(tokens), 1)

    def _score_context(self, tokens: set, context: VisualSelectionContext) -> float:
        neighbor_text = f"{context.previous_scene_summary} {context.next_scene_summary}".strip()
        if not neighbor_text or not tokens:
            return 0.0
        neighbor_terms = self._tokenize(neighbor_text)
        if not neighbor_terms:
            return 0.0
        return len(neighbor_terms & tokens) / len(neighbor_terms)

    def _score_metadata(self, candidate: VisualCandidate) -> float:
        fields = [
            candidate.width, candidate.height, candidate.duration, candidate.fps,
            candidate.aspect_ratio, candidate.file_size, candidate.resolution,
            candidate.license, candidate.tags,
        ]
        present = sum(1 for f in fields if f not in (None, "", []))
        return present / len(fields)

    def _normalize(self, dims: Dict[str, float]) -> float:
        weight_map = {
            "primary_concept": self.weights.primary_concept,
            "supporting_concepts": self.weights.supporting_concepts,
            "topic": self.weights.topic,
            "domain": self.weights.domain,
            "keyword_overlap": self.weights.keyword_overlap,
            "scene_specificity": self.weights.scene_specificity,
            "context_consistency": self.weights.context_consistency,
            "metadata_completeness": self.weights.metadata_completeness,
        }
        total_weight = sum(weight_map.values()) or 1.0
        weighted_sum = sum(dims[k] * weight_map[k] for k in dims)
        return max(0.0, min(1.0, weighted_sum / total_weight))

    def _build_reason(self, dims: Dict[str, float], context: VisualSelectionContext) -> str:
        strongest = max(dims, key=dims.get) if dims else None
        weakest = min(dims, key=dims.get) if dims else None
        concept = context.primary_concept or "the scene"
        if strongest and dims[strongest] > 0.0:
            summary = f"Candidate metadata aligns most strongly on {strongest.replace('_', ' ')} for {concept}."
        else:
            summary = f"Candidate metadata shows little detectable alignment with {concept}."
        if weakest and dims.get(weakest, 1.0) < 0.2:
            summary += f" Weak signal on {weakest.replace('_', ' ')}."
        return summary


@dataclass(frozen=True)
class EmotionWeights:
    """Immutable weight configuration for EmotionalAnalyzer dimensions."""
    tone_alignment: float = 0.30
    intensity: float = 0.14
    expression: float = 0.14
    body_language: float = 0.10
    mood_atmosphere: float = 0.18
    lighting_warmth: float = 0.14


class EmotionalAnalyzer(VisualAnalyzer):
    """
    Scores how well a VisualCandidate emotionally reinforces the narration —
    tone alignment, intensity, expression/body-language cues, mood/atmosphere,
    and lighting warmth — inferred from an emotion-keyword lexicon rather
    than concept/topic overlap (that's SemanticAnalyzer's job). Deterministic,
    stateless, no I/O, no computer vision assumed.
    """

    name: str = "emotional"
    priority: int = 20

    # Emotion category -> keywords that signal that emotion in text metadata.
    _EMOTION_LEXICON: Dict[str, List[str]] = {
        "hope": ["hope", "hopeful", "renewal", "new beginning", "light", "sunrise", "uplifting"],
        "despair": ["despair", "hopeless", "grief", "loss", "mourning", "sorrow", "darkness"],
        "joy": ["joy", "joyful", "happy", "happiness", "smiling", "celebration", "laughter"],
        "fear": ["fear", "afraid", "anxious", "anxiety", "dread", "danger", "threat"],
        "calm": ["calm", "serene", "serenity", "peaceful", "peace", "tranquil", "still"],
        "tension": ["tense", "tension", "urgent", "urgency", "conflict", "crisis", "struggle"],
        "awe": ["awe", "wonder", "majestic", "grand", "vast", "sublime"],
        "warmth": ["warm", "warmth", "embrace", "comfort", "tender", "gentle", "loving"],
        "cold": ["cold", "isolated", "alone", "distant", "bleak", "empty", "sterile"],
        "inspiration": ["inspire", "inspiring", "inspiration", "triumph", "overcome", "victory"],
    }

    # Emotion category -> emotions it's compatible with (for conflict detection).
    _OPPOSITES: Dict[str, set] = {
        "hope": {"despair"}, "despair": {"hope", "joy"},
        "joy": {"despair", "fear"}, "fear": {"calm", "joy"},
        "calm": {"tension", "fear"}, "tension": {"calm"},
        "warmth": {"cold"}, "cold": {"warmth"},
    }

    def __init__(self, weights: Optional[EmotionWeights] = None) -> None:
        self.weights = weights or EmotionWeights()

    async def analyze(
        self, candidate: VisualCandidate, context: VisualSelectionContext
    ) -> DimensionScore:
        scene_emotions = self._infer_emotions(self._scene_text(context))
        candidate_blob = self._candidate_blob(candidate)
        candidate_emotions = self._infer_emotions(candidate_blob)

        dims: Dict[str, float] = {
            "tone_alignment": self._score_tone(scene_emotions, candidate_emotions),
            "intensity": self._score_intensity(scene_emotions, candidate_emotions),
            "expression": self._score_expression(candidate_blob, scene_emotions),
            "body_language": self._score_body_language(candidate_blob, scene_emotions),
            "mood_atmosphere": self._score_mood(scene_emotions, candidate_emotions),
            "lighting_warmth": self._score_lighting(candidate_blob, scene_emotions),
        }

        score = self._normalize(dims)
        reason = self._build_reason(scene_emotions, candidate_emotions, dims)

        return DimensionScore(
            dimension="emotional",
            score=score,
            reason=reason,
            analyzer_name=self.name,
        )

    # -- helpers -----------------------------------------------------------

    def _scene_text(self, context: VisualSelectionContext) -> str:
        parts = [context.scene_text or "", context.tone or ""]
        return " ".join(parts).lower()

    def _candidate_blob(self, candidate: VisualCandidate) -> str:
        parts: List[str] = list(candidate.tags)
        for key in ("title", "description", "alt", "caption", "mood", "emotion"):
            val = candidate.raw.get(key)
            if isinstance(val, str):
                parts.append(val)
        return " ".join(parts).lower()

    def _infer_emotions(self, text: str) -> Dict[str, float]:
        """Returns {emotion: strength 0..1} based on keyword hit density. Empty text -> {}."""
        if not text:
            return {}
        found: Dict[str, float] = {}
        for emotion, keywords in self._EMOTION_LEXICON.items():
            hits = sum(1 for kw in keywords if kw in text)
            if hits:
                found[emotion] = min(1.0, hits / max(len(keywords), 1) * 2)
        return found

    def _score_tone(self, scene: Dict[str, float], candidate: Dict[str, float]) -> float:
        if not scene:
            return 0.0
        if not candidate:
            return 0.0
        shared = set(scene) & set(candidate)
        if shared:
            return sum(min(scene[e], candidate[e]) for e in shared) / len(shared)
        # No shared emotion — check for direct conflict
        for s_emotion in scene:
            if s_emotion in self._OPPOSITES and self._OPPOSITES[s_emotion] & set(candidate):
                return 0.0
        return 0.1  # unrelated but not contradictory

    def _score_intensity(self, scene: Dict[str, float], candidate: Dict[str, float]) -> float:
        if not scene or not candidate:
            return 0.0
        scene_peak = max(scene.values())
        cand_peak = max(candidate.values())
        return max(0.0, 1.0 - abs(scene_peak - cand_peak))

    def _score_expression(self, blob: str, scene: Dict[str, float]) -> float:
        expr_terms = ["smiling", "crying", "frowning", "laughing", "tearful", "expression", "face"]
        if not blob or not any(t in blob for t in expr_terms):
            return 0.0
        return 0.6 if scene else 0.3

    def _score_body_language(self, blob: str, scene: Dict[str, float]) -> float:
        body_terms = ["embrace", "hugging", "reaching", "kneeling", "praying", "slumped", "open arms"]
        if not blob or not any(t in blob for t in body_terms):
            return 0.0
        return 0.6 if scene else 0.3

    def _score_mood(self, scene: Dict[str, float], candidate: Dict[str, float]) -> float:
        return self._score_tone(scene, candidate)  # same overlap logic, distinct dimension slot

    def _score_lighting(self, blob: str, scene: Dict[str, float]) -> float:
        warm_terms = ["warm light", "golden", "sunlight", "glow", "soft light"]
        cold_terms = ["cold light", "dark", "shadow", "gray", "grey", "dim"]
        wants_warm = "warmth" in scene or "hope" in scene or "joy" in scene
        wants_cold = "cold" in scene or "despair" in scene or "fear" in scene
        has_warm = any(t in blob for t in warm_terms)
        has_cold = any(t in blob for t in cold_terms)
        if wants_warm and has_warm:
            return 1.0
        if wants_cold and has_cold:
            return 1.0
        if wants_warm and has_cold:
            return 0.0
        if wants_cold and has_warm:
            return 0.0
        return 0.2 if (has_warm or has_cold) else 0.0

    def _normalize(self, dims: Dict[str, float]) -> float:
        weight_map = {
            "tone_alignment": self.weights.tone_alignment,
            "intensity": self.weights.intensity,
            "expression": self.weights.expression,
            "body_language": self.weights.body_language,
            "mood_atmosphere": self.weights.mood_atmosphere,
            "lighting_warmth": self.weights.lighting_warmth,
        }
        total_weight = sum(weight_map.values()) or 1.0
        weighted_sum = sum(dims[k] * weight_map[k] for k in dims)
        return max(0.0, min(1.0, weighted_sum / total_weight))

    def _build_reason(
        self, scene: Dict[str, float], candidate: Dict[str, float], dims: Dict[str, float]
    ) -> str:
        if not scene:
            return "No inferable emotional cues in scene text — emotional score defaults to low confidence."
        top_scene = max(scene, key=scene.get)
        if not candidate:
            return f"Scene conveys {top_scene}, but candidate metadata has no detectable emotional cues."
        top_candidate = max(candidate, key=candidate.get)
        if top_scene == top_candidate or dims["tone_alignment"] > 0.5:
            return f"Scene conveys {top_scene}. Candidate metadata reflects {top_candidate}. Strong emotional alignment."
        if dims["tone_alignment"] == 0.0:
            return f"Narration conveys {top_scene}, but candidate appears {top_candidate}, producing emotional conflict."
        return f"Scene conveys {top_scene}; candidate leans {top_candidate}. Partial emotional alignment."

@dataclass(frozen=True)
class CompositionWeights:
    """Immutable weight configuration for CompositionAnalyzer dimensions."""
    resolution: float = 0.18
    aspect_ratio: float = 0.16
    orientation: float = 0.16
    framing: float = 0.14
    subject_prominence: float = 0.12
    crop_safety: float = 0.12
    readability: float = 0.12


class CompositionAnalyzer(VisualAnalyzer):
    """
    Scores how well a VisualCandidate's composition supports storytelling —
    resolution adequacy, aspect ratio/orientation suitability, framing,
    subject prominence, crop safety, and subtitle readability — inferred
    purely from VisualCandidate metadata. No pixel inspection; helper
    methods are designed as swap-in points for future VLM/CV upgrades
    without changing the public analyze()/DimensionScore contract.
    Deterministic, stateless, no I/O.
    """

    name: str = "composition"
    priority: int = 30

    # Reference landscape target (typical widescreen narration format).
    _TARGET_ASPECT: float = 16 / 9
    _ASPECT_TOLERANCE: float = 0.35

    _MIN_USABLE_DIM: int = 480
    _GOOD_DIM: int = 1080

    _CLUTTER_TERMS = ["crowd", "busy", "cluttered", "collage", "multiple", "group of many", "chaotic"]
    _SIMPLE_TERMS = ["portrait", "close-up", "closeup", "single subject", "isolated", "centered", "minimal"]
    _EDGE_RISK_TERMS = ["panorama", "wide crowd", "cropped", "text overlay", "watermark", "border"]

    def __init__(self, weights: Optional[CompositionWeights] = None) -> None:
        self.weights = weights or CompositionWeights()

    async def analyze(
        self, candidate: VisualCandidate, context: VisualSelectionContext
    ) -> DimensionScore:
        blob = self._blob(candidate)
        aspect = self._resolve_aspect_ratio(candidate)

        dims: Dict[str, float] = {
            "resolution": self._score_resolution(candidate),
            "aspect_ratio": self._score_aspect_ratio(aspect),
            "orientation": self._score_orientation(candidate, aspect),
            "framing": self._score_framing(blob),
            "subject_prominence": self._score_subject_prominence(blob),
            "crop_safety": self._score_crop_safety(blob, aspect),
            "readability": self._score_readability(candidate, blob),
        }

        score = self._normalize(dims)
        reason = self._build_reason(candidate, aspect, dims)

        return DimensionScore(
            dimension="composition",
            score=score,
            reason=reason,
            analyzer_name=self.name,
        )

    # -- helpers -----------------------------------------------------------
    # Each _score_* helper is an isolated swap point: a future CV/VLM pass
    # can replace its internals (e.g. real subject-detection instead of
    # keyword inference) without touching analyze() or the return contract.

    def _blob(self, candidate: VisualCandidate) -> str:
        parts: List[str] = list(candidate.tags)
        for key in ("title", "description", "alt", "caption"):
            val = candidate.raw.get(key)
            if isinstance(val, str):
                parts.append(val)
        return " ".join(parts).lower()

    def _resolve_aspect_ratio(self, candidate: VisualCandidate) -> Optional[float]:
        if candidate.aspect_ratio:
            return candidate.aspect_ratio
        if candidate.width and candidate.height:
            return candidate.width / candidate.height
        return None

    def _score_resolution(self, candidate: VisualCandidate) -> float:
        dim = min([d for d in (candidate.width, candidate.height) if d], default=None)
        if dim is None:
            return 0.0
        if dim < self._MIN_USABLE_DIM:
            return max(0.0, dim / self._MIN_USABLE_DIM * 0.4)
        if dim >= self._GOOD_DIM:
            return 1.0
        span = self._GOOD_DIM - self._MIN_USABLE_DIM
        return 0.4 + 0.6 * (dim - self._MIN_USABLE_DIM) / span

    def _score_aspect_ratio(self, aspect: Optional[float]) -> float:
        if aspect is None:
            return 0.0
        deviation = abs(aspect - self._TARGET_ASPECT) / self._TARGET_ASPECT
        return max(0.0, 1.0 - deviation / self._ASPECT_TOLERANCE)

    def _score_orientation(self, candidate: VisualCandidate, aspect: Optional[float]) -> float:
        if aspect is None:
            return 0.0
        if aspect >= 1.2:      # landscape
            return 1.0
        if 0.85 <= aspect < 1.2:  # near-square — usable but not ideal
            return 0.5
        return 0.1              # portrait — high crop risk for landscape narration

    def _score_framing(self, blob: str) -> float:
        if not blob:
            return 0.0
        if any(t in blob for t in self._SIMPLE_TERMS):
            return 0.9
        if any(t in blob for t in self._CLUTTER_TERMS):
            return 0.2
        return 0.4  # no signal either way

    def _score_subject_prominence(self, blob: str) -> float:
        if not blob:
            return 0.0
        if any(t in blob for t in self._SIMPLE_TERMS):
            return 0.8
        if any(t in blob for t in self._CLUTTER_TERMS):
            return 0.3
        return 0.4

    def _score_crop_safety(self, blob: str, aspect: Optional[float]) -> float:
        base = 0.5
        if aspect is not None:
            base = self._score_aspect_ratio(aspect)
        if blob and any(t in blob for t in self._EDGE_RISK_TERMS):
            base *= 0.4
        return max(0.0, min(1.0, base))

    def _score_readability(self, candidate: VisualCandidate, blob: str) -> float:
        res_ok = self._score_resolution(candidate) >= 0.4
        clutter = blob and any(t in blob for t in self._CLUTTER_TERMS)
        if res_ok and not clutter:
            return 0.8
        if res_ok and clutter:
            return 0.4
        return 0.1

    def _normalize(self, dims: Dict[str, float]) -> float:
        weight_map = {
            "resolution": self.weights.resolution,
            "aspect_ratio": self.weights.aspect_ratio,
            "orientation": self.weights.orientation,
            "framing": self.weights.framing,
            "subject_prominence": self.weights.subject_prominence,
            "crop_safety": self.weights.crop_safety,
            "readability": self.weights.readability,
        }
        total_weight = sum(weight_map.values()) or 1.0
        weighted_sum = sum(dims[k] * weight_map[k] for k in dims)
        return max(0.0, min(1.0, weighted_sum / total_weight))

    def _build_reason(
        self, candidate: VisualCandidate, aspect: Optional[float], dims: Dict[str, float]
    ) -> str:
        if aspect is None and candidate.width is None:
            return "No resolution or aspect ratio metadata available — composition score reflects low confidence."

        orientation = "landscape" if (aspect or 0) >= 1.2 else "near-square" if (aspect or 0) >= 0.85 else "portrait"
        res_quality = "high" if dims["resolution"] >= 0.7 else "moderate" if dims["resolution"] >= 0.4 else "low"

        if dims["orientation"] < 0.3:
            return (
                f"{orientation.capitalize()} image with {res_quality} resolution may require "
                f"excessive cropping, reducing storytelling clarity."
            )
        if dims["resolution"] >= 0.7 and dims["orientation"] >= 0.9:
            return (
                f"{orientation.capitalize()} orientation, {res_quality} resolution and stable framing "
                f"provide strong composition for narration."
            )
        return (
            f"{orientation.capitalize()} orientation with {res_quality} resolution — "
            f"adequate but not ideal composition for narration."
        )

@dataclass(frozen=True)
class SymbolicWeights:
    """Immutable weight configuration for SymbolicAnalyzer dimensions."""
    symbolic_match: float = 0.32
    domain_symbolism: float = 0.28
    metaphor: float = 0.18
    theme_alignment: float = 0.14
    context: float = 0.08


class SymbolicAnalyzer(VisualAnalyzer):
    """
    Scores whether a VisualCandidate reinforces the scene through symbolic
    or metaphorical meaning rather than literal depiction — general symbolic
    concepts (hope, sacrifice, renewal, etc.) plus domain-specific symbolism
    keyed off context.domain. Deterministic, stateless, no I/O, no CV/VLM.
    """

    name: str = "symbolic"
    priority: int = 40

    # General symbolic concept -> associated metaphor keywords.
    _SYMBOL_LEXICON: Dict[str, List[str]] = {
        "hope": ["sunrise", "dawn", "light", "horizon", "new beginning", "rainbow"],
        "faith": ["prayer", "kneeling", "hands clasped", "candle", "altar"],
        "redemption": ["broken chains", "open door", "rising", "second chance"],
        "freedom": ["open sky", "flying birds", "open road", "unlocked", "released"],
        "suffering": ["storm", "thorns", "rain", "shadow", "struggle"],
        "healing": ["bandage", "sunlight through window", "green shoot", "gentle hands"],
        "wisdom": ["open book", "elder", "owl", "candle light", "library"],
        "sacrifice": ["empty chair", "outstretched hands", "cross", "giving"],
        "justice": ["scales", "gavel", "courthouse", "balance"],
        "peace": ["dove", "still water", "calm sea", "quiet field"],
        "perseverance": ["climbing", "uphill path", "marathon", "planting"],
        "growth": ["seedling", "sapling", "green shoot", "sunrise field"],
        "decay": ["withered", "ruins", "rust", "fallen leaves"],
        "victory": ["raised arms", "finish line", "summit", "flag"],
        "defeat": ["fallen", "empty field", "broken", "slumped"],
        "life": ["newborn", "green field", "blooming", "sunrise"],
        "death": ["grave", "wilted", "bare tree", "dusk"],
        "unity": ["holding hands", "circle of people", "bridge", "joined hands"],
        "isolation": ["alone", "empty room", "solitary figure", "distant"],
        "renewal": ["spring", "new leaves", "sunrise", "fresh start"],
        "courage": ["standing tall", "facing storm", "lion", "step forward"],
        "fear": ["dark hallway", "shadow", "storm clouds", "cornered"],
    }

    # Domain -> symbolic concepts most relevant to it (subset of general lexicon,
    # plus domain-specific extra terms merged in at lookup time).
    _DOMAIN_SYMBOLS: Dict[str, Dict[str, List[str]]] = {
        "medical": {
            "healing": ["recovery", "bandage change", "steady hands", "green shoot"],
            "growth": ["recovery chart improving", "steps of progress"],
            "hope": ["sunrise through hospital window"],
            "perseverance": ["physical therapy", "walking again"],
        },
        "theology": {
            "faith": ["cross", "prayer", "candle", "kneeling"],
            "hope": ["light breaking through clouds", "dawn"],
            "redemption": ["empty tomb", "open door", "forgiveness embrace"],
            "peace": ["dove", "still water"],
        },
        "history": {
            "freedom": ["broken chains", "raised flag", "open gates"],
            "victory": ["raised flag", "monument", "parade"],
            "defeat": ["ruins", "abandoned battlefield"],
            "unity": ["crowd gathering", "handshake"],
        },
        "agriculture": {
            "growth": ["seedling", "green field", "harvest ready"],
            "perseverance": ["plowing", "tending field"],
            "renewal": ["spring planting", "new crop"],
        },
        "technology": {
            "growth": ["network expanding", "circuit glowing"],
            "unity": ["connected devices", "network lines"],
        },
    }

    def __init__(self, weights: Optional[SymbolicWeights] = None) -> None:
        self.weights = weights or SymbolicWeights()

    async def analyze(
        self, candidate: VisualCandidate, context: VisualSelectionContext
    ) -> DimensionScore:
        blob = self._blob(candidate)
        scene_text = (context.scene_text or "").lower()

        scene_symbols = self._infer_symbols(scene_text, self._SYMBOL_LEXICON)
        candidate_symbols = self._infer_symbols(blob, self._SYMBOL_LEXICON)
        domain_map = self._DOMAIN_SYMBOLS.get((context.domain or "").lower(), {})
        candidate_domain_symbols = self._infer_symbols(blob, domain_map) if domain_map else {}

        dims: Dict[str, float] = {
            "symbolic_match": self._score_symbolic_match(scene_symbols, candidate_symbols),
            "domain_symbolism": self._score_domain_symbolism(
                scene_symbols, candidate_domain_symbols, domain_map
            ),
            "metaphor": self._score_metaphor(blob, candidate_symbols),
            "theme_alignment": self._score_theme_alignment(context, candidate_symbols),
            "context": self._score_context(context, candidate_symbols),
        }

        score = self._normalize(dims)
        reason = self._build_reason(scene_symbols, candidate_symbols, dims)

        return DimensionScore(
            dimension="symbolic",
            score=score,
            reason=reason,
            analyzer_name=self.name,
        )

    # -- helpers -----------------------------------------------------------
    # Each inference step is isolated so a future VLM-based symbolic reasoner
    # can replace _infer_symbols/_score_metaphor internals without changing
    # analyze() or the DimensionScore contract.

    def _blob(self, candidate: VisualCandidate) -> str:
        parts: List[str] = list(candidate.tags)
        for key in ("title", "description", "alt", "caption"):
            val = candidate.raw.get(key)
            if isinstance(val, str):
                parts.append(val)
        return " ".join(parts).lower()

    def _infer_symbols(self, text: str, lexicon: Dict[str, List[str]]) -> Dict[str, float]:
        """Returns {symbol: strength 0..1} from keyword hit density. Empty text -> {}."""
        if not text or not lexicon:
            return {}
        found: Dict[str, float] = {}
        for symbol, keywords in lexicon.items():
            hits = sum(1 for kw in keywords if kw in text)
            if hits:
                found[symbol] = min(1.0, hits / max(len(keywords), 1) * 2)
        return found

    def _score_symbolic_match(
        self, scene_symbols: Dict[str, float], candidate_symbols: Dict[str, float]
    ) -> float:
        if not scene_symbols or not candidate_symbols:
            return 0.0
        shared = set(scene_symbols) & set(candidate_symbols)
        if not shared:
            return 0.0
        return sum(min(scene_symbols[s], candidate_symbols[s]) for s in shared) / len(shared)

    def _score_domain_symbolism(
        self,
        scene_symbols: Dict[str, float],
        candidate_domain_symbols: Dict[str, float],
        domain_map: Dict[str, List[str]],
    ) -> float:
        if not domain_map or not candidate_domain_symbols:
            return 0.0
        relevant = set(domain_map) & set(scene_symbols) if scene_symbols else set(domain_map)
        shared = relevant & set(candidate_domain_symbols)
        if not shared:
            return 0.0
        return sum(candidate_domain_symbols[s] for s in shared) / len(shared)

    def _score_metaphor(self, blob: str, candidate_symbols: Dict[str, float]) -> float:
        """Rewards candidates carrying symbolic meaning without being a literal
        restatement of the scene subject (approximated: symbol hit present,
        but blob is short/non-literal rather than a dense literal description)."""
        if not candidate_symbols:
            return 0.0
        word_count = len(blob.split())
        if word_count == 0:
            return 0.0
        density = len(candidate_symbols) / max(word_count, 1)
        return max(0.0, min(1.0, 0.5 + density * 5))

    def _score_theme_alignment(
        self, context: VisualSelectionContext, candidate_symbols: Dict[str, float]
    ) -> float:
        if not candidate_symbols or not context.primary_concept:
            return 0.0
        concept = context.primary_concept.lower()
        return 1.0 if any(sym in concept or concept in sym for sym in candidate_symbols) else 0.2

    def _score_context(
        self, context: VisualSelectionContext, candidate_symbols: Dict[str, float]
    ) -> float:
        if not candidate_symbols:
            return 0.0
        neighbor_text = f"{context.previous_scene_summary} {context.next_scene_summary}".lower().strip()
        if not neighbor_text:
            return 0.0
        neighbor_symbols = self._infer_symbols(neighbor_text, self._SYMBOL_LEXICON)
        shared = set(neighbor_symbols) & set(candidate_symbols)
        return len(shared) / max(len(candidate_symbols), 1) if shared else 0.0

    def _normalize(self, dims: Dict[str, float]) -> float:
        weight_map = {
            "symbolic_match": self.weights.symbolic_match,
            "domain_symbolism": self.weights.domain_symbolism,
            "metaphor": self.weights.metaphor,
            "theme_alignment": self.weights.theme_alignment,
            "context": self.weights.context,
        }
        total_weight = sum(weight_map.values()) or 1.0
        weighted_sum = sum(dims[k] * weight_map[k] for k in dims)
        return max(0.0, min(1.0, weighted_sum / total_weight))

    def _build_reason(
        self,
        scene_symbols: Dict[str, float],
        candidate_symbols: Dict[str, float],
        dims: Dict[str, float],
    ) -> str:
        if not scene_symbols:
            return "No inferable symbolic theme in scene text — symbolic score reflects low confidence."
        top_scene = max(scene_symbols, key=scene_symbols.get)
        if not candidate_symbols:
            return f"Narration theme suggests {top_scene}, but candidate is literally correct with little symbolic value."
        top_candidate = max(candidate_symbols, key=candidate_symbols.get)
        if dims["symbolic_match"] > 0.5:
            return f"Candidate imagery reinforces the narration's theme of {top_scene} through {top_candidate} symbolism."
        if top_scene == top_candidate:
            return f"Candidate weakly echoes the {top_scene} theme through {top_candidate} imagery."
        return f"Candidate suggests {top_candidate} symbolism, only loosely related to the narration's {top_scene} theme."

@dataclass(frozen=True)
class TechnicalQualityWeights:
    """Immutable weight configuration for TechnicalQualityAnalyzer dimensions.
    Video-only dimensions (framerate, duration, codec) are simply excluded
    from normalization for image candidates rather than weighted to zero,
    so image scores aren't diluted by inapplicable dimensions."""
    resolution: float = 0.28
    aspect_ratio: float = 0.16
    orientation: float = 0.10
    metadata_completeness: float = 0.10
    framerate: float = 0.14      # video only
    duration: float = 0.12       # video only
    codec: float = 0.10          # video only


class TechnicalQualityAnalyzer(VisualAnalyzer):
    """
    Ranks candidates by technical quality — resolution, aspect ratio,
    orientation, and (for video) frame rate, duration, and codec — using
    only VisualCandidate metadata. Does not reject candidates; hard
    failures are VisualFilter's responsibility. Deterministic, stateless,
    no pixel inspection, no I/O.
    """

    name: str = "technical_quality"
    priority: int = 50

    _MIN_USABLE_DIM: int = 480
    _GOOD_DIM: int = 1080
    _TARGET_ASPECT: float = 16 / 9
    _ASPECT_TOLERANCE: float = 0.35

    _MIN_FPS: float = 15.0
    _GOOD_FPS: float = 30.0

    _MIN_DURATION: float = 2.0
    _GOOD_DURATION_LOW: float = 4.0
    _GOOD_DURATION_HIGH: float = 20.0
    _MAX_DURATION: float = 60.0

    _PREFERRED_CODECS = {"h264", "h.264", "avc1", "hevc", "h265", "h.265", "vp9"}

    def __init__(self, weights: Optional[TechnicalQualityWeights] = None) -> None:
        self.weights = weights or TechnicalQualityWeights()

    async def analyze(
        self, candidate: VisualCandidate, context: VisualSelectionContext
    ) -> DimensionScore:
        is_video = candidate.media_type == "video"
        aspect = self._resolve_aspect_ratio(candidate)

        dims: Dict[str, float] = {
            "resolution": self._score_resolution(candidate),
            "aspect_ratio": self._score_aspect_ratio(aspect),
            "orientation": self._score_orientation(aspect),
            "metadata_completeness": self._score_metadata(candidate),
        }
        if is_video:
            dims["framerate"] = self._score_framerate(candidate)
            dims["duration"] = self._score_duration(candidate)
            dims["codec"] = self._score_codec(candidate)

        score = self._normalize(dims, is_video)
        reason = self._build_reason(candidate, dims, is_video)

        return DimensionScore(
            dimension="technical_quality",
            score=score,
            reason=reason,
            analyzer_name=self.name,
        )

    # -- helpers -----------------------------------------------------------
    # Isolated per-dimension so future FFmpeg-probe or CV-based sharpness/
    # bitrate analysis can replace internals without changing analyze()
    # or the DimensionScore contract.

    def _resolve_aspect_ratio(self, candidate: VisualCandidate) -> Optional[float]:
        if candidate.aspect_ratio:
            return candidate.aspect_ratio
        if candidate.width and candidate.height:
            return candidate.width / candidate.height
        return None

    def _score_resolution(self, candidate: VisualCandidate) -> float:
        dim = min([d for d in (candidate.width, candidate.height) if d], default=None)
        if dim is None:
            return 0.0
        if dim < self._MIN_USABLE_DIM:
            return max(0.0, dim / self._MIN_USABLE_DIM * 0.4)
        if dim >= self._GOOD_DIM:
            return 1.0
        span = self._GOOD_DIM - self._MIN_USABLE_DIM
        return 0.4 + 0.6 * (dim - self._MIN_USABLE_DIM) / span

    def _score_aspect_ratio(self, aspect: Optional[float]) -> float:
        if aspect is None:
            return 0.0
        deviation = abs(aspect - self._TARGET_ASPECT) / self._TARGET_ASPECT
        return max(0.0, 1.0 - deviation / self._ASPECT_TOLERANCE)

    def _score_orientation(self, aspect: Optional[float]) -> float:
        if aspect is None:
            return 0.0
        if aspect >= 1.2:
            return 1.0
        if 0.85 <= aspect < 1.2:
            return 0.5
        return 0.1

    def _score_framerate(self, candidate: VisualCandidate) -> float:
        if not candidate.fps:
            return 0.0
        if candidate.fps < self._MIN_FPS:
            return max(0.0, candidate.fps / self._MIN_FPS * 0.4)
        if candidate.fps >= self._GOOD_FPS:
            return 1.0
        span = self._GOOD_FPS - self._MIN_FPS
        return 0.4 + 0.6 * (candidate.fps - self._MIN_FPS) / span

    def _score_duration(self, candidate: VisualCandidate) -> float:
        d = candidate.duration
        if not d:
            return 0.0
        if d < self._MIN_DURATION or d > self._MAX_DURATION:
            return 0.1
        if self._GOOD_DURATION_LOW <= d <= self._GOOD_DURATION_HIGH:
            return 1.0
        if d < self._GOOD_DURATION_LOW:
            span = self._GOOD_DURATION_LOW - self._MIN_DURATION
            return 0.1 + 0.9 * (d - self._MIN_DURATION) / span
        span = self._MAX_DURATION - self._GOOD_DURATION_HIGH
        return 1.0 - 0.9 * (d - self._GOOD_DURATION_HIGH) / span

    def _score_codec(self, candidate: VisualCandidate) -> float:
        codec = candidate.raw.get("codec") or candidate.raw.get("video_codec")
        if not codec or not isinstance(codec, str):
            return 0.0
        return 1.0 if codec.strip().lower() in self._PREFERRED_CODECS else 0.4

    def _score_metadata(self, candidate: VisualCandidate) -> float:
        fields = [
            candidate.width, candidate.height, candidate.file_size,
            candidate.resolution, candidate.license,
        ]
        if candidate.media_type == "video":
            fields += [candidate.duration, candidate.fps]
        present = sum(1 for f in fields if f not in (None, "", []))
        return present / len(fields)

    def _normalize(self, dims: Dict[str, float], is_video: bool) -> float:
        weight_map = {
            "resolution": self.weights.resolution,
            "aspect_ratio": self.weights.aspect_ratio,
            "orientation": self.weights.orientation,
            "metadata_completeness": self.weights.metadata_completeness,
        }
        if is_video:
            weight_map.update({
                "framerate": self.weights.framerate,
                "duration": self.weights.duration,
                "codec": self.weights.codec,
            })
        total_weight = sum(weight_map.values()) or 1.0
        weighted_sum = sum(dims[k] * weight_map[k] for k in dims)
        return max(0.0, min(1.0, weighted_sum / total_weight))

    def _build_reason(
        self, candidate: VisualCandidate, dims: Dict[str, float], is_video: bool
    ) -> str:
        if dims["metadata_completeness"] < 0.3:
            return "Limited metadata prevents full technical evaluation."

        orientation = "landscape" if dims["orientation"] >= 0.9 else "near-square" if dims["orientation"] >= 0.4 else "portrait"
        res_quality = "high-resolution" if dims["resolution"] >= 0.7 else "moderate-resolution" if dims["resolution"] >= 0.4 else "low-resolution"

        if not is_video:
            if dims["resolution"] >= 0.7 and dims["orientation"] >= 0.9:
                return f"{res_quality.capitalize()} {orientation} image with complete metadata. Excellent technical quality."
            return f"{res_quality.capitalize()} {orientation} image with acceptable technical quality."

        fps_note = ""
        if "framerate" in dims:
            if dims["framerate"] >= 0.7:
                fps_note = "Smooth frame rate."
            elif dims["framerate"] > 0.0:
                fps_note = "Low frame rate reduces visual smoothness."
            else:
                fps_note = "Frame rate unknown."

        duration_note = ""
        if "duration" in dims and dims["duration"] < 0.3:
            duration_note = "Duration may be unsuitable for the target segment."

        base = f"{res_quality.capitalize()} {orientation} video."
        parts = [p for p in (base, fps_note, duration_note) if p]
        return " ".join(parts)


@dataclass(frozen=True)
class DomainRules:
    """Immutable reward/penalty keyword rules for one domain. Reward terms
    signal expert-appropriate representation; penalty terms signal
    inaccuracy or inappropriateness a domain expert would flag — distinct
    from SemanticAnalyzer's topic-overlap concern."""
    reward_terms: tuple = ()
    penalty_terms: tuple = ()


@dataclass(frozen=True)
class DomainKnowledgeWeights:
    """Immutable weight configuration for DomainKnowledgeAnalyzer dimensions."""
    reward_alignment: float = 0.45
    penalty_avoidance: float = 0.35
    metadata_confidence: float = 0.20


class DomainKnowledgeAnalyzer(VisualAnalyzer):
    """
    Scores whether a VisualCandidate is domain-appropriate — would a domain
    expert consider this an authentic representation — as distinct from
    SemanticAnalyzer's topical relevance check. Rule-based per domain via
    keyword reward/penalty lexicons, keyed off context.domain. Unknown
    domains degrade gracefully to a neutral, low-confidence score.
    Deterministic, stateless, no I/O, no OCR/CV.
    """

    name: str = "domain_knowledge"
    priority: int = 60

    _DOMAIN_RULES: Dict[str, DomainRules] = {
        "medical": DomainRules(
            reward_terms=(
                "clinical", "hospital", "surgical", "diagnostic", "stethoscope",
                "medical equipment", "patient care", "nurse", "physician",
                "laboratory", "anatomically accurate", "evidence-based",
            ),
            penalty_terms=(
                "toy anatomy", "cartoon organ", "stock prop", "fake blood",
                "pseudoscience", "unrealistic equipment", "staged prop",
                "inaccurate procedure",
            ),
        ),
        "theology": DomainRules(
            reward_terms=(
                "biblical", "historically appropriate", "period-accurate robes",
                "reverent", "scripture", "church interior", "prayer",
                "symbolic consistency",
            ),
            penalty_terms=(
                "anachronistic", "mixed religious symbolism", "costume prop",
                "culturally inappropriate", "caricature",
            ),
        ),
        "history": DomainRules(
            reward_terms=(
                "period accurate", "authentic clothing", "historical architecture",
                "period artifact", "archival", "reenactment accurate",
            ),
            penalty_terms=(
                "anachronistic", "modern object in period scene", "costume prop",
                "replica inaccurate",
            ),
        ),
        "agriculture": DomainRules(
            reward_terms=(
                "realistic farming", "authentic equipment", "seasonal crop",
                "field work", "harvest", "farmland",
            ),
            penalty_terms=(
                "stock prop farm", "staged garden", "wrong season crop",
                "toy equipment",
            ),
        ),
        "technology": DomainRules(
            reward_terms=(
                "modern hardware", "realistic computing", "data center",
                "correct infrastructure", "authentic device",
            ),
            penalty_terms=(
                "outdated prop", "fake interface", "stock futuristic prop",
                "unrealistic hologram",
            ),
        ),
        "science": DomainRules(
            reward_terms=(
                "laboratory equipment", "accurate diagram", "peer reviewed",
                "authentic research setting", "correct instrumentation",
            ),
            penalty_terms=(
                "pseudoscience", "inaccurate diagram", "staged experiment prop",
            ),
        ),
        "education": DomainRules(
            reward_terms=(
                "classroom authentic", "real students", "genuine learning",
                "accurate materials",
            ),
            penalty_terms=(
                "staged classroom prop", "stock stagey pose",
            ),
        ),
        "business": DomainRules(
            reward_terms=(
                "authentic office", "real meeting", "genuine workplace",
                "professional environment",
            ),
            penalty_terms=(
                "staged handshake stock", "generic corporate prop",
            ),
        ),
    }

    def __init__(
        self,
        weights: Optional[DomainKnowledgeWeights] = None,
        extra_rules: Optional[Dict[str, DomainRules]] = None,
    ) -> None:
        self.weights = weights or DomainKnowledgeWeights()
        self.rules: Dict[str, DomainRules] = dict(self._DOMAIN_RULES)
        if extra_rules:
            self.rules.update(extra_rules)

    async def analyze(
        self, candidate: VisualCandidate, context: VisualSelectionContext
    ) -> DimensionScore:
        blob = self._blob(candidate)
        domain = (context.domain or "").lower().strip()
        rules = self.rules.get(domain)

        if rules is None:
            dims = self._score_unknown(blob)
        else:
            dims = {
                "reward_alignment": self._score_rewards(blob, rules),
                "penalty_avoidance": self._score_penalties(blob, rules),
                "metadata_confidence": self._score_metadata_confidence(candidate, blob),
            }

        score = self._normalize(dims)
        reason = self._build_reason(domain, rules, dims, blob)

        return DimensionScore(
            dimension="domain_knowledge",
            score=score,
            reason=reason,
            analyzer_name=self.name,
        )

    # -- helpers -----------------------------------------------------------
    # Domain-specific scoring is isolated per rule lookup rather than per
    # hardcoded branch, so future ontology/knowledge-graph/VLM domain
    # reasoners can extend `self.rules` or override _score_rewards/
    # _score_penalties without touching analyze() or the public contract.

    def _blob(self, candidate: VisualCandidate) -> str:
        parts: List[str] = list(candidate.tags)
        for key in ("title", "description", "alt", "caption"):
            val = candidate.raw.get(key)
            if isinstance(val, str):
                parts.append(val)
        return " ".join(parts).lower()

    def _score_rewards(self, blob: str, rules: DomainRules) -> float:
        if not blob or not rules.reward_terms:
            return 0.0
        hits = sum(1 for t in rules.reward_terms if t in blob)
        return min(1.0, hits / max(len(rules.reward_terms), 1) * 3)

    def _score_penalties(self, blob: str, rules: DomainRules) -> float:
        """Returns an *avoidance* score: 1.0 means no penalty terms present."""
        if not blob or not rules.penalty_terms:
            return 1.0 if blob else 0.5  # no signal either way -> mild confidence
        hits = sum(1 for t in rules.penalty_terms if t in blob)
        if hits == 0:
            return 1.0
        return max(0.0, 1.0 - hits / max(len(rules.penalty_terms), 1) * 2)

    def _score_metadata_confidence(self, candidate: VisualCandidate, blob: str) -> float:
        signal = 0.0
        if blob:
            signal += 0.5
        if candidate.tags:
            signal += 0.3
        if candidate.license:
            signal += 0.2
        return min(1.0, signal)

    def _score_medical(self, blob: str) -> Dict[str, float]:
        rules = self.rules.get("medical")
        return {
            "reward_alignment": self._score_rewards(blob, rules),
            "penalty_avoidance": self._score_penalties(blob, rules),
        }

    def _score_theology(self, blob: str) -> Dict[str, float]:
        rules = self.rules.get("theology")
        return {
            "reward_alignment": self._score_rewards(blob, rules),
            "penalty_avoidance": self._score_penalties(blob, rules),
        }

    def _score_history(self, blob: str) -> Dict[str, float]:
        rules = self.rules.get("history")
        return {
            "reward_alignment": self._score_rewards(blob, rules),
            "penalty_avoidance": self._score_penalties(blob, rules),
        }

    def _score_agriculture(self, blob: str) -> Dict[str, float]:
        rules = self.rules.get("agriculture")
        return {
            "reward_alignment": self._score_rewards(blob, rules),
            "penalty_avoidance": self._score_penalties(blob, rules),
        }

    def _score_technology(self, blob: str) -> Dict[str, float]:
        rules = self.rules.get("technology")
        return {
            "reward_alignment": self._score_rewards(blob, rules),
            "penalty_avoidance": self._score_penalties(blob, rules),
        }

    def _score_unknown(self, blob: str) -> Dict[str, float]:
        """No domain rules registered — neutral, low-confidence, no fabricated certainty."""
        return {
            "reward_alignment": 0.0,
            "penalty_avoidance": 0.5,
            "metadata_confidence": 0.2 if blob else 0.0,
        }

    def _normalize(self, dims: Dict[str, float]) -> float:
        weight_map = {
            "reward_alignment": self.weights.reward_alignment,
            "penalty_avoidance": self.weights.penalty_avoidance,
            "metadata_confidence": self.weights.metadata_confidence,
        }
        total_weight = sum(weight_map[k] for k in dims) or 1.0
        weighted_sum = sum(dims[k] * weight_map[k] for k in dims)
        return max(0.0, min(1.0, weighted_sum / total_weight))

    def _build_reason(
        self,
        domain: str,
        rules: Optional[DomainRules],
        dims: Dict[str, float],
        blob: str,
    ) -> str:
        if rules is None:
            return (
                f"No domain rules registered for {domain or 'unspecified domain'} — "
                f"score reflects neutral, low confidence rather than fabricated certainty."
            )
        if not blob:
            return f"No candidate metadata available to evaluate {domain} appropriateness."
        if dims["penalty_avoidance"] < 0.5:
            return f"Candidate metadata suggests elements a {domain} expert would flag as inaccurate or inappropriate."
        if dims["reward_alignment"] >= 0.6:
            return f"Candidate metadata reflects authentic, {domain}-appropriate representation."
        return f"Candidate is plausible for {domain} but metadata offers limited evidence of expert-level authenticity."


class ProviderTrustAnalyzer(VisualAnalyzer):
    """
    Gives Wikimedia Commons a strong-but-not-absolute scoring edge for
    medical/anatomy scenes. Wikimedia's medical imagery is overwhelmingly
    sourced from peer-reviewed illustrations, textbook diagrams, and
    institutional donations (vs. generic stock-footage libraries), so for
    this domain the provider itself is a meaningful trust signal — distinct
    from, and independent of, SemanticAnalyzer's topical-match check or
    DomainKnowledgeAnalyzer's keyword-based authenticity check.

    Deliberately registered as a BONUS dimension (see AggregatorWeights.
    bonus_dimensions), not blended into the core weighted average:
      - Added to CandidateScore.final *after* the semantic gate, so it
        cannot be diluted the way a core dimension would be.
      - Still additive rather than a hard override — a non-Wikimedia
        candidate whose core weighted/gated score is far enough ahead
        (i.e. it is genuinely more anatomically accurate, per
        SemanticAnalyzer + DomainKnowledgeAnalyzer + CompositionAnalyzer)
        can still out-total a boosted Wikimedia candidate. See
        AggregatorWeights.provider_trust for the bonus magnitude and the
        reasoning behind its size.

    Stateless, deterministic, no I/O. Only reacts to `candidate.provider`
    and `context.domain` — never inspects tags/title, so it never competes
    with or duplicates SemanticAnalyzer's or DomainKnowledgeAnalyzer's job.
    """

    name: str = "provider_trust"
    priority: int = 65  # runs alongside domain_knowledge; order doesn't matter, dimensions are independent

    # Proxy for "anatomy scene": VisualSelectionContext has no finer-grained
    # anatomy/sub-domain flag today, so context.domain is the only signal
    # available. Matches this pipeline's existing domain label ("medical",
    # per production logs) plus a couple of harmless synonyms in case the
    # domain classifier ever emits a more specific label.
    _ANATOMY_DOMAINS = frozenset({"medical", "anatomy", "anatomical"})
    _TRUSTED_PROVIDER = "wikimedia"

    async def analyze(
        self, candidate: VisualCandidate, context: VisualSelectionContext
    ) -> DimensionScore:
        domain = (context.domain or "").strip().lower()
        provider = (candidate.provider or "").strip().lower()

        if domain not in self._ANATOMY_DOMAINS:
            return DimensionScore(
                dimension=self.name,
                score=0.0,
                reason=f"domain={domain or 'unspecified'} is not an anatomy/medical domain — no provider bonus applies",
                analyzer_name=self.name,
            )

        if provider != self._TRUSTED_PROVIDER:
            return DimensionScore(
                dimension=self.name,
                score=0.0,
                reason=f"provider={provider or 'unknown'} — only Wikimedia receives the anatomy trust bonus",
                analyzer_name=self.name,
            )

        return DimensionScore(
            dimension=self.name,
            score=1.0,
            reason="Wikimedia Commons — trusted source for anatomically accurate medical imagery",
            analyzer_name=self.name,
        )


@dataclass(frozen=True)
class AggregatorWeights:
    """
    Immutable weight configuration mapping analyzer dimension name (the
    `DimensionScore.dimension` string each analyzer emits) to its
    contribution weight. Named fields cover the analyzers implemented so
    far; `overrides` lets any *future* analyzer contribute simply by
    supplying a weight there — no change to this class or to
    ScoreAggregator is required to support a new dimension name.

    `penalty_dimensions` / `bonus_dimensions` name dimensions (from any
    analyzer, present or future) whose DimensionScore.score should be
    folded into CandidateScore.penalties / .bonuses instead of the core
    weighted average — e.g. a future analyzer emitting dimension="reuse_penalty".
    """
    semantic: float = 0.30
    emotional: float = 0.15
    composition: float = 0.15
    symbolic: float = 0.15
    technical_quality: float = 0.10
    domain_knowledge: float = 0.15
    default_weight: float = 0.10          # applied to any unlisted core dimension
    overrides: Dict[str, float] = field(default_factory=dict)
    penalty_dimensions: tuple = ()

    # "provider_trust" (ProviderTrustAnalyzer) defaults into bonus_dimensions
    # so its score is added to CandidateScore.bonuses *after* the semantic
    # gate below, rather than diluted into the core weighted average like
    # composition/domain_knowledge/etc. See ProviderTrustAnalyzer's
    # docstring for why this dimension exists and why it must be additive
    # rather than folded into the core blend.
    bonus_dimensions: tuple = ("provider_trust",)

    # Strong-but-not-absolute: chosen to comfortably beat the ~0.01-0.10
    # score gaps observed between real candidates in production telemetry
    # (so Wikimedia "usually wins" for medical/anatomy scenes), while still
    # leaving headroom for a non-Wikimedia candidate whose core
    # weighted/gated score is genuinely, substantially higher — i.e. one
    # SemanticAnalyzer + DomainKnowledgeAnalyzer + CompositionAnalyzer
    # agree is more anatomically accurate — to out-total it. Not a hard
    # override: see ProviderTrustAnalyzer.
    provider_trust: float = 0.18

    # Phase 3 semantic gate: a candidate whose raw "semantic" DimensionScore
    # falls below this floor cannot be lifted above it by emotional,
    # composition, symbolic, or technical_quality scores. 0.0 disables the
    # gate and restores prior (pure weighted-average) behavior exactly.
    semantic_floor: float = 0.35

    def weight_for(self, dimension: str) -> float:
        if dimension in self.overrides:
            return self.overrides[dimension]
        return getattr(self, dimension, self.default_weight)


class ScoreAggregator:
    """
    Single authority that combines every DimensionScore produced for a
    candidate into one CandidateScore. Analyzers never see each other or
    aggregate anything themselves — this is the only place scores are
    combined. Adding a new analyzer requires only registering its
    dimension weight (via AggregatorWeights fields/overrides); this class
    never needs to change.
    """

    def __init__(self, weights: Optional[AggregatorWeights] = None) -> None:
        self.weights = weights or AggregatorWeights()

    def aggregate(
        self,
        assessment: VisualAssessment,
        trace: Optional[VisualTrace] = None,
    ) -> VisualAssessment:
        """
        Reads assessment.dimension_scores (untouched — never mutated or
        rerun), computes raw_score/weighted_score/penalties/bonuses, and
        returns a new VisualAssessment with `.score` populated. If `trace`
        is provided, an explanation breakdown is appended to trace.notes;
        the trace is purely diagnostic and has no effect on the result.
        """
        core, penalty_terms, bonus_terms = self._partition(assessment.dimension_scores)

        raw_score = self._raw_score(core)
        weighted_score = self._weighted_score(core)
        weighted_score = self._apply_semantic_gate(weighted_score, core)
        penalties = self._penalty_total(penalty_terms)
        bonuses = self._bonus_total(bonus_terms) * self._semantic_bonus_gate_ratio(core)
        provider_trust_bonus = sum(
            ds.score * self.weights.weight_for(ds.dimension)
            for ds in bonus_terms
            if ds.dimension == "provider_trust"
        ) * self._semantic_bonus_gate_ratio(core)

        score = CandidateScore(
            raw_score=raw_score,
            weighted_score=weighted_score,
            penalties=penalties,
            bonuses=bonuses,
            provider_trust_bonus=provider_trust_bonus,
        )

        if trace is not None:
            trace.notes.append(self._build_explanation(core, penalty_terms, bonus_terms, score))

        return VisualAssessment(
            candidate=assessment.candidate,
            dimension_scores=assessment.dimension_scores,
            score=score,
            disqualified=assessment.disqualified,
            disqualify_reason=assessment.disqualify_reason,
        )

    # -- helpers -----------------------------------------------------------

    def _partition(
        self, dimension_scores: List[DimensionScore]
    ) -> tuple:
        """Splits dimension scores into (core, penalty, bonus) buckets per config."""
        core, penalties, bonuses = [], [], []
        for ds in dimension_scores:
            if ds.dimension in self.weights.penalty_dimensions:
                penalties.append(ds)
            elif ds.dimension in self.weights.bonus_dimensions:
                bonuses.append(ds)
            else:
                core.append(ds)
        return core, penalties, bonuses

    def _raw_score(self, core: List[DimensionScore]) -> float:
        if not core:
            return 0.0
        return sum(ds.score for ds in core) / len(core)

    def _weighted_score(self, core: List[DimensionScore]) -> float:
        if not core:
            return 0.0
        total_weight = sum(self.weights.weight_for(ds.dimension) for ds in core) or 1.0
        weighted_sum = sum(ds.score * self.weights.weight_for(ds.dimension) for ds in core)
        return max(0.0, min(1.0, weighted_sum / total_weight))

    def _apply_semantic_gate(self, weighted_score: float, core: List[DimensionScore]) -> float:
        """Phase 3 semantic eligibility gate. If the candidate's semantic
        DimensionScore is below `semantic_floor`, the blended score cannot
        exceed the floor itself — i.e. no amount of emotional/composition/
        symbolic/technical_quality score can lift a below-floor candidate
        past the ceiling a borderline-semantic candidate would be allowed
        to reach. No dimension is reweighted or recomputed; this only caps
        the final number the same way a penalty would.

        BUGFIX (VIE semantic-gate collapse): this previously clamped to
        `semantic_ds.score` (the candidate's own raw semantic sub-score)
        instead of `floor`. Production telemetry showed real-world
        candidates from lexical/tag-based metadata essentially never
        clear `semantic_floor` (observed range ~0.01-0.31 against a 0.35
        floor across every scene sampled), so the gate was engaging on
        effectively 100% of candidates rather than as a rare safety net.
        Clamping to the raw semantic score in that regime discarded the
        entire weighted blend (composition/domain_knowledge/technical_
        quality) and made `final` exactly equal to a noisy, sub-0.35
        lexical-overlap number for every candidate — so ranking degenerated
        into ordering by small, often meaningless differences in raw
        semantic score alone. That is what let a candidate with the worst
        upstream ScoringEngine score in the pool (e.g. -0.7609, dead last)
        outrank the candidate ScoringEngine had ranked best (98.5876),
        purely because it happened to have a marginally higher lexical-
        overlap score. Clamping to the constant `floor` instead lets the
        properly weighted blend pass through unchanged whenever it
        naturally stays under the floor (the common case for this
        analyzer's score distribution), while still preventing non-semantic
        dimensions from pushing a candidate above the floor when its own
        semantic signal is weak — preserving the gate's stated intent
        without destroying the blend's differentiation."""
        floor = self.weights.semantic_floor
        if floor <= 0.0:
            return weighted_score  # gate disabled — identical to prior behavior
        semantic_ds = next((ds for ds in core if ds.dimension == "semantic"), None)
        if semantic_ds is None:
            return weighted_score  # no semantic signal available — nothing to gate on
        if semantic_ds.score < floor:
            return min(weighted_score, floor)
        return weighted_score

    def _semantic_bonus_gate_ratio(self, core: List[DimensionScore]) -> float:
        """Activate authority bonuses only above the semantic floor.

        The provider-trust bonus is bounded at its configured weight and
        rises linearly from zero at ``semantic_floor`` to the full bonus at
        semantic=1.0.  This keeps source authority subordinate to candidate
        relevance while preserving the existing bonus-dimension contract.
        """
        floor = self.weights.semantic_floor
        if floor <= 0.0:
            return 1.0  # gate disabled — identical to prior behavior
        semantic_ds = next((ds for ds in core if ds.dimension == "semantic"), None)
        if semantic_ds is None:
            return 0.0  # no semantic signal — no authority bonus
        if floor >= 1.0:
            return 0.0
        return max(0.0, min(1.0, (semantic_ds.score - floor) / (1.0 - floor)))

    def _penalty_total(self, penalty_terms: List[DimensionScore]) -> float:
        if not penalty_terms:
            return 0.0
        return sum(ds.score * self.weights.weight_for(ds.dimension) for ds in penalty_terms)

    def _bonus_total(self, bonus_terms: List[DimensionScore]) -> float:
        if not bonus_terms:
            return 0.0
        return sum(ds.score * self.weights.weight_for(ds.dimension) for ds in bonus_terms)

    def _build_explanation(
        self,
        core: List[DimensionScore],
        penalty_terms: List[DimensionScore],
        bonus_terms: List[DimensionScore],
        score: CandidateScore,
    ) -> str:
        lines = []
        for ds in core:
            w = self.weights.weight_for(ds.dimension)
            lines.append(f"{ds.dimension:<15} {ds.score:.2f} × {w:.2f}")
        for ds in penalty_terms:
            w = self.weights.weight_for(ds.dimension)
            lines.append(f"{ds.dimension:<15} -{ds.score * w:.2f} (penalty)")
        for ds in bonus_terms:
            w = self.weights.weight_for(ds.dimension)
            lines.append(f"{ds.dimension:<15} +{ds.score * w:.2f} (bonus)")
        lines.append(f"Penalty         -{score.penalties:.2f}")
        lines.append(f"Bonus           +{score.bonuses:.2f}")
        lines.append(f"Final           {score.final:.3f}")
        return "\n".join(lines)


@dataclass(frozen=True)
class FilterResult:
    """
    Immutable outcome of one VisualFilter check. Not part of the VisualFilter
    protocol itself (that stays check()/reason(), per the frozen interface) —
    this is DefaultVisualFilter's internal, deterministic computation, so
    check() and reason() both derive from the same single evaluation logic
    without duplicating validation rules across the two protocol methods.
    """
    accepted: bool
    rejection_reason: Optional[str] = None
    filter_name: str = "default_visual_filter"
    details: Optional[str] = None


@dataclass(frozen=True)
class VisualFilterRules:
    """
    Immutable, toggleable validation configuration for DefaultVisualFilter.
    Disabling a check (`check_*=False`) skips it entirely rather than
    always-passing it, so audits of what actually ran stay accurate.
    """
    check_identity: bool = True
    check_media_type: bool = True
    check_dimensions: bool = True
    check_duration: bool = True
    check_framerate: bool = True
    check_license: bool = True
    check_metadata: bool = True
    check_duplicates: bool = True

    supported_media_types: tuple = ("image", "video")
    min_dimension: int = 1
    max_dimension: int = 20000
    min_duration: float = 0.0            # videos only; 0 means "not required to be positive"
    max_duration: float = 3600.0
    min_fps: float = 1.0
    max_fps: float = 240.0
    min_aspect_ratio: float = 0.2
    max_aspect_ratio: float = 5.0
    banned_licenses: tuple = ()          # e.g. ("editorial_only",) — case-insensitive match
    required_raw_fields: tuple = ()      # e.g. ("provider_id",) — configurable, none required by default


class DefaultVisualFilter(VisualFilter):
    """
    Binary accept/reject gate over VisualCandidate metadata. Never scores,
    never reorders, never picks a winner — that's VisualAnalyzer/
    ScoreAggregator's job. Runs before analyzers in VisualIntelligenceEngine
    so ranking never wastes effort on structurally invalid candidates.
    Deterministic, metadata-only, no pixel inspection, no network calls.

    Duplicate detection needs to know about candidates already accepted
    within the current selection run, which the VisualFilter protocol
    (check(candidate, context) only) does not pass explicitly. This is
    tracked via a small per-instance set, scoped to one engine.select()
    call — call reset() between runs (or use a fresh instance per run) to
    avoid cross-run leakage. This is the only mutable state in the class;
    all validation itself remains pure and stateless.
    """

    name: str = "default_visual_filter"

    def __init__(self, rules: Optional[VisualFilterRules] = None) -> None:
        self.rules = rules or VisualFilterRules()
        self._seen_asset_ids: set = set()

    def reset(self) -> None:
        """Clears duplicate-tracking state. Call between independent selection runs."""
        self._seen_asset_ids = set()

    async def check(
        self, candidate: VisualCandidate, context: VisualSelectionContext
    ) -> bool:
        result = self._validate(candidate, context)
        if result.accepted and self.rules.check_duplicates:
            self._seen_asset_ids.add(candidate.asset_id)
        return result.accepted

    async def reason(
        self, candidate: VisualCandidate, context: VisualSelectionContext
    ) -> Optional[str]:
        return self._validate(candidate, context).rejection_reason

    # -- validation ----------------------------------------------------------

    def _validate(self, candidate: VisualCandidate, context: VisualSelectionContext) -> FilterResult:
        checks = (
            self._check_identity,
            self._check_media_type,
            self._check_dimensions,
            self._check_duration,
            self._check_framerate,
            self._check_license,
            self._check_metadata,
            self._check_duplicates,
        )
        for check_fn in checks:
            result = check_fn(candidate, context)
            if result is not None:
                return result
        return FilterResult(accepted=True, filter_name=self.name)

    # -- helpers ---------------------------------------------------------
    # Each returns None (pass) or a FilterResult (reject) — isolated so
    # future checks (OCR, watermark detection, NSFW/VLM moderation,
    # perceptual-hash dedup, medical image validation) can be added as new
    # methods appended to the `checks` tuple above without touching
    # check()/reason() or the public VisualFilter contract.

    def _check_identity(self, candidate: VisualCandidate, context: VisualSelectionContext) -> Optional[FilterResult]:
        if not self.rules.check_identity:
            return None
        if not candidate.url or not candidate.url.strip():
            return FilterResult(False, "missing_url", self.name, "candidate.url is empty")
        if not candidate.asset_id or not str(candidate.asset_id).strip():
            return FilterResult(False, "missing_metadata", self.name, "candidate.asset_id is empty")
        if not candidate.provider or not candidate.provider.strip():
            return FilterResult(False, "invalid_provider", self.name, "candidate.provider is empty")
        return None

    def _check_media_type(self, candidate: VisualCandidate, context: VisualSelectionContext) -> Optional[FilterResult]:
        if not self.rules.check_media_type:
            return None
        if candidate.media_type not in self.rules.supported_media_types:
            return FilterResult(
                False, "unsupported_media", self.name,
                f"media_type={candidate.media_type!r} not in {self.rules.supported_media_types}",
            )
        return None

    def _check_dimensions(self, candidate: VisualCandidate, context: VisualSelectionContext) -> Optional[FilterResult]:
        if not self.rules.check_dimensions:
            return None
        w, h = candidate.width, candidate.height
        if w is None and h is None:
            return None  # unknown, not invalid — absence handled by metadata check
        for dim, label in ((w, "width"), (h, "height")):
            if dim is not None and (dim <= 0 or dim < self.rules.min_dimension or dim > self.rules.max_dimension):
                return FilterResult(
                    False, "invalid_dimensions", self.name,
                    f"{label}={dim} outside [{self.rules.min_dimension}, {self.rules.max_dimension}]",
                )
        aspect = candidate.aspect_ratio or (w / h if w and h else None)
        if aspect is not None and not (self.rules.min_aspect_ratio <= aspect <= self.rules.max_aspect_ratio):
            return FilterResult(
                False, "invalid_dimensions", self.name,
                f"aspect_ratio={aspect:.2f} outside [{self.rules.min_aspect_ratio}, {self.rules.max_aspect_ratio}]",
            )
        return None

    def _check_duration(self, candidate: VisualCandidate, context: VisualSelectionContext) -> Optional[FilterResult]:
        if not self.rules.check_duration or candidate.media_type != "video":
            return None
        if candidate.duration is None:
            return None
        if candidate.duration < self.rules.min_duration or candidate.duration > self.rules.max_duration:
            return FilterResult(
                False, "invalid_duration", self.name,
                f"duration={candidate.duration} outside [{self.rules.min_duration}, {self.rules.max_duration}]",
            )
        return None

    def _check_framerate(self, candidate: VisualCandidate, context: VisualSelectionContext) -> Optional[FilterResult]:
        if not self.rules.check_framerate or candidate.media_type != "video":
            return None
        if candidate.fps is None:
            return None
        if candidate.fps < self.rules.min_fps or candidate.fps > self.rules.max_fps:
            return FilterResult(
                False, "invalid_fps", self.name,
                f"fps={candidate.fps} outside [{self.rules.min_fps}, {self.rules.max_fps}]",
            )
        return None

    def _check_license(self, candidate: VisualCandidate, context: VisualSelectionContext) -> Optional[FilterResult]:
        if not self.rules.check_license or not self.rules.banned_licenses:
            return None
        if candidate.license and candidate.license.strip().lower() in {
            l.lower() for l in self.rules.banned_licenses
        }:
            return FilterResult(
                False, "invalid_license", self.name, f"license={candidate.license!r} is banned",
            )
        return None

    def _check_metadata(self, candidate: VisualCandidate, context: VisualSelectionContext) -> Optional[FilterResult]:
        if not self.rules.check_metadata:
            return None
        if not isinstance(candidate.raw, dict):
            return FilterResult(False, "corrupt_metadata", self.name, "candidate.raw is not a dict")
        for field_name in self.rules.required_raw_fields:
            if field_name not in candidate.raw or candidate.raw.get(field_name) in (None, ""):
                return FilterResult(
                    False, "missing_metadata", self.name, f"required raw field {field_name!r} absent",
                )
        return None

    def _check_duplicates(self, candidate: VisualCandidate, context: VisualSelectionContext) -> Optional[FilterResult]:
        if not self.rules.check_duplicates:
            return None
        if candidate.asset_id in self._seen_asset_ids:
            return FilterResult(
                False, "duplicate_asset", self.name, f"asset_id={candidate.asset_id!r} already accepted this run",
            )
        return None



@dataclass(frozen=True)
class DiversityWeights:
    """Immutable penalty/bonus magnitudes for DefaultDiversityController.
    All values are positive magnitudes — penalties are subtracted, bonuses added."""
    repeated_asset_penalty: float = 0.50   # severe — same exact asset reused
    repeated_provider_penalty: float = 0.03
    repeated_tag_penalty: float = 0.02
    repeated_concept_penalty: float = 0.03
    repeated_orientation_penalty: float = 0.02
    repeated_aspect_ratio_penalty: float = 0.02
    repeated_palette_penalty: float = 0.02
    repeated_style_penalty: float = 0.02
    novelty_bonus: float = 0.04


@dataclass(frozen=True)
class DiversityRules:
    """Toggles for each diversity check, independent of weight magnitude."""
    check_asset: bool = True
    check_provider: bool = True
    check_tags: bool = True
    check_concept: bool = True
    check_orientation: bool = True
    check_aspect_ratio: bool = True
    check_palette: bool = True
    check_style: bool = True
    reward_novelty: bool = True
    lookback: int = 5   # how many recent entries from ContextMemory history to consider


class DefaultDiversityController(DiversityController):
    """
    Re-ranks already-aggregated VisualAssessments to reduce repetitive
    selections across scenes — repeated assets/providers/tags/concepts/
    orientation/aspect-ratio/palette/style — while leaving every analyzer's
    DimensionScore and the aggregator's raw/weighted score untouched.
    Adjustments land only in a new CandidateScore's penalties/bonuses.

    History comes exclusively from the injected ContextMemory (via
    `memory.recall(context)`); this class holds no state of its own beyond
    that single collaborator reference, so there's no hidden/global memory.
    If no ContextMemory is configured, diversity adjustment is a no-op
    (returns assessments with zero adjustment, not an error).
    """

    _DIVERSITY_BONUS_CAP = 0.04

    def __init__(
        self,
        memory: Optional[ContextMemory] = None,
        weights: Optional[DiversityWeights] = None,
        rules: Optional[DiversityRules] = None,
    ) -> None:
        self.memory = memory
        self.weights = weights or DiversityWeights()
        self.rules = rules or DiversityRules()

    async def adjust(
        self, assessments: List[VisualAssessment], context: VisualSelectionContext
    ) -> List[VisualAssessment]:
        history = await self._recall_history(context)
        adjusted = [
            self._apply_adjustments(a, history, context)
            for a in assessments
        ]
        adjusted.sort(key=lambda a: a.score.final, reverse=True)
        return adjusted

    # -- helpers -----------------------------------------------------------
    # Each _penalize_*/_reward_* helper inspects one repetition axis in
    # isolation and returns (penalty_or_bonus, trace_line) or None if the
    # check is disabled/inapplicable — so future axes (perceptual hash,
    # CLIP/embedding similarity, scene-graph comparison) can be added as
    # new helper methods appended to `_apply_adjustments` without touching
    # the public adjust() contract.

    async def _recall_history(self, context: VisualSelectionContext) -> Dict[str, Any]:
        if self.memory is None:
            return {}
        try:
            return await self.memory.recall(context) or {}
        except Exception:
            return {}   # diversity is best-effort; never breaks selection

    def _recent(self, history: Dict[str, Any], key: str) -> List[Any]:
        values = history.get(key) or []
        return list(values)[-self.rules.lookback:]

    def _recent_records(self, history: Dict[str, Any]) -> List[Any]:
        return list(history.get("recent_scenes") or [])[-self.rules.lookback:]

    @staticmethod
    def _normalized_tags(tags: Any) -> set:
        if not isinstance(tags, (list, tuple, set)):
            return set()
        return {
            str(tag).strip().lower()
            for tag in tags
            if str(tag).strip()
        }

    @staticmethod
    def _candidate_aspect_ratio(candidate: VisualCandidate) -> Optional[float]:
        ratio = candidate.aspect_ratio
        if ratio is None and candidate.width and candidate.height:
            ratio = candidate.width / candidate.height
        if ratio is None or not isinstance(ratio, (int, float)) or not math.isfinite(ratio) or ratio <= 0:
            return None
        return float(ratio)

    @staticmethod
    def _orientation_for_ratio(ratio: Optional[float]) -> Optional[str]:
        if ratio is None:
            return None
        return "landscape" if ratio >= 1.2 else "square" if ratio >= 0.85 else "portrait"

    def _penalize_asset(self, candidate: VisualCandidate, history: Dict[str, Any]) -> Optional[tuple]:
        if not self.rules.check_asset:
            return None
        recent = self._recent(history, "recent_asset_ids")
        if candidate.asset_id in recent:
            return (self.weights.repeated_asset_penalty, "Repeated asset\nPenalty: -%.2f" % self.weights.repeated_asset_penalty)
        return None

    def _penalize_provider(self, candidate: VisualCandidate, history: Dict[str, Any]) -> Optional[tuple]:
        if not self.rules.check_provider:
            return None
        recent = self._recent(history, "recent_providers")
        if candidate.provider in recent:
            return (self.weights.repeated_provider_penalty, "Repeated provider\nPenalty: -%.2f" % self.weights.repeated_provider_penalty)
        return None

    def _penalize_tags(self, candidate: VisualCandidate, history: Dict[str, Any]) -> Optional[tuple]:
        if not self.rules.check_tags or not candidate.tags:
            return None
        recent_tags = set(self._recent(history, "recent_tags"))
        if recent_tags and set(candidate.tags) & recent_tags:
            return (self.weights.repeated_tag_penalty, "Repeated tags\nPenalty: -%.2f" % self.weights.repeated_tag_penalty)
        return None

    def _penalize_concept(self, context: VisualSelectionContext, history: Dict[str, Any]) -> Optional[tuple]:
        if not self.rules.check_concept or not context.primary_concept:
            return None
        recent = self._recent(history, "recent_primary_concepts")
        if context.primary_concept in recent:
            return (self.weights.repeated_concept_penalty, "Repeated dominant concept\nPenalty: -%.2f" % self.weights.repeated_concept_penalty)
        return None

    def _penalize_orientation(self, candidate: VisualCandidate, history: Dict[str, Any]) -> Optional[tuple]:
        if not self.rules.check_orientation:
            return None
        orientation = self._orientation_for_ratio(self._candidate_aspect_ratio(candidate))
        if orientation is None:
            return None
        recent = self._recent(history, "recent_orientations")
        if orientation in recent:
            return (self.weights.repeated_orientation_penalty, "Repeated orientation\nPenalty: -%.2f" % self.weights.repeated_orientation_penalty)
        return None

    def _penalize_aspect_ratio(self, candidate: VisualCandidate, history: Dict[str, Any]) -> Optional[tuple]:
        if not self.rules.check_aspect_ratio or candidate.aspect_ratio is None:
            return None
        recent = self._recent(history, "recent_aspect_ratios")
        if any(abs(candidate.aspect_ratio - r) < 0.05 for r in recent if isinstance(r, (int, float))):
            return (self.weights.repeated_aspect_ratio_penalty, "Repeated aspect ratio\nPenalty: -%.2f" % self.weights.repeated_aspect_ratio_penalty)
        return None

    def _penalize_palette(self, candidate: VisualCandidate, history: Dict[str, Any]) -> Optional[tuple]:
        if not self.rules.check_palette:
            return None
        palette = candidate.raw.get("dominant_color") or candidate.raw.get("palette")
        if not palette:
            return None
        recent = self._recent(history, "recent_palettes")
        if palette in recent:
            return (self.weights.repeated_palette_penalty, "Repeated color palette\nPenalty: -%.2f" % self.weights.repeated_palette_penalty)
        return None

    def _penalize_style(self, candidate: VisualCandidate, history: Dict[str, Any]) -> Optional[tuple]:
        if not self.rules.check_style:
            return None
        style = candidate.raw.get("visual_style") or candidate.raw.get("style")
        if not style:
            return None
        recent = self._recent(history, "recent_styles")
        if style in recent:
            return (self.weights.repeated_style_penalty, "Repeated visual style\nPenalty: -%.2f" % self.weights.repeated_style_penalty)
        return None

    def _tag_novelty(
        self, candidate: VisualCandidate, history: Dict[str, Any]
    ) -> Optional[float]:
        candidate_tags = self._normalized_tags(candidate.tags)
        if len(candidate_tags) < 2:
            return None
        historical_sets = [
            self._normalized_tags(getattr(record, "tags", ()))
            for record in self._recent_records(history)
        ]
        historical_sets = [tags for tags in historical_sets if len(tags) >= 2]
        if not historical_sets:
            return None
        max_similarity = max(
            len(candidate_tags & previous) / len(candidate_tags | previous)
            for previous in historical_sets
        )
        confidence = min(1.0, len(candidate_tags) / 3.0)
        return max(0.0, min(1.0, (1.0 - max_similarity) * confidence))

    def _orientation_novelty(
        self, candidate: VisualCandidate, history: Dict[str, Any]
    ) -> Optional[float]:
        orientation = self._orientation_for_ratio(self._candidate_aspect_ratio(candidate))
        if orientation is None:
            return None
        historical = [
            getattr(record, "orientation", None)
            for record in self._recent_records(history)
        ]
        historical = [value for value in historical if value]
        if not historical:
            return None
        return 0.0 if orientation in historical else 1.0

    def _aspect_novelty(
        self, candidate: VisualCandidate, history: Dict[str, Any]
    ) -> Optional[float]:
        ratio = self._candidate_aspect_ratio(candidate)
        if ratio is None:
            return None
        historical = [
            getattr(record, "aspect_ratio", None)
            for record in self._recent_records(history)
        ]
        historical = [
            value for value in historical
            if isinstance(value, (int, float)) and math.isfinite(value) and value > 0
        ]
        if not historical:
            return None
        distances = [
            min(1.0, abs(math.log(ratio / previous)) / math.log(2.0))
            for previous in historical
        ]
        return max(0.0, min(1.0, min(distances)))

    def _metadata_novelty(
        self, candidate: VisualCandidate, history: Dict[str, Any]
    ) -> tuple:
        components = {
            "tag_novelty": self._tag_novelty(candidate, history),
            "orientation_novelty": self._orientation_novelty(candidate, history),
            "aspect_novelty": self._aspect_novelty(candidate, history),
        }
        weights = {
            "tag_novelty": 0.70,
            "orientation_novelty": 0.15,
            "aspect_novelty": 0.15,
        }
        available = [name for name, value in components.items() if value is not None]
        metadata_novelty = sum(
            weights[name] * components[name]
            for name in available
        )
        components["metadata_novelty"] = max(0.0, min(1.0, metadata_novelty))
        components["metadata_components_available"] = tuple(available)
        return components["metadata_novelty"], components

    def _semantic_readiness(self, assessment: VisualAssessment) -> float:
        semantic = next(
            (dimension.score for dimension in assessment.dimension_scores if dimension.dimension == "semantic"),
            None,
        )
        if semantic is None:
            return 0.0
        return max(0.0, min(1.0, (semantic - 0.35) / 0.65))

    def _reward_visual_novelty(
        self,
        assessment: VisualAssessment,
        history: Dict[str, Any],
        exact_repeat: bool,
    ) -> tuple:
        candidate = assessment.candidate
        semantic_readiness = self._semantic_readiness(assessment)
        metadata_novelty, components = self._metadata_novelty(candidate, history)
        components["semantic_readiness"] = semantic_readiness
        if (
            not self.rules.reward_novelty
            or exact_repeat
            or not history
            or not components["metadata_components_available"]
            or semantic_readiness <= 0.0
        ):
            return 0.0, components
        return (
            max(
                0.0,
                min(
                    self._DIVERSITY_BONUS_CAP,
                    self.weights.novelty_bonus * metadata_novelty * semantic_readiness,
                ),
            ),
            components,
        )

    def _apply_adjustments(
        self, assessment: VisualAssessment, history: Dict[str, Any], context: VisualSelectionContext
    ) -> VisualAssessment:
        candidate = assessment.candidate
        penalty_checks = [
            ("exact_repeat_penalty", self._penalize_asset(candidate, history)),
            ("provider_repeat_penalty", self._penalize_provider(candidate, history)),
            ("tag_repeat_penalty", self._penalize_tags(candidate, history)),
            ("concept_repeat_penalty", self._penalize_concept(context, history)),
            ("orientation_repeat_penalty", self._penalize_orientation(candidate, history)),
            ("aspect_repeat_penalty", self._penalize_aspect_ratio(candidate, history)),
            ("palette_repeat_penalty", self._penalize_palette(candidate, history)),
            ("style_repeat_penalty", self._penalize_style(candidate, history)),
        ]
        penalty_results = [(name, result) for name, result in penalty_checks if result is not None]
        total_penalty = sum(result[0] for _, result in penalty_results)

        exact_repeat = any(name == "exact_repeat_penalty" for name, _ in penalty_results)
        total_bonus, diversity_components = self._reward_visual_novelty(
            assessment, history, exact_repeat
        )
        penalty_diagnostics = {
            name: result[0] if result is not None else 0.0
            for name, result in penalty_checks
        }

        new_score = CandidateScore(
            raw_score=assessment.score.raw_score,
            weighted_score=assessment.score.weighted_score,
            penalties=assessment.score.penalties + total_penalty,
            bonuses=assessment.score.bonuses + total_bonus,
            provider_trust_bonus=assessment.score.provider_trust_bonus,
            diversity_bonus=total_bonus,
            diversity_penalties=total_penalty,
            diversity_components={
                **diversity_components,
                **penalty_diagnostics,
            },
        )

        lines = [result[1] for _, result in penalty_results]
        if total_bonus:
            lines.append("Metadata novelty\nBonus: +%.2f" % total_bonus)
        lines.append("Final diversity adjustment: %+.2f" % (total_bonus - total_penalty))

        return VisualAssessment(
            candidate=candidate,
            dimension_scores=assessment.dimension_scores,   # untouched
            score=new_score,
            disqualified=assessment.disqualified,
            disqualify_reason=assessment.disqualify_reason,
        )


@dataclass(frozen=True)
class ContextMemoryConfig:
    """Immutable configuration for DefaultContextMemory. `max_history` bounds
    how many scene records are retained (oldest evicted first); the
    `retain_*` flags let a caller cheaply disable storing fields it doesn't
    need, without changing the storage shape or public interface."""
    max_history: int = 20
    retain_tags: bool = True
    retain_providers: bool = True
    retain_dimensions: bool = True
    retain_concepts: bool = True


@dataclass(frozen=True)
class SceneMemoryRecord:
    """One immutable, lightweight snapshot of a scene's selection outcome.
    No raw asset payloads — only the fields diversity/continuity checks need."""
    order: int
    scene_id: int
    asset_id: Optional[str] = None
    provider: Optional[str] = None
    media_type: Optional[str] = None
    final_score: float = 0.0
    tags: tuple = ()
    primary_concept: Optional[str] = None
    orientation: Optional[str] = None
    aspect_ratio: Optional[float] = None
    selection_reason: str = ""
    winning_dimensions: tuple = ()


class DefaultContextMemory(ContextMemory):
    """
    Deterministic, in-memory, insertion-ordered store of scene selection
    history for the duration of one pipeline run. Purely passive — records
    what happened via `remember()`, and returns read-only recall data via
    `recall()`. Makes no decisions, scores nothing, filters nothing.

    Storage is a private `list` behind `_history`/`_by_scene`, chosen so a
    future backend (SQLite, Redis, vector store) can replace the internals
    of `recall`/`remember` without changing this class's public shape or
    the ContextMemory protocol it implements. No locking is implemented
    now; swapping `_history` for a thread-/async-safe structure later
    requires no interface change.
    """

    def __init__(self, config: Optional[ContextMemoryConfig] = None) -> None:
        self.config = config or ContextMemoryConfig()
        self._history: List[SceneMemoryRecord] = []
        self._by_scene: Dict[int, SceneMemoryRecord] = {}
        self._next_order: int = 0

    async def recall(self, context: VisualSelectionContext) -> Dict[str, Any]:
        """
        Returns a read-only snapshot dict keyed for direct consumption by
        DiversityController implementations (e.g. "recent_asset_ids",
        "recent_providers", ...), plus "previous_scene" for continuity
        analyzers. Never mutates internal state.
        """
        recent = list(self._history)  # already bounded to max_history by remember()
        return {
            "previous_scene": self._by_scene.get(context.scene_id - 1),
            "recent_scenes": tuple(recent),
            "recent_asset_ids": tuple(r.asset_id for r in recent if r.asset_id),
            "recent_providers": tuple(r.provider for r in recent if r.provider),
            "recent_tags": tuple(t for r in recent for t in r.tags),
            "recent_primary_concepts": tuple(r.primary_concept for r in recent if r.primary_concept),
            "recent_orientations": tuple(r.orientation for r in recent if r.orientation),
            "recent_aspect_ratios": tuple(r.aspect_ratio for r in recent if r.aspect_ratio is not None),
        }

    async def remember(self, selection: VisualSelection, context: VisualSelectionContext) -> None:
        """
        Appends one SceneMemoryRecord derived from `selection`/`context`.
        Never mutates `selection` or `context`; never mutates previously
        stored records. Oldest record is evicted once `max_history` is
        exceeded (insertion order preserved for the remainder).
        """
        record = self._build_record(selection, context)
        self._history.append(record)
        self._by_scene[record.scene_id] = record
        self._next_order += 1

        if len(self._history) > self.config.max_history:
            evicted = self._history.pop(0)
            if self._by_scene.get(evicted.scene_id) is evicted:
                del self._by_scene[evicted.scene_id]

    # -- helpers -----------------------------------------------------------

    def _build_record(
        self, selection: VisualSelection, context: VisualSelectionContext
    ) -> SceneMemoryRecord:
        candidate = selection.chosen
        aspect = None
        orientation = None
        if candidate is not None:
            aspect = candidate.aspect_ratio or (
                candidate.width / candidate.height
                if candidate.width and candidate.height else None
            )
            if aspect is not None:
                orientation = "landscape" if aspect >= 1.2 else "square" if aspect >= 0.85 else "portrait"

        return SceneMemoryRecord(
            order=self._next_order,
            scene_id=selection.scene_id,
            asset_id=candidate.asset_id if candidate else None,
            provider=candidate.provider if (candidate and self.config.retain_providers) else None,
            media_type=candidate.media_type if candidate else None,
            final_score=self._final_score(selection),
            tags=tuple(candidate.tags) if (candidate and self.config.retain_tags) else (),
            primary_concept=context.primary_concept if self.config.retain_concepts else None,
            orientation=orientation if self.config.retain_dimensions else None,
            aspect_ratio=aspect if self.config.retain_dimensions else None,
            selection_reason=selection.selection_reason,
            winning_dimensions=tuple(selection.winning_dimensions),
        )

    def _final_score(self, selection: VisualSelection) -> float:
        for assessment in selection.assessments:
            if assessment.candidate is selection.chosen:
                return assessment.score.final
        return 0.0
