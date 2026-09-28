# john_video_package/services/audio/__init__.py
from .tts_engine import ProfessionalTTSEngine
from .background_music import BackgroundMusicManager
from .signature_music_generator import SignatureMusicGenerator

__all__ = [
    'ProfessionalTTSEngine',
    'BackgroundMusicManager',
    'SignatureMusicGenerator',
]