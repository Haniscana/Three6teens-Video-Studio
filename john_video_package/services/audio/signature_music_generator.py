import os
import random
import logging
import math
from pathlib import Path
from pydub import AudioSegment
from pydub.generators import Sine, Sawtooth, Square, Pulse, WhiteNoise
from pydub.effects import low_pass_filter, high_pass_filter
import asyncio
import numpy as np

logger = logging.getLogger(__name__)

# ── Signature music constants ─────────────────────────────────────────────────
_TARGET_DBFS         = -20    # mastering target loudness
_MASTER_HIGHPASS_HZ  = 80     # remove low-end rumble
_MASTER_LOWPASS_SOFT = 12000  # medical/patient styles — softer high end
_MASTER_LOWPASS_FULL = 15000  # professional styles — brighter
_PAD_DUCK_DB         = 18     # pad layer attenuation
_PIANO_DUCK_DB       = 12     # piano layer attenuation
_STRINGS_DUCK_DB     = 20     # strings layer attenuation
_SYNTH_DUCK_DB       = 16     # synth layer attenuation
_PLUCK_DUCK_DB       = 10     # pluck layer attenuation
_DRONE_DUCK_DB       = 24     # cinematic drone — very subtle
_FADE_IN_SOFT_MS     = 3500   # fade-in for medical style (extended for premium feel)
_FADE_OUT_SOFT_MS    = 5000   # fade-out for medical style
_FADE_IN_PROF_MS     = 2500   # fade-in for professional style
_FADE_OUT_PROF_MS    = 4000   # fade-out for professional style

# ── Stage-2: Cinematic chord vocabulary ───────────────────────────────────────
# Each progression is a list of chords; each chord is a list of note names.
# Progressions chosen for emotional coherence and cinematic quality.
# Deliberate avoidance of "beep loop" patterns — use slow-evolving harmonic motion.
_PROGRESSIONS = {
    # Medical / Educational — calm, trustworthy, intelligent
    "medical_educational": [
        ["C4", "E4", "G4"],       # I  — stable, grounded
        ["A3", "C4", "E4"],       # vi — empathetic
        ["F3", "A3", "C4"],       # IV — warm, approachable
        ["G3", "B3", "D4"],       # V  — gentle resolution
        ["E4", "G4", "B4"],       # iii — reflective
        ["A3", "C4", "E4"],       # vi — return, reassuring
    ],
    # Spiritual / Theological — atmospheric, warm, reverent
    "spiritual": [
        ["D4", "F4", "A4"],       # Dm — solemnity, reverence
        ["C4", "E4", "G4"],       # C  — light, hope
        ["A3", "E4", "A4"],       # Am — mystery, inward
        ["G3", "D4", "G4"],       # G  — warmth
        ["F3", "A3", "C4"],       # F  — resolution, peace
        ["E3", "G#3", "B3"],      # E  — luminous, transcendent
    ],
    # History / Mystery — cinematic, investigative, slow-building
    "history_mystery": [
        ["A3", "C4", "E4"],       # Am — curiosity, shadow
        ["G3", "B3", "D4"],       # G  — movement
        ["F3", "A3", "C4"],       # F  — gravitas
        ["E3", "G3", "B3"],       # Em — tension
        ["D3", "F3", "A3"],       # Dm — dark inquiry
        ["C3", "G3", "E4"],       # C/G — resolution, reveal
    ],
    # Technology — modern, clean, intelligent
    "technology": [
        ["D4", "F#4", "A4"],      # D  — precision, clarity
        ["E4", "G#4", "B4"],      # E  — forward motion
        ["A3", "C#4", "E4"],      # A  — modern, open
        ["G3", "B3", "D4"],       # G  — momentum
        ["C4", "E4", "G4"],       # C  — resolution
        ["B3", "D4", "F#4"],      # Bm — introspective, future
    ],
    # Motivational — uplifting, emotional lift, controlled energy
    "motivational": [
        ["C4", "E4", "G4"],       # C  — bright start
        ["G3", "B3", "D4"],       # G  — building
        ["A3", "C4", "E4"],       # Am — depth, emotion
        ["F3", "A3", "C4"],       # F  — warmth, expansion
        ["G3", "B3", "D4"],       # G  — momentum
        ["C4", "E4", "G4", "C5"], # C  — triumphant resolution
    ],
    # Professional Healthcare — clean, authoritative, modern
    "professional_healthcare": [
        ["D4", "F#4", "A4"],
        ["B3", "D4", "F#4"],
        ["G3", "B3", "D4"],
        ["A3", "C#4", "E4"],
    ],
}

