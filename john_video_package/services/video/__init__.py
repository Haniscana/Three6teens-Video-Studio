"""
Easy Medics Daily - Video Services Package
"""

import logging

logger = logging.getLogger(__name__)
logger.debug("Initializing Easy Medics Daily video services...")

try:
    from .composer import VideoComposer
    from .enhanced_subtitle_composer import EnhancedSubtitleComposer
    # REMOVE this line - OrchestratorSceneGenerator doesn't exist
    # from .scene_generator import OrchestratorSceneGenerator
    __all__ = ["VideoComposer", "EnhancedSubtitleComposer"]  # Remove OrchestratorSceneGenerator
    logger.debug("✅ video.services initialized successfully")
except Exception as e:
    logger.warning(f"⚠️ Some video components could not be imported: {e}")
    __all__ = []