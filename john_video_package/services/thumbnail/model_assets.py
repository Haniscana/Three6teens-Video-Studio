# model_assets.py
"""
Model registry + safe on-demand download for the Phase-1 thumbnail stack.

Design rules
------------
* Never raises. get_model_path() returns a path or None; callers degrade.
* One failed download writes a marker so a run without internet does not
  retry (and stall) on every image. Retry window: THUMB_RETRY_HOURS (default 6).
* Everything is overridable by environment variable:
    THUMB_MODELS_DIR             directory holding the model files
    THUMB_AUTO_DOWNLOAD=0        never download; use only files already present
    THUMB_MODEL_<KEY>_PATH       explicit file for one model
    THUMB_MODEL_<KEY>_URL        alternate download URL for one model
  <KEY> is the upper-case registry key, e.g. THUMB_MODEL_YUNET_PATH.

NOTE: URLs below are the public upstream locations. Integrity hashes are
deliberately not pinned here because they could not be verified from the
build environment; run verify_phase1.py after the first download.
"""
from __future__ import annotations

import logging
import os
import time
import urllib.request
from pathlib import Path
from typing import Dict, Optional

logger = logging.getLogger(__name__)

_CLIP_BASE = "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/main"

MODELS: Dict[str, Dict[str, str]] = {
    "yunet": {
        "file": "face_detection_yunet_2023mar.onnx",
        "url": "https://github.com/opencv/opencv_zoo/raw/main/models/"
               "face_detection_yunet/face_detection_yunet_2023mar.onnx",
    },
    "face_landmarker": {
        "file": "face_landmarker.task",
        "url": "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
               "face_landmarker/float16/1/face_landmarker.task",
    },
    "clip_vision": {
        "file": "clip_vit_b32_vision_q.onnx",
        "url": f"{_CLIP_BASE}/onnx/vision_model_quantized.onnx",
    },
    "clip_text": {
        "file": "clip_vit_b32_text_q.onnx",
        "url": f"{_CLIP_BASE}/onnx/text_model_quantized.onnx",
    },
    "clip_tokenizer": {
        "file": "clip_tokenizer.json",
        "url": f"{_CLIP_BASE}/tokenizer.json",
    },
}

_MIN_BYTES = 1024  # anything smaller is an error page, not a model


def models_dir() -> Path:
    env = os.getenv("THUMB_MODELS_DIR")
    candidates = [Path(env)] if env else []
    candidates += [Path(__file__).resolve().parent / "models",
                   Path.home() / ".cache" / "john_video" / "thumb_models"]
    for d in candidates:
        try:
            d.mkdir(parents=True, exist_ok=True)
            if os.access(d, os.W_OK):
                return d
        except Exception:
            continue
    return candidates[-1]


def _marker(path: Path) -> Path:
    return path.with_name(path.name + ".failed")


def _recently_failed(path: Path) -> bool:
    m = _marker(path)
    try:
        hours = float(os.getenv("THUMB_RETRY_HOURS", "6"))
        return m.exists() and (time.time() - m.stat().st_mtime) < hours * 3600
    except Exception:
        return False


def _download(url: str, dest: Path, timeout: int = 60) -> bool:
    tmp = dest.with_name(dest.name + ".part")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "john_video/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r, open(tmp, "wb") as f:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
        if tmp.stat().st_size < _MIN_BYTES:
            raise IOError("downloaded file too small")
        os.replace(tmp, dest)
        try:
            _marker(dest).unlink()
        except Exception:
            pass
        return True
    except Exception as exc:
        logger.warning("model download failed (%s): %s", dest.name, exc)
        try:
            tmp.unlink()
        except Exception:
            pass
        try:
            _marker(dest).write_text(str(exc)[:200])
        except Exception:
            pass
        return False


def get_model_path(key: str, download: Optional[bool] = None) -> Optional[str]:
    """Return the local path for a registry model, downloading it if allowed."""
    try:
        explicit = os.getenv(f"THUMB_MODEL_{key.upper()}_PATH")
        if explicit:
            return explicit if os.path.exists(explicit) else None
        spec = MODELS[key]
        dest = models_dir() / spec["file"]
        if dest.exists() and dest.stat().st_size >= _MIN_BYTES:
            return str(dest)
        if download is None:
            download = os.getenv("THUMB_AUTO_DOWNLOAD", "1") != "0"
        if not download or _recently_failed(dest):
            return None
        url = os.getenv(f"THUMB_MODEL_{key.upper()}_URL", spec["url"])
        logger.info("downloading model %s -> %s", key, dest)
        return str(dest) if _download(url, dest) else None
    except Exception as exc:
        logger.debug("get_model_path(%s) failed: %s", key, exc)
        return None


def cpu_threads() -> int:
    """Conservative thread count: fast on a 4-core i5 without starving the
    rest of the pipeline (FFmpeg etc.) on older machines."""
    try:
        n = os.cpu_count() or 2
        return max(1, min(4, n // 2 if n > 2 else n))
    except Exception:
        return 2