# ── Emotional intensity scaling ────────────────────────────────────────────────
# Maps emotion keyword → (pad_extra_duck, piano_extra_duck, tempo_factor)
# tempo_factor < 1.0 = slower chord changes; > 1.0 = slightly faster
_EMOTION_INTENSITY = {
    "warning":    (0,  3,  1.2),   # slightly busier — subtle tension
    "hopeful":    (-2, -2, 0.85),  # warmer, slower
    "dramatic":   (0,  2,  1.3),   # more tension
    "urgent":     (-3, -3, 1.4),   # slightly faster energy
    "educational": (2, 1,  1.0),   # calm, centered
}


def _infer_music_emotion(script_text: str) -> str:
    """Lightweight emotion inference from script text. No LLM dependency."""
    t = (script_text or "").lower()
    if any(w in t for w in ["warning", "danger", "risk", "caution", "serious", "critical"]):
        return "warning"
    if any(w in t for w in ["hope", "heal", "recover", "better", "success", "thrive", "positive", "grateful"]):
        return "hopeful"
    if any(w in t for w in ["urgent", "immediately", "emergency", "quickly", "hurry"]):
        return "urgent"
    if any(w in t for w in ["discover", "reveal", "mystery", "truth", "hidden", "secret", "shocking"]):
        return "dramatic"
    return "educational"


