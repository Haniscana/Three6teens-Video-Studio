import os
import json
import hashlib
import asyncio
import logging
import tempfile
import random
import re as _re
import numpy as np
from gtts import gTTS
from pydub import AudioSegment
from pydub.effects import low_pass_filter
from john_video_package.core.models import VoiceOption

logger = logging.getLogger(__name__)

# ── TTS constants ─────────────────────────────────────────────────────────────
_SILENCE_LEAD_MS      = 50   # brief lead silence before speech
_TTS_VOICE_BOOST_DB   = 3    # light TTS-level gain; full normalization is downstream
_TTS_VERIFY_MIN_BYTES = 1000 # minimum valid audio file size (bytes)
# Timeouts now scale with script word count — flat values always fail on long scripts.
# Formula: BASE + (words / throughput_estimate). Ceiling: 300s.
_EDGE_TTS_BASE_S        = 20
_EDGE_TTS_WORDS_PER_S   = 12  # Real-world Edge TTS throughput ~10–12 words/sec including network latency.
_GOOGLE_TTS_BASE_S      = 20
_GOOGLE_TTS_WORDS_PER_S = 60   # conservative — blocking call in executor
_OPENAI_TTS_BASE_S      = 25
_OPENAI_TTS_WORDS_PER_S = 60
_TTS_MAX_TIMEOUT_S      = 300


def _calc_tts_timeout(text: str, base_s: int, words_per_s: int) -> int:
    words = len(text.split())
    return min(base_s + int(words / words_per_s), _TTS_MAX_TIMEOUT_S)
# ── Word-boundary sidecar: single-stream subtitle sync ───────────────────────
# Edge TTS emits WordBoundary events on the SAME stream that produces the audio.
# Capturing them here (instead of re-synthesizing the script a second time in the
# subtitle stage) guarantees the karaoke timeline belongs to the exact narration
# file that gets muxed: same voice, same failover result, same prosody, same
# stream. It also removes a second full-length network synthesis whose fixed
# timeout was the reason karaoke fell back to SRT on long scripts.
_WORD_EVENTS_VERSION = 1


def word_events_sidecar_path(audio_path) -> str:
    """narration.wav -> narration.words.json (same folder)."""
    return os.path.splitext(str(audio_path))[0] + ".words.json"


def _text_fingerprint(text: str) -> str:
    return hashlib.sha1((text or "").encode("utf-8")).hexdigest()


def remove_word_events(audio_path) -> None:
    """Delete a stale sidecar (called before every synthesis)."""
    try:
        os.remove(word_events_sidecar_path(audio_path))
    except FileNotFoundError:
        pass
    except OSError as exc:
        logger.debug("[TTS] Could not remove stale word-events sidecar: %s", exc)


def save_word_events(audio_path, events, audio_duration_ms, voice, text) -> str:
    """Atomically write the sidecar. events = [{"word","start_ms","dur_ms"}, ...]
    already expressed on the FINAL narration.wav timeline."""
    path = word_events_sidecar_path(audio_path)
    payload = {
        "version": _WORD_EVENTS_VERSION,
        "voice": voice,
        "text_sha1": _text_fingerprint(text),
        "text_words": len((text or "").split()),
        "audio_duration_ms": float(audio_duration_ms),
        "events": events,
    }
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh)
    os.replace(tmp, path)
    return path


def load_word_events(audio_path, expected_text=None):
    """Return the validated sidecar dict, or None if missing / stale / implausible.
    Never raises. Validation is content-based (text hash, coverage, duration),
    not mtime-based, so an in-place re-encode of the wav does not silently
    disable it (the caller still compares against the real file duration)."""
    path = word_events_sidecar_path(audio_path)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    try:
        if data.get("version") != _WORD_EVENTS_VERSION:
            return None
        if expected_text is not None and data.get("text_sha1") != _text_fingerprint(expected_text):
            logger.warning("[TTS] Word-events sidecar text mismatch - ignoring stale sidecar")
            return None
        ev = data.get("events")
        dur_ms = float(data.get("audio_duration_ms", 0.0))
        if not isinstance(ev, list) or not ev or dur_ms <= 0:
            return None
        clean = []
        for e in ev:
            s, d = float(e["start_ms"]), float(e["dur_ms"])
            if not (s >= 0 and d >= 0) or s != s or d != d:
                return None
            clean.append({"word": str(e["word"]), "start_ms": s, "dur_ms": d})
        clean.sort(key=lambda x: x["start_ms"])
        words = int(data.get("text_words", 0))
        if words and len(clean) < 0.5 * words:
            logger.warning("[TTS] Word-events sidecar covers %d/%d words - ignoring", len(clean), words)
            return None
        last_end = clean[-1]["start_ms"] + clean[-1]["dur_ms"]
        if last_end > dur_ms + 1500 or last_end < dur_ms - 5000:
            logger.warning("[TTS] Word-events end (%.1fs) does not match audio (%.1fs) - ignoring",
                           last_end / 1000, dur_ms / 1000)
            return None
        data["events"] = clean
        data["audio_duration_ms"] = dur_ms
        return data
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


async def _stream_edge_with_word_events(edge_tts_mod, text, voice, rate, pitch, mp3_path):
    """One Edge stream -> mp3 on disk + WordBoundary events (start/dur in ms, raw
    stream timeline). Replaces communicate.save() so audio and timing come from
    the very same synthesis."""
    try:
        communicate = edge_tts_mod.Communicate(text, voice, rate=rate, pitch=pitch,
                                               boundary="WordBoundary")
    except TypeError:  # very old edge_tts: no boundary kwarg (WordBoundary was default)
        communicate = edge_tts_mod.Communicate(text, voice, rate=rate, pitch=pitch)
    events = []
    with open(mp3_path, "wb") as fh:
        async for message in communicate.stream():
            _t = message.get("type")
            if _t == "audio":
                fh.write(message["data"])
            elif _t == "WordBoundary":
                events.append({
                    "word": message.get("text", ""),
                    "start_ms": float(message.get("offset", 0)) / 10000.0,  # 100-ns ticks
                    "dur_ms": float(message.get("duration", 0)) / 10000.0,
                })
    return events

