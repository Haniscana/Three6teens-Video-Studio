"""
pipeline_trace.py
====================
Structured execution trace for testing/debugging only. No production module
imports or writes to this — populated exclusively by test/integration harnesses.
"""
from __future__ import annotations
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

__all__ = ["PipelineTraceEvent", "PipelineTrace"]


@dataclass
class PipelineTraceEvent:
    sequence: int
    module: str
    phase: str          # "start" | "complete" | "error" | "reused"
    status: str          # "OK" | "FAILED" | "SKIPPED"
    outcome: Dict[str, Any] = field(default_factory=dict)
    recovery_cycle: int = 0
    timestamp: Optional[float] = None


class PipelineTrace:
    """Append-only, reusable for telemetry/visualization later."""

    def __init__(self):
        self._events: List[PipelineTraceEvent] = []
        self._seq = 0

    def record(self, module: str, phase: str, status: str,
               outcome: Optional[Dict[str, Any]] = None, recovery_cycle: int = 0) -> PipelineTraceEvent:
        self._seq += 1
        evt = PipelineTraceEvent(self._seq, module, phase, status, outcome or {}, recovery_cycle, time.monotonic())
        self._events.append(evt)
        return evt

    @property
    def events(self) -> List[PipelineTraceEvent]:
        return list(self._events)

    def completed_module_sequence(self) -> List[str]:
        return [e.module for e in self._events if e.phase in ("complete", "reused")]

    def to_dict(self) -> List[Dict[str, Any]]:
        return [asdict(e) for e in self._events]