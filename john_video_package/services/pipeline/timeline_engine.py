"""
timeline_engine.py
==================
Pure timeline construction, validation, and video assembly module.

Responsibilities:
    - Timeline construction (build_timeline)
    - Clip duration management (fix_clip_duration)
    - Timeline validation (validate_timeline)
    - Video assembly (assemble_video)
    - Transition application (apply_transitions)

Explicitly NOT responsible for:
    - API calls
    - Asset fetching
    - Business/domain logic
    - Upload logic
"""

from __future__ import annotations

import logging
import math
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Floating-point tolerance used throughout the module
# ---------------------------------------------------------------------------
_FLOAT_EPSILON: float = 1e-4          # gaps / overlaps smaller than this are corrected silently
_DURATION_EPSILON: float = 1e-3       # tolerance for clip-vs-scene duration mismatch reporting


# ===========================================================================
# DATA CLASSES
# ===========================================================================

@dataclass
class SceneEntry:
    """Describes one scene slot on the timeline.

    Attributes:
        scene_id:    Opaque identifier matching a clip key in the clips dict.
        start_time:  Absolute start, in seconds, relative to the beginning of the video.
        end_time:    Absolute end, in seconds.
        duration:    end_time - start_time (always positive, computed by build_timeline).
        index:       Zero-based position in the timeline sequence.
        label:       Optional human-readable label for logging / debugging.
    """
    scene_id: str
    start_time: float
    end_time: float
    duration: float
    index: int
    label: str = ""

    def __post_init__(self) -> None:
        if self.duration <= 0:
            raise ValueError(
                f"SceneEntry '{self.scene_id}' has non-positive duration {self.duration:.6f}s"
            )
        # Correct minor float drift between (end - start) and stored duration
        computed = self.end_time - self.start_time
        if abs(computed - self.duration) > _FLOAT_EPSILON:
            raise ValueError(
                f"SceneEntry '{self.scene_id}': duration {self.duration:.6f} does not match "
                f"end_time - start_time = {computed:.6f}"
            )


@dataclass
class Timeline:
    """Ordered sequence of SceneEntry objects that together span the full video.

    Attributes:
        scenes:          Ordered list of SceneEntry objects.
        total_duration:  Sum of all scene durations (authoritative, float-corrected).
        audio_duration:  Duration of the backing audio track.
        intro_duration:  Duration of any leading intro clip (may be 0.0).
        fps:             Frames per second used during assembly.
    """
    scenes: List[SceneEntry] = field(default_factory=list)
    total_duration: float = 0.0
    audio_duration: float = 0.0
    intro_duration: float = 0.0
    fps: int = 30

    @property
    def content_start(self) -> float:
        """Absolute time at which the main content begins (after intro)."""
        return self.intro_duration

    @property
    def scene_count(self) -> int:
        return len(self.scenes)


@dataclass
class ValidationReport:
    """Result of validate_timeline().

    Attributes:
        is_valid:        True only when ALL checks pass.
        errors:          Fatal issues that prevent assembly.
        warnings:        Non-fatal issues worth logging.
        missing_clips:   scene_ids for which no clip was supplied.
        zero_duration:   scene_ids whose duration is 0 or negative.
        duration_mismatches: {scene_id: (expected, actual)} pairs where
                             clip duration differs from scene duration by
                             more than _DURATION_EPSILON.
        gaps:            List of (start, end) time ranges that are uncovered.
        checked_scenes:  Number of scenes evaluated.
    """
    is_valid: bool = True
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    missing_clips: List[str] = field(default_factory=list)
    zero_duration: List[str] = field(default_factory=list)
    duration_mismatches: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    gaps: List[Tuple[float, float]] = field(default_factory=list)
    checked_scenes: int = 0

    def _fail(self, message: str) -> None:
        self.is_valid = False
        self.errors.append(message)

    def _warn(self, message: str) -> None:
        self.warnings.append(message)


