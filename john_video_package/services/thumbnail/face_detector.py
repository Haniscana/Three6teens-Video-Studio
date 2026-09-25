import logging
import os
import threading
from typing import Any, Dict, List, Optional

try:
    import cv2
    import numpy as np
    _CV2_OK = True
except ImportError:
    _CV2_OK = False

try:
    from .model_assets import get_model_path
    from .expression_analyzer import ExpressionAnalyzer
except ImportError:  # flat layout
    from model_assets import get_model_path  # type: ignore
    from expression_analyzer import ExpressionAnalyzer  # type: ignore

logger = logging.getLogger(__name__)

_YUNET_MAX_SIDE = 640      # detector input is downscaled to this longest side
_YUNET_SCORE = 0.60        # detection confidence threshold
_EXPR_MIN_AREA = 0.03      # skip expression analysis for faces smaller than 3 % of frame


class FaceDetector:
    """
    Face detection with rich spatial + expression metadata.
    Never raises — safe to call anywhere in the pipeline.

    Backends (env THUMB_FACE_BACKEND = auto | yunet | haar):
      * YuNet (OpenCV FaceDetectorYN) — primary when its model file is available
      * Haar cascade — fallback, and always used as the eye cascade fallback
    Expression (MediaPipe Face Landmarker blendshapes) is computed for the
    largest face only, on a face crop, and only if the model is available
    (env THUMB_EXPRESSION=0 disables it).

    All keys of the previous schema are preserved; new keys are additive.
    """

    def __init__(self, expression_analyzer: Optional[ExpressionAnalyzer] = None):
        self.enabled = False
        self.backend = "none"
        self.face_cascade = None
        self.eye_cascade = None
        self._yunet = None
        self._yunet_lock = threading.Lock()
        self._expr = expression_analyzer
        self._expr_enabled = os.getenv("THUMB_EXPRESSION", "1") != "0"

        if not _CV2_OK:
            return

        pref = os.getenv("THUMB_FACE_BACKEND", "auto").strip().lower()
        if pref in ("auto", "yunet"):
            self._init_yunet()
        self._init_haar()

        if self._yunet is not None:
            self.enabled, self.backend = True, "yunet"
        elif self.face_cascade is not None:
            self.enabled, self.backend = True, "haar"
        logger.info("FaceDetector backend=%s expression=%s",
                    self.backend, "on" if self._expr_enabled else "off")

    # ── Backend init ──────────────────────────────────────────────────────────

    def _init_yunet(self) -> None:
        try:
            if not hasattr(cv2, "FaceDetectorYN"):
                logger.info("FaceDetector: this OpenCV has no FaceDetectorYN; using Haar")
                return
            path = get_model_path("yunet")
            if not path:
                return
            self._yunet = cv2.FaceDetectorYN.create(
                path, "", (320, 320), _YUNET_SCORE, 0.3, 200)
        except Exception as exc:
            logger.warning("FaceDetector: YuNet init failed (%s); using Haar", exc)
            self._yunet = None

    def _init_haar(self) -> None:
        try:
            fc_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
            ec_path = cv2.data.haarcascades + "haarcascade_eye.xml"
            fc = cv2.CascadeClassifier(fc_path)
            ec = cv2.CascadeClassifier(ec_path) if os.path.exists(ec_path) else None
            if not fc.empty():
                self.face_cascade = fc
                self.eye_cascade = ec if (ec and not ec.empty()) else None
        except Exception:
            self.face_cascade = None

    def _get_expr(self) -> Optional[ExpressionAnalyzer]:
        if not self._expr_enabled:
            return None
        if self._expr is None:
            self._expr = ExpressionAnalyzer()
        return self._expr

    # ── Public API ────────────────────────────────────────────────────────────

    def analyze_image(self, image_path: str) -> Dict:
        """
        Returns enriched face metadata dict.

        Legacy keys
        -----------
        face_detected, face_count, dominant_position ("left"|"right"|"center"),
        eye_visible, face_area_ratio, face_dominant (single face >= 12 %), faces

        Per-face keys (legacy): x y w h cx cy position eye_visible area_ratio
                                aspect_ok clipped
        Per-face keys (new):    score frontal yaw_ratio sharpness brightness
                                expression expression_intensity

        New top-level keys (describe the largest face)
        ----------------------------------------------
        detector, expression ("unknown" if not analysed), expression_scores,
        expression_intensity, expression_available, gaze_ok (None if unknown),
        frontal (None if unknown), face_sharpness, face_brightness

        eye_visible means "eyes open": from blendshapes when available,
        otherwise from the Haar eye cascade as before.
        """
        empty = self._empty_result()
        if not self.enabled:
            return empty
        try:
            return self._analyze(image_path, empty)
        except Exception as exc:  # never raise
            logger.debug("FaceDetector.analyze_image failed: %s", exc)
            return empty

    # ── Core ──────────────────────────────────────────────────────────────────

    def _analyze(self, image_path: str, empty: Dict) -> Dict:
        image_path = self._resolve_path(image_path)
        if not os.path.exists(image_path):
            return empty
        img = cv2.imread(image_path)
        if img is None:
            return empty

        ih, iw = img.shape[:2]
        img_area = max(iw * ih, 1)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        if self._yunet is not None:
            dets = self._detect_yunet(img)
            detector = "yunet"
        else:
            dets = self._detect_haar(gray)
            detector = "haar"
        if not dets:
            return empty

        gray_eq = cv2.equalizeHist(gray) if self.eye_cascade is not None else None

        faces: List[Dict[str, Any]] = []
        any_eye_visible = False

        for d in dets:
            rx, ry, rw, rh = d["box"]
            clipped = (rx <= 2 or ry <= 2 or rx + rw >= iw - 2 or ry + rh >= ih - 2)
            x, y = max(0, int(round(rx))), max(0, int(round(ry)))
            w = max(1, min(int(round(rw)), iw - x))
            h = max(1, min(int(round(rh)), ih - y))
            if w < 24 or h < 24:
                continue

            cx, cy = int(x + w / 2), int(y + h / 2)
            area_ratio = (w * h) / img_area
            aspect_ok = 0.6 <= (w / max(h, 1)) <= 1.6

            eye_vis = False
            if self.eye_cascade is not None and gray_eq is not None:
                try:
                    roi = gray_eq[y:y + h, x:x + w]
                    eyes = self.eye_cascade.detectMultiScale(roi, 1.1, 4, minSize=(10, 10))
                    eye_vis = len(eyes) > 0
                except Exception:
                    pass
            any_eye_visible = any_eye_visible or eye_vis

            pos = "left" if cx < iw * 0.38 else ("right" if cx > iw * 0.62 else "center")

            crop = gray[y:y + h, x:x + w]
            small = cv2.resize(crop, (96, 96), interpolation=cv2.INTER_AREA)
            sharp = float(cv2.Laplacian(small, cv2.CV_64F).var())
            bright = float(small.mean())

            yaw_ratio, frontal = self._pose_from_landmarks(d.get("landmarks"))

            faces.append({
                "x": x, "y": y, "w": w, "h": h, "cx": cx, "cy": cy,
                "position": pos,
                "eye_visible": eye_vis,
                "area_ratio": round(area_ratio, 4),
                "aspect_ok": aspect_ok,
                "clipped": bool(clipped),
                "score": round(float(d.get("score", 0.0)), 3),
                "frontal": frontal,
                "yaw_ratio": yaw_ratio,
                "sharpness": round(sharp, 1),
                "brightness": round(bright, 1),
                "expression": "unknown",
                "expression_intensity": 0.0,
            })

        if not faces:
            return empty

        largest = max(faces, key=lambda f: f["area_ratio"])
        largest_ratio = largest["area_ratio"]

        result = self._empty_result()
        result.update({
            "face_detected": True,
            "face_count": len(faces),
            "dominant_position": largest["position"],
            "eye_visible": any_eye_visible,
            "face_area_ratio": round(largest_ratio, 4),
            "face_dominant": (len(faces) == 1 and largest_ratio >= 0.12),
            "faces": faces,
            "detector": detector,
            "frontal": largest["frontal"],
            "face_sharpness": largest["sharpness"],
            "face_brightness": largest["brightness"],
        })

        # ── Expression on the largest face (bounded cost) ─────────────────────
        if largest_ratio >= _EXPR_MIN_AREA:
            expr = self._get_expr()
            if expr is not None and expr.available:
                res = expr.analyze(self._expression_crop(img, largest))
                if res:
                    largest["expression"] = res["label"]
                    largest["expression_intensity"] = round(float(res["intensity"]), 3)
                    result.update({
                        "expression": res["label"],
                        "expression_scores": res["scores"],
                        "expression_intensity": round(float(res["intensity"]), 3),
                        "expression_available": True,
                        "gaze_ok": bool(res["gaze_ok"]),
                        "eye_visible": bool(res["eye_open"]),
                    })
        return result

    # ── Detection backends ────────────────────────────────────────────────────

    def _detect_yunet(self, img) -> List[Dict[str, Any]]:
        ih, iw = img.shape[:2]
        scale = min(1.0, _YUNET_MAX_SIDE / float(max(ih, iw)))
        if scale < 1.0:
            sw, sh = max(1, int(iw * scale)), max(1, int(ih * scale))
            small = cv2.resize(img, (sw, sh), interpolation=cv2.INTER_AREA)
        else:
            sw, sh, small = iw, ih, img
        try:
            with self._yunet_lock:
                self._yunet.setInputSize((sw, sh))
                _, rows = self._yunet.detect(small)
        except Exception as exc:
            logger.debug("YuNet detect failed: %s", exc)
            return []
        if rows is None:
            return []
        inv = 1.0 / scale
        out = []
        for r in rows:
            out.append({
                "box": (float(r[0]) * inv, float(r[1]) * inv,
                        float(r[2]) * inv, float(r[3]) * inv),
                "landmarks": [(float(r[4 + 2 * i]) * inv, float(r[5 + 2 * i]) * inv)
                              for i in range(5)],
                "score": float(r[14]),
            })
        return out

    def _detect_haar(self, gray) -> List[Dict[str, Any]]:
        if self.face_cascade is None:
            return []
        try:
            eq = cv2.equalizeHist(gray)
            raw = self.face_cascade.detectMultiScale(
                eq, scaleFactor=1.08, minNeighbors=4, minSize=(30, 30),
                flags=cv2.CASCADE_SCALE_IMAGE)
        except Exception:
            return []
        return [{"box": (float(x), float(y), float(w), float(h)),
                 "landmarks": None, "score": 0.5} for (x, y, w, h) in raw]

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _pose_from_landmarks(lm):
        """YuNet landmark order: right eye, left eye, nose, right mouth, left mouth.
        yaw_ratio ~ nose offset from the eye midpoint in inter-eye units;
        |ratio| < 0.35 is treated as roughly frontal (heuristic)."""
        if not lm:
            return None, None
        try:
            (rex, rey), (lex, ley), (nx, _ny) = lm[0], lm[1], lm[2]
            eye_dist = max(abs(lex - rex), 1e-6)
            yaw = (nx - (rex + lex) / 2.0) / eye_dist
            return round(float(yaw), 3), bool(abs(yaw) < 0.35)
        except Exception:
            return None, None

    @staticmethod
    def _expression_crop(img, face: Dict[str, Any], margin: float = 0.35):
        ih, iw = img.shape[:2]
        x, y, w, h = face["x"], face["y"], face["w"], face["h"]
        x0, y0 = max(0, int(x - margin * w)), max(0, int(y - margin * h))
        x1, y1 = min(iw, int(x + w * (1 + margin))), min(ih, int(y + h * (1 + margin)))
        crop = img[y0:y1, x0:x1]
        side = max(crop.shape[:2])
        if side < 256:
            f = 256.0 / side
            crop = cv2.resize(crop, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)
        elif side > 512:
            f = 512.0 / side
            crop = cv2.resize(crop, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        return crop

    @staticmethod
    def _empty_result() -> Dict:
        return {
            "face_detected":        False,
            "face_count":           0,
            "dominant_position":    "center",
            "eye_visible":          False,
            "face_area_ratio":      0.0,
            "face_dominant":        False,
            "faces":                [],
            # additive (v2)
            "detector":             "none",
            "expression":           "unknown",
            "expression_scores":    {},
            "expression_intensity": 0.0,
            "expression_available": False,
            "gaze_ok":              None,
            "frontal":              None,
            "face_sharpness":       0.0,
            "face_brightness":      0.0,
        }

    @staticmethod
    def _resolve_path(path: str) -> str:
        if os.path.exists(path):
            return path
        base = os.path.splitext(path)[0]
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            c = base + ext
            if os.path.exists(c):
                return c
        return path
