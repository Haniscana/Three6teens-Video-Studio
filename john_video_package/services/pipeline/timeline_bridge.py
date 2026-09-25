"""
timeline_bridge.py
==================
Production-grade strict interface between asset_system.py and timeline_engine.py.

This module is the MOST CRITICAL layer in the video composition system.
It enforces a deterministic, validated pipeline between the messy real-world
asset layer and the pure timeline engine — guaranteeing no silent failures,
no missing clips, and no duration violations.

Author : Senior Systems Engineer
Version: 1.0.0
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from .asset_system import AssetManager
from .timeline_engine import TimelineEngine
from .visual_intent_engine import VisualIntentEngine

# ---------------------------------------------------------------------------
# Third-party / project imports (assumed to exist in the runtime environment)
# ---------------------------------------------------------------------------
try:
    from moviepy.editor import (
        ColorClip,
        CompositeVideoClip,
        VideoFileClip,
        concatenate_videoclips,
    )
    import moviepy.video.fx.all as vfx
except ModuleNotFoundError:
    from moviepy import (
        ColorClip,
        CompositeVideoClip,
        VideoFileClip,
        concatenate_videoclips,
    )
    import moviepy.video.fx as vfx

# Project-local imports — these are the only two modules we are allowed to call.
from .asset_system import AssetManager, QueryBuilder
from .timeline_engine import assemble_video, build_timeline, validate_timeline

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

TARGET_FPS: int = 30
TARGET_RESOLUTION: Tuple[int, int] = (1920, 1080)  # (width, height)
TARGET_CODEC: str = "libx264"
MIN_CLIP_DURATION: float = 0.1          # seconds — absolute floor
DURATION_TOLERANCE: float = 0.02        # seconds — acceptable rounding error
MAX_FETCH_RETRIES: int = 3
FALLBACK_COLOR: Tuple[int, int, int] = (10, 10, 10)  # near-black safe fallback

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

log = logging.getLogger("timeline_bridge")
log.setLevel(logging.DEBUG)

if not log.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
    )
    log.addHandler(_handler)


# ---------------------------------------------------------------------------
# Domain types
# ---------------------------------------------------------------------------

class FallbackReason(Enum):
    """Reason a fallback asset was used instead of the primary candidate."""
    FETCH_FAILED       = auto()
    QUERY_REJECTED     = auto()
    ASSET_TOO_SHORT    = auto()
    ASSET_CORRUPT      = auto()
    CLIP_BUILD_FAILED  = auto()
    VALIDATION_REPAIR  = auto()


@dataclass
class AssetRecord:
    """Audit record for a single asset selection decision."""
    scene_index: int
    query: str
    source: str
    asset_path: Optional[str]
    fallback_used: bool
    fallback_reason: Optional[FallbackReason]
    clip_duration: float
    required_duration: float
    duration_fixed: bool
    timestamp: float = field(default_factory=time.time)


@dataclass
class BridgeError(Exception):
    """Structured error raised when the bridge cannot recover automatically."""
    stage: str
    scene_index: Optional[int]
    detail: str
    inner: Optional[Exception] = None

    def __str__(self) -> str:
        loc = f"scene[{self.scene_index}]" if self.scene_index is not None else "pipeline"
        return f"BridgeError @ {self.stage}/{loc}: {self.detail}"


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _normalize_clip(clip: VideoFileClip) -> VideoFileClip:
    """
    Normalise a MoviePy clip to the canonical fps, resolution, and codec hint.

    Resolution is enforced via resize + padding so aspect ratio is preserved.
    The codec hint is stored as clip metadata; actual encoding happens in
    assemble_video().
    """
    tw, th = TARGET_RESOLUTION

    # ── FPS ────────────────────────────────────────────────────────────────
    if clip.fps != TARGET_FPS:
        log.debug("Normalising fps: %.2f → %d", clip.fps, TARGET_FPS)
        clip = clip.set_fps(TARGET_FPS)

    # ── Resolution ─────────────────────────────────────────────────────────
    cw, ch = clip.size
    if (cw, ch) != (tw, th):
        log.debug("Normalising resolution: %dx%d → %dx%d", cw, ch, tw, th)
        scale = min(tw / cw, th / ch)
        new_w = int(cw * scale)
        new_h = int(ch * scale)
        clip = clip.resize((new_w, new_h))

        # Letterbox / pillarbox padding to exact target resolution
        if (new_w, new_h) != (tw, th):
            pad = ColorClip(size=(tw, th), color=FALLBACK_COLOR, duration=clip.duration)
            x_off = (tw - new_w) // 2
            y_off = (th - new_h) // 2
            clip = CompositeVideoClip(
                [pad, clip.set_position((x_off, y_off))],
                size=(tw, th),
            ).set_fps(TARGET_FPS)

    # ── Codec hint (metadata only) ──────────────────────────────────────────
    clip._target_codec = TARGET_CODEC  # type: ignore[attr-defined]

    return clip


def fix_clip_duration(
    clip: VideoFileClip,
    required_duration: float,
    scene_index: int,
) -> Tuple[VideoFileClip, bool]:
    """
    Enforce that *clip* is AT LEAST *required_duration* seconds long.

    Strategy:
    1. If the clip is within tolerance → accept as-is.
    2. If the clip is longer           → subclip to exact duration.
    3. If the clip is shorter          → loop until long enough, then subclip.

    Returns (adjusted_clip, was_fixed: bool).
    This function MUST be called on every clip before handing it to the engine.
    """
    if required_duration < MIN_CLIP_DURATION:
        required_duration = MIN_CLIP_DURATION
        log.warning(
            "scene[%d] required_duration below floor; clamped to %.3fs",
            scene_index, MIN_CLIP_DURATION,
        )

    actual = clip.duration or 0.0
    delta = actual - required_duration

    # ── Within tolerance — no fix needed ───────────────────────────────────
    if abs(delta) <= DURATION_TOLERANCE:
        log.debug(
            "scene[%d] duration OK: actual=%.3fs required=%.3fs",
            scene_index, actual, required_duration,
        )
        return clip, False

    # ── Clip is too long — trim ─────────────────────────────────────────────
    if delta > DURATION_TOLERANCE:
        log.info(
            "scene[%d] trimming clip %.3fs → %.3fs",
            scene_index, actual, required_duration,
        )
        fixed = clip.subclip(0, required_duration)
        return fixed, True

    # ── Clip is too short — loop ────────────────────────────────────────────
    log.warning(
        "scene[%d] clip too short (%.3fs < %.3fs); looping to fill",
        scene_index, actual, required_duration,
    )
    loops_needed = int(required_duration / actual) + 2
    looped = concatenate_videoclips([clip] * loops_needed)
    fixed = looped.subclip(0, required_duration)
    log.info(
        "scene[%d] duration fixed via loop: %.3fs → %.3fs",
        scene_index, actual, required_duration,
    )
    return fixed, True


def _make_safe_fallback_clip(duration: float, scene_index: int) -> VideoFileClip:
    """
    Create a solid-colour placeholder clip as the last-resort fallback.

    This guarantees the pipeline never has a *None* or missing clip.
    """
    log.warning(
        "scene[%d] using SAFE FALLBACK clip (colour=%s, duration=%.3fs)",
        scene_index, FALLBACK_COLOR, duration,
    )
    clip = ColorClip(
        size=TARGET_RESOLUTION,
        color=FALLBACK_COLOR,
        duration=max(duration, MIN_CLIP_DURATION),
    ).set_fps(TARGET_FPS)
    # ColorClip has no audio track; that is acceptable — audio comes from audio_path.
    return clip  # type: ignore[return-value]


def _attempt_repair(
    timeline: Dict[str, Any],
    clips: List[VideoFileClip],
    scenes: List[Any],
) -> Tuple[Dict[str, Any], List[VideoFileClip]]:
    """
    Attempt automatic repair of a failed validate_timeline() result.

    Repair strategies (applied in order):
    1. Replace any None clip with a safe fallback.
    2. Re-run fix_clip_duration() on every clip to re-align durations.

    Returns the (possibly repaired) timeline and clips.
    Raises BridgeError if repair is structurally impossible.
    """
    log.warning("Attempting automatic timeline repair…")

    repaired_clips: List[VideoFileClip] = []
    for i, (clip, scene) in enumerate(zip(clips, scenes)):
        required = _extract_scene_duration(scene)

        if clip is None:
            log.error(
                "scene[%d] clip is None during repair — injecting safe fallback", i
            )
            clip = _make_safe_fallback_clip(required, i)

        fixed_clip, was_fixed = fix_clip_duration(clip, required, i)
        if was_fixed:
            log.info("scene[%d] duration re-fixed during repair pass", i)
        repaired_clips.append(fixed_clip)

    # Rebuild timeline metadata with repaired clips
    try:
        repaired_timeline = build_timeline(
            scenes=scenes,
            clips=repaired_clips,
        )
    except Exception as exc:
        raise BridgeError(
            stage="repair/build_timeline",
            scene_index=None,
            detail="Cannot rebuild timeline after repair",
            inner=exc,
        ) from exc

    log.info("Timeline repair complete.")
    return repaired_timeline, repaired_clips


def _extract_scene_duration(scene: Any) -> float:
    """
    Extract the required duration from a scene descriptor.

    Supports dict, object-with-attribute, and plain numeric conventions.
    """
    if isinstance(scene, dict):
        return float(scene.get("duration", scene.get("duration_seconds", 5.0)))
    if hasattr(scene, "duration"):
        return float(scene.duration)
    if hasattr(scene, "duration_seconds"):
        return float(scene.duration_seconds)
    # Last resort: assume 5-second scene
    log.warning("Cannot determine scene duration from %r; defaulting to 5.0s", scene)
    return 5.0


def _scene_label(scene: Any, index: int) -> str:
    """Return a human-readable label for logging."""
    if isinstance(scene, dict):
        return scene.get("title", scene.get("label", f"scene_{index}"))
    return getattr(scene, "title", getattr(scene, "label", f"scene_{index}"))


# ---------------------------------------------------------------------------
# Asset fetching with retry / fallback logic
# ---------------------------------------------------------------------------

async def _fetch_asset_with_fallback(
    asset_manager: AssetManager,
    query_builder: QueryBuilder,
    scene: Any,
    scene_index: int,
    topic: str,
) -> Tuple[Optional[str], AssetRecord]:
    """
    Fetch the best available asset for *scene*, trying up to three strategies:

    1. Primary query  → AssetManager.fetch()
    2. Refined query  → AssetManager.fetch() with QueryBuilder.refine()
    3. Alternate source → AssetManager.fetch(source="alternate")

    If all strategies fail, returns (None, record) with fallback_used=True.
    The caller MUST then generate a safe fallback clip.
    """
    required_duration = _extract_scene_duration(scene)
    label = _scene_label(scene, scene_index)

    # Build primary query
    primary_query = query_builder.build(
        scene=scene,
        topic=topic,
        index=scene_index,
    )
    log.info("scene[%d] '%s' primary query: %r", scene_index, label, primary_query)

    strategies: List[Tuple[str, str, Optional[str]]] = [
        ("primary",   primary_query,                        None),
        ("refined",   query_builder.refine(primary_query),  None),
        ("alternate", primary_query,                        "alternate"),
    ]

    for attempt, (strategy_name, query, source_override) in enumerate(strategies, 1):
        try:
            log.debug(
                "scene[%d] attempt %d/%d [%s] query=%r source=%r",
                scene_index, attempt, MAX_FETCH_RETRIES,
                strategy_name, query, source_override,
            )
            fetch_kwargs: Dict[str, Any] = {"query": query}
            if source_override:
                fetch_kwargs["source"] = source_override

            asset_path: Optional[str] = await asset_manager.fetch(**fetch_kwargs)

            if not asset_path:
                log.warning(
                    "scene[%d] [%s] fetch returned empty path",
                    scene_index, strategy_name,
                )
                continue

            log.info(
                "scene[%d] [%s] asset acquired: %s",
                scene_index, strategy_name, asset_path,
            )
            return asset_path, AssetRecord(
                scene_index=scene_index,
                query=query,
                source=source_override or "primary",
                asset_path=asset_path,
                fallback_used=(attempt > 1),
                fallback_reason=FallbackReason.FETCH_FAILED if attempt > 1 else None,
                clip_duration=0.0,        # filled in later
                required_duration=required_duration,
                duration_fixed=False,     # filled in later
            )

        except Exception as exc:
            log.warning(
                "scene[%d] [%s] fetch exception (attempt %d): %s",
                scene_index, strategy_name, attempt, exc,
            )

    # All strategies exhausted
    log.error(
        "scene[%d] ALL fetch strategies failed — will use safe fallback clip",
        scene_index,
    )
    return None, AssetRecord(
        scene_index=scene_index,
        query=primary_query,
        source="none",
        asset_path=None,
        fallback_used=True,
        fallback_reason=FallbackReason.FETCH_FAILED,
        clip_duration=0.0,
        required_duration=required_duration,
        duration_fixed=False,
    )


# ---------------------------------------------------------------------------
# Clip construction
# ---------------------------------------------------------------------------

def _build_clip_from_asset(
    asset_path: str,
    scene_index: int,
) -> Optional[VideoFileClip]:
    """
    Load and normalise a VideoFileClip from *asset_path*.

    Returns None on any error so the caller can trigger fallback logic.
    """
    try:
        raw_clip = VideoFileClip(asset_path)
        normalised = _normalize_clip(raw_clip)
        log.debug(
            "scene[%d] clip built: path=%s fps=%d size=%s dur=%.3fs",
            scene_index, asset_path, normalised.fps,
            normalised.size, normalised.duration,
        )
        return normalised
    except Exception as exc:
        log.error(
            "scene[%d] clip build failed for %r: %s",
            scene_index, asset_path, exc,
        )
        return None


# ---------------------------------------------------------------------------
# ProductionVideoEngine
# ---------------------------------------------------------------------------

class ProductionVideoEngine:
    """
    Strict interface bridge between asset_system and timeline_engine.

    Responsibilities
    ----------------
    - Translate scene descriptors into validated, duration-correct MoviePy clips.
    - Guarantee no clip is shorter than its scene's required duration.
    - Guarantee no silent failures: every error triggers a logged fallback or raises
      a structured BridgeError.
    - Delegate all timeline logic exclusively to timeline_engine — zero reimplementation.
    """

    def __init__(
        self,
        asset_manager: Optional[AssetManager] = None,
        query_builder: Optional[QueryBuilder] = None,
    ) -> None:
        self._asset_manager: AssetManager = asset_manager or AssetManager()
        self._query_builder: QueryBuilder = query_builder or QueryBuilder()
        self._audit_log: List[AssetRecord] = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def compose_video(
        self,
        scenes: List[Any],
        audio_path: str,
        audio_duration: float,
        topic: str,
        subtitles: Optional[Any] = None,
    ) -> Any:
        """
        Compose a video from *scenes* following the strict six-stage pipeline.

        Parameters
        ----------
        scenes         : List of scene descriptors (dict or dataclass).
        audio_path     : Path to the pre-rendered audio track.
        audio_duration : Total duration of the audio track in seconds.
        topic          : Subject matter — used to guide asset queries.
        subtitles      : Optional subtitle data forwarded to the engine.

        Returns
        -------
        The assembled video artefact returned by timeline_engine.assemble_video().

        Raises
        ------
        BridgeError : On unrecoverable pipeline failure.
        ValueError  : On clearly invalid input.
        """
        if not scenes:
            raise ValueError("compose_video() received an empty scenes list.")
        if not audio_path:
            raise ValueError("compose_video() requires a non-empty audio_path.")
        if audio_duration <= 0:
            raise ValueError(f"audio_duration must be positive; got {audio_duration!r}.")

        log.info(
            "=== compose_video START | topic=%r scenes=%d audio_duration=%.3fs ===",
            topic, len(scenes), audio_duration,
        )

        # ── STAGE 1 : BUILD TIMELINE ────────────────────────────────────────
        timeline = await self._stage_build_timeline(
            scenes=scenes,
            audio_path=audio_path,
            audio_duration=audio_duration,
            subtitles=subtitles,
        )

        # ── STAGE 2 : ASSET FETCHING ────────────────────────────────────────
        asset_paths, audit_records = await self._stage_fetch_assets(
            scenes=scenes,
            topic=topic,
        )

        # ── STAGE 3 : CLIP CREATION ─────────────────────────────────────────
        raw_clips = self._stage_build_clips(
            scenes=scenes,
            asset_paths=asset_paths,
            audit_records=audit_records,
        )

        # ── STAGE 4 : DURATION ENFORCEMENT ─────────────────────────────────
        enforced_clips = self._stage_enforce_durations(
            scenes=scenes,
            raw_clips=raw_clips,
            audit_records=audit_records,
        )

        # ── STAGE 5 : VALIDATION (with auto-repair) ─────────────────────────
        validated_timeline, validated_clips = await self._stage_validate(
            timeline=timeline,
            clips=enforced_clips,
            scenes=scenes,
        )

        # ── STAGE 6 : ASSEMBLY ──────────────────────────────────────────────
        result = self._stage_assemble(
            timeline=validated_timeline,
            clips=validated_clips,
            audio_path=audio_path,
            subtitles=subtitles,
        )

        self._audit_log.extend(audit_records)
        log.info("=== compose_video COMPLETE ===")
        return result

    # ------------------------------------------------------------------
    # Pipeline stages (private)
    # ------------------------------------------------------------------

    async def _stage_build_timeline(
        self,
        scenes: List[Any],
        audio_path: str,
        audio_duration: float,
        subtitles: Optional[Any],
    ) -> Dict[str, Any]:
        """
        STAGE 1 — Build Timeline.
        Delegates entirely to timeline_engine.build_timeline().
        No timeline logic is implemented here.
        """
        log.info("STAGE 1 | Building timeline via timeline_engine…")
        try:
            timeline = build_timeline(
                scenes=scenes,
                audio_path=audio_path,
                audio_duration=audio_duration,
                subtitles=subtitles,
            )
            log.info("STAGE 1 | Timeline built successfully.")
            return timeline
        except Exception as exc:
            raise BridgeError(
                stage="build_timeline",
                scene_index=None,
                detail=f"timeline_engine.build_timeline() raised: {exc}",
                inner=exc,
            ) from exc

    async def _stage_fetch_assets(
        self,
        scenes: List[Any],
        topic: str,
    ) -> Tuple[List[Optional[str]], List[AssetRecord]]:
        """
        STAGE 2 — Asset Fetching.
        Concurrently fetches assets for all scenes.
        Each scene independently retries refined query → alternate source → None.
        """
        log.info("STAGE 2 | Fetching assets for %d scenes…", len(scenes))

        fetch_tasks = [
            _fetch_asset_with_fallback(
                asset_manager=self._asset_manager,
                query_builder=self._query_builder,
                scene=scene,
                scene_index=i,
                topic=topic,
            )
            for i, scene in enumerate(scenes)
        ]

        results = await asyncio.gather(*fetch_tasks, return_exceptions=False)

        asset_paths: List[Optional[str]] = []
        audit_records: List[AssetRecord] = []

        for i, (path, record) in enumerate(results):
            asset_paths.append(path)
            audit_records.append(record)
            if record.fallback_used:
                log.warning(
                    "STAGE 2 | scene[%d] fallback used — reason: %s",
                    i, record.fallback_reason,
                )
            else:
                log.info("STAGE 2 | scene[%d] primary asset selected: %s", i, path)

        log.info("STAGE 2 | Asset fetching complete.")
        return asset_paths, audit_records

    def _stage_build_clips(
        self,
        scenes: List[Any],
        asset_paths: List[Optional[str]],
        audit_records: List[AssetRecord],
    ) -> List[VideoFileClip]:
        """
        STAGE 3 — Clip Creation.
        Converts asset paths into normalised MoviePy clips.
        Any failed clip build triggers a safe fallback clip.
        """
        log.info("STAGE 3 | Building clips for %d scenes…", len(scenes))

        clips: List[VideoFileClip] = []

        for i, (scene, asset_path, record) in enumerate(
            zip(scenes, asset_paths, audit_records)
        ):
            required = _extract_scene_duration(scene)
            clip: Optional[VideoFileClip] = None

            if asset_path:
                clip = _build_clip_from_asset(asset_path, i)
                if clip is None:
                    log.error(
                        "STAGE 3 | scene[%d] clip build failed — using safe fallback", i
                    )
                    record.fallback_used = True
                    record.fallback_reason = FallbackReason.CLIP_BUILD_FAILED

            if clip is None:
                # Asset fetch failed OR clip build failed — guaranteed fallback
                clip = _make_safe_fallback_clip(required, i)
                record.fallback_used = True
                if record.fallback_reason is None:
                    record.fallback_reason = FallbackReason.ASSET_CORRUPT

            clips.append(clip)
            log.debug("STAGE 3 | scene[%d] clip ready: dur=%.3fs", i, clip.duration)

        log.info("STAGE 3 | Clip creation complete.")
        return clips

    def _stage_enforce_durations(
        self,
        scenes: List[Any],
        raw_clips: List[VideoFileClip],
        audit_records: List[AssetRecord],
    ) -> List[VideoFileClip]:
        """
        STAGE 4 — Duration Enforcement (CRITICAL).
        Calls fix_clip_duration() on EVERY clip without exception.
        No raw clip may pass this stage without explicit duration validation.
        """
        log.info("STAGE 4 | Enforcing durations on %d clips…", len(raw_clips))

        enforced: List[VideoFileClip] = []

        for i, (clip, scene, record) in enumerate(
            zip(raw_clips, scenes, audit_records)
        ):
            required = _extract_scene_duration(scene)
            fixed_clip, was_fixed = fix_clip_duration(clip, required, i)

            record.clip_duration = fixed_clip.duration
            record.duration_fixed = was_fixed

            if was_fixed:
                log.info(
                    "STAGE 4 | scene[%d] duration fixed: %.3fs → %.3fs",
                    i, clip.duration, fixed_clip.duration,
                )
            else:
                log.debug(
                    "STAGE 4 | scene[%d] duration OK: %.3fs", i, fixed_clip.duration
                )

            # Paranoia check: guarantee the invariant is upheld
            if fixed_clip.duration < required - DURATION_TOLERANCE:
                raise BridgeError(
                    stage="duration_enforcement",
                    scene_index=i,
                    detail=(
                        f"fix_clip_duration() invariant violated: "
                        f"clip={fixed_clip.duration:.3f}s < required={required:.3f}s"
                    ),
                )

            enforced.append(fixed_clip)

        log.info("STAGE 4 | Duration enforcement complete.")
        return enforced

    async def _stage_validate(
        self,
        timeline: Dict[str, Any],
        clips: List[VideoFileClip],
        scenes: List[Any],
    ) -> Tuple[Dict[str, Any], List[VideoFileClip]]:
        """
        STAGE 5 — Validation.
        Calls timeline_engine.validate_timeline().
        On failure, attempts automatic repair once.
        Raises BridgeError if repair also fails.
        """
        log.info("STAGE 5 | Validating timeline…")

        validation_result = validate_timeline(timeline=timeline, clips=clips)

        if validation_result.is_valid:
            log.info("STAGE 5 | Validation passed.")
            return timeline, clips

        log.warning(
            "STAGE 5 | Validation FAILED: %s — attempting repair…",
            validation_result.errors,
        )

        try:
            repaired_timeline, repaired_clips = _attempt_repair(
                timeline=timeline,
                clips=clips,
                scenes=scenes,
            )
        except BridgeError:
            raise
        except Exception as exc:
            raise BridgeError(
                stage="validate/repair",
                scene_index=None,
                detail=f"Automatic repair raised unexpected exception: {exc}",
                inner=exc,
            ) from exc

        # Second validation pass after repair
        second_result = validate_timeline(timeline=repaired_timeline, clips=repaired_clips)
        if second_result.is_valid:
            log.info("STAGE 5 | Validation passed after repair.")
            return repaired_timeline, repaired_clips

        raise BridgeError(
            stage="validate/post_repair",
            scene_index=None,
            detail=(
                f"Timeline still invalid after automatic repair. "
                f"Errors: {second_result.errors}"
            ),
        )

    def _stage_assemble(
        self,
        timeline: Dict[str, Any],
        clips: List[VideoFileClip],
        audio_path: str,
        subtitles: Optional[Any],
    ) -> Any:
        """
        STAGE 6 — Assembly.
        Delegates entirely to timeline_engine.assemble_video().
        No assembly logic is implemented here.
        """
        log.info("STAGE 6 | Assembling video via timeline_engine…")
        try:
            result = assemble_video(
                timeline=timeline,
                clips=clips,
                audio_path=audio_path,
                subtitles=subtitles,
            )
            log.info("STAGE 6 | Assembly complete.")
            return result
        except Exception as exc:
            raise BridgeError(
                stage="assemble_video",
                scene_index=None,
                detail=f"timeline_engine.assemble_video() raised: {exc}",
                inner=exc,
            ) from exc

    # ------------------------------------------------------------------
    # Diagnostics
    # ------------------------------------------------------------------

    def get_audit_log(self) -> List[AssetRecord]:
        """Return the full asset audit log for the last compose_video() call."""
        return list(self._audit_log)

    def print_audit_summary(self) -> None:
        """Print a human-readable audit summary to the log."""
        if not self._audit_log:
            log.info("Audit log is empty.")
            return

        fallbacks = [r for r in self._audit_log if r.fallback_used]
        fixes = [r for r in self._audit_log if r.duration_fixed]

        log.info("── Audit Summary ──────────────────────────────────────")
        log.info("  Total scenes   : %d", len(self._audit_log))
        log.info("  Fallbacks used : %d", len(fallbacks))
        log.info("  Duration fixes : %d", len(fixes))

        for record in self._audit_log:
            status = "FALLBACK" if record.fallback_used else "OK"
            log.info(
                "  scene[%02d] %-8s | dur=%.3f/%.3f | %s",
                record.scene_index,
                status,
                record.clip_duration,
                record.required_duration,
                record.fallback_reason or "—",
            )
        log.info("──────────────────────────────────────────────────────")

class TimelineBridge:
    """
    Converts orchestrator data → timeline_engine format
    """

    def to_timeline_format(self, scenes):
        """
        Ensure scenes match required format:
        {
            "id": str,
            "duration": float,
            "text": str,
            "type": str
        }
        """
        formatted = []

        for i, scene in enumerate(scenes):
            formatted.append({
                "id": scene.get("id", f"scene_{i}"),
                "duration": scene.get("duration", 3.0),
                "text": scene.get("text", ""),
                "type": scene.get("type", "explanation"),
            })

        return formatted

__all__ = ["ProductionVideoEngine","TimelineBridge", "BridgeError", "FallbackReason", "AssetRecord"]