@dataclass
class AssemblyResult:
    """Result of assemble_video().

    Attributes:
        success:          True when the output file was written without errors.
        output_path:      Absolute path to the assembled video file.
        duration:         Measured duration of the output file (seconds).
        scene_count:      Number of scenes that were composited.
        audio_synced:     Whether audio was successfully muxed.
        subtitles_burned: Whether subtitles were embedded.
        error:            Error message if success is False.
        warnings:         Non-fatal issues encountered during assembly.
    """
    success: bool = False
    output_path: str = ""
    duration: float = 0.0
    scene_count: int = 0
    audio_synced: bool = False
    subtitles_burned: bool = False
    error: str = ""
    warnings: List[str] = field(default_factory=list)


# ===========================================================================
# 1. build_timeline
# ===========================================================================

def build_timeline(
    scenes: List[Dict],
    audio_duration: float,
    intro_duration: float = 0.0,
    fps: int = 30,
) -> Timeline:
    if not scenes:
        raise ValueError("build_timeline: 'scenes' must not be empty.")
    if audio_duration <= 0:
        raise ValueError(f"build_timeline: audio_duration must be positive, got {audio_duration}.")
    if intro_duration < 0:
        raise ValueError(f"build_timeline: intro_duration must be >= 0, got {intro_duration}.")

    frame_duration = 1.0 / fps

    def _snap(value: float) -> float:
        frames = round(value / frame_duration)
        return frames * frame_duration

    _ENERGY_BEAT_RANGE = {
        "hook": (2.0, 3.0),
        "intro": (2.0, 3.5),
        "explanation": (3.0, 5.0),
        "body": (3.0, 5.0),
        "detail": (3.0, 5.0),
        "reflection": (4.0, 6.0),
        "outro": (4.0, 6.0),
        "conclusion": (4.0, 6.0),
    }
    _DEFAULT_BEAT_RANGE = (3.0, 5.0)
    _MICRO_SPLIT_MIN_DURATION = 6.0

    def _micro_beats(scene_id, raw_dur, scene_type):
        if raw_dur < _MICRO_SPLIT_MIN_DURATION:
            return [(scene_id, raw_dur)]
        lo, hi = _ENERGY_BEAT_RANGE.get(scene_type, _DEFAULT_BEAT_RANGE)
        beat_target = (lo + hi) / 2.0
        n_beats = max(2, min(3, int(round(raw_dur / beat_target))))
        base = raw_dur / n_beats
        beats = []
        remaining = raw_dur
        for b in range(n_beats):
            if b == n_beats - 1:
                beats.append((f"{scene_id}_b{b}", remaining))
            else:
                beat_dur = max(lo, min(hi, base))
                beats.append((f"{scene_id}_b{b}", beat_dur))
                remaining -= beat_dur
        return beats

    scene_entries: List[SceneEntry] = []
    cursor: float = _snap(intro_duration)
    _micro_idx: int = 0

    for idx, raw in enumerate(scenes):
        scene_id: str = str(raw.get("id", f"scene_{idx}"))
        raw_dur: float = float(raw.get("duration", 0.0))
        scene_text: str = raw.get("text", raw.get("content", ""))
        scene_type: str = raw.get("type", raw.get("scene_type", "explanation"))

        if raw_dur <= 0:
            raise ValueError(
                f"build_timeline: scene '{scene_id}' (index {idx}) has "
                f"non-positive duration {raw_dur}."
            )

        for beat_id, beat_dur in _micro_beats(scene_id, raw_dur, scene_type):
            duration: float = _snap(beat_dur)
            if duration <= 0:
                duration = frame_duration
            start_time: float = cursor
            end_time: float = _snap(cursor + duration)
            duration = end_time - start_time
            entry = SceneEntry(
                scene_id=beat_id,
                start_time=start_time,
                end_time=end_time,
                duration=duration,
                index=_micro_idx,
                label=scene_text[:60] if scene_text else "",
            )
            scene_entries.append(entry)
            cursor = end_time
            _micro_idx += 1

    total_duration = cursor - _snap(intro_duration)

    _assert_no_gaps_or_overlaps(scene_entries)

    timeline = Timeline(
        scenes=scene_entries,
        total_duration=_snap(total_duration),
        audio_duration=audio_duration,
        intro_duration=_snap(intro_duration),
        fps=fps,
    )

    logger.info(
        "build_timeline: constructed %d scenes, total_duration=%.3fs, "
        "audio_duration=%.3fs, intro_duration=%.3fs",
        len(scene_entries),
        timeline.total_duration,
        audio_duration,
        intro_duration,
    )
    return timeline

