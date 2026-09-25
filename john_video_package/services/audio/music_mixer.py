# services/audio/music_mixer.py
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

class MusicMixer:
    """
    STUB: mix_music always returns None to route callers to BackgroundMusicManager.
    File preserved to avoid ImportError at startup. Do not add implementation here.
    """

    def __init__(self, config):
        self.config = config
        logger.info("[MUSIC] MusicMixer initialized (stub — delegates to BackgroundMusicManager)")

    async def mix_music(
        self,
        narration_path: str,
        output_path: str,
        music_style: str = "ambient_calm",
        volume_balance: float = 0.2,
        ducking_enabled: bool = True,
    ) -> Optional[str]:
        """Intentional stub: returns None to trigger BackgroundMusicManager fallback."""
        logger.info("[MUSIC] MusicMixer.mix_music → returning None (stub, triggers fallback)")
        return None