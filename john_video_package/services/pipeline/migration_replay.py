"""
migration_replay.py
=====================
Replay Validation: runs the new Visual Intelligence Engine offline against a
static corpus of already-produced legacy decisions. Zero production traffic,
zero orchestrator interaction. Reports agreement rate and failure rate only
-- this does NOT reuse PipelineTrace (test-only) and does NOT touch any
completed module's implementation.

Usage:
    replayer = ReplayValidator(provider_fetchers=real_fetchers)
    report = await replayer.run(cases)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

try:
    from .visual_intelligence_pipeline import VisualIntelligencePipeline
except ImportError:
    from visual_intelligence_pipeline import VisualIntelligencePipeline

__all__ = ["ReplayCase", "ReplayOutcome", "MigrationTelemetry", "ReplayValidator"]


@dataclass
class ReplayCase:
    """One historical scene the legacy pipeline already produced a decision for."""
    scene_index: int
    narration: str
    topic: str = ""
    legacy_asset_id: str = ""
    legacy_provider: str = ""


@dataclass
class ReplayOutcome:
    case: ReplayCase
    new_winner_asset_id: Optional[str]
    new_winner_provider: Optional[str]
    new_status: str
    agrees_with_legacy: Optional[bool]   # None if legacy id unknown -- not a mismatch, just unverifiable


@dataclass
class MigrationTelemetry:
    """Production-safe replay telemetry. Distinct from PipelineTrace (test-only)."""
    outcomes: List[ReplayOutcome] = field(default_factory=list)

    def summary(self) -> Dict[str, Any]:
        total = len(self.outcomes)
        fallbacks = sum(1 for o in self.outcomes if o.new_status == "FALLBACK")
        comparable = [o for o in self.outcomes if o.agrees_with_legacy is not None]
        agreements = sum(1 for o in comparable if o.agrees_with_legacy)
        return {
            "total_cases": total,
            "fallback_count": fallbacks,
            "fallback_rate": round(fallbacks / total, 4) if total else 0.0,
            "comparable_cases": len(comparable),
            "agreement_count": agreements,
            "agreement_rate": round(agreements / len(comparable), 4) if comparable else None,
        }


class ReplayValidator:
    """Offline only. Never called by the production orchestrator."""

    def __init__(self, provider_fetchers: Dict[str, Callable], reasoning_engine=None):
        self.provider_fetchers = provider_fetchers
        self.reasoning_engine = reasoning_engine

    async def run(self, cases: List[ReplayCase]) -> MigrationTelemetry:
        telemetry = MigrationTelemetry()
        for case in cases:
            pipeline = VisualIntelligencePipeline(
                provider_fetchers=self.provider_fetchers,
                reasoning_engine=self.reasoning_engine,
            )
            try:
                result = await pipeline.process_scene(
                    narration=case.narration, scene_index=case.scene_index, topic=case.topic,
                )
                winner_id = result.winner.candidate.asset_id if result.winner else None
                winner_provider = result.winner.candidate.provider if result.winner else None
                agrees = (winner_id == case.legacy_asset_id) if case.legacy_asset_id else None
                telemetry.outcomes.append(ReplayOutcome(
                    case, winner_id, winner_provider, result.status, agrees,
                ))
            except Exception as exc:
                telemetry.outcomes.append(ReplayOutcome(case, None, None, f"ERROR:{exc}", None))
        return telemetry