def _assert_no_gaps_or_overlaps(entries: List[SceneEntry]) -> None:
    """Internal consistency check — raises AssertionError on failure."""
    for i in range(1, len(entries)):
        prev = entries[i - 1]
        curr = entries[i]
        gap = curr.start_time - prev.end_time
        if abs(gap) > _FLOAT_EPSILON:
            raise AssertionError(
                f"build_timeline internal error: gap/overlap of {gap:.6f}s "
                f"between scene '{prev.scene_id}' (ends {prev.end_time:.6f}s) "
                f"and scene '{curr.scene_id}' (starts {curr.start_time:.6f}s)."
            )


# ===========================================================================
# 2. fix_clip_duration
# ===========================================================================

def fix_clip_duration(clip, target_duration: float):
    """Return a MoviePy clip that is EXACTLY ``target_duration`` seconds long.

    Strategy:
        - If ``clip.duration < target_duration``: loop the clip until it
          exceeds the target, then trim to the exact length.
        - If ``clip.duration > target_duration``: trim to the exact length.
        - If ``clip.duration == target_duration`` (within epsilon): return
          a trimmed copy to guarantee the attribute is set correctly.

    The returned clip is always a fresh sub-clip so that the caller's
    original reference is not mutated.

    Args:
        clip:            A MoviePy ``VideoFileClip`` or compatible clip object.
        target_duration: Desired duration in seconds (must be positive).

    Returns:
        A MoviePy clip with ``clip.duration == target_duration``
        (within floating-point representation limits).

    Raises:
        ValueError: If ``target_duration`` is not positive.
        ImportError: If MoviePy is not installed.
    """
    if target_duration <= 0:
        raise ValueError(f"fix_clip_duration: target_duration must be positive, got {target_duration}.")

    try:
        from moviepy.editor import concatenate_videoclips  # noqa: PLC0415
    except ImportError as exc:
        raise ImportError(
            "fix_clip_duration requires MoviePy. Install it with: pip install moviepy"
        ) from exc

    clip_dur: float = clip.duration

    if clip_dur <= 0:
        raise ValueError(
            f"fix_clip_duration: supplied clip has non-positive duration {clip_dur}."
        )

    if abs(clip_dur - target_duration) <= _DURATION_EPSILON:
        # Already the right length; return a trimmed copy to canonicalise
        return clip.subclip(0, target_duration)

    if clip_dur < target_duration:
        # --- LOOP strategy ---------------------------------------------------
        # Determine how many full copies we need, then concatenate and trim.
        copies_needed: int = math.ceil(target_duration / clip_dur)
        logger.debug(
            "fix_clip_duration: looping clip %.3fs × %d to reach %.3fs",
            clip_dur, copies_needed, target_duration,
        )
        looped = concatenate_videoclips([clip] * copies_needed)
        result = looped.subclip(0, target_duration)
    else:
        # --- TRIM strategy ---------------------------------------------------
        logger.debug(
            "fix_clip_duration: trimming clip %.3fs → %.3fs",
            clip_dur, target_duration,
        )
        result = clip.subclip(0, target_duration)

    # Sanity-check the output duration
    actual: float = result.duration
    if abs(actual - target_duration) > _DURATION_EPSILON:
        logger.warning(
            "fix_clip_duration: expected %.6fs but got %.6fs (delta %.6fs)",
            target_duration, actual, abs(actual - target_duration),
        )

    return result


# ===========================================================================
# 3. validate_timeline
# ===========================================================================

