# services/audio/audio_volume_fixer.py
# COMPATIBILITY WRAPPER — all processing routed to volume_fixer.AudioVolumeFixer (canonical)
import os
import logging
from pydub import AudioSegment

logger = logging.getLogger(__name__)

# Preserved for legacy fallback path only
_LEGACY_BOOST_DB = 8

# Module-level cache; avoids repeated instantiation and circular-import risk at load time
# Module-level cache removed — replaced with instance-level lazy init.
# Kept as None for any external code that references this name directly.
_canonical_fixer_instance = None


class AudioVolumeFixer:
    """Backward-compatible wrapper. Delegates to volume_fixer.AudioVolumeFixer."""

    def __init__(self, config):
        self.config = config
        self._canonical_fixer = None  # instance-scoped; not shared across renders

    def _get_canonical_fixer(self):
        """Lazy-load canonical fixer on first use for this instance."""
        if self._canonical_fixer is None:
            try:
                from .volume_fixer import AudioVolumeFixer as _Canonical
                self._canonical_fixer = _Canonical(self.config)
                logger.debug("[VOLUME] Canonical volume_fixer loaded into audio_volume_fixer shim")
            except ImportError as exc:
                logger.warning(f"[VOLUME] Could not import canonical volume_fixer: {exc}")
        return self._canonical_fixer

    async def fix_audio_volume(self, audio_path: str) -> str:
        """Route to canonical fixer. Fall back to legacy +8 dB boost only if unavailable."""
        logger.info("[VOLUME] audio_volume_fixer shim → delegating to canonical volume_fixer")
        try:
            fixer = self._get_canonical_fixer()
            if fixer is not None:
                return await fixer.fix_audio_volume(audio_path)
        except Exception as exc:
            logger.warning(f"[VOLUME] Canonical fixer raised {exc}; falling back to legacy boost")

        # Legacy fallback — only reached if canonical fixer is unavailable
        try:
            audio = AudioSegment.from_file(audio_path)
            boosted = audio + _LEGACY_BOOST_DB
            output_path = audio_path.replace('.wav', '_BOOSTED.wav')
            boosted.export(output_path, format="wav")
            logger.info(f"[VOLUME] Legacy boost applied: +{_LEGACY_BOOST_DB} dB → {output_path}")
            return output_path
        except Exception as exc:
            logger.warning(f"[VOLUME] Legacy boost also failed: {exc}")
            return audio_path