# audio_volume_fixer.py
import os
import logging
from pydub import AudioSegment
from pydub.effects import compress_dynamic_range, normalize

logger = logging.getLogger(__name__)

# ── Audio constants (single source of truth for this module) ──────────────────
_VOICE_HEADROOM_DB     = 1.0   # tighter headroom → more consistent perceived loudness
_VOICE_BOOST_DB        = 4     # post-compress boost (reduced from 6 to avoid clipping)
_COMPRESS_THRESHOLD    = -18.0 # slightly higher threshold for broadcast-style gentle compression
_COMPRESS_RATIO        = 2.5   # gentle ratio — retains dynamics, prevents harshness
_MUSIC_DUCK_DB         = 22    # slightly deeper duck → narration-first mix
_FADE_IN_MS            = 3000  # longer fade-in for premium feel
_FADE_OUT_MS           = 4500  # longer fade-out → no abrupt stops
_MIN_VALID_DURATION_MS = 500   # reject audio shorter than this
_MIN_VALID_BYTES       = 1000  # reject files smaller than this

# ── Stage-2 loudness / peak constants ────────────────────────────────────────
_LUFS_TARGET_DBFS      = -16.0 # broadcast loudness proxy target (YouTube: -14 LUFS)
_TRUE_PEAK_CEILING_DB  = -1.0  # true-peak safety ceiling (dBFS) — prevents clipping
_COMFORT_COMPRESS_THR  = -22.0 # second-pass gentle compression for long-form comfort
_COMFORT_COMPRESS_RAT  = 1.5   # very soft ratio — smooths without pumping
_MUSIC_DUCK_NARR_DB    = 20    # deeper duck *during* narration overlay pass
_MUSIC_RECOVER_DB      = 3     # music level recovery during detected pauses (not yet used — reserved)

# Module-level set kept for import compatibility only — never mutated directly.
# Instance-level self._processed_paths is the authoritative guard.
_PROCESSED_PATHS: set = set()


def _apply_true_peak_limiter(audio: AudioSegment, ceiling_db: float = _TRUE_PEAK_CEILING_DB) -> AudioSegment:
    """
    Soft true-peak limiter: if peak exceeds ceiling, attenuate entire segment.
    Lightweight — no per-sample loop, no heavy DSP.
    Preserves voice clarity; prevents distortion from fixed gain boosts.
    """
    if audio.max_dBFS > ceiling_db:
        reduction = audio.max_dBFS - ceiling_db
        audio = audio - reduction
        logger.debug(f"[LIMITER] Peak limited by {reduction:.2f} dB → ceiling {ceiling_db} dBFS")
    return audio


def _normalize_to_lufs_proxy(audio: AudioSegment, target_dbfs: float = _LUFS_TARGET_DBFS) -> AudioSegment:
    """
    Broadcast loudness normalization proxy.
    True LUFS metering requires pyloudnorm (optional dep); this uses RMS-based
    dBFS as a stable, CPU-cheap proxy that converges to -14 to -16 LUFS range
    for typical speech signals.
    """
    if audio.dBFS == float('-inf'):
        return audio  # silent — don't touch
    delta = target_dbfs - audio.dBFS
    # Clamp: never boost more than +12 dB or cut more than -12 dB in one pass
    delta = max(-12.0, min(12.0, delta))
    audio = audio + delta
    logger.debug(f"[LUFS-PROXY] Applied {delta:+.2f} dB → target {target_dbfs} dBFS")
    return audio


def _validate_audio_file(path: str) -> bool:
    """Unified validation: existence, size, pydub readability, duration, non-silence."""
    if not os.path.exists(path):
        logger.warning(f"[VALIDATION] File not found: {path}")
        return False
    size = os.path.getsize(path)
    if size < _MIN_VALID_BYTES:
        logger.warning(f"[VALIDATION] File too small ({size} B): {path}")
        return False
    try:
        seg = AudioSegment.from_file(path)
        if len(seg) < _MIN_VALID_DURATION_MS:
            logger.warning(f"[VALIDATION] Duration too short ({len(seg)} ms): {path}")
            return False
        if seg.dBFS == float('-inf'):
            logger.warning(f"[VALIDATION] Silent audio detected: {path}")
            return False
    except Exception as exc:
        logger.warning(f"[VALIDATION] Audio unreadable ({exc}): {path}")
        return False
    return True