def validate_timeline(
    timeline: Timeline,
    clips: Dict[str, object],
) -> ValidationReport:
    """Validate that a Timeline and its associated clips are consistent.

    Checks performed (in order):
        1. No zero-duration scenes.
        2. No missing clips (scene_id not in clips dict).
        3. Clip duration matches scene duration (within _DURATION_EPSILON).
        4. No timeline gaps between consecutive scenes.

    Args:
        timeline: A :class:`Timeline` built by :func:`build_timeline`.
        clips:    Mapping of ``scene_id`` → MoviePy clip (or any object
                  that has a ``.duration`` attribute).

    Returns:
        A :class:`ValidationReport` with ``is_valid=True`` only when all
        checks pass.
    """
    report = ValidationReport(checked_scenes=len(timeline.scenes))

    if not timeline.scenes:
        report._fail("Timeline contains no scenes.")
        return report

    for entry in timeline.scenes:
        # ------------------------------------------------------------------
        # Check 1: zero / negative duration
        # ------------------------------------------------------------------
        if entry.duration <= 0:
            report.zero_duration.append(entry.scene_id)
            report._fail(
                f"Scene '{entry.scene_id}' has non-positive duration {entry.duration:.6f}s."
            )

        # ------------------------------------------------------------------
        # Check 2: missing clip
        # ------------------------------------------------------------------
        if entry.scene_id not in clips:
            report.missing_clips.append(entry.scene_id)
            report._fail(
                f"Clip for scene '{entry.scene_id}' is missing from clips dict."
            )
            continue  # can't check duration if clip doesn't exist

        # ------------------------------------------------------------------
        # Check 3: clip duration vs scene duration
        # ------------------------------------------------------------------
        clip = clips[entry.scene_id]
        clip_dur: Optional[float] = getattr(clip, "duration", None)

        if clip_dur is None:
            report._fail(
                f"Clip for scene '{entry.scene_id}' has no 'duration' attribute."
            )
            continue

        delta = abs(clip_dur - entry.duration)
        if delta > _DURATION_EPSILON:
            report.duration_mismatches[entry.scene_id] = (entry.duration, clip_dur)
            # This is an error: the assembler would produce a gap or freeze
            report._fail(
                f"Clip '{entry.scene_id}': scene expects {entry.duration:.4f}s "
                f"but clip is {clip_dur:.4f}s (Δ={delta:.4f}s). "
                f"Run fix_clip_duration() before assembly."
            )

    # ------------------------------------------------------------------
    # Check 4: timeline gaps
    # ------------------------------------------------------------------
    for i in range(1, len(timeline.scenes)):
        prev = timeline.scenes[i - 1]
        curr = timeline.scenes[i]
        gap = curr.start_time - prev.end_time
        if gap > _FLOAT_EPSILON:
            report.gaps.append((prev.end_time, curr.start_time))
            report._fail(
                f"Gap of {gap:.6f}s between scene '{prev.scene_id}' "
                f"(ends {prev.end_time:.4f}s) and scene '{curr.scene_id}' "
                f"(starts {curr.start_time:.4f}s)."
            )
        elif gap < -_FLOAT_EPSILON:
            # Overlap
            report._fail(
                f"Overlap of {abs(gap):.6f}s between scene '{prev.scene_id}' "
                f"and scene '{curr.scene_id}'."
            )

    _log_validation_report(report)
    return report


def _log_validation_report(report: ValidationReport) -> None:
    if report.is_valid:
        logger.info(
            "validate_timeline: PASS — %d scenes checked, no issues found.",
            report.checked_scenes,
        )
    else:
        logger.error(
            "validate_timeline: FAIL — %d error(s), %d warning(s).",
            len(report.errors),
            len(report.warnings),
        )
        for err in report.errors:
            logger.error("  ERROR: %s", err)
    for warn in report.warnings:
        logger.warning("  WARN: %s", warn)


# ===========================================================================
# 4. assemble_video
# ===========================================================================