# ── Stage-2: Natural pause constants (ms) ────────────────────────────────────
_PAUSE_PERIOD_MS       = 150   # sentence end "."
_PAUSE_COMMA_MS        = 0   # comma ","
_PAUSE_QUESTION_MS     = 150   # question "?" — slightly contemplative
_PAUSE_EXCLAIM_MS      = 120   # exclamation "!" — dramatic beat
_PAUSE_ELLIPSIS_MS     = 200   # "..." — dramatic emphasis
_PAUSE_JITTER_MS       = 60    # ±random jitter per pause for naturalness

# ── Stage-2: Breath simulation constants ─────────────────────────────────────
_BREATH_PROB           = 0.12  # PATCH: reduced from 0.30 — high values caused mid-word silence artifacts
_BREATH_DURATION_MS    = 120   # subtle breath length
_BREATH_VOLUME_DB      = -38   # very quiet — not creepy, just present

# ── Stage-2: Harshness reduction ─────────────────────────────────────────────
_HARSH_LOWPASS_HZ      = 9500  # soft high-shelf cut — removes TTS edge, keeps clarity

# ── Stage-2: Expanded Edge TTS voice pools ───────────────────────────────────
# Curated by category. Priority order within each list = preferred → fallback.
_VOICE_POOLS = {
    "medical_educational": [
        "en-US-ChristopherNeural",   # calm, professional, trustworthy
        "en-US-GuyNeural",           # neutral, clear, documentary feel
        "en-GB-RyanNeural",          # warm British authority
        "en-US-DavisNeural",         # modern, intelligent
        "en-AU-WilliamNeural",       # measured, credible
    ],
    # FORENSIC FIX: Previous patch added the comment but left Ryan at position 0.
    # Christopher is now truly first; Ryan is position 1 so cooldown rotation applies.
    "spiritual": [
        "en-US-ChristopherNeural",
        "en-GB-RyanNeural",
        "en-IE-ConnorNeural",        # gentle Irish cadence, reverent
        "en-US-GuyNeural",
    ],
    "history_mystery": [
        "en-GB-RyanNeural",          # cinematic British
        "en-US-GuyNeural",           # documentary gravitas
        "en-AU-WilliamNeural",
        "en-US-ChristopherNeural",
    ],
    "motivational": [
        "en-US-DavisNeural",         # energetic, persuasive
        "en-US-ChristopherNeural",
        "en-US-GuyNeural",
        "en-GB-RyanNeural",
    ],
    "technology": [
        "en-US-GuyNeural",           # modern, precise
        "en-US-DavisNeural",
        "en-GB-LibbyNeural",         # clean, intelligent
        "en-US-ChristopherNeural",
    ],
    "default": [
        "en-US-ChristopherNeural",
        "en-GB-RyanNeural",
        "en-US-GuyNeural",
    ],
}

# Cross-video rotation tracker (module-level, resets per process — sufficient for monotony prevention)
_voice_recent_uses: dict = {}  # voice_name → last-used call counter
_voice_call_counter: int = 0
_VOICE_COOLDOWN_CALLS = 3      # don't reuse same voice within N generate_speech calls
# ── PATCH 1-2: Canonical voice alias map ─────────────────────────────────────
# Maps user-facing aliases (strings, VoiceOption values) → provider voice IDs.
# This is the SINGLE source of truth. Category router MUST NOT override an
# explicitly requested voice.
_VOICE_ALIAS_MAP: dict = {
    # Explicit string aliases (case-insensitive keys; resolve at lookup time)
    "christopher":  "en-US-ChristopherNeural",
    "brian":        "en-GB-RyanNeural",
    "ryan":         "en-GB-RyanNeural",
    "emma":         "en-GB-LibbyNeural",
    "libby":        "en-GB-LibbyNeural",
    "guy":          "en-US-GuyNeural",
    "matthew":      "en-US-GuyNeural",
    "davis":        "en-US-DavisNeural",
    "david":        "en-US-DavisNeural",
    "andrew":       "en-US-AndrewNeural",
    "eric":         "en-US-EricNeural",
    "jennifer":     "en-US-JennyNeural",
    "jenny":        "en-US-JennyNeural",
    "joanna":       "en-US-AriaNeural",
    "aria":         "en-US-AriaNeural",
    "amy":          "en-GB-SoniaNeural",
    "sonia":        "en-GB-SoniaNeural",
    "william":      "en-AU-WilliamNeural",
    "connor":       "en-IE-ConnorNeural",
}

# Per-voice failure cooldown cache: voice_id → expiry_epoch_seconds (PATCH 4)
_voice_failure_cache: dict = {}   # {voice_id: expiry_timestamp}
_VOICE_FAILURE_COOLDOWN_S = 120   # 2-minute cooldown per failed voice


def _resolve_explicit_voice(voice) -> str | None:
    """
    Resolve a user-supplied voice (VoiceOption enum or plain string) to a
    provider voice ID using _VOICE_ALIAS_MAP.
    Returns None if the input is falsy or unrecognised — callers treat None
    as "no explicit voice requested, use category routing".
    """
    if voice is None:
        return None
    # Try enum map first (VoiceOption)
    from john_video_package.core.models import VoiceOption as _VO
    _ENUM_MAP = {
        _VO.CHRISTOPHER: "en-US-ChristopherNeural",
        _VO.BRIAN:       "en-GB-RyanNeural",
        _VO.EMMA:        "en-GB-LibbyNeural",
    }
    if isinstance(voice, _VO):
        return _ENUM_MAP.get(voice, "en-US-ChristopherNeural")
    # Plain string: normalise and look up
    key = str(voice).strip().lower()
    if not key:
        return None
    # Direct alias hit
    if key in _VOICE_ALIAS_MAP:
        return _VOICE_ALIAS_MAP[key]
    # Already a full provider ID (e.g. "en-US-ChristopherNeural")
    if key.startswith("en-") and "neural" in key:
        return str(voice).strip()
    return None


