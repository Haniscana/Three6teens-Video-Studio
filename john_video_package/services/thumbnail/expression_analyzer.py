# expression_analyzer.py
"""
Facial-expression analysis for thumbnail face scoring.

Uses MediaPipe Face Landmarker blendshapes (52 ARKit-style coefficients, CPU).
Blendshapes are geometric intensities, so we get *how strong* an expression
is, not just a class label. The blendshape -> expression formulas below are
transparent heuristics (weights are starting values, tune with
verify_phase1.py on your own sample images), not a trained classifier.

Never raises. If mediapipe or the model file is missing, available is False
and analyze() returns None; callers fall back to geometry-only scoring.
"""
from __future__ import annotations

import logging
import threading
from typing import Any, Dict, Optional

try:
    from .model_assets import get_model_path
except ImportError:  # flat layout
    from model_assets import get_model_path  # type: ignore

logger = logging.getLogger(__name__)

EXPRESSIONS = ("surprise", "fear", "concern", "joy", "serious", "intrigue")


def _g(bs: Dict[str, float], name: str) -> float:
    try:
        return float(bs.get(name, 0.0) or 0.0)
    except Exception:
        return 0.0


def _avg(bs: Dict[str, float], a: str, b: str) -> float:
    return (_g(bs, a) + _g(bs, b)) / 2.0


def _sat(x: float, k: float) -> float:
    return max(0.0, min(1.0, x / k))


def scores_from_blendshapes(bs: Dict[str, float]) -> Dict[str, float]:
    """Pure function: blendshape dict -> {expression: 0..1, 'neutral': 0..1}."""
    eye_wide = _sat(_avg(bs, "eyeWideLeft", "eyeWideRight"), 0.45)
    brow_in = _sat(_g(bs, "browInnerUp"), 0.55)
    brow_out = _sat(_avg(bs, "browOuterUpLeft", "browOuterUpRight"), 0.50)
    brow_dn = _sat(_avg(bs, "browDownLeft", "browDownRight"), 0.55)
    jaw = _sat(_g(bs, "jawOpen"), 0.50)
    smile = _sat(_avg(bs, "mouthSmileLeft", "mouthSmileRight"), 0.60)
    cheek = _sat(_avg(bs, "cheekSquintLeft", "cheekSquintRight"), 0.50)
    frown = _sat(_avg(bs, "mouthFrownLeft", "mouthFrownRight"), 0.45)
    stretch = _sat(_avg(bs, "mouthStretchLeft", "mouthStretchRight"), 0.45)
    press = _sat(_avg(bs, "mouthPressLeft", "mouthPressRight"), 0.45)
    sneer = _sat(_avg(bs, "noseSneerLeft", "noseSneerRight"), 0.45)
    squint = _sat(_avg(bs, "eyeSquintLeft", "eyeSquintRight"), 0.50)

    calm_mouth = 1.0 - 0.6 * jaw
    no_smile = 1.0 - 0.7 * smile

    raw = {
        "surprise": 0.30 * eye_wide + 0.25 * brow_in + 0.15 * brow_out + 0.30 * jaw,
        "fear": (0.30 * eye_wide + 0.30 * brow_in + 0.25 * stretch + 0.15 * jaw) * no_smile,
        "concern": (0.45 * brow_in + 0.45 * frown + 0.10 * press) * no_smile,
        "joy": 0.70 * smile + 0.30 * cheek,
        "serious": (0.45 * brow_dn + 0.20 * press + 0.15 * sneer + 0.20 * squint) * no_smile,
        "intrigue": (0.45 * brow_out + 0.25 * brow_in + 0.15 * eye_wide + 0.15 * smile) * calm_mouth,
    }
    out = {k: round(max(0.0, min(1.0, v)), 3) for k, v in raw.items()}
    out["neutral"] = round(max(0.0, 1.0 - max(out.values())), 3)
    return out


def summarize_blendshapes(bs: Dict[str, float]) -> Dict[str, Any]:
    scores = scores_from_blendshapes(bs)
    strongest = max(EXPRESSIONS, key=lambda k: scores[k])
    intensity = scores[strongest]
    blink = _avg(bs, "eyeBlinkLeft", "eyeBlinkRight")
    look = max(
        _g(bs, n) for n in (
            "eyeLookInLeft", "eyeLookOutLeft", "eyeLookUpLeft", "eyeLookDownLeft",
            "eyeLookInRight", "eyeLookOutRight", "eyeLookUpRight", "eyeLookDownRight",
        )
    )
    return {
        "scores": scores,
        "label": strongest if intensity >= 0.25 else "neutral",
        "intensity": intensity,
        "eye_open": blink < 0.50,
        "gaze_ok": look < 0.50,
    }


class ExpressionAnalyzer:
    """Lazy MediaPipe Face Landmarker wrapper (thread-safe, CPU)."""

    def __init__(self, model_path: Optional[str] = None, landmarker: Any = None) -> None:
        self._path = model_path
        self._lm = landmarker
        self._tried = landmarker is not None
        self._lock = threading.Lock()

    def _ensure(self) -> None:
        if self._lm is not None or self._tried:
            return
        self._tried = True
        try:
            path = self._path or get_model_path("face_landmarker")
            if not path:
                logger.info("ExpressionAnalyzer: face_landmarker model unavailable")
                return
            from mediapipe.tasks.python import BaseOptions, vision
            opts = vision.FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=path),
                running_mode=vision.RunningMode.IMAGE,
                num_faces=1,
                min_face_detection_confidence=0.3,
                min_face_presence_confidence=0.3,
                output_face_blendshapes=True,
            )
            self._lm = vision.FaceLandmarker.create_from_options(opts)
        except Exception as exc:
            logger.warning("ExpressionAnalyzer disabled: %s", exc)
            self._lm = None

    @property
    def available(self) -> bool:
        self._ensure()
        return self._lm is not None

    def analyze(self, bgr_crop) -> Optional[Dict[str, Any]]:
        """bgr_crop: a face crop with some margin. Returns summary or None."""
        if not self.available:
            return None
        try:
            import cv2
            import mediapipe as mp
            import numpy as np
            rgb = np.ascontiguousarray(cv2.cvtColor(bgr_crop, cv2.COLOR_BGR2RGB))
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            with self._lock:
                result = self._lm.detect(image)
            if not result.face_blendshapes:
                return None
            bs = {c.category_name: c.score for c in result.face_blendshapes[0]}
            return summarize_blendshapes(bs)
        except Exception as exc:
            logger.debug("ExpressionAnalyzer.analyze failed: %s", exc)
            return None
