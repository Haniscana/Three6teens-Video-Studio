"""
Compatibility proxy: the real metadata app lives in services/content/metadata/.
This file exists to stop import warnings and provide a stub until that module is restored.
"""

try:
    from john_video_package.services.content import metadata as _real_metadata
    # Export everything from the real module
    globals().update(vars(_real_metadata))
except Exception:
    # Fallback stub so nothing crashes
    class SmartMetadataGenerator:
        def __init__(self, *args, **kwargs):
            print("[Info] SmartMetadataGenerator stub loaded (real module missing).")

        def generate(self, *args, **kwargs):
            print("[Info] Metadata generator stub called; no metadata generated.")
            return None

    _real_metadata = None

__all__ = ["SmartMetadataGenerator"]