def _is_voice_on_cooldown(voice_id: str) -> bool:
    """PATCH 4: Return True if voice_id is in the failure cooldown window."""
    import time as _time
    expiry = _voice_failure_cache.get(voice_id)
    if expiry is None:
        return False
    if _time.monotonic() < expiry:
        logger.debug(f"[TTS-COOLDOWN] Voice {voice_id} still on cooldown")
        return True
    # Expired — remove
    del _voice_failure_cache[voice_id]
    return False


def _mark_voice_failed(voice_id: str) -> None:
    """PATCH 4: Put voice_id into cooldown for _VOICE_FAILURE_COOLDOWN_S seconds."""
    import time as _time
    _voice_failure_cache[voice_id] = _time.monotonic() + _VOICE_FAILURE_COOLDOWN_S
    logger.warning(f"[TTS-COOLDOWN] Voice {voice_id} marked failed — cooldown {_VOICE_FAILURE_COOLDOWN_S}s")


def _infer_voice_category(text: str) -> str:
    """Lightweight keyword-based category inference. No LLM, no heavy NLP."""
    t = text.lower()
    if any(w in t for w in ["pray", "god", "faith", "spiritual", "soul", "sacred", "worship", "holy", "scripture"]):
        return "spiritual"
    if any(w in t for w in ["history", "ancient", "mystery", "investigate", "century", "discovered", "secret", "hidden"]):
        return "history_mystery"
    if any(w in t for w in ["motivation", "success", "achieve", "goal", "overcome", "inspire", "potential", "mindset"]):
        return "motivational"
    if any(w in t for w in ["tech", "software", "algorithm", "digital", "ai ", "machine", "code", "data", "cyber"]):
        return "technology"
    return "medical_educational"  # safe default for medical/educational content


def _select_best_voice(text: str, requested_voice_str: str = None) -> str:
    """
    Pick best voice from pool for text category.
    PATCH 2: If requested_voice_str is set (explicit user request), it is
    returned directly — category routing is SKIPPED entirely.
    Rotation/cooldown logic applies only to category-routed voices.
    """
    global _voice_call_counter
    _voice_call_counter += 1

    # ── STRICT CONTRACT: explicit voice bypasses category routing ────────────
    if requested_voice_str:
        logger.info(f"[TTS-VOICE] Explicit voice requested — skipping category routing → {requested_voice_str}")
        return requested_voice_str

    # ── Category routing (only when NO explicit voice is provided) ───────────
    category = _infer_voice_category(text)
    pool = _VOICE_POOLS.get(category, _VOICE_POOLS["default"])
    logger.info(f"[TTS-VOICE] Category={category} → pool={pool}")

    # Filter out recently used voices (cooldown) AND failure-cached voices
    available = [
        v for v in pool
        if (_voice_call_counter - _voice_recent_uses.get(v, 0)) > _VOICE_COOLDOWN_CALLS
        and not _is_voice_on_cooldown(v)
    ]
    if not available:
        # All on rotation cooldown — still honour failure cooldown
        available = [v for v in pool if not _is_voice_on_cooldown(v)]
    if not available:
        available = pool  # all failed recently; let retries sort it out

    chosen = available[0]  # first = highest priority available
    _voice_recent_uses[chosen] = _voice_call_counter
    logger.info(f"[TTS-VOICE] Category={category} → selected voice={chosen}")
    return chosen


def _infer_emotion(text: str) -> str:
    """
    Infer emotional tone from script text for pacing modulation.
    Returns: 'warning' | 'hopeful' | 'dramatic' | 'urgent' | 'educational'
    """
    t = text.lower()
    if any(w in t for w in ["warning", "danger", "risk", "caution", "serious", "critical", "never", "avoid"]):
        return "warning"
    if any(w in t for w in ["hope", "heal", "recover", "better", "improve", "success", "thrive", "positive"]):
        return "hopeful"
    if any(w in t for w in ["urgent", "immediately", "emergency", "now", "quickly", "fast", "hurry"]):
        return "urgent"
    if any(w in t for w in ["discover", "reveal", "mystery", "shocking", "truth", "hidden", "secret"]):
        return "dramatic"
    return "educational"


def _build_natural_pause(base_ms: int) -> AudioSegment:
    """Return a silence segment with slight random jitter for naturalness."""
    jitter = random.randint(-_PAUSE_JITTER_MS, _PAUSE_JITTER_MS)
    duration = max(80, base_ms + jitter)
    return AudioSegment.silent(duration=duration)


def _build_breath_segment() -> AudioSegment:
    """
    Generate a subtle synthetic breath.
    Uses very-low-amplitude white-noise burst shaped with fast fade — not creepy.
    CPU-safe: pydub WhiteNoise is a simple generator.
    """
    try:
        from pydub.generators import WhiteNoise
        breath = WhiteNoise().to_audio_segment(duration=_BREATH_DURATION_MS)
        breath = low_pass_filter(breath,
                                 700)  # FORENSIC FIX: narrower LP (was 800Hz) — less broadband static, more "air" character
        breath = breath + _BREATH_VOLUME_DB
        breath = breath.fade_in(40).fade_out(
            80)  # FORENSIC FIX: longer fades (was 30/60) — mimics natural exhalation curve
        return breath
    except Exception:
        return AudioSegment.silent(duration=_BREATH_DURATION_MS)  # silence always safer than a bad noise burst

