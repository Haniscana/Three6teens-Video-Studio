"""
visual_intelligence_pipeline.py
==================================
Production composition root for the Visual Intelligence Engine. Wires the
9 completed modules together exactly as proven in the integration suite.

This is NOT new architecture — it is the single authoritative place that
composition lives, so Replay Validation, Shadow Mode, and eventual Cutover
all call the same code path instead of each re-implementing the wiring.

Not imported by intelligent_orchestrator.py yet. No production behavior
change until a later migration phase explicitly wires this in.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

try:
    from .scene_director import SceneDirector, VisualDirection
    from .query_synthesizer import QuerySynthesizer
    from .provider_router import ProviderRouter
    from .candidate_collector import CandidateCollector
    from .eligibility_gate import EligibilityGate
    from .educational_ranker import EducationalRanker, RankedCandidate
    from .scene_memory import SceneMemory, SceneMemoryEntry
    from .failure_recovery import FailureRecovery, RecoveryStatus
    from .reasoning_engine import ReasoningEngine
except ImportError:
    from scene_director import SceneDirector, VisualDirection
    from query_synthesizer import QuerySynthesizer
    from provider_router import ProviderRouter
    from candidate_collector import CandidateCollector
    from eligibility_gate import EligibilityGate
    from educational_ranker import EducationalRanker, RankedCandidate
    from scene_memory import SceneMemory, SceneMemoryEntry
    from failure_recovery import FailureRecovery, RecoveryStatus
    from reasoning_engine import ReasoningEngine

__all__ = ["PipelineResult", "VisualIntelligencePipeline"]


@dataclass
class PipelineResult:
    winner: Optional[RankedCandidate]
    status: str                      # "SUCCESS" | "FALLBACK"
    recovery_cycles: int
    diagnosed_failures: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


class VisualIntelligencePipeline:
    """Composition root only. No decision logic lives here."""

    def __init__(self, provider_fetchers: Dict[str, Callable], scene_memory: Optional[SceneMemory] = None,
                 reasoning_engine: Optional[ReasoningEngine] = None, max_recovery_cycles: int = 3):
        self.scene_director = SceneDirector(reasoning_engine=reasoning_engine)
        self.query_synthesizer = QuerySynthesizer()
        self.provider_router = ProviderRouter()
        self.candidate_collector = CandidateCollector(provider_fetchers)
        self.eligibility_gate = EligibilityGate()
        self.educational_ranker = EducationalRanker()
        self.failure_recovery = FailureRecovery()
        self.scene_memory = scene_memory or SceneMemory()
        self.max_recovery_cycles = max_recovery_cycles

    async def process_scene(
        self, narration: str, scene_index: int = 0,
        previous_scene_summary: str = "", next_scene_summary: str = "",
        project_context: str = "", topic: str = "", audience: str = "", tone: str = "",
    ) -> PipelineResult:
        direction = await self.scene_director.direct(
            narration=narration, previous_scene_summary=previous_scene_summary,
            next_scene_summary=next_scene_summary, project_context=project_context,
            topic=topic, audience=audience, tone=tone, cache_key=f"{topic}:{scene_index}",
        )
        plan = self.query_synthesizer.synthesize(direction)

        diagnosed, history, cycle = [], [], 0
        while True:
            requests = self.provider_router.route(plan)
            collection = await self.candidate_collector.collect(requests)
            eligible = self.eligibility_gate.filter(collection, direction, plan)
            ranked = self.educational_ranker.rank(eligible, direction, plan)
            decision = self.failure_recovery.recover(
                ranked, eligible, collection.errors, direction, plan,
                self.scene_memory.get_context(), history, attempt=cycle + 1,
            )
            diagnosed.append(decision.diagnosed_failure)

            if decision.status == RecoveryStatus.SUCCESS_ACCEPTED:
                winner = ranked.ranked[0]
                self.scene_memory.record_selection(SceneMemoryEntry(
                    scene_index=scene_index, asset_id=winner.candidate.asset_id,
                    provider=winner.candidate.provider, primary_concept=direction.primary_concept,
                    supporting_concepts=direction.supporting_concepts,
                    visual_modality=direction.visual_modality,
                ))
                return PipelineResult(winner, "SUCCESS", cycle, diagnosed,
                                       {"scene_index": scene_index})

            if decision.status == RecoveryStatus.RETRY and cycle < self.max_recovery_cycles:
                sig_meta = decision.execution_metadata.get("state_signature")
                if sig_meta:
                    from .failure_recovery import RecoveryStateSignature
                    history.append(RecoveryStateSignature(**sig_meta))
                plan = decision.updated_search_plan
                cycle += 1
                continue

            return PipelineResult(None, "FALLBACK", cycle, diagnosed, {"scene_index": scene_index})