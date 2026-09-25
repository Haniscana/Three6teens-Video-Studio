"""
scene_memory.py
==================
Persistent contextual memory of previously selected visuals across a video's
timeline. Passive store only — no retrieval, no reasoning, no ranking.

Stores: asset identity, concepts taught, visual modality, camera angle,
subjects, and recurring style — the viewer's visual experience.
Never stores: narration, prompts, LLM responses, provider queries/responses,
search plans, or download state.

Read by (future): EducationalRanker, via get_context() — a read-only
snapshot. Written by: the orchestrator, once per scene, after final
selection — never by EducationalRanker itself.
"""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Set

__all__ = [
    "SceneMemoryEntry", "AssetMemoryRecord", "SceneMemoryContext", "SceneMemory",
]

_DEFAULT_MAX_HISTORY = 500      # full detailed history (debugging/serialization)
_DEFAULT_RECENCY_WINDOW = 10    # rapidly-changing attributes: camera, palette, style, modality


@dataclass
class SceneMemoryEntry:
    """One finalized visual decision for one scene. Immutable once recorded."""
    scene_index: int
    asset_id: str
    provider: str
    fingerprint: str = ""
    primary_concept: str = ""
    supporting_concepts: List[str] = field(default_factory=list)
    visual_modality: str = "live_footage"
    subjects: List[str] = field(default_factory=list)
    camera_angle: str = ""
    color_palette: str = ""          # e.g. "warm", "desaturated"; recency-windowed
    visual_style: List[str] = field(default_factory=list)


@dataclass
class AssetMemoryRecord:
    asset_id: str
    provider: str
    fingerprint: str
    first_used: int
    last_used: int
    use_count: int = 1


@dataclass
class SceneMemoryContext:
    """Read-only snapshot. Consumers must not mutate the contained collections."""
    used_asset_ids: Set[str]
    used_fingerprints: Set[str]
    concept_counts: Dict[str, int]               # cumulative — long-lived
    concept_progress: List[str]                   # cumulative — long-lived
    subject_counts: Dict[str, int]                # cumulative — long-lived
    recent_modality_counts: Dict[str, int]        # windowed — last N scenes only
    recent_camera_counts: Dict[str, int]          # windowed — last N scenes only
    recent_palette_counts: Dict[str, int]         # windowed — last N scenes only
    recent_style_counts: Dict[str, int]           # windowed — last N scenes only
    recency_window: int
    total_scenes_recorded: int


