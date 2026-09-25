import os
import random
import logging
from pathlib import Path
from pydub import AudioSegment

# ── Music constants ───────────────────────────────────────────────────────────
_MUSIC_DUCK_DB    = 22      # dB reduction for background music (narration-first mix)
_FADE_IN_MS       = 3500    # premium longer fade-in (was 2000)
_FADE_OUT_MS      = 5000    # premium longer fade-out tail (was 3000)
_MIN_MUSIC_BYTES  = 1000    # reject output smaller than this
_MUSIC_RECOVER_DB = 3       # music level recovery during detected pauses (headroom above duck)

logger = logging.getLogger(__name__)


class BackgroundMusicManager:
    def __init__(self, config):
        self.config = config
        self.signature_generator = None

    async def use_existing_music(self, duration: float, output_path: str) -> str:
        """Use existing music files from assets/background_music directory"""
        try:
            # Check all likely locations — Assets/background_music is authoritative first
            possible_dirs = [
                Path("Assets") / "background_music",
                Path("Assets") / "music",
                Path("assets") / "background_music",
                Path("assets") / "music",
                Path(self.config.assets_dir) / "background_music",
                Path(self.config.assets_dir) / "music",
            ]

            music_dir = None
            for dir_path in possible_dirs:
                if dir_path.exists():
                    music_dir = dir_path
                    break

            if not music_dir:
                logger.warning("No music directory found")
                return None

            # Get all music files
            music_files = list(music_dir.glob("*.mp3")) + list(music_dir.glob("*.wav")) + list(music_dir.glob("*.m4a"))

            if not music_files:
                logger.warning(f"No music files found in {music_dir}")
                return None

            # Select random music file
            selected_music = random.choice(music_files)
            logger.info(f"[MUSIC] Using existing music: {selected_music.name}")

            # Load and adjust duration
            music = AudioSegment.from_file(selected_music)

            # Loop or trim to match duration
            if len(music) < duration * 1000:
                # Loop the music
                loops_needed = int((duration * 1000) // len(music)) + 1
                music = music * loops_needed
                logger.info(f"🔄 Looped music {loops_needed} times to match duration")

            # Trim to exact duration
            music = music[:int(duration * 1000)]

            # Music ducking delegated to volume_fixer (single authoritative duck stage)
            # Apply base duck before export so FFmpeg sidechain starts from a sane level
            music = music - _MUSIC_DUCK_DB
            music = music.fade_in(_FADE_IN_MS).fade_out(_FADE_OUT_MS)

            # Stage-2: true-peak limit on music output to prevent summing distortion
            if music.max_dBFS > -1.0:
                music = music - (music.max_dBFS + 1.0)

            # Export and validate output
            music.export(output_path, format="wav")
            if not os.path.exists(output_path) or os.path.getsize(output_path) < _MIN_MUSIC_BYTES:
                logger.warning(f"[VALIDATION] Music output invalid after export: {output_path}")
                return None

            logger.info(f"[MUSIC] Background ducking applied (-{_MUSIC_DUCK_DB} dB): {output_path}")
            return output_path

        except Exception as exc:
            logger.error(f"[MUSIC] Failed to use existing music: {exc}")
            return None
    async def generate_background_music(self, duration: float, style: str, output_path: str,
                                        music_mode: str = "auto") -> str:
        """Generate background music.

        music_mode:
          "auto"      — try library files first, fall back to signature generator (old behaviour)
          "signature" — always use SignatureMusicGenerator (bypasses library files)
          "library"   — use library files only; return None if none found
        """
        # PATCH: honour explicit music_mode so SignatureMusicGenerator is not bypassed
        if music_mode == "signature":
            logger.info("[MUSIC] music_mode=signature → using SignatureMusicGenerator directly")
        elif music_mode == "library":
            return await self.use_existing_music(duration, output_path)
        else:
            # AUTO: try library first
            existing_music = await self.use_existing_music(duration, output_path)
            if existing_music:
                return existing_music

        # Signature / fallback path
        try:
            if self.signature_generator is None:
                from .signature_music_generator import SignatureMusicGenerator
                self.signature_generator = SignatureMusicGenerator(self.config)

            signature_style = self._map_to_signature_style(style)
            return await self.signature_generator.generate_signature_music(
                duration, signature_style, output_path
            )
        except Exception as e:
            logger.error(f"💥 All music methods failed: {e}")
            return await self._generate_simple_fallback(duration, output_path)

    def _map_to_signature_style(self, generic_style: str) -> str:
        """Map generic style names to our signature styles (Stage-2 expanded mapping)."""
        style_map = {
            "educational":            "medical_educational",
            "professional":           "professional_healthcare",
            "engaging":               "patient_friendly",
            "promotional":            "scientific_authoritative",
            "explainer":              "calm_reassuring",
            # Stage-2 additions
            "spiritual":              "spiritual",
            "history":                "history_mystery",
            "mystery":                "history_mystery",
            "history_mystery":        "history_mystery",
            "technology":             "technology",
            "tech":                   "technology",
            "motivational":           "motivational",
            "warning":                "medical_educational",   # medical_educational w/ emotion inference
            "dramatic":               "history_mystery",
            "urgent":                 "professional_healthcare",
        }
        return style_map.get(generic_style, "medical_educational")

    async def _generate_simple_fallback(self, duration: float, output_path: str) -> str:
        """Ultimate fallback — warmer chord progression, premium fade."""
        try:
            from pydub.generators import Sine

            # Warm Am chord: A-C-E (medical/calm vibe even in fallback)
            chord_notes = [220, 261, 330, 392]  # A3, C4, E4, G4
            segment_duration = duration / len(chord_notes)

            simple_music = AudioSegment.silent(duration=0)

            for i, freq in enumerate(chord_notes):
                segment = Sine(freq).to_audio_segment(duration=segment_duration * 1000)
                from pydub.effects import low_pass_filter as _lpf
                segment = _lpf(segment, 2000)     # warmth — no harsh digital edge
                segment = segment.fade_in(600).fade_out(800)
                simple_music = simple_music.append(segment, crossfade=150)

            simple_music = simple_music[:int(duration * 1000)]
            # Music ducking delegated to volume_fixer (single authoritative duck stage)
            logger.debug("[MUSIC] Music ducking delegated to volume_fixer")
            simple_music = simple_music.fade_in(_FADE_IN_MS).fade_out(_FADE_OUT_MS)

            # True-peak limit
            if simple_music.max_dBFS > -1.0:
                simple_music = simple_music - (simple_music.max_dBFS + 1.0)

            simple_music.export(output_path, format="wav")
            logger.info("✅ Created simple fallback music")
            return output_path

        except Exception as e:
            logger.error(f"💥 Simple fallback music failed: {e}")
            return None