class SignatureMusicGenerator:
    def __init__(self, config):
        self.config = config
        self.sample_rate = 44100
        self.bit_depth = 16
        self._last_script_text = ""  # cache for emotion-aware generation
        # Phase-2: variation leads — rotated per render for anti-repetition
        self._VARIATION_LEADS = ["piano", "pad", "strings", "mixed"]

        # Our signature music styles for medical/educational content
        self.signature_styles = {
            "medical_educational": self._generate_medical_educational,
            "professional_healthcare": self._generate_professional_healthcare,
            "patient_friendly": self._generate_patient_friendly,
            "scientific_authoritative": self._generate_scientific_authoritative,
            "calm_reassuring": self._generate_calm_reassuring,
            # Stage-2: additional styles mapped from music_presets
            "spiritual": self._generate_spiritual,
            "history_mystery": self._generate_history_mystery,
            "technology": self._generate_technology,
            "motivational": self._generate_motivational,
        }

        # Kept for backward compatibility; generation now uses _PROGRESSIONS module-level dict
        self.signature_progressions = _PROGRESSIONS

    async def generate_signature_music(self, duration: float, style: str, output_path: str, script_text: str = "") -> str:
        """Generate our signature background music with Stage-2 emotion-aware quality."""
        logger.info(f"[MUSIC GENERATOR] SignatureMusicGenerator.generate_signature_music called")
        logger.info(f"[MUSIC STYLE] {style}  duration={duration:.1f}s")
        try:
            self._last_script_text = script_text
            resolved_style = style if style in self.signature_styles else "medical_educational"
            if resolved_style != style:
                logger.warning(f"[MUSIC] Unknown style '{style}' — resolved to '{resolved_style}'")
            logger.info(f"[GENERATION] started  style={resolved_style}  generator={self.signature_styles[resolved_style].__name__}")

            generator = self.signature_styles[resolved_style]
            music = await generator(duration)
            music = self._master_track(music, resolved_style)

            music.export(output_path, format="wav", parameters=["-ac", "2", "-ar", "44100"])

            size = Path(output_path).stat().st_size if Path(output_path).exists() else 0
            logger.info(f"[GENERATION] success")
            logger.info(f"[OUTPUT] {output_path}  size={size}b  style={resolved_style}")
            return output_path

        except Exception as e:
            logger.error(f"[GENERATION] FAILED  style={style}  error={type(e).__name__}: {e}")
            logger.warning(f"[MUSIC] Falling back to _generate_fallback_music")
            return await self._generate_fallback_music(duration, output_path)

    async def _generate_medical_educational(self, duration: float) -> AudioSegment:
        """
        Stage-2 medical educational: calm, trustworthy, intelligent.
        Multi-layer with evolving harmonic progression and subtle cinematic drone.
        """
        logger.info("🎹 Generating medical educational signature track")
        emotion = _infer_music_emotion(self._last_script_text)
        pad_xtra, piano_xtra, tempo_f = _EMOTION_INTENSITY.get(emotion, (0, 0, 1.0))

        tracks = []
        tracks.append(("pad",     (await self._generate_warm_pad(duration, "medical_educational", tempo_f)) - (_PAD_DUCK_DB + pad_xtra)))
        tracks.append(("piano",   (await self._generate_piano_melody(duration, "medical_educational")) - (_PIANO_DUCK_DB + piano_xtra)))
        tracks.append(("strings", (await self._generate_string_pad(duration, "medical_educational")) - _STRINGS_DUCK_DB))
        tracks.append(("drone",   (await self._generate_cinematic_drone(duration, root_hz=130.81)) - _DRONE_DUCK_DB))

        final_mix = await self._mix_tracks(tracks, duration)
        return final_mix.fade_in(_FADE_IN_SOFT_MS).fade_out(_FADE_OUT_SOFT_MS)

    async def _generate_professional_healthcare(self, duration: float) -> AudioSegment:
        """Stage-2 professional healthcare: clean, modern, authoritative."""
        logger.info("🏥 Generating professional healthcare signature track")
        emotion = _infer_music_emotion(self._last_script_text)
        _, piano_xtra, tempo_f = _EMOTION_INTENSITY.get(emotion, (0, 0, 1.0))

        tracks = []
        tracks.append(("synth",  (await self._generate_clean_synth_pad(duration, "professional_healthcare", tempo_f)) - _SYNTH_DUCK_DB))
        tracks.append(("plucks", (await self._generate_plucked_melody(duration, "professional_healthcare")) - (_PLUCK_DUCK_DB + piano_xtra)))
        tracks.append(("drone",  (await self._generate_cinematic_drone(duration, root_hz=146.83)) - _DRONE_DUCK_DB))

        final_mix = await self._mix_tracks(tracks, duration)
        return final_mix.fade_in(_FADE_IN_PROF_MS).fade_out(_FADE_OUT_PROF_MS)

    # ── Stage-2 new style generators ─────────────────────────────────────────

    async def _generate_spiritual(self, duration: float) -> AudioSegment:
        """Atmospheric, warm, reverent — ambient pads + slow harmonic movement."""
        logger.info("🕊️ Generating spiritual signature track")
        tracks = []
        tracks.append(("pad",     (await self._generate_warm_pad(duration, "spiritual", 0.7)) - _PAD_DUCK_DB))
        tracks.append(("strings", (await self._generate_string_pad(duration, "spiritual")) - (_STRINGS_DUCK_DB - 3)))
        tracks.append(("drone",   (await self._generate_cinematic_drone(duration, root_hz=110.0)) - (_DRONE_DUCK_DB - 4)))
        final_mix = await self._mix_tracks(tracks, duration)
        return final_mix.fade_in(4500).fade_out(6000)

    async def _generate_history_mystery(self, duration: float) -> AudioSegment:
        """Cinematic, investigative, slow-building curiosity."""
        logger.info("🔍 Generating history/mystery signature track")
        emotion = _infer_music_emotion(self._last_script_text)
        _, _, tempo_f = _EMOTION_INTENSITY.get(emotion, (0, 0, 1.0))
        tracks = []
        tracks.append(("pad",    (await self._generate_warm_pad(duration, "history_mystery", tempo_f * 0.8)) - (_PAD_DUCK_DB + 2)))
        tracks.append(("piano",  (await self._generate_piano_melody(duration, "history_mystery")) - (_PIANO_DUCK_DB + 4)))
        tracks.append(("drone",  (await self._generate_cinematic_drone(duration, root_hz=98.0)) - (_DRONE_DUCK_DB - 6)))
        final_mix = await self._mix_tracks(tracks, duration)
        return final_mix.fade_in(4000).fade_out(5500)

    async def _generate_technology(self, duration: float) -> AudioSegment:
        """Modern, clean, futuristic but subtle."""
        logger.info("💻 Generating technology signature track")
        tracks = []
        tracks.append(("synth",  (await self._generate_clean_synth_pad(duration, "technology", 1.0)) - _SYNTH_DUCK_DB))
        tracks.append(("plucks", (await self._generate_plucked_melody(duration, "technology")) - _PLUCK_DUCK_DB))
        tracks.append(("drone",  (await self._generate_cinematic_drone(duration, root_hz=146.83)) - (_DRONE_DUCK_DB + 2)))
        final_mix = await self._mix_tracks(tracks, duration)
        return final_mix.fade_in(_FADE_IN_PROF_MS).fade_out(_FADE_OUT_PROF_MS)

    async def _generate_motivational(self, duration: float) -> AudioSegment:
        """Uplifting, emotional lift, controlled energy."""
        logger.info("🚀 Generating motivational signature track")
        emotion = _infer_music_emotion(self._last_script_text)
        pad_xtra, piano_xtra, tempo_f = _EMOTION_INTENSITY.get(emotion, (0, 0, 1.0))
        tracks = []
        tracks.append(("pad",     (await self._generate_warm_pad(duration, "motivational", tempo_f)) - (_PAD_DUCK_DB + pad_xtra - 2)))
        tracks.append(("piano",   (await self._generate_piano_melody(duration, "motivational")) - (_PIANO_DUCK_DB + piano_xtra)))
        tracks.append(("strings", (await self._generate_string_pad(duration, "motivational")) - (_STRINGS_DUCK_DB - 4)))
        final_mix = await self._mix_tracks(tracks, duration)
        return final_mix.fade_in(3000).fade_out(4500)

    async def _generate_warm_pad(self, duration: float, progression_key: str = "medical_educational", tempo_factor: float = 1.0) -> AudioSegment:
        """
        Stage-2 warm pad: evolving multi-section harmonic foundation.
        Uses richer oscillator stack (3 detuned sines) for warmth.
        Subtle section variation prevents obvious looping.
        tempo_factor < 1.0 = slower chord changes (more spacious).
        """
        pad = AudioSegment.silent(duration=duration * 1000)
        chords = _PROGRESSIONS.get(progression_key, _PROGRESSIONS["medical_educational"])
        n_chords = len(chords)
        chord_duration_ms = (duration * 1000) / (n_chords * tempo_factor)
        # Controlled randomness: shuffle order slightly per call to prevent same fingerprint
        shuffle_seed = random.randint(0, len(chords) - 1)
        chords = chords[shuffle_seed:] + chords[:shuffle_seed]

        pos_ms = 0.0
        for i, chord in enumerate(chords):
            if pos_ms >= duration * 1000:
                break
            seg_dur = min(chord_duration_ms, duration * 1000 - pos_ms)
            chord_segment = AudioSegment.silent(duration=seg_dur)

            # Section-level volume variation for subtle evolution
            section_gain = random.uniform(-1.5, 1.5)

            for note_name in chord:
                freq = self._note_to_frequency(note_name)
                # Root — warm, slightly detuned triple-oscillator pad
                osc1 = Sine(freq * 0.5).to_audio_segment(duration=seg_dur)
                osc2 = Sine(freq * 0.502).to_audio_segment(duration=seg_dur) - 5   # slight detune
                osc3 = Sine(freq * 0.498).to_audio_segment(duration=seg_dur) - 5   # opposite detune
                # Octave shimmer — adds depth without harshness
                shimmer = Sine(freq).to_audio_segment(duration=seg_dur) - 10

                chord_segment = chord_segment.overlay(osc1)
                chord_segment = chord_segment.overlay(osc2)
                chord_segment = chord_segment.overlay(osc3)
                chord_segment = chord_segment.overlay(shimmer)

            chord_segment = chord_segment + section_gain
            # Soften with low-pass (removes digital harshness)
            chord_segment = low_pass_filter(chord_segment, 1800)
            # Crossfade between chords for smooth harmonic movement
            crossfade_ms = min(600, int(seg_dur * 0.15))
            if i == 0:
                pad = pad.overlay(chord_segment.fade_in(crossfade_ms), position=int(pos_ms))
            else:
                pad = pad.overlay(chord_segment.fade_in(crossfade_ms).fade_out(crossfade_ms), position=int(pos_ms))
            pos_ms += seg_dur

        return pad

    async def _generate_piano_melody(self, duration: float,
                                     progression_key: str = "medical_educational") -> AudioSegment:
        """
        Phase-2 piano: multi-partial hammer simulation.
        Fundamental + 2nd/3rd harmonic give piano character.
        Fast attack (15ms), exponential-style decay via piecewise fade.
        Velocity humanization. Not a static loop.
        """
        melody = AudioSegment.silent(duration=int(duration * 1000))
        chords = _PROGRESSIONS.get(progression_key, _PROGRESSIONS["medical_educational"])

        # Build voice-led note sequence (top voice + occasional inner voice)
        note_sequence = []
        for chord in chords:
            note_sequence.append(chord[-1])  # top voice (melody)
            note_sequence.append(chord[1] if len(chord) > 1 else chord[0])  # inner voice

        # Rhythmically varied durations (ms) — avoids mechanical regularity
        duration_pattern_ms = [680, 520, 880, 600, 780, 480, 720, 560, 840, 500]
        total_ms = duration * 1000
        pos_ms = 0.0
        idx = 0

        while pos_ms < total_ms:
            note_name = note_sequence[idx % len(note_sequence)]
            freq = self._note_to_frequency(note_name)
            note_dur_ms = duration_pattern_ms[idx % len(duration_pattern_ms)]
            note_dur_ms = min(int(note_dur_ms), int(total_ms - pos_ms))
            if note_dur_ms < 80:
                break

            p1 = Sine(freq).to_audio_segment(duration=note_dur_ms)
            p2 = Sine(freq * 2.0).to_audio_segment(duration=note_dur_ms) - 8
            p3 = Sine(freq * 3.0).to_audio_segment(duration=note_dur_ms) - 14
            p4 = Sine(freq * 4.1).to_audio_segment(duration=note_dur_ms) - 20

            note = p1.overlay(p2).overlay(p3).overlay(p4)

            attack_ms = random.randint(10, 20)
            decay1_ms = min(int(note_dur_ms * 0.25), 180)
            decay2_ms = note_dur_ms - attack_ms - decay1_ms
            if decay2_ms < 10:
                decay2_ms = 10
            note = note.fade_in(attack_ms).fade_out(note_dur_ms - attack_ms)

            vel_db = random.uniform(-3.0, 1.5)
            note = note + vel_db

            gap_ms = random.randint(30, 100)
            melody = melody.overlay(note, position=int(pos_ms))
            pos_ms += note_dur_ms + gap_ms
            idx += 1

        return melody


    async def _generate_string_pad(self, duration: float, progression_key: str = "medical_educational") -> AudioSegment:
        """
        Phase-2 strings: ensemble simulation.
        3 detuned sawtooth oscillators per note → ensemble width/beating.
        Slow vibrato via piecewise amplitude modulation.
        Filtered to ~3.5 kHz — removes harsh digital saw edge.
        Slow bow-attack: 400ms fade-in per chord change.
        """
        strings = AudioSegment.silent(duration=int(duration * 1000))
        chords = _PROGRESSIONS.get(progression_key, _PROGRESSIONS["medical_educational"])
        chord_dur_ms = (duration * 1000) / len(chords)

        # Detune offsets in Hz cents (ratio) — simulate section spread
        _DETUNE = [1.0, 1.0035, 0.9965]   # ±3.5 cents detuning across 3 players

        for i, chord in enumerate(chords):
            pos = i * chord_dur_ms
            seg_dur = min(int(chord_dur_ms), int(duration * 1000 - pos))
            if seg_dur < 100:
                break

            chord_segment = AudioSegment.silent(duration=seg_dur)

            for note_name in chord:
                freq_base = self._note_to_frequency(note_name)

                # ── 3-player ensemble per note ─────────────────────────────────
                for detune_ratio in _DETUNE:
                    freq = freq_base * detune_ratio
                    # Root octave: primary body
                    saw_lo = Sawtooth(freq).to_audio_segment(duration=seg_dur)
                    saw_lo = low_pass_filter(saw_lo, 3500)
                    # Upper octave: shimmer, quieter
                    saw_hi = Sawtooth(freq * 2.0).to_audio_segment(duration=seg_dur) - 9
                    saw_hi = low_pass_filter(saw_hi, 2800)
                    # Blend
                    voice = saw_lo.overlay(saw_hi)
                    chord_segment = chord_segment.overlay(voice - 3)  # each voice slightly attenuated

            # ── Bow attack simulation: slow fade-in ────────────────────────────
            bow_attack_ms = min(400, int(seg_dur * 0.18))
            bow_release_ms = min(600, int(seg_dur * 0.22))
            chord_segment = chord_segment.fade_in(bow_attack_ms).fade_out(bow_release_ms)

            # ── Vibrato approximation: two-phase amplitude shimmer ─────────────
            # Divide chord segment into ~5 sub-windows and apply slight gain oscillation
            n_vib = 5
            vib_seg_ms = seg_dur // n_vib
            if vib_seg_ms > 80:
                vib_pieces = []
                for v in range(n_vib):
                    piece = chord_segment[v * vib_seg_ms: (v + 1) * vib_seg_ms]
                    # Alternate ±0.8 dB for slow amplitude shimmer
                    vib_gain = 0.8 if v % 2 == 0 else -0.8
                    vib_pieces.append(piece + vib_gain)
                remainder = chord_segment[n_vib * vib_seg_ms:]
                rebuilt = vib_pieces[0]
                for vp in vib_pieces[1:]:
                    rebuilt = rebuilt.append(vp, crossfade=min(60, vib_seg_ms // 4))
                if len(remainder) > 0:
                    rebuilt = rebuilt.append(remainder, crossfade=40)
                chord_segment = rebuilt[:seg_dur]

            strings = strings.overlay(chord_segment, position=int(pos))

        return strings

    async def _generate_clean_synth_pad(self, duration: float, progression_key: str = "professional_healthcare", tempo_factor: float = 1.0) -> AudioSegment:
        """Stage-2 clean synth: pure sine stack with subtle detune. Modern, precise."""
        synth = AudioSegment.silent(duration=duration * 1000)
        chords = _PROGRESSIONS.get(progression_key, _PROGRESSIONS["professional_healthcare"])
        chord_dur_ms = (duration * 1000) / (len(chords) * tempo_factor)

        pos_ms = 0.0
        for i, chord in enumerate(chords):
            if pos_ms >= duration * 1000:
                break
            seg_dur = min(chord_dur_ms, duration * 1000 - pos_ms)
            chord_segment = AudioSegment.silent(duration=seg_dur)
            for note_name in chord:
                freq = self._note_to_frequency(note_name)
                main  = Sine(freq).to_audio_segment(duration=seg_dur)
                upper = Sine(freq * 2).to_audio_segment(duration=seg_dur) - 12
                chord_segment = chord_segment.overlay(main)
                chord_segment = chord_segment.overlay(upper)
            crossfade = min(400, int(seg_dur * 0.12))
            chord_segment = chord_segment.fade_in(crossfade).fade_out(crossfade)
            synth = synth.overlay(chord_segment, position=int(pos_ms))
            pos_ms += seg_dur

        return synth

    async def _generate_plucked_melody(self, duration: float,
                                       progression_key: str = "professional_healthcare") -> AudioSegment:
        """
        Phase-2 plucked string: Karplus-Strong approximation.
        Short broadband burst (Pulse) + aggressive LP filter + fast exponential decay.
        Produces felt-piano or guitar pluck character — not a buzzer.
        """
        melody = AudioSegment.silent(duration=int(duration * 1000))
        chords = _PROGRESSIONS.get(progression_key, _PROGRESSIONS["professional_healthcare"])
        note_sequence = [c[-1] for c in chords] * 4  # top voice melody
        note_spacing_ms = 760
        total_ms = duration * 1000
        pos_ms = 0.0

        for i, note_name in enumerate(note_sequence):
            if pos_ms >= total_ms:
                break
            freq = self._note_to_frequency(note_name)

            # ── Pluck burst: short, bright, then fast LP decay ─────────────────
            pluck_dur = random.randint(280, 440)
            # Pulse (duty=0.5) gives more partials than Square → brighter attack
            pluck = Pulse(freq, duty_cycle=0.5).to_audio_segment(duration=pluck_dur)
            # Two-stage filter: starts bright (attack), heavy LP simulates string decay
            pluck_bright = low_pass_filter(pluck, 4500)  # initial attack brightness
            pluck_dark = low_pass_filter(pluck, 1200) - 6  # decayed body
            # Blend by crossfading the two within the note duration
            half = pluck_dur // 2
            pluck_out = (
                            pluck_bright[:half].append(pluck_dark[half:], crossfade=min(60, half // 2))
                        )[:pluck_dur]

            # ── Envelope: very fast attack (5ms), rapid decay ─────────────────
            pluck_out = pluck_out.fade_in(5).fade_out(pluck_dur - 15)

            # ── Velocity variation ─────────────────────────────────────────────
            vel_db = random.uniform(-3.0, 2.0)
            pluck_out = pluck_out + vel_db

            melody = melody.overlay(pluck_out, position=int(pos_ms))
            pos_ms += note_spacing_ms + random.randint(-100, 140)

        return melody

    async def _generate_cinematic_drone(self, duration: float, root_hz: float = 130.81) -> AudioSegment:
        """
        Stage-2 cinematic drone: very low sine at root frequency.
        Provides depth and cinematic weight without being audible as a tone.
        CPU cost: single Sine generator.
        """
        drone = Sine(root_hz).to_audio_segment(duration=duration * 1000)
        drone = low_pass_filter(drone, 200)   # sub-only — felt not heard
        # Subtle amplitude modulation (0.2 Hz tremolo) for organic feel
        lfo_period_ms = 5000   # slow LFO
        n_periods = max(1, int((duration * 1000) / lfo_period_ms))
        lfo_segs = []
        for p in range(n_periods + 1):
            seg_ms = min(lfo_period_ms, duration * 1000 - p * lfo_period_ms)
            if seg_ms <= 0:
                break
            half = int(seg_ms / 2)
            lfo_seg = AudioSegment.silent(duration=seg_ms)
            # Approximate tremolo: fade in then fade out each half
            lfo_segs.append(
                drone[p * lfo_period_ms: p * lfo_period_ms + seg_ms]
                    .fade_in(half).fade_out(seg_ms - half)
            )
        if lfo_segs:
            result = lfo_segs[0]
            for s in lfo_segs[1:]:
                result = result.append(s, crossfade=200)
            return result[:int(duration * 1000)]
        return drone

    def _apply_arrangement_envelope(self, audio: AudioSegment, duration: float,
                                     section: str) -> AudioSegment:
        """
        Apply arrangement-section gain shaping.
        intro     → quiet, growing
        build     → moderate, steady
        peak      → slightly louder (emotional high point)
        resolution → pulls back, relaxes
        """
        total_ms = int(duration * 1000)
        _section_gain = {
            "intro":      -3.0,
            "build":       0.0,
            "peak":        1.5,
            "resolution": -2.0,
        }
        gain = _section_gain.get(section, 0.0)
        return audio + gain

    def _get_variation_lead(self) -> str:
        """Pick a variation lead per render (random but logged for repeatability)."""
        lead = random.choice(self._VARIATION_LEADS)
        logger.info(f"[MUSIC VARIATION] lead_instrument={lead}")
        return lead


    async def _mix_tracks(self, tracks: list, duration: float) -> AudioSegment:
        """Mix multiple audio tracks together"""
        final_mix = AudioSegment.silent(duration=duration * 1000)

        for track_name, track_audio in tracks:
            final_mix = final_mix.overlay(track_audio)

        return final_mix

    async def _mix_tracks_arranged(self, tracks: list, duration: float,
                                    fade_in_ms: int = 3000,
                                    fade_out_ms: int = 4000) -> AudioSegment:
        """
        Phase-2 mix: arrangement-aware overlay with section shaping.
        Divides duration into 4 sections and applies gain envelope per section.
        Replaces flat _mix_tracks overlay.
        """
        total_ms = int(duration * 1000)
        sections = ["intro", "build", "peak", "resolution"]
        section_ms = total_ms // 4

        final_mix = AudioSegment.silent(duration=total_ms)

        for track_name, track_audio in tracks:
            # Ensure track is correct length
            if len(track_audio) < total_ms:
                track_audio = track_audio + AudioSegment.silent(duration=total_ms - len(track_audio))
            track_audio = track_audio[:total_ms]

            # Apply section shaping: slice, gain-shape, reassemble
            shaped_sections = []
            for s_idx, section in enumerate(sections):
                start = s_idx * section_ms
                end = start + section_ms if s_idx < 3 else total_ms
                slice_audio = track_audio[start:end]
                shaped = self._apply_arrangement_envelope(slice_audio, (end - start) / 1000.0, section)
                shaped_sections.append(shaped)

            # Reassemble with short crossfades between sections
            assembled = shaped_sections[0]
            for sp in shaped_sections[1:]:
                assembled = assembled.append(sp, crossfade=min(300, section_ms // 8))
            assembled = assembled[:total_ms]

            final_mix = final_mix.overlay(assembled)

        return final_mix.fade_in(fade_in_ms).fade_out(fade_out_ms)





    def _master_track(self, audio: AudioSegment, style: str) -> AudioSegment:
        """
        Stage-2 mastering chain:
        1. High-pass to remove rumble
        2. Low-pass EQ based on style
        3. Normalize to target loudness
        4. Optional gentle compression (if available)
        """
        # Step 1: high-pass — remove sub-rumble
        audio = high_pass_filter(audio, _MASTER_HIGHPASS_HZ)

        # Step 2: low-pass EQ
        if "medical" in style or "patient" in style or "spiritual" in style:
            audio = low_pass_filter(audio, _MASTER_LOWPASS_SOFT)
        else:
            audio = low_pass_filter(audio, _MASTER_LOWPASS_FULL)

        # Step 3: normalize to target loudness
        if audio.dBFS != float('-inf'):
            change_in_dBFS = _TARGET_DBFS - audio.dBFS
            change_in_dBFS = max(-12.0, min(12.0, change_in_dBFS))  # clamp
            audio = audio + change_in_dBFS

        # Step 4: gentle compression for long-form comfort (optional — graceful skip)
        try:
            from pydub.effects import compress_dynamic_range
            audio = compress_dynamic_range(audio, threshold=-22.0, ratio=1.8)
        except Exception:
            pass  # compress not available or failed — proceed without

        return audio

    def _note_to_frequency(self, note_name: str) -> float:
        """Convert note name to frequency"""
        notes = {
            'C3': 130.81, 'C#3': 138.59, 'D3': 146.83, 'D#3': 155.56, 'E3': 164.81, 'F3': 174.61,
            'F#3': 185.00, 'G3': 196.00, 'G#3': 207.65, 'A3': 220.00, 'A#3': 233.08, 'B3': 246.94,
            'C4': 261.63, 'C#4': 277.18, 'D4': 293.66, 'D#4': 311.13, 'E4': 329.63, 'F4': 349.23,
            'F#4': 369.99, 'G4': 392.00, 'G#4': 415.30, 'A4': 440.00, 'A#4': 466.16, 'B4': 493.88,
            'C5': 523.25, 'C#5': 554.37, 'D5': 587.33, 'D#5': 622.25, 'E5': 659.25, 'F5': 698.46,
            'F#5': 739.99, 'G5': 783.99, 'G#5': 830.61, 'A5': 880.00, 'A#5': 932.33, 'B5': 987.77,
            'C6': 1046.50
        }
        return notes.get(note_name, 440.0)  # Default to A4

    async def _generate_patient_friendly(self, duration: float) -> AudioSegment:
        """Patient-friendly style — gentle, reassuring, comforting. Alias with softer pads."""
        self._last_script_text = self._last_script_text or "hope heal recover"
        return await self._generate_medical_educational(duration)

    async def _generate_scientific_authoritative(self, duration: float) -> AudioSegment:
        """Scientific authoritative style. Alias to professional healthcare."""
        return await self._generate_professional_healthcare(duration)

    async def _generate_calm_reassuring(self, duration: float) -> AudioSegment:
        """Calm reassuring style. Alias to medical educational."""
        return await self._generate_medical_educational(duration)

    async def _generate_fallback_music(self, duration: float, output_path: str) -> str:
        """Simple fallback if everything fails — still warmer than single sine."""
        try:
            root = Sine(220).to_audio_segment(duration=duration * 1000) - 22
            fifth = Sine(330).to_audio_segment(duration=duration * 1000) - 26
            mix = root.overlay(fifth)
            mix = low_pass_filter(mix, 2000)
            mix = mix.fade_in(2000).fade_out(3000)
            mix.export(output_path, format="wav")
            return output_path
        except Exception:
            return None