def _equal_power_append(base: AudioSegment, segment: AudioSegment, xfade_ms: int) -> AudioSegment:
    """
    Append `segment` onto `base` using an equal-power (cosine) crossfade.

    pydub's built-in append() uses a linear crossfade, which passes through
    zero when the two chunks have opposite phase at the join — producing an
    audible blip/click/mute at every splice boundary.

    Equal-power crossfade keeps the combined energy constant through the
    transition: gain_out = cos(t·π/2), gain_in = sin(t·π/2).  The RMS at
    any point in the overlap = √(cos²+sin²) · original_RMS = original_RMS.
    No zero-crossing, no blip.
    """
    if xfade_ms <= 0 or len(base) < xfade_ms or len(segment) < xfade_ms:
        return base + segment  # too short — hard join is safe here

    xfade_samples = int(xfade_ms * base.frame_rate / 1000)
    n_channels = base.channels
    sample_width = base.sample_width

    # Extract overlap regions as numpy float arrays
    base_arr = np.array(base[-xfade_ms:].get_array_of_samples(), dtype=np.float64)
    seg_arr  = np.array(segment[:xfade_ms].get_array_of_samples(), dtype=np.float64)

    # Trim to same length (in case of rounding)
    min_len = min(len(base_arr), len(seg_arr))
    base_arr = base_arr[:min_len]
    seg_arr  = seg_arr[:min_len]

    # Equal-power envelope
    t = np.linspace(0.0, 1.0, min_len // n_channels, endpoint=False)
    gain_out = np.cos(t * (np.pi / 2.0))
    gain_in  = np.sin(t * (np.pi / 2.0))
    if n_channels == 2:
        gain_out = np.repeat(gain_out, 2)
        gain_in  = np.repeat(gain_in,  2)
    gain_out = gain_out[:min_len]
    gain_in  = gain_in[:min_len]

    # Blend and clip to int16 range
    blended = (base_arr * gain_out + seg_arr * gain_in)
    max_val = float(2 ** (8 * sample_width - 1) - 1)
    blended = np.clip(blended, -max_val, max_val).astype(np.int16)

    # Re-wrap as AudioSegment
    import array as _array
    blended_seg = base._spawn(
        _array.array(base.array_type, blended),
        overrides={"frame_rate": base.frame_rate, "channels": n_channels,
                   "sample_width": sample_width}
    )

    # Assemble: base (minus overlap) + blended + segment (minus overlap)
    result = base[:-xfade_ms] + blended_seg + segment[xfade_ms:]
    return result


# ── Stage-2: Prosody tuning by category (replaces splice-based pause injection) ──
_PROSODY_BY_CATEGORY: dict = {
    "medical_educational": ("-8%",  "-1Hz"),
    "spiritual":           ("-12%", "-2Hz"),
    "history_mystery":     ("-6%",  "-1Hz"),
    "motivational":        ("+3%",  "+1Hz"),
    "technology":          ("-4%",  "+0Hz"),
    "default":             ("-6%",  "+0Hz"),
}

def _get_prosody_for_category(category: str) -> tuple[str, str]:
    """Return (rate, pitch) Edge TTS prosody strings for the given category."""
    return _PROSODY_BY_CATEGORY.get(category, _PROSODY_BY_CATEGORY["default"])

def _normalize_prosody_value(value: str) -> str:
    """
    Guarantee a rate/pitch string carries an explicit sign before it reaches
    edge_tts.Communicate(). edge_tts validates these with a strict regex that
    rejects an unsigned "0Hz"/"0%" outright (this is exactly what caused every
    voice in the Edge TTS failover chain to fail identically on 2026-06-26).
    This is a defensive normalization, not a replacement for keeping the table
    correct — it just makes a future unsigned entry fail safe instead of fail loud.
    """
    if not value:
        return value
    return value if value[0] in ("+", "-") else f"+{value}"


def _validate_prosody_table() -> None:
    """Load-time sanity check: catch a malformed (unsigned) prosody entry at
    import time in dev, instead of three TTS providers deep into a real run."""
    for _cat, (_rate, _pitch) in _PROSODY_BY_CATEGORY.items():
        for _label, _val in (("rate", _rate), ("pitch", _pitch)):
            if not _val or _val[0] not in ("+", "-"):
                logger.warning(
                    "[TTS-PROSODY] category=%s %s=%r is missing a sign prefix — "
                    "edge_tts will reject this at runtime unless normalized",
                    _cat, _label, _val,
                )


_validate_prosody_table()


def _inject_natural_pauses_and_breath(audio: AudioSegment, text: str) -> AudioSegment:

    # Extract boundary events from text: (char_index, pause_ms, try_breath)
    boundaries = []
    for m in _re.finditer(r'([.!?,]|\.\.\.)', text):
        punct = m.group(0)
        char_pos = m.start()
        if punct == '...':
            boundaries.append((char_pos, _PAUSE_ELLIPSIS_MS, True))
        elif punct == '.':
            boundaries.append((char_pos, _PAUSE_PERIOD_MS, True))
        elif punct == '?':
            boundaries.append((char_pos, _PAUSE_QUESTION_MS, True))
        elif punct == '!':
            boundaries.append((char_pos, _PAUSE_EXCLAIM_MS, False))
        elif punct == ',':
            boundaries.append((char_pos, _PAUSE_COMMA_MS, False))

    if not boundaries:
        return audio

    total_chars = max(len(text), 1)
    audio_duration_ms = len(audio)
    result = AudioSegment.silent(duration=0)
    prev_ms = 0

    # Minimum slice gap — prevents inserting pauses into sub-250ms slices
    # which are almost certainly mid-word in medical content.
    _MIN_SLICE_MS = 350

    # Crossfade length for each splice (ms).
    # FORENSIC ROOT CAUSE: pydub's + operator uses crossfade=0 (hard cut).
    # A hard cut on a non-zero waveform sample creates a click/pop artifact.
    # For a 5-min script this produces ~195 hard cuts = ~195 potential glitch points.
    # A 10 ms crossfade is inaudible as a pause change but eliminates the click.
    _SPLICE_XFADE_MS = 30

    for char_pos, pause_ms, try_breath in boundaries:
        # Estimate time position proportionally
        target_ms = int((char_pos / total_chars) * audio_duration_ms)
        target_ms = max(prev_ms, min(target_ms, audio_duration_ms))

        # ── PATCH: find nearest quiet region to avoid cutting mid-word ──
        # FORENSIC FIX: wider probe (40ms vs 20ms) spans full pitch periods at low F0,
        # preventing the scanner from landing inside a consonant closure.
        # Wider search window (±200ms vs ±120ms) handles cases where the proportional
        # estimate is off by >100ms on fast-spoken passages.
        # Smoothed RMS (3-sample average) prevents a single outlier quiet window winning.
        _SEARCH_WINDOW_MS = 200
        _PROBE_MS = 40
        _STEP_MS = 5

        start_ms = max(prev_ms + 1, target_ms - _SEARCH_WINDOW_MS)
        end_ms = min(audio_duration_ms - _PROBE_MS, target_ms + _SEARCH_WINDOW_MS)

        rms_scores = []
        for ms in range(start_ms, end_ms, _STEP_MS):
            chunk = audio[ms: ms + _PROBE_MS]
            if len(chunk) < _PROBE_MS // 2:
                break
            rms_scores.append((ms, float(chunk.rms)))

        if rms_scores:
            # 3-sample smoothed RMS to avoid outlier transient dips
            smoothed = []
            for i, (ms, rms) in enumerate(rms_scores):
                neighbours = rms_scores[max(0, i - 1): i + 2]
                avg = sum(r for _, r in neighbours) / len(neighbours)
                smoothed.append((ms, avg))
            best_ms, best_rms = min(smoothed, key=lambda x: x[1])
            correction_ms = best_ms - target_ms
            logger.debug(
                "[SPLICE] char=%d estimated_ms=%d best_ms=%d correction_ms=%+d tail_rms=%.0f",
                char_pos, target_ms, best_ms, correction_ms, best_rms,
            )
            target_ms = best_ms
        # else: degenerate range — keep proportional estimate as-is
        # Skip boundary if the slice would be too short
        if target_ms - prev_ms < _MIN_SLICE_MS:
            continue

        if target_ms > prev_ms:
            chunk = audio[prev_ms:target_ms]
            # FORENSIC FIX: use equal-power crossfade instead of linear append
            # to eliminate click artifacts at every splice point.
            result = _equal_power_append(result, chunk, _SPLICE_XFADE_MS)
            prev_ms = target_ms

            # Insert pause first (silence — hard join is fine, silence has no waveform)
            if pause_ms > 0:
                result = result + _build_natural_pause(pause_ms)

            # FORENSIC FIX: breath inserted AFTER silence (was before).
            # Placing breath after the gap means it cannot land at a splice boundary,
            # eliminating the case where a noise burst at a phoneme join resembles
            # microphone handling noise.
            if try_breath and random.random() < _BREATH_PROB:
                result = result + _build_breath_segment()

    # Append remainder
    # Append remainder
    if prev_ms < audio_duration_ms:
        remainder = audio[prev_ms:]
        result = _equal_power_append(result, remainder, _SPLICE_XFADE_MS)

    return result


def _apply_harshness_reduction(audio: AudioSegment) -> AudioSegment:
    """
    Light high-frequency roll-off to soften TTS artifacts.
    Preserves voice clarity; removes edge/harshness above ~9.5 kHz.
    CPU-safe: single low_pass_filter call.
    """
    try:
        return low_pass_filter(audio, _HARSH_LOWPASS_HZ)
    except Exception as exc:
        logger.debug(f"[TTS] Harshness reduction skipped: {exc}")
        return audio

def _declick_audio(audio: AudioSegment, fade_ms: int = 3) -> AudioSegment:
    """
    Apply a brief fade-in and fade-out to the whole decoded TTS segment.
    This eliminates any residual boundary click from MP3 decoder flush that
    survived the head/tail trim — costs nothing perceptually on a 4+ minute
    narration.
    """
    if len(audio) <= fade_ms * 2:
        return audio
    return audio.fade_in(fade_ms).fade_out(fade_ms)


class ProfessionalTTSEngine:
    def __init__(self, config):
        self.config = config
        # Legacy voice_mapping preserved for backward compatibility (direct VoiceOption lookup)
        self.voice_mapping = {
            VoiceOption.CHRISTOPHER: "en-US-ChristopherNeural",
            VoiceOption.BRIAN: "en-GB-RyanNeural",
            VoiceOption.EMMA: "en-GB-LibbyNeural"
        }

    async def generate_speech(self, text: str, output_path: str, voice: VoiceOption) -> str:
        """
        PATCH 1: Voice is threaded as the original user-supplied value through the
        entire pipeline. _resolve_explicit_voice() handles all alias/enum resolution
        inside _generate_edge_tts — no silent override at this level.
        """
        try:
            logger.info(f"[TTS] generate_speech: requested_voice={voice!r} output={output_path}")

            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            remove_word_events(output_path)  # never let a stale sidecar describe new audio

            _edge_timeout = _calc_tts_timeout(text, _EDGE_TTS_BASE_S, _EDGE_TTS_WORDS_PER_S)
            _google_timeout = _calc_tts_timeout(text, _GOOGLE_TTS_BASE_S, _GOOGLE_TTS_WORDS_PER_S)
            _openai_timeout = _calc_tts_timeout(text, _OPENAI_TTS_BASE_S, _OPENAI_TTS_WORDS_PER_S)
            logger.info(
                "[TTS] Script: %d words | timeouts edge=%ds google=%ds openai=%ds",
                len(text.split()), _edge_timeout, _google_timeout, _openai_timeout,
            )

            # ── Stage 1: Edge TTS (with internal strict-voice + staged failover) ──
            try:
                logger.info("[TTS] Attempting Edge TTS (timeout=%ds)...", _edge_timeout)
                await asyncio.wait_for(
                    self._generate_edge_tts(text, output_path, voice),
                    timeout=_edge_timeout,
                )
                logger.info(
                    "[TTS] Edge TTS succeeded: requested_voice=%r output=%s",
                    str(voice), output_path,
                )
                return output_path
            except asyncio.TimeoutError:
                logger.warning(
                    "[TTS] Edge TTS timed out (timeout=%ds) — retrying once: requested_voice=%r",
                    _edge_timeout, str(voice),
                )
                await asyncio.sleep(2)
                try:
                    await asyncio.wait_for(
                        self._generate_edge_tts(text, output_path, voice),
                        timeout=_edge_timeout,
                    )
                    logger.info("[TTS] Edge TTS succeeded on retry: requested_voice=%r", str(voice))
                    return output_path
                except asyncio.TimeoutError:
                    logger.warning(
                        "[TTS] Edge TTS timed out on retry → falling back to Google TTS: "
                        "requested_voice=%r", str(voice),
                    )
                except Exception as exc:
                    logger.warning(
                        "[TTS] Edge TTS failed on retry → falling back to Google TTS: "
                        "requested_voice=%r error=%s", str(voice), exc,
                    )
            except Exception as exc:
                logger.warning(
                    "[TTS] Edge TTS failed → falling back to Google TTS: "
                    "requested_voice=%r error=%s", str(voice), exc,
                )

            # ── Stage 2: Google TTS ───────────────────────────────────────────
            try:
                logger.warning(
                    "[TTS-FALLBACK] provider=edge → provider=google: "
                    "requested_voice=%r — voice identity will change", str(voice),
                )
                await asyncio.wait_for(
                    self._generate_google_tts(text, output_path),
                    timeout=_google_timeout,
                )
                logger.info("[TTS] Google TTS succeeded (fallback from Edge)")
                return output_path
            except asyncio.TimeoutError:
                logger.warning("[TTS] Google TTS timed out → falling back to OpenAI TTS")
            except Exception as exc:
                logger.warning(f"[TTS] Google TTS failed → falling back to OpenAI TTS: {exc}")

            # ── Stage 3: OpenAI TTS ───────────────────────────────────────────
            try:
                logger.warning(
                    "[TTS-FALLBACK] provider=google → provider=openai: "
                    "requested_voice=%r", str(voice),
                )
                await asyncio.wait_for(
                    self._generate_openai_tts(text, output_path, voice),
                    timeout=_openai_timeout,
                )
                logger.info("[TTS] OpenAI TTS succeeded (fallback from Google)")
                return output_path
            except asyncio.TimeoutError:
                logger.warning("[TTS] OpenAI TTS timed out → emergency placeholder")
            except Exception as exc:
                logger.warning(f"[TTS] OpenAI TTS failed → emergency placeholder: {exc}")

            # ── Stage 4: Emergency placeholder ───────────────────────────────
            logger.error(
                "[TTS-FALLBACK] All providers exhausted: "
                "provider=edge/google/openai → emergency_placeholder: requested_voice=%r",
                str(voice),
            )
            await self._generate_placeholder_audio(text, output_path)
            return output_path

        except Exception as e:
            logger.error(f"[TTS] Pipeline failed: {e}")
            await self._generate_placeholder_audio(text, output_path)
            return output_path

    async def generate_speech_with_timestamps(self, text: str, output_path: str, voice: str = None):
        """Generate speech with timestamps - FORCE GOOGLE TTS ONLY"""
        logger.info("🎙️ Using Google TTS ONLY (Edge TTS disabled)")

        # Force Google TTS and skip Edge TTS entirely
        audio_path, timestamps = await self._generate_google_tts_with_timestamps(text, output_path, voice)

        return audio_path, timestamps

    async def _generate_edge_tts(self, text: str, output_path: str, voice):
        """
        PATCH 1+3+7: Strict voice contract + honest structured telemetry + staged failover.

        Failover order:
          1. requested_voice (up to 2 attempts)
          2. same-provider backup from pool (skips cooldown voices)
          3. hard default (en-US-ChristopherNeural)
        Category routing is BYPASSED when an explicit voice is provided.
        All fallback transitions are logged explicitly.
        """
        import edge_tts
        import time as _time

        # ── Resolve requested voice ───────────────────────────────────────────
        requested_provider_voice = _resolve_explicit_voice(voice)
        explicit_request = requested_provider_voice is not None

        if explicit_request:
            # Strict contract: use exactly what was asked for; no category override
            primary_voice = requested_provider_voice
            logger.info(
                f"[TTS] Strict voice contract: requested={voice!r} "
                f"→ resolved={primary_voice} (category routing skipped)"
            )
        else:
            # No explicit voice — use category routing
            primary_voice = _select_best_voice(text, None)
            logger.info(f"[TTS] No explicit voice — category routing selected: {primary_voice}")

        # ── Build staged failover chain ───────────────────────────────────────
        # Stage 1: primary (requested or category-selected)
        # Stage 2: backup from same pool (only if primary ≠ pool[0]; avoids dup)
        # Stage 3: hard default
        category = _infer_voice_category(text)
        pool = _VOICE_POOLS.get(category, _VOICE_POOLS["default"])
        backup_voices = [v for v in pool if v != primary_voice and not _is_voice_on_cooldown(v)]
        hard_default = "en-US-ChristopherNeural"

        failover_chain = [primary_voice]
        if explicit_request:
            # For explicit requests: retry same voice once before offering backups
            failover_chain.append(primary_voice)   # retry slot
        failover_chain.extend(backup_voices[:2])   # up to 2 backups from pool
        if hard_default not in failover_chain:
            failover_chain.append(hard_default)

        # ── Attempt chain ─────────────────────────────────────────────────────
        audio = None
        actual_voice = None
        fallback_used = False
        attempt_log = []

        word_events_raw = None
        _events_shift_ms = 0.0
        for attempt_idx, attempt_voice in enumerate(failover_chain):
            is_retry_of_primary = (attempt_idx == 1 and explicit_request and attempt_voice == primary_voice)
            is_fallback = attempt_idx > 0 and not is_retry_of_primary

            if is_fallback and not fallback_used:
                fallback_used = True
                logger.warning(
                    f"[TTS-FALLBACK] Explicit voice {primary_voice!r} exhausted. "
                    f"Falling back to {attempt_voice!r}. "
                    f"requested={voice!r} explicit={explicit_request}"
                )

            if _is_voice_on_cooldown(attempt_voice) and attempt_voice != hard_default:
                logger.debug(f"[TTS] Skipping cooldown voice: {attempt_voice}")
                attempt_log.append({"voice": attempt_voice, "result": "skipped_cooldown"})
                continue

            t0 = _time.monotonic()
            try:
                temp_mp3 = output_path.replace('.wav', '_temp.mp3')
                _rate, _pitch = _get_prosody_for_category(_infer_voice_category(text))
                _rate, _pitch = _normalize_prosody_value(_rate), _normalize_prosody_value(_pitch)
                _attempt_events = await _stream_edge_with_word_events(
                    edge_tts, text, attempt_voice, _rate, _pitch, temp_mp3)
                loaded_raw = AudioSegment.from_mp3(temp_mp3)
                if os.path.exists(temp_mp3):
                    os.remove(temp_mp3)

                # Validate before trimming
                if len(loaded_raw) < 500:
                    raise Exception(f"Audio too short after decode: {len(loaded_raw)}ms")

                _MP3_HEAD_TRIM_MS = 60
                _MP3_TAIL_TRIM_MS = 40
                loaded = loaded_raw[_MP3_HEAD_TRIM_MS : len(loaded_raw) - _MP3_TAIL_TRIM_MS]

                if len(loaded) < 400:
                    raise Exception(f"Audio too short after MP3 trim: {len(loaded)}ms")

                latency_ms = int((_time.monotonic() - t0) * 1000)
                attempt_log.append({"voice": attempt_voice, "result": "ok", "latency_ms": latency_ms})
                audio = loaded
                actual_voice = attempt_voice
                word_events_raw = _attempt_events
                # narration.wav = 50ms lead silence + raw[60ms:]  ->  raw timeline shifts by -10ms
                _events_shift_ms = _SILENCE_LEAD_MS - _MP3_HEAD_TRIM_MS
                break

            except Exception as ve:
                latency_ms = int((_time.monotonic() - t0) * 1000)
                logger.warning(
                    f"[TTS] Voice attempt failed: voice={attempt_voice!r} "
                    f"attempt={attempt_idx + 1}/{len(failover_chain)} "
                    f"latency_ms={latency_ms} error={ve}"
                )
                attempt_log.append({"voice": attempt_voice, "result": "failed",
                                     "latency_ms": latency_ms, "error": str(ve)})
                _mark_voice_failed(attempt_voice)
                audio = None
                word_events_raw = None
                if os.path.exists(output_path.replace('.wav', '_temp.mp3')):
                    try:
                        os.remove(output_path.replace('.wav', '_temp.mp3'))
                    except OSError:
                        pass

        if audio is None:
            raise Exception(
                f"[TTS] All Edge TTS voice attempts failed. "
                f"requested={voice!r} chain={[e['voice'] for e in attempt_log]}"
            )

        # ── Post-processing ───────────────────────────────────────────────────
        short_silence = AudioSegment.silent(duration=_SILENCE_LEAD_MS)
        audio = short_silence + audio
        audio = _apply_harshness_reduction(audio)
        audio = _declick_audio(audio)  # ← add this line
        # DISABLED: splice-based pause injection removed — pacing now controlled via Edge TTS prosody (rate/pitch).
        # audio = _inject_natural_pauses_and_breath(audio, text)
        audio = self._normalize_audio(audio)
        audio.export(output_path, format="wav")
        self._verify_audio_file(output_path)

        # ── Word-boundary sidecar (never allowed to fail the narration) ──────
        try:
            if word_events_raw:
                _shifted = [{
                    "word": _e["word"],
                    "start_ms": round(max(0.0, _e["start_ms"] + _events_shift_ms), 1),
                    "dur_ms": round(_e["dur_ms"], 1),
                } for _e in word_events_raw]
                _sp = save_word_events(output_path, _shifted, len(audio), actual_voice, text)
                logger.info("[TTS] Saved %d word-boundary events (%s) for subtitle sync",
                            len(_shifted), os.path.basename(_sp))
            else:
                logger.warning("[TTS] Edge stream produced no WordBoundary events - "
                               "subtitles will use the fallback aligner")
        except Exception as _we:
            logger.warning("[TTS] Could not save word-boundary sidecar: %s", _we)

        # ── PATCH 3: Structured telemetry log ─────────────────────────────────
        logger.info(
            "[TTS-TELEMETRY] provider=edge "
            "requested_voice=%r "
            "resolved_voice=%r "
            "actual_voice=%r "
            "fallback_used=%s "
            "attempts=%d "
            "attempt_detail=%s",
            str(voice), primary_voice, actual_voice,
            fallback_used, len(attempt_log), attempt_log,
        )
        if fallback_used:
            logger.warning(
                "[TTS-FALLBACK-SUMMARY] Voice substitution occurred: "
                "requested=%r actual=%r — narration voice IS NOT what was requested.",
                str(voice), actual_voice,
            )
    async def _generate_google_tts(self, text: str, output_path: str):
        """Generate TTS using Google TTS with Stage-2 post-processing."""
        try:
            logger.info("🔊 Using Google TTS with immediate voice start")

            with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as temp_mp3:
                temp_mp3_path = temp_mp3.name

            # gTTS.save() is blocking HTTP — run in executor so wait_for can fire
            def _gtts_save():
                gTTS(text=text, lang='en', slow=False).save(temp_mp3_path)

            await asyncio.get_event_loop().run_in_executor(None, _gtts_save)
            audio = AudioSegment.from_mp3(temp_mp3_path)
            # MP3 boundary trim — same rationale as Edge TTS path
            if len(audio) > 200:
                audio = audio[60 : len(audio) - 40]

            # Prepend brief silence for immediate voice start
            short_silence = AudioSegment.silent(duration=_SILENCE_LEAD_MS)
            audio = short_silence + audio

            # Stage-2: harshness reduction (Google TTS can be sharp)
            audio = _apply_harshness_reduction(audio)

            # Stage-2: natural pauses + breath simulation
            # DISABLED: splice-based pause injection removed — pacing now controlled via Edge TTS prosody (rate/pitch).
            # audio = _inject_natural_pauses_and_breath(audio, text)

            # Light TTS-level gain only; full normalization is handled by volume_fixer downstream
            audio = self._normalize_audio(audio)

            audio.export(output_path, format="wav")
            os.unlink(temp_mp3_path)

            self._verify_audio_file(output_path)
            logger.info(f"✅ Google TTS completed: {output_path}")

        except Exception as e:
            raise Exception(f"Google TTS error: {e}")

    def _normalize_audio(self, audio_segment: AudioSegment) -> AudioSegment:
        """Light TTS-level gain only. Full normalization is handled by volume_fixer downstream."""
        try:
            return audio_segment + _TTS_VOICE_BOOST_DB
        except Exception as exc:
            logger.warning(f"[TTS] Light normalization failed, using original: {exc}")
            return audio_segment

    async def _generate_openai_tts(self, text: str, output_path: str, voice: VoiceOption):
        """Generate TTS using OpenAI (if API key available)"""
        try:
            import openai
            import tempfile

            # Check if OpenAI API key is available
            if not os.getenv('OPENAI_API_KEY'):
                raise Exception("OpenAI API key not set")
                # Skip immediately if quota was exhausted in a prior attempt this session
            if getattr(self, '_openai_quota_exhausted', False):
                raise Exception("OpenAI quota exhausted (cached) — skipping")

            # Map voices to OpenAI voices
            openai_voice_mapping = {
                VoiceOption.CHRISTOPHER: "alloy",
                VoiceOption.BRIAN: "echo",
                VoiceOption.EMMA: "nova"
            }

            openai_voice = openai_voice_mapping.get(voice, "alloy")
            logger.info(f"🔊 Using OpenAI TTS voice: {openai_voice}")

            # Initialize OpenAI client
            client = openai.OpenAI(api_key=os.getenv('OPENAI_API_KEY'))

            with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as temp_mp3:
                temp_mp3_path = temp_mp3.name

            # client.audio.speech.create() + stream_to_file() are blocking — run in executor
            def _openai_save():
                response = client.audio.speech.create(
                    model="tts-1",
                    voice=openai_voice,
                    input=text
                )
                response.stream_to_file(temp_mp3_path)

            await asyncio.get_event_loop().run_in_executor(None, _openai_save)

            # Convert to WAV
            audio = AudioSegment.from_mp3(temp_mp3_path)
            audio.export(output_path, format="wav")

            # Clean up
            os.unlink(temp_mp3_path)

            self._verify_audio_file(output_path)
            logger.info(f"✅ OpenAI TTS completed: {output_path}")

        except Exception as e:
            # Cache quota exhaustion so subsequent calls skip OpenAI immediately
            if "429" in str(e) or "quota" in str(e).lower() or "exceeded" in str(e).lower():
                self._openai_quota_exhausted = True
                logger.warning("[TTS] OpenAI quota exhausted — disabling for this session")
            raise Exception(f"OpenAI TTS error: {e}")

    async def _generate_placeholder_audio(self, text: str, output_path: str):
        """Generate placeholder audio when all TTS methods fail"""
        try:
            logger.info("🆘 Creating emergency audio file")

            # Use Google TTS as emergency fallback with forced text
            emergency_text = "Audio generation issue. " + text[:100]  # Limit text length

            try:
                with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as temp_mp3:
                    tts = gTTS(text=emergency_text, lang='en', slow=False)
                    tts.save(temp_mp3.name)
                    temp_mp3_path = temp_mp3.name

                # Convert MP3 to WAV
                audio = AudioSegment.from_mp3(temp_mp3_path)
                audio.export(output_path, format="wav")
                os.unlink(temp_mp3_path)

                logger.info(f"✅ Emergency audio created using Google TTS: {output_path}")
                return
            except:
                pass  # If even emergency Google TTS fails, continue to silent audio

            # Create a simple silent WAV file with dynamic duration
            import wave
            import struct

            sample_rate = 22050
            duration = max(2, len(text) / 15)  # Dynamic duration based on text length
            num_samples = int(sample_rate * duration)

            with wave.open(output_path, 'w') as wav_file:
                wav_file.setnchannels(1)  # Mono
                wav_file.setsampwidth(2)  # 2 bytes per sample
                wav_file.setframerate(sample_rate)

                # Generate silent audio
                for i in range(num_samples):
                    value = 0
                    data = struct.pack('<h', value)
                    wav_file.writeframes(data)

            logger.info(f"✅ Silent emergency audio created: {output_path}")

        except Exception as e:
            logger.error(f"💥 Emergency audio failed: {e}")
            # Last resort - create empty file
            open(output_path, 'w').close()

    def _verify_audio_file(self, file_path: str) -> None:
        """
        PATCH 5 — Hardened validation. Raises on:
          • missing file
          • file too small (< _TTS_VERIFY_MIN_BYTES)
          • pydub-unreadable / corrupted WAV
          • duration < 700 ms
          • silent audio (dBFS == -inf)
          • near-zero RMS (dBFS < -55 dBFS — detects near-silence)
          • extreme clipping proxy (max_dBFS > -0.1 dBFS on a TTS file)
        """
        if not os.path.exists(file_path):
            raise Exception(f"[VALIDATION] Audio file not created: {file_path}")

        file_size = os.path.getsize(file_path)
        if file_size < _TTS_VERIFY_MIN_BYTES:
            raise Exception(
                f"[VALIDATION] Audio file too small: {file_size} bytes ({file_path})"
            )

        try:
            seg = AudioSegment.from_file(file_path)
        except Exception as exc:
            raise Exception(f"[VALIDATION] Audio unreadable/corrupted: {exc} ({file_path})")

        duration_ms = len(seg)
        if duration_ms < 700:
            raise Exception(f"[VALIDATION] Duration too short: {duration_ms} ms ({file_path})")

        if seg.dBFS == float('-inf'):
            raise Exception(f"[VALIDATION] Audio is silent (dBFS=-inf): {file_path}")

        if seg.dBFS < -55.0:
            raise Exception(
                f"[VALIDATION] Near-zero RMS ({seg.dBFS:.1f} dBFS) — effectively silent: {file_path}"
            )

        if seg.max_dBFS > -0.1:
            # Not a hard reject — TTS occasionally peaks near 0; warn and continue
            logger.warning(
                f"[VALIDATION] Clipping risk: max_dBFS={seg.max_dBFS:.2f} dBFS ({file_path})"
            )

        logger.info(
            f"[VALIDATION] Audio OK: {file_path} | size={file_size}B "
            f"| duration={duration_ms}ms | dBFS={seg.dBFS:.1f} | max_dBFS={seg.max_dBFS:.1f}"
        )