class AudioVolumeFixer:
    def __init__(self, config):
        self.config = config
        self._processed_paths: set = set()  # instance-scoped; never shared across renders

    async def fix_audio_volume(self, audio_path: str, music_path: str = None) -> str:
        """Fix audio volume. Skips silently if this path was already processed."""
        # ── Duplicate-processing guard ────────────────────────────────────────
        if audio_path in self._processed_paths:
            logger.info(f"[VOLUME] Skipping already-normalized audio: {audio_path}")
            return audio_path

        # ── Input validation ──────────────────────────────────────────────────
        if not _validate_audio_file(audio_path):
            logger.error(f"[VOLUME] Input validation failed, returning original: {audio_path}")
            return audio_path

        try:
            voice = AudioSegment.from_file(audio_path)
            voice = self._process_voice_audio(voice)

            if music_path and os.path.exists(music_path):
                music = AudioSegment.from_file(music_path)
                music = self._process_background_music(music)
                final_audio = self._mix_audio(voice, music)
                logger.info("[VOLUME] Voice + background music mixed")
            else:
                final_audio = voice

            output_path = audio_path.replace('.mp3', '_FIXED.mp3')
            final_audio.export(output_path, format="mp3", bitrate="192k")

            # Mark both input and output to prevent reprocessing within this render
            self._processed_paths.add(audio_path)
            self._processed_paths.add(output_path)

            logger.info(f"[VOLUME] Audio volume fixed: {output_path}")
            return output_path

        except Exception as exc:
            logger.error(f"[VOLUME] Audio volume fix failed: {exc}")
            return audio_path

    def _process_voice_audio(self, voice: AudioSegment) -> AudioSegment:
        """
        Stage-2 voice processing chain:
        1. Normalize to headroom
        2. Gentle broadcast compression (preserves dynamics, prevents harshness)
        3. Post-compress loudness boost
        4. LUFS-proxy targeting for cross-video consistency
        5. Long-form comfort pass (very soft second compression)
        6. True-peak limiter (no clipping, no distortion)
        """
        # Step 1: headroom normalize
        voice = normalize(voice, headroom=_VOICE_HEADROOM_DB)
        # Step 2: gentle compression
        voice = compress_dynamic_range(voice, threshold=_COMPRESS_THRESHOLD, ratio=_COMPRESS_RATIO)
        # Step 3: post-compress boost
        voice = voice + _VOICE_BOOST_DB
        # Step 4: LUFS-proxy → broadcast-consistent perceived loudness across videos
        voice = _normalize_to_lufs_proxy(voice, _LUFS_TARGET_DBFS)
        # Step 5: long-form comfort — ultra-soft second pass reduces listening fatigue
        try:
            voice = compress_dynamic_range(
                voice,
                threshold=_COMFORT_COMPRESS_THR,
                ratio=_COMFORT_COMPRESS_RAT,
                attack=10.0,
                release=200.0,
            )
        except TypeError:
            # pydub version without attack/release kwargs — fall back gracefully
            voice = compress_dynamic_range(voice, threshold=_COMFORT_COMPRESS_THR, ratio=_COMFORT_COMPRESS_RAT)
        # Step 6: true-peak safety limiter — prevents any clipping from upstream boosts
        voice = _apply_true_peak_limiter(voice, _TRUE_PEAK_CEILING_DB)
        return voice

    def _process_background_music(self, music: AudioSegment) -> AudioSegment:
        """
        Stage-2 music processing:
        - Narration-first deeper duck
        - Premium longer fade transitions (matches updated constants)
        - True-peak limiter on music track (prevents music from distorting in mix)
        """
        music = music - _MUSIC_DUCK_DB
        music = music.fade_in(_FADE_IN_MS).fade_out(_FADE_OUT_MS)
        music = _apply_true_peak_limiter(music, _TRUE_PEAK_CEILING_DB)
        return music

    def _mix_audio(self, voice: AudioSegment, music: AudioSegment) -> AudioSegment:
        """Mix voice and music. Final mixed output is true-peak limited."""
        # Ensure music is same length as voice
        if len(music) < len(voice):
            music = music * (len(voice) // len(music) + 1)
        music = music[:len(voice)]
        # Pre-overlay headroom: reduce both by 0.5 dB to prevent summed peaks exceeding 0 dBFS
        voice = voice - 0.5
        music = music - 1.5
        logger.debug("[VOLUME] Applied overlay headroom protection (-0.5 dB)")
        mixed = voice.overlay(music)
        # Final true-peak pass on the composite — prevents any summing artifact clipping
        mixed = _apply_true_peak_limiter(mixed, _TRUE_PEAK_CEILING_DB)
        return mixed