def assemble_video(
        timeline: Timeline,
        clips: Dict[str, object],
        audio_path: str,
        subtitles: Optional[List[Dict]] = None,
        output_path: Optional[str] = None,
        codec: str = "libx264",
        audio_codec: str = "aac",
        threads: int = 4,
        workspace=None,
) -> AssemblyResult:
    """Assemble a final video from timeline, clips, audio, and subtitles.

    Assembly pipeline
    -----------------
    1. Validate inputs; bail out with a populated error result if invalid.
    2. For each scene in timeline order, place the matching clip at the
       correct absolute position using ``set_start()`` — **composition-
       based** approach (no in-memory concatenation of giant arrays).
    3. Composite all scene clips into a ``CompositeVideoClip`` to prevent
       freeze bugs that occur with naive ``concatenate_videoclips`` when
       clips have variable frame rates or encode gaps.
    4. Attach the audio track, trimmed to the video duration.
    5. Burn subtitles as ``TextClip`` objects anchored to timeline
       timestamps (not relative to individual clip start).
    6. Write the final file.

    Args:
        timeline:     A validated :class:`Timeline`.
        clips:        Mapping of ``scene_id`` → MoviePy clip, with durations
                      already fixed by :func:`fix_clip_duration`.
        audio_path:   Path to the audio file (WAV or MP3).
        subtitles:    Optional list of subtitle dicts, each containing:
                        ``start`` (float) – absolute start time in seconds
                        ``end``   (float) – absolute end time in seconds
                        ``text``  (str)   – subtitle text
        output_path:  Destination file path.  A temporary file is created
                      when *None*.
        codec:        Video codec passed to MoviePy write_videofile.
        audio_codec:  Audio codec passed to MoviePy write_videofile.
        threads:      CPU threads for ffmpeg encoding.

    Returns:
        An :class:`AssemblyResult`.
    """
    result = AssemblyResult()

    # ------------------------------------------------------------------
    # Dependency check
    # ------------------------------------------------------------------
    try:
        from moviepy.editor import (  # noqa: PLC0415
            AudioFileClip,
            CompositeVideoClip,
            TextClip,
        )
    except ImportError as exc:
        result.error = f"MoviePy not installed: {exc}"
        logger.error("assemble_video: %s", result.error)
        return result

    # ------------------------------------------------------------------
    # Input validation
    # ------------------------------------------------------------------
    if not timeline.scenes:
        result.error = "Timeline has no scenes."
        logger.error("assemble_video: %s", result.error)
        return result

    for entry in timeline.scenes:
        if entry.scene_id not in clips:
            result.error = f"Missing clip for scene '{entry.scene_id}'."
            logger.error("assemble_video: %s", result.error)
            return result

    if not os.path.isfile(audio_path):
        result.error = f"Audio file not found: {audio_path}"
        logger.error("assemble_video: %s", result.error)
        return result

    if output_path is None:
        if workspace is not None:
            import uuid as _uuid
            output_path = str(workspace.get_temp_dir() / f"assembled_{_uuid.uuid4().hex[:8]}.mp4")
        else:
            tmp = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
            output_path = tmp.name
            tmp.close()

    # ------------------------------------------------------------------
    # Determine output dimensions from the first clip
    # ------------------------------------------------------------------
    first_clip = clips[timeline.scenes[0].scene_id]
    video_size: Tuple[int, int] = getattr(first_clip, "size", (1920, 1080))

    # ------------------------------------------------------------------
    # Step 1: Place each scene clip at its absolute timeline position
    # ------------------------------------------------------------------
    positioned_clips = []

    for entry in timeline.scenes:
        clip = clips[entry.scene_id]

        # Defensive: ensure clip duration == scene duration before placing
        clip_dur: float = getattr(clip, "duration", -1.0)
        if abs(clip_dur - entry.duration) > _DURATION_EPSILON:
            logger.warning(
                "assemble_video: clip '%s' duration %.4fs differs from scene %.4fs "
                "— auto-fixing.",
                entry.scene_id, clip_dur, entry.duration,
            )
            clip = fix_clip_duration(clip, entry.duration)
            result.warnings.append(
                f"Auto-fixed clip '{entry.scene_id}' duration: "
                f"{clip_dur:.4f}s → {entry.duration:.4f}s"
            )

        # set_start places the clip at the correct absolute position
        # without creating a freeze between clips (composition approach)
        positioned = clip.set_start(entry.start_time)
        positioned_clips.append(positioned)
        logger.debug(
            "assemble_video: placed scene '%s' at [%.3f, %.3f]s",
            entry.scene_id, entry.start_time, entry.end_time,
        )

    # ------------------------------------------------------------------
    # Step 2: Composite all clips — this is the freeze-bug prevention core.
    # CompositeVideoClip renders only the active clip at each frame
    # instead of seeking through a concatenated chain, eliminating the
    # decoder-stall freeze that concatenate_videoclips can produce.
    # ------------------------------------------------------------------
    total_video_duration = timeline.intro_duration + timeline.total_duration

    composite = CompositeVideoClip(
        positioned_clips,
        size=video_size,
        use_bgclip=True,
    ).set_duration(total_video_duration)

    # ------------------------------------------------------------------
    # Step 3: Attach audio
    # ------------------------------------------------------------------
    audio_synced = False
    try:
        audio_clip = AudioFileClip(audio_path)
        # Trim audio to video length to maintain sync
        if audio_clip.duration > total_video_duration:
            audio_clip = audio_clip.subclip(0, total_video_duration)
        elif audio_clip.duration < total_video_duration - _FLOAT_EPSILON:
            result.warnings.append(
                f"Audio ({audio_clip.duration:.2f}s) is shorter than video "
                f"({total_video_duration:.2f}s); silence will pad the end."
            )
        composite = composite.set_audio(audio_clip)
        audio_synced = True
    except Exception as exc:
        result.warnings.append(f"Audio attachment failed: {exc}")
        logger.warning("assemble_video: audio attachment failed — %s", exc)

    # ------------------------------------------------------------------
    # Step 4: Burn subtitles anchored to timeline timestamps
    # ------------------------------------------------------------------
    subtitles_burned = False
    if subtitles:
        subtitle_clips = _build_subtitle_clips(
            subtitles=subtitles,
            video_size=video_size,
            total_duration=total_video_duration,
        )
        if subtitle_clips:
            all_clips = [composite] + subtitle_clips
            composite = CompositeVideoClip(all_clips, size=video_size).set_duration(
                total_video_duration
            )
            subtitles_burned = True

    # ------------------------------------------------------------------
    # Step 5: Write output
    # ------------------------------------------------------------------
    try:
        composite.write_videofile(
            output_path,
            codec=codec,
            audio_codec=audio_codec,
            fps=timeline.fps,
            threads=threads,
            logger=None,  # suppress MoviePy's internal tqdm bar in server contexts
        )
    except Exception as exc:
        result.error = f"write_videofile failed: {exc}"
        logger.error("assemble_video: %s", result.error)
        return result
    finally:
        # Always close clips to release file handles
        _safe_close(composite)
        for clip in positioned_clips:
            _safe_close(clip)

    # ------------------------------------------------------------------
    # Populate result
    # ------------------------------------------------------------------
    result.success = True
    result.output_path = os.path.abspath(output_path)
    result.duration = total_video_duration
    result.scene_count = len(timeline.scenes)
    result.audio_synced = audio_synced
    result.subtitles_burned = subtitles_burned

    logger.info(
        "assemble_video: SUCCESS — %d scenes, %.2fs, output: %s",
        result.scene_count, result.duration, result.output_path,
    )
    return result