class SceneMemory:
    """Deterministic, passive, dependency-injectable. No LLMs, no I/O, no ranking."""

    def __init__(self, max_history: int = _DEFAULT_MAX_HISTORY,
                 recency_window: int = _DEFAULT_RECENCY_WINDOW):
        self.max_history = max_history
        self.recency_window = recency_window
        self._history: "deque[SceneMemoryEntry]" = deque(maxlen=max_history)

        # Cumulative — long-lived (unique assets/concepts, not scene count)
        self._asset_records: Dict[str, AssetMemoryRecord] = {}
        self._fingerprints: Set[str] = set()
        self._concept_counts: Dict[str, int] = {}
        self._concept_progress: List[str] = []
        self._subject_counts: Dict[str, int] = {}

        # Recency-windowed — rapidly-changing attributes
        self._recent_entries: "deque[SceneMemoryEntry]" = deque(maxlen=recency_window)
        self._recent_modality_counts: Dict[str, int] = {}
        self._recent_camera_counts: Dict[str, int] = {}
        self._recent_palette_counts: Dict[str, int] = {}
        self._recent_style_counts: Dict[str, int] = {}

    # ------------------------------------------------------------------
    # Writes — single deterministic entry point
    # ------------------------------------------------------------------

    def record_selection(self, entry: SceneMemoryEntry) -> None:
        self._history.append(entry)

        rec = self._asset_records.get(entry.asset_id)
        if rec:
            rec.last_used = entry.scene_index
            rec.use_count += 1
        else:
            self._asset_records[entry.asset_id] = AssetMemoryRecord(
                asset_id=entry.asset_id, provider=entry.provider, fingerprint=entry.fingerprint,
                first_used=entry.scene_index, last_used=entry.scene_index,
            )
        if entry.fingerprint:
            self._fingerprints.add(entry.fingerprint)

        for concept in ([entry.primary_concept] if entry.primary_concept else []) + list(entry.supporting_concepts):
            key = concept.strip().lower()
            if not key:
                continue
            if key not in self._concept_counts:
                self._concept_progress.append(key)
            self._concept_counts[key] = self._concept_counts.get(key, 0) + 1

        for subject in entry.subjects:
            key = subject.strip().lower()
            if key:
                self._subject_counts[key] = self._subject_counts.get(key, 0) + 1

        # Sliding window: evict oldest entry's contribution BEFORE the deque drops it,
        # so windowed counts stay in sync with what's still "in view".
        if len(self._recent_entries) == self._recent_entries.maxlen:
            self._evict_oldest_recent()
        self._recent_entries.append(entry)
        self._bump(self._recent_modality_counts, entry.visual_modality)
        self._bump(self._recent_camera_counts, entry.camera_angle)
        self._bump(self._recent_palette_counts, entry.color_palette)
        for style in entry.visual_style:
            self._bump(self._recent_style_counts, style.strip().lower())

    @staticmethod
    def _bump(counts: Dict[str, int], key: str) -> None:
        key = (key or "").strip().lower() if isinstance(key, str) else key
        if not key:
            return
        counts[key] = counts.get(key, 0) + 1

    def _evict_oldest_recent(self) -> None:
        oldest = self._recent_entries[0]
        self._decrement(self._recent_modality_counts, oldest.visual_modality)
        self._decrement(self._recent_camera_counts, oldest.camera_angle)
        self._decrement(self._recent_palette_counts, oldest.color_palette)
        for style in oldest.visual_style:
            self._decrement(self._recent_style_counts, style.strip().lower())

    @staticmethod
    def _decrement(counts: Dict[str, int], key: str) -> None:
        key = (key or "").strip().lower() if isinstance(key, str) else key
        if not key or key not in counts:
            return
        counts[key] -= 1
        if counts[key] <= 0:
            del counts[key]

    # ------------------------------------------------------------------
    # Reads — targeted queries (cheap, constant-time dict/set lookups)
    # ------------------------------------------------------------------

    def was_asset_used(self, asset_id: str) -> bool:
        return asset_id in self._asset_records

    def was_fingerprint_used(self, fingerprint: str) -> bool:
        return fingerprint in self._fingerprints

    def asset_use_count(self, asset_id: str) -> int:
        rec = self._asset_records.get(asset_id)
        return rec.use_count if rec else 0

    def concept_count(self, concept: str) -> int:
        return self._concept_counts.get(concept.strip().lower(), 0)

    def recent_modality_count(self, modality: str) -> int:
        return self._recent_modality_counts.get(modality, 0)

    def modality_count(self, modality: str) -> int:
        """Backward-compatible alias — modality tracking is recency-windowed."""
        return self.recent_modality_count(modality)

    def recent_camera_count(self, angle: str) -> int:
        return self._recent_camera_counts.get(angle.strip().lower(), 0)

    def recent_palette_count(self, palette: str) -> int:
        return self._recent_palette_counts.get(palette.strip().lower(), 0)

    def recent_style_count(self, style: str) -> int:
        return self._recent_style_counts.get(style.strip().lower(), 0)

    def get_context(self) -> SceneMemoryContext:
        return SceneMemoryContext(
            used_asset_ids=set(self._asset_records.keys()),
            used_fingerprints=set(self._fingerprints),
            concept_counts=dict(self._concept_counts),
            concept_progress=list(self._concept_progress),
            subject_counts=dict(self._subject_counts),
            recent_modality_counts=dict(self._recent_modality_counts),
            recent_camera_counts=dict(self._recent_camera_counts),
            recent_palette_counts=dict(self._recent_palette_counts),
            recent_style_counts=dict(self._recent_style_counts),
            recency_window=self.recency_window,
            total_scenes_recorded=len(self._history),
        )

    def stats(self) -> Dict[str, Any]:
        return {
            "total_scenes_recorded": len(self._history),
            "distinct_assets": len(self._asset_records),
            "distinct_concepts": len(self._concept_counts),
            "recency_window": self.recency_window,
            "recent_entries_held": len(self._recent_entries),
            "history_capacity": self.max_history,
            "history_utilization": round(len(self._history) / self.max_history, 4) if self.max_history else 0.0,
        }

    # ------------------------------------------------------------------
    # Serialization — debugging today, persistence-ready without redesign
    # ------------------------------------------------------------------

    def to_dict(self) -> Dict[str, Any]:
        return {
            "max_history": self.max_history,
            "recency_window": self.recency_window,
            "history": [asdict(e) for e in self._history],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SceneMemory":
        mem = cls(
            max_history=data.get("max_history", _DEFAULT_MAX_HISTORY),
            recency_window=data.get("recency_window", _DEFAULT_RECENCY_WINDOW),
        )
        for h in data.get("history", []):
            mem.record_selection(SceneMemoryEntry(**h))  # replay rebuilds all counts deterministically
        return mem