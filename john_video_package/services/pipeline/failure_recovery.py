"""
failure_recovery.py
======================
Deterministic orchestration: diagnoses a failed retrieval outcome and decides
the next recovery action. Owns workflow, policy selection, retry state, and
termination — never reasoning, never queries, never ranking.

Policies only apply pure, deterministic transforms to an existing SearchPlan
(drop a strategy, relax a constraint, promote fallback) — never invent new
search intent. Re-running ProviderRouter/CandidateCollector/EligibilityGate/
EducationalRanker on the updated SearchPlan is the caller's job, not this
module's.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol

try:
    from .educational_ranker import RankedCandidateCollection
    from .eligibility_gate import EligibleCandidateCollection
    from .scene_director import VisualDirection
    from .query_synthesizer import SearchPlan, SearchStrategy
    from .scene_memory import SceneMemoryContext
except ImportError:
    from educational_ranker import RankedCandidateCollection
    from eligibility_gate import EligibleCandidateCollection
    from scene_director import VisualDirection
    from query_synthesizer import SearchPlan, SearchStrategy
    from scene_memory import SceneMemoryContext

__all__ = [
    "FailureReason", "RecoveryStatus", "RecoveryStateSignature",
    "RecoveryContext", "RecoveryDecision", "FailureRecovery",
]

_MAX_ATTEMPTS = 4
_MIN_ACCEPTABLE_SCORE = 0.35


class FailureReason:
    NO_RESULTS = "NO_RESULTS"
    ALL_REJECTED = "ALL_REJECTED"
    LOW_EDUCATIONAL_SCORE = "LOW_EDUCATIONAL_SCORE"
    MODALITY_MISMATCH = "MODALITY_MISMATCH"
    PROVIDER_FAILURE = "PROVIDER_FAILURE"
    PROVIDER_TIMEOUT = "PROVIDER_TIMEOUT"
    DUPLICATE_DOMINANCE = "DUPLICATE_DOMINANCE"
    RETRY_EXHAUSTED = "RETRY_EXHAUSTED"
    UNKNOWN = "UNKNOWN"


class RecoveryStatus:
    RETRY = "RETRY"
    FALLBACK = "FALLBACK"
    SUCCESS_ACCEPTED = "SUCCESS_ACCEPTED"


@dataclass(frozen=True)
class RecoveryStateSignature:
    failure_reason: str
    search_plan_fingerprint: str
    policy_name: str = ""


@dataclass
class RecoveryContext:
    """Immutable bundle passed to policies. Never mutated."""
    ranked: RankedCandidateCollection
    eligible: EligibleCandidateCollection
    collection_errors: List[Dict[str, str]]
    visual_direction: VisualDirection
    search_plan: SearchPlan
    scene_memory: Optional[SceneMemoryContext]
    attempt: int
    history: List[RecoveryStateSignature]


@dataclass
class RecoveryDecision:
    status: str
    diagnosed_failure: str
    selected_policy: str = ""
    recovery_action: str = ""
    retry_required: bool = False
    updated_search_plan: Optional[SearchPlan] = None
    termination_reason: str = ""
    execution_metadata: Dict[str, Any] = field(default_factory=dict)


class RecoveryPolicy(Protocol):
    name: str
    priority: int
    def applicable(self, reason: str, ctx: RecoveryContext) -> bool: ...
    def execute(self, reason: str, ctx: RecoveryContext) -> SearchPlan: ...


def _plan_fingerprint(plan: SearchPlan) -> str:
    key = "|".join(
        f"{s.priority}:{s.strategy_type}:{','.join(s.phrases)}:{s.modality_hint}:{s.expected_asset_type}"
        for s in plan.strategies  # order preserved intentionally — reordering IS a state change
    )
    return hashlib.md5(key.encode()).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Diagnosis — pure function over already-computed outcomes
# ---------------------------------------------------------------------------

def diagnose(ctx: RecoveryContext) -> str:
    if ctx.collection_errors and not ctx.eligible.eligible and not ctx.ranked.ranked:
        errs = [e.get("error", "").lower() for e in ctx.collection_errors]
        if errs and all("timeout" in e for e in errs):
            return FailureReason.PROVIDER_TIMEOUT
        return FailureReason.PROVIDER_FAILURE

    if not ctx.eligible.eligible and not ctx.ranked.ranked:
        reasons = {r.rejection_reason for r in ctx.eligible.results if r.rejection_reason}
        if reasons == {"asset_type_mismatch"}:
            return FailureReason.MODALITY_MISMATCH
        if reasons:
            return FailureReason.ALL_REJECTED
        return FailureReason.NO_RESULTS

    if not ctx.ranked.ranked:
        return FailureReason.NO_RESULTS

    top = ctx.ranked.ranked[0]
    if top.final_score < _MIN_ACCEPTABLE_SCORE:
        return FailureReason.LOW_EDUCATIONAL_SCORE

    if ctx.scene_memory and len(ctx.ranked.ranked) >= 3:
        if ctx.scene_memory.recent_modality_counts.get(ctx.visual_direction.visual_modality, 0) >= 3:
            return FailureReason.DUPLICATE_DOMINANCE

    return FailureReason.UNKNOWN  # top score acceptable, no known failure — caller treats as success


# ---------------------------------------------------------------------------
# Policies — deterministic SearchPlan transforms only
# ---------------------------------------------------------------------------

class DropWeakestStrategyPolicy:
    name = "drop_weakest_strategy"
    priority = 1

    def applicable(self, reason, ctx):
        return reason in (FailureReason.ALL_REJECTED, FailureReason.LOW_EDUCATIONAL_SCORE) \
            and len(ctx.search_plan.strategies) > 1

    def execute(self, reason, ctx):
        strategies = sorted(ctx.search_plan.strategies, key=lambda s: s.priority)[:-1]
        return SearchPlan(strategies=strategies, preferred_modalities=ctx.search_plan.preferred_modalities,
                           negative_terms=ctx.search_plan.negative_terms,
                           priority=strategies[0].priority if strategies else 5,
                           confidence=ctx.search_plan.confidence,
                           expected_asset_types=ctx.search_plan.expected_asset_types,
                           metadata=dict(ctx.search_plan.metadata))


class RelaxModalityConstraintPolicy:
    name = "relax_modality_constraint"
    priority = 2

    def applicable(self, reason, ctx):
        return reason == FailureReason.MODALITY_MISMATCH

    def execute(self, reason, ctx):
        strategies = [SearchStrategy(s.strategy_type, s.phrases, s.modality_hint, "any",
                                      s.negative_terms, s.priority, s.confidence)
                      for s in ctx.search_plan.strategies]
        return SearchPlan(strategies=strategies, preferred_modalities=ctx.search_plan.preferred_modalities,
                           negative_terms=ctx.search_plan.negative_terms, priority=ctx.search_plan.priority,
                           confidence=ctx.search_plan.confidence, expected_asset_types=["any"],
                           metadata=dict(ctx.search_plan.metadata))


class PromoteFallbackSemanticPolicy:
    name = "promote_fallback_semantic"
    priority = 3

    def applicable(self, reason, ctx):
        return reason in (FailureReason.NO_RESULTS, FailureReason.DUPLICATE_DOMINANCE) \
            and any(s.strategy_type == "fallback_semantic" for s in ctx.search_plan.strategies)

    def execute(self, reason, ctx):
        fallback = [s for s in ctx.search_plan.strategies if s.strategy_type == "fallback_semantic"]
        others = [s for s in ctx.search_plan.strategies if s.strategy_type != "fallback_semantic"]
        # Priorities derived only from strategy_type/position, never from the
        # strategy's current priority — re-applying this policy is now a true no-op.
        strategies = (
            [SearchStrategy(s.strategy_type, s.phrases, s.modality_hint, s.expected_asset_type,
                             s.negative_terms, 0, s.confidence) for s in fallback]
            + [SearchStrategy(s.strategy_type, s.phrases, s.modality_hint, s.expected_asset_type,
                               s.negative_terms, 100 + i, s.confidence) for i, s in enumerate(others)]
        )
        return SearchPlan(strategies=strategies, preferred_modalities=ctx.search_plan.preferred_modalities,
                           negative_terms=ctx.search_plan.negative_terms, priority=0,
                           confidence=ctx.search_plan.confidence,
                           expected_asset_types=ctx.search_plan.expected_asset_types,
                           metadata=dict(ctx.search_plan.metadata))

_DEFAULT_POLICIES: List[RecoveryPolicy] = [
    DropWeakestStrategyPolicy(), RelaxModalityConstraintPolicy(), PromoteFallbackSemanticPolicy(),
]


class FailureRecovery:
    """Deterministic state machine: Diagnose -> Select Policy -> Execute -> Terminate/Continue."""

    def __init__(self, policies: Optional[List[RecoveryPolicy]] = None, max_attempts: int = _MAX_ATTEMPTS):
        self.policies = sorted(policies if policies is not None else list(_DEFAULT_POLICIES),
                                key=lambda p: p.priority)
        self.max_attempts = max_attempts

    def recover(
        self,
        ranked: RankedCandidateCollection,
        eligible: EligibleCandidateCollection,
        collection_errors: List[Dict[str, str]],
        visual_direction: VisualDirection,
        search_plan: SearchPlan,
        scene_memory: Optional[SceneMemoryContext] = None,
        history: Optional[List[RecoveryStateSignature]] = None,
        attempt: int = 1,
    ) -> RecoveryDecision:
        history = list(history or [])
        ctx = RecoveryContext(ranked, eligible, collection_errors, visual_direction,
                               search_plan, scene_memory, attempt, history)
        reason = diagnose(ctx)

        if reason == FailureReason.UNKNOWN:
            return RecoveryDecision(RecoveryStatus.SUCCESS_ACCEPTED, reason,
                                     execution_metadata={"attempt": attempt})

        if attempt > self.max_attempts:
            return self._terminate(reason, "max_attempts_exceeded", attempt)

        plan_fp = _plan_fingerprint(search_plan)
        for policy in self.policies:
            sig = RecoveryStateSignature(reason, plan_fp, policy.name)
            if sig in history or not policy.applicable(reason, ctx):
                continue

            updated_plan = policy.execute(reason, ctx)
            if _plan_fingerprint(updated_plan) == plan_fp:
                continue  # no actual change produced — not a valid recovery step

            return RecoveryDecision(
                status=RecoveryStatus.RETRY, diagnosed_failure=reason,
                selected_policy=policy.name, recovery_action=f"applied_{policy.name}",
                retry_required=True, updated_search_plan=updated_plan,
                execution_metadata={"attempt": attempt, "state_signature": sig.__dict__},
            )

        return self._terminate(reason, "policies_exhausted", attempt)

    def _terminate(self, reason: str, why: str, attempt: int) -> RecoveryDecision:
        return RecoveryDecision(RecoveryStatus.FALLBACK, reason, recovery_action="accept_fallback",
                                 retry_required=False, termination_reason=why,
                                 execution_metadata={"attempt": attempt})