def _build_subtitle_clips(
    subtitles: List[Dict],
    video_size: Tuple[int, int],
    total_duration: float,
) -> List:
    """Convert subtitle dicts to positioned TextClip objects.

    Each subtitle dict must have:
        ``start`` (float): absolute start time on the timeline (seconds)
        ``end``   (float): absolute end time on the timeline (seconds)
        ``text``  (str):   subtitle text

    Subtitles are anchored to TIMELINE timestamps, not to any individual
    clip's internal clock, ensuring correct sync regardless of looping or
    trimming applied to clips.

    Returns an empty list and logs a warning if TextClip is unavailable
    (e.g. PIL not installed).
    """
    try:
        from moviepy.editor import TextClip
    except ImportError:
        logger.warning("_build_subtitle_clips: MoviePy TextClip unavailable; skipping subtitles.")
        return []

    width, height = video_size
    margin = int(height * 0.05)          # 5% from bottom
    font_size = max(24, int(height / 30))
    text_clips = []

    for sub in subtitles:
        start: float = float(sub.get("start", 0.0))
        end: float = float(sub.get("end", 0.0))
        text: str = str(sub.get("text", "")).strip()

        if not text:
            continue
        if end <= start:
            logger.warning(
                "_build_subtitle_clips: subtitle '%s' has end <= start (%.3f <= %.3f); skipping.",
                text[:30], end, start,
            )
            continue
        if start >= total_duration:
            continue
        # Clamp to video duration
        end = min(end, total_duration)

        try:
            # PATCH 4A: Use method='label' instead of 'caption' (faster, fewer subprocesses)
            # 'label' uses PIL (in-process) instead of ImageMagick (subprocess)
            tc = (
                TextClip(
                    text,
                    fontsize=font_size,
                    color="white",
                    stroke_color="black",
                    stroke_width=1,
                    method="label",  # ← PATCH 4A: PIL instead of ImageMagick
                )
                .set_start(start)
                .set_end(end)
                .set_position(("center", height - margin - font_size))
            )
            text_clips.append(tc)
        except Exception as exc:
            logger.warning(
                "_build_subtitle_clips: failed to create TextClip for '%s': %s",
                text[:30], exc,
            )

    logger.info(f"🔒 PATCH 4A: Created {len(text_clips)} subtitle clips (method=label)")
    return text_clips


