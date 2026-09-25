import os
import logging
from pathlib import Path
from pydub import AudioSegment
import math

logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────────────────────────
_MUSIC_FILE_DUCK_DB = 12    # dB reduction when mixing found music file
_MUSIC_GEN_DUCK_DB  = 15    # dB reduction for generated fallback music
_DEPRECATED         = True  # Set False only to intentionally re-enable


class ForceMusic:
    """
    DEPRECATED: Superseded by BackgroundMusicManager.
    Kept to avoid ImportError if still referenced. Logs a warning on instantiation.
    """

    def __init__(self, config):
        self.config = config
        if _DEPRECATED:
            logger.warning(
                "[MUSIC] ForceMusic is deprecated and superseded by BackgroundMusicManager. "
                "This instance will still function but should be replaced."
            )

    async def add_background_music_guaranteed(self, audio_file: str, duration: float) -> str:
        """FORCE background music to work no matter what"""
        try:
            logger.info("🎵 FORCING BACKGROUND MUSIC INTEGRATION...")

            # STEP 1: Find music files aggressively
            music_file = await self._find_music_file()

            if music_file:
                logger.info(f"🎵 USING MUSIC FILE: {music_file}")
                return await self._mix_with_file(audio_file, music_file, duration)
            else:
                logger.info("🎵 CREATING BACKGROUND MUSIC...")
                return await self._create_and_mix_music(audio_file, duration)

        except Exception as e:
            logger.error(f"❌ Music failed: {e}")
            # Return original audio but log it
            return audio_file

    async def _find_music_file(self):
        """Aggressively find any music file"""
        music_locations = [
            "assets/music",
            "assets/background_music",
            "assets/audio",
            "music",
            "background_music",
            "assets",
            "."
        ]

        for location in music_locations:
            path = Path(location)
            if path.exists():
                # Look for ANY audio files
                for ext in ['*.mp3', '*.wav', '*.m4a', '*.aac', '*.ogg']:
                    files = list(path.glob(ext)) + list(path.glob(ext.upper()))
                    if files:
                        logger.info(f"🎵 Found {len(files)} music files in {location}")
                        return str(files[0])  # Use first found file

        logger.warning("❌ No music files found anywhere")
        return None

    async def _mix_with_file(self, audio_file: str, music_file: str, duration: float):
        """Mix with found music file"""
        try:
            # Load audio
            main_audio = AudioSegment.from_wav(audio_file)
            background_music = AudioSegment.from_file(music_file)

            # Calculate required length
            required_ms = len(main_audio)

            # Loop music if needed
            if len(background_music) < required_ms:
                loops = math.ceil(required_ms / len(background_music))
                background_music = background_music * loops
                logger.info(f"🔄 Looped music {loops} times")

            # Trim to exact length
            background_music = background_music[:required_ms]

            background_music = background_music - _MUSIC_FILE_DUCK_DB

            # Mix them
            mixed = main_audio.overlay(background_music)

            # Save
            mixed_file = audio_file.replace('.wav', '_mixed.wav')
            mixed.export(mixed_file, format="wav")

            logger.info("✅ BACKGROUND MUSIC SUCCESSFULLY ADDED!")
            return mixed_file

        except Exception as e:
            logger.error(f"❌ Music mixing failed: {e}")
            raise

    async def _create_and_mix_music(self, audio_file: str, duration: float):
        """Create background music from scratch"""
        try:
            from pydub.generators import Sine, Sawtooth

            logger.info("🎵 Generating professional background music...")

            # Create professional-sounding music
            duration_ms = duration * 1000

            # Chord progression for medical/educational vibe
            chords = [
                (220, 262, 330),  # A minor
                (196, 247, 294),  # G major
                (247, 294, 370),  # B minor
                (220, 262, 330),  # A minor
            ]

            background_music = AudioSegment.silent(duration=0)
            chord_duration = duration_ms / len(chords)

            for i, chord in enumerate(chords):
                # Create chord with multiple oscillators
                chord_audio = AudioSegment.silent(duration=chord_duration)

                for freq in chord:
                    # Main tone
                    main = Sine(freq).to_audio_segment(duration=chord_duration)
                    # Harmony
                    harmony = Sine(freq * 1.5).to_audio_segment(duration=chord_duration) - 8
                    # Bass
                    bass = Sine(freq * 0.5).to_audio_segment(duration=chord_duration) - 12

                    chord_audio = chord_audio.overlay(main)
                    chord_audio = chord_audio.overlay(harmony)
                    chord_audio = chord_audio.overlay(bass)

                # Add effects
                chord_audio = chord_audio.fade_in(500).fade_out(500)
                background_music = background_music.append(chord_audio)

            # Trim to exact duration
            background_music = background_music[:duration_ms]

            # Load main audio
            main_audio = AudioSegment.from_wav(audio_file)

            background_music = background_music - _MUSIC_GEN_DUCK_DB

            # Mix
            mixed = main_audio.overlay(background_music)
            mixed_file = audio_file.replace('.wav', '_mixed.wav')
            mixed.export(mixed_file, format="wav")

            logger.info("✅ GENERATED BACKGROUND MUSIC ADDED!")
            return mixed_file

        except Exception as e:
            logger.error(f"❌ Generated music failed: {e}")
            raise