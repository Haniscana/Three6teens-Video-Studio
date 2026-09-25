"""
John Video Package - Automated Video Creation Pipeline
"""

__version__ = "1.0.0"
__author__ = "Three6teens"
__description__ = "Automated video creation pipeline for medical education content"

# Import with error handling
try:
    from john_video_package.core.config import load_config
    from john_video_package.core.models import VideoConfig
    from john_video_package.services.pipeline.intelligent_orchestrator import IntelligentVideoOrchestrator

    __all__ = [
        "load_config",
        "VideoConfig",
        "IntelligentVideoOrchestrator"
    ]

except ImportError as e:
    print(f"Warning: Some imports failed: {e}")
    __all__ = []