def _safe_close(clip) -> None:
    """Close a MoviePy clip without raising if it is already closed."""
    try:
        clip.close()
    except Exception:
        pass


# ===========================================================================
# 5. apply_transitions
# ===========================================================================

def apply_transitions(
    clips: List,
    transition_duration: float = 0.5,
    transition_type: str = "xfade",
    batch_size: int = 20,
) -> List:
    """Apply crossfade transitions between clips, using batched xfade for >20 clips.

    For ``len(clips) <= batch_size``:
        A single-pass xfade is applied across all clips.

    For ``len(clips) > batch_size``:
        Clips are split into batches of ``batch_size``.  Each batch is
        processed independently, then the batches themselves are joined
        with a crossfade.  This prevents the O(n²) memory growth that
        occurs when MoviePy builds a single chain of n nested composites.

    Transition anchor
    -----------------
    Each clip's *end* overlaps with the next clip's *start* by
    ``transition_duration`` seconds.  Because build_timeline already
    assigned non-overlapping absolute timestamps, the caller must
    shorten each clip by ``transition_duration / 2`` on each side
    **before** calling apply_transitions if sub-frame-accurate sync with
    the original timeline is required.  The function does not re-anchor
    to timeline timestamps — that responsibility belongs to
    assemble_video / build_timeline.

    Args:
        clips:              Ordered list of MoviePy clip objects.
        transition_duration: Duration of each crossfade overlap (seconds).
        transition_type:    Currently ``"xfade"`` (crossfade).  Reserved
                            for future transition types.
        batch_size:         Maximum clips per processing batch.  Clips
                            lists larger than this are batched to control
                            memory usage.

    Returns:
        A list containing one MoviePy clip per batch, joined by crossfades.
        If only one batch is needed the list contains exactly one element.

    Raises:
        ValueError: If ``clips`` is empty or ``transition_duration`` is
                    not positive.
        ImportError: If MoviePy is not installed.
    """
    if not clips:
        raise ValueError("apply_transitions: clips list must not be empty.")
    if transition_duration <= 0:
        raise ValueError(
            f"apply_transitions: transition_duration must be positive, got {transition_duration}."
        )

    try:
        from moviepy.editor import concatenate_videoclips  # noqa: PLC0415
    except ImportError as exc:
        raise ImportError(
            "apply_transitions requires MoviePy. Install it with: pip install moviepy"
        ) from exc

    if len(clips) == 1:
        return list(clips)  # nothing to transition

    n = len(clips)
    logger.info(
        "apply_transitions: %d clips, transition=%.2fs, batch_size=%d",
        n, transition_duration, batch_size,
    )

    if n > batch_size:
        # ------------------------------------------------------------------
        # Batched xfade for large clip lists
        # ------------------------------------------------------------------
        logger.info(
            "apply_transitions: %d clips exceed batch_size=%d — using batched xfade.",
            n, batch_size,
        )
        batches = _chunk_list(clips, batch_size)
        batch_results = []

        for batch_idx, batch in enumerate(batches):
            logger.debug(
                "apply_transitions: processing batch %d/%d (%d clips)",
                batch_idx + 1, len(batches), len(batch),
            )
            batch_result = _apply_xfade_single_pass(
                batch, transition_duration, concatenate_videoclips
            )
            batch_results.append(batch_result)

        if len(batch_results) == 1:
            return batch_results

        # Join batches with crossfades
        final = _apply_xfade_single_pass(
            batch_results, transition_duration, concatenate_videoclips
        )
        return [final]

    else:
        # ------------------------------------------------------------------
        # Single-pass xfade
        # ------------------------------------------------------------------
        result = _apply_xfade_single_pass(clips, transition_duration, concatenate_videoclips)
        return [result]


def _apply_xfade_single_pass(
    clips: List,
    transition_duration: float,
    concatenate_fn,
) -> object:
    """Apply crossfade transitions across a single list of clips.

    Uses MoviePy's ``crossfadein`` and the ``padding`` parameter of
    ``concatenate_videoclips`` to overlap adjacent clips.

    The first clip is unchanged.  Every subsequent clip receives a
    ``crossfadein(transition_duration)`` effect so that it fades in over
    the tail of the preceding clip.  ``concatenate_videoclips`` is called
    with ``padding=-transition_duration`` to position the overlapping
    region correctly without introducing silence or gaps.

    Args:
        clips:             Ordered list of MoviePy clip objects.
        transition_duration: Overlap duration in seconds.
        concatenate_fn:    ``moviepy.editor.concatenate_videoclips`` (passed
                           in to avoid redundant imports inside the loop).

    Returns:
        A single MoviePy clip with transitions applied.
    """
    if len(clips) == 1:
        return clips[0]

    # Validate that no clip is shorter than the transition
    processed = []
    for i, clip in enumerate(clips):
        dur = getattr(clip, "duration", 0.0)
        if dur <= transition_duration:
            logger.warning(
                "_apply_xfade_single_pass: clip %d duration %.3fs <= transition %.3fs; "
                "reducing transition to half the clip duration.",
                i, dur, transition_duration,
            )
            effective_td = dur * 0.4  # use 40 % of clip duration to stay safe
        else:
            effective_td = transition_duration

        if i == 0:
            # First clip: no crossfade-in needed
            processed.append(clip)
        else:
            # Apply crossfade-in effect; MoviePy composites the overlap automatically
            processed.append(clip.crossfadein(effective_td))

    composed = concatenate_fn(
        processed,
        padding=-transition_duration,
        method="compose",
    )
    return composed


def _chunk_list(lst: List, size: int) -> List[List]:
    """Split ``lst`` into consecutive chunks of at most ``size`` elements."""
    return [lst[i : i + size] for i in range(0, len(lst), size)]

# ===========================================================================
# CLASS WRAPPER (for orchestrator compatibility)
# ===========================================================================

class TimelineEngine:
    """
    Thin wrapper around functional timeline system
    """

    def build(self, scenes, audio_duration, intro_duration=0.0, fps=30):
        return build_timeline(
            scenes=scenes,
            audio_duration=audio_duration,
            intro_duration=intro_duration,
            fps=fps,
        )

    def validate(self, timeline, clips):
        return validate_timeline(timeline, clips)

    def assemble(
        self,
        timeline,
        clips,
        audio_path,
        subtitles=None,
        output_path=None,
    ):
        return assemble_video(
            timeline=timeline,
            clips=clips,
            audio_path=audio_path,
            subtitles=subtitles,
            output_path=output_path,
        )

    def fix_duration(self, clip, target_duration):
        return fix_clip_duration(clip, target_duration)

    def apply_transitions(self, clips, duration=0.5):
        return apply_transitions(clips, transition_duration=duration)

# ===========================================================================
# Module-level convenience
# ===========================================================================

__all__ = [
    # Data classes
    "SceneEntry",
    "Timeline",
    "ValidationReport",
    "AssemblyResult",
    # Core functions
    "build_timeline",
    "fix_clip_duration",
    "validate_timeline",
    "assemble_video",
    "apply_transitions",
    "TimelineEngine",
]