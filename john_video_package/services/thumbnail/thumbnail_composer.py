from __future__ import annotations

import logging
import math
import os
import re
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# ── PIL (required) ──────────────────────────────────────────────────────────
try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance, ImageOps
    _PIL_AVAILABLE = True
    _PIL_OK = True
except ImportError:
    _PIL_AVAILABLE = False
    _PIL_OK = False

# ── NumPy (required for colour ops) ─────────────────────────────────────────
try:
    import numpy as np
    _NP_AVAILABLE = True
    _NP_OK = True
except ImportError:
    _NP_AVAILABLE = False
    _NP_OK = False

# ── OpenCV (optional — graceful) ────────────────────────────────────────────
try:
    import cv2 as _cv2
    _CV2_AVAILABLE = True
except ImportError:
    _CV2_AVAILABLE = False

_CV2_OK = _CV2_AVAILABLE

# ── Logging ─────────────────────────────────────────────────────────────────
logger = logging.getLogger(__name__)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.setLevel(logging.INFO)

# ── Constants ────────────────────────────────────────────────────────────────
THUMB_W, THUMB_H = 1280, 720          # YouTube standard thumbnail
SAFE_MARGIN      = 48                 # px — keep text inside this border
MIN_FONT_SIZE    = 52
MAX_FONT_SIZE    = 160
OUTPUT_DIR       = Path("temp_thumbnails")
_SAFE_M = 48
_THUMB_W, _THUMB_H = 1280, 720

# Colour palette (R, G, B, A)
_WHITE   = (255, 255, 255, 255)
_YELLOW  = (255, 230,  30, 255)
_RED     = (220,  30,  30, 255)
_ORANGE  = (255, 140,   0, 255)
_BLACK   = (  0,   0,   0, 255)
_SHADOW  = (  0,   0,   0, 180)

# Gradient presets  (top_RGBA, bottom_RGBA)
_GRAD_DARK_BOTTOM  = ((0,0,0,0),   (0,0,0,220))
_GRAD_DARK_TOP     = ((0,0,0,200), (0,0,0,0))
_GRAD_RED_TOP      = ((180,0,0,200),(0,0,0,0))
_GRAD_DRAMA_FULL   = ((0,0,0,120), (0,0,0,200))

# Font search paths (fallbacks for systems without a specific font)
_FONT_SEARCH = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/Arial.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/arial.ttf",
]


# ══════════════════════════════════════════════════════════════════════════════
# ── PATCH START: Smart adaptive text placement ────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

# Candidate placement zones — (x_frac, y_frac, w_frac, h_frac) of image dims
_TEXT_ZONES: Dict[str, Tuple[float, float, float, float]] = {
    "top":          (0.05, 0.02,  0.90, 0.22),
    "bottom":       (0.05, 0.75,  0.90, 0.22),
    "upper_left":   (0.02, 0.05,  0.42, 0.30),
    "upper_right":  (0.54, 0.05,  0.42, 0.30),
    "middle_left":  (0.02, 0.35,  0.40, 0.30),
    "middle_right": (0.56, 0.35,  0.40, 0.30),
    "bottom_left":  (0.02, 0.72,  0.42, 0.26),
    "bottom_right": (0.54, 0.72,  0.42, 0.26),
}

# When face is centered/dominant: restrict to vertical extremes only
_CENTER_FACE_SAFE_ZONES = {"top", "bottom"}


# ── PATCH: Smart text placement with face/object collision avoidance (Issue 3) ─

class SmartTextPlacer:
    """
    Evaluates 6 canonical placement zones and selects the one with the
    best negative space, face avoidance, and contrast opportunity.
    Never raises — returns safe defaults on any error.
    """

    # Zone definitions as normalised (rx0, ry0, rx1, ry1) fractions
    ZONES = {
        "top-left":      (0.00, 0.00, 0.48, 0.34),
        "top-center":    (0.26, 0.00, 0.74, 0.34),
        "top-right":     (0.52, 0.00, 1.00, 0.34),
        "bottom-left":   (0.00, 0.66, 0.48, 1.00),
        "bottom-center": (0.26, 0.66, 0.74, 1.00),
        "bottom-right":  (0.52, 0.66, 1.00, 1.00),
    }

    def select_zone(
        self,
        img_w:      int,
        img_h:      int,
        face_data:  dict,
        n_lines:    int = 1,
    ) -> dict:
        """
        Returns a placement dict:
        {
          "zone":   str,       # e.g. "bottom-left"
          "x":      int,       # absolute pixel x for text anchor
          "y":      int,       # absolute pixel y
          "anchor": str,       # "left" | "center" | "right"
        }
        """
        zone_scores: dict = {}

        for zone, (rx0, ry0, rx1, ry1) in self.ZONES.items():
            score = 5.0

            # Corner/edge zones tend to have more negative space
            if "left" in zone or "right" in zone:
                score += 0.5
            # Top-center is often focal region — mild penalty
            if zone == "top-center":
                score -= 0.5
            # Bottom zones safer for text legibility in most compositions
            if "bottom" in zone:
                score += 0.3

            # ── Face/eye collision avoidance ──────────────────────────────
            if face_data and face_data.get("face_detected"):
                for face in face_data.get("faces", []):
                    fx0 = face["x"] / img_w
                    fy0 = face["y"] / img_h
                    fx1 = (face["x"] + face["w"]) / img_w
                    fy1 = (face["y"] + face["h"]) / img_h

                    # Full face overlap → heavy penalty
                    if self._overlaps(rx0, ry0, rx1, ry1, fx0, fy0, fx1, fy1):
                        score -= 3.5

                    # Eye region (top 55 % of face bbox) → additional penalty
                    eye_fy1 = fy0 + (fy1 - fy0) * 0.55
                    if self._overlaps(rx0, ry0, rx1, ry1, fx0, fy0, fx1, eye_fy1):
                        score -= 1.5

                # Reward zone on opposite side from dominant face
                dom = face_data.get("dominant_position", "center")
                if dom == "left" and "right" in zone:
                    score += 2.0
                elif dom == "right" and "left" in zone:
                    score += 2.0
                elif dom == "center" and zone in ("bottom-left", "bottom-right"):
                    score += 1.0

            zone_scores[zone] = score

        best_zone = max(zone_scores, key=lambda z: zone_scores[z])
        rx0, ry0, rx1, ry1 = self.ZONES[best_zone]

        # Determine anchor + pixel position
        if "left" in best_zone:
            anchor = "left"
            x = int(rx0 * img_w + 24)
        elif "right" in best_zone:
            anchor = "right"
            x = int(rx1 * img_w - 24)
        else:
            anchor = "center"
            x = int((rx0 + rx1) / 2 * img_w)

        # Vertical: centre of zone, adjusted for multi-line text
        cy = int((ry0 + ry1) / 2 * img_h)
        line_offset = (n_lines - 1) * 20   # approx half-height correction
        y = cy - line_offset

        return {"zone": best_zone, "x": x, "y": y, "anchor": anchor}

    def get_contrast_style(self, region_brightness: float) -> dict:
        """
        Given mean brightness (0–255) of the text landing region,
        return shadow/stroke parameters for cinematic legibility.
        No ugly black boxes — uses graduated shadow + stroke only.
        """
        if region_brightness > 175:          # Very bright area
            return {"shadow_opacity": 210, "stroke_width": 3, "shadow_blur": 7}
        elif region_brightness > 120:        # Mid-bright
            return {"shadow_opacity": 185, "stroke_width": 2, "shadow_blur": 5}
        elif region_brightness > 60:         # Mid-dark
            return {"shadow_opacity": 160, "stroke_width": 2, "shadow_blur": 4}
        else:                                # Dark area — text already readable
            return {"shadow_opacity": 130, "stroke_width": 1, "shadow_blur": 3}

    @staticmethod
    def _overlaps(ax0, ay0, ax1, ay1, bx0, by0, bx1, by1) -> bool:
        return ax0 < bx1 and ax1 > bx0 and ay0 < by1 and ay1 > by0

# ── END PATCH ────────────────────────────────────────────────────────────────

def _region_pixels(img_np, xf: float, yf: float, wf: float, hf: float):
    """Slice a BGR numpy array by fractional coordinates."""
    if not _CV2_OK or img_np is None:
        return None
    ih, iw = img_np.shape[:2]
    x = int(xf * iw)
    y = int(yf * ih)
    x2 = min(x + int(wf * iw), iw)
    y2 = min(y + int(hf * ih), ih)
    return img_np[y:y2, x:x2]


def _entropy_score(region_bgr) -> float:
    """Low entropy → less clutter → better backdrop. Returns 0–1 (1 = ideal)."""
    if region_bgr is None or region_bgr.size == 0:
        return 0.5
    gray = _cv2.cvtColor(region_bgr, _cv2.COLOR_BGR2GRAY)
    hist = _cv2.calcHist([gray], [0], None, [64], [0, 256]).flatten()
    hist = hist / (hist.sum() + 1e-9)
    entropy = -float(np.sum(hist * np.log2(hist + 1e-9)))
    return round(max(0.0, 1.0 - entropy / 6.0), 3)


def _contrast_score(region_bgr) -> float:
    """Higher luminance std-dev → more contrast available for text. Returns 0–1."""
    if region_bgr is None or region_bgr.size == 0:
        return 0.5
    gray = _cv2.cvtColor(region_bgr, _cv2.COLOR_BGR2GRAY)
    return round(min(float(np.std(gray)) / 80.0, 1.0), 3)


def _edge_density_score(region_bgr) -> float:
    """Low edge density → cleaner backdrop. Returns 0–1 (1 = very clean)."""
    if region_bgr is None or region_bgr.size == 0:
        return 0.5
    gray = _cv2.cvtColor(region_bgr, _cv2.COLOR_BGR2GRAY)
    edges = _cv2.Canny(gray, 60, 150)
    density = float(edges.mean()) / 255.0
    return round(max(0.0, 1.0 - density * 4), 3)


def _face_overlap_penalty(
    xf: float, yf: float, wf: float, hf: float,
    face_data: Dict,
    iw: int, ih: int,
) -> float:
    """
    Fraction of zone area covered by face bounding boxes (with margin).
    Returns 0–1 (1 = completely covered → disqualify zone).
    """
    if not (face_data or {}).get("face_detected"):
        return 0.0
    faces: List[Dict] = face_data.get("faces", [])
    if not faces:
        return 0.0

    zx = xf * iw
    zy = yf * ih
    zx2 = zx + wf * iw
    zy2 = zy + hf * ih
    zone_area = max((zx2 - zx) * (zy2 - zy), 1.0)
    overlap = 0.0

    for f in faces:
        margin = int(f["h"] * 0.15)
        fx = max(f["x"] - margin, 0)
        fy = max(f["y"] - margin, 0)
        fx2 = min(f["x"] + f["w"] + 2 * margin, iw)
        fy2 = min(f["y"] + f["h"] + 2 * margin, ih)
        ix1 = max(zx, fx)
        iy1 = max(zy, fy)
        ix2 = min(zx2, fx2)
        iy2 = min(zy2, fy2)
        overlap += max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)

    return round(min(overlap / zone_area, 1.0), 3)


def _score_text_region(
    img_np,
    zone_name: str,
    zone: Tuple[float, float, float, float],
    face_data: Dict,
    iw: int,
    ih: int,
) -> float:
    """
    Composite readability score for one zone candidate.

    Weights
    -------
    entropy   0.35   (low visual clutter)
    contrast  0.25   (legibility potential)
    edge      0.20   (clean backdrop)
    face_pen  0.20   (subtracted — face avoidance)

    Returns 0–1 (higher = better).
    Falls back to static heuristics when cv2 unavailable.
    """
    xf, yf, wf, hf = zone
    region = _region_pixels(img_np, xf, yf, wf, hf)

    if not _CV2_OK or region is None:
        fallback = {
            "top": 0.70, "bottom": 0.65,
            "upper_left": 0.60, "upper_right": 0.60,
            "middle_left": 0.50, "middle_right": 0.50,
            "bottom_left": 0.55, "bottom_right": 0.55,
        }
        return fallback.get(zone_name, 0.50)

    ent = _entropy_score(region)
    con = _contrast_score(region)
    edge = _edge_density_score(region)
    face_pen = _face_overlap_penalty(xf, yf, wf, hf, face_data, iw, ih)

    return round(max(0.0, min(
        (1.0 - ent) * 0.35 + con * 0.25 + edge * 0.20 - face_pen * 0.20,
        1.0,
    )), 4)


def _find_best_text_region(
    img_np,
    face_data: Dict,
    iw: int,
    ih: int,
) -> Dict:
    """
    Score all candidate zones and return the best placement descriptor.

    Face heuristics applied before scoring
    ----------------------------------------
    face on left    → exclude left-side zones
    face on right   → exclude right-side zones
    face centered/dominant → restrict to top/bottom only

    Returns
    -------
    {
        "zone":   str,    # e.g. "upper_right"
        "x":      int,    # pixel x anchor (top-left of text block)
        "y":      int,    # pixel y anchor
        "score":  float,  # winning score 0–1
        "anchor": str,    # "lt" | "mt" | "rt"  → use as PIL draw anchor hint
    }
    """
    dom_pos = (face_data or {}).get("dominant_position", "none")
    f_dom = (face_data or {}).get("face_dominant", False)

    excluded: set = set()
    if dom_pos == "left":
        excluded = {"upper_left", "middle_left", "bottom_left"}
    elif dom_pos == "right":
        excluded = {"upper_right", "middle_right", "bottom_right"}
    elif f_dom:
        excluded = {z for z in _TEXT_ZONES if z not in _CENTER_FACE_SAFE_ZONES}

    candidates = {k: v for k, v in _TEXT_ZONES.items() if k not in excluded}
    if not candidates:
        candidates = _TEXT_ZONES   # never exclude everything

    scores = {
        name: _score_text_region(img_np, name, zone, face_data, iw, ih)
        for name, zone in candidates.items()
    }

    best_zone = max(scores, key=lambda k: scores[k])
    xf, yf, _, _ = _TEXT_ZONES[best_zone]

    anchor = "rt" if "right" in best_zone else ("lt" if "left" in best_zone else "mt")

    return {
        "zone": best_zone,
        "x": int(xf * iw),
        "y": int(yf * ih),
        "score": scores[best_zone],
        "anchor": anchor,
    }

# ── PATCH END ─────────────────────────────────────────────────────────────────


# ═══════════════════════════════════════════════════════════════════════════
# FONT LOADER  (module-level singleton)
# ═══════════════════════════════════════════════════════════════════════════

def _load_font(size: int):
    """Load best available bold font at given size, fallback to default."""
    if not _PIL_AVAILABLE:
        raise RuntimeError("PIL is required.")
    for path in _FONT_SEARCH:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


# ═══════════════════════════════════════════════════════════════════════════
# IMAGE ENHANCER  — cinematic colour grading
# ═══════════════════════════════════════════════════════════════════════════

class _ImageEnhancer:
    @staticmethod
    def enhance(img, intent="general_high_ctr"):
        img = img.convert("RGB")
        sat_factor = {
            "warning_threat": 1.35, "revelation_expose": 1.30, "urgent_action": 1.40,
            "struggle_conflict": 1.25, "before_after_transformation": 1.20,
            "expert_authority": 1.15, "mystery_unknown": 1.10, "general_high_ctr": 1.25,
        }.get(intent, 1.25)
        img = ImageEnhance.Color(img).enhance(sat_factor)
        contrast_factor = {"warning_threat": 1.30, "urgent_action": 1.35, "mystery_unknown": 1.40}.get(intent, 1.20)
        img = ImageEnhance.Contrast(img).enhance(contrast_factor)
        if _NP_AVAILABLE:
            arr = np.array(img, dtype=np.float32)
            mean = arr.mean()
            if mean < 80:
                arr = np.clip(arr * 1.20 + 15, 0, 255)
                img = Image.fromarray(arr.astype(np.uint8))
            elif mean > 200:
                arr = np.clip(arr * 0.88, 0, 255)
                img = Image.fromarray(arr.astype(np.uint8))
        img = img.filter(ImageFilter.UnsharpMask(radius=1.2, percent=120, threshold=3))
        return img

    @staticmethod
    def vignette(img, strength=0.55):
        if not _NP_AVAILABLE:
            return img
        w, h = img.size
        arr = np.array(img, dtype=np.float32)
        cx, cy = w / 2, h / 2
        Y, X = np.ogrid[:h, :w]
        dist = np.sqrt(((X - cx) / cx) ** 2 + ((Y - cy) / cy) ** 2)
        # Phase 1 fix: the 0.3 floor meant every layout's edges/corners got crushed to
        # ~70% darker, since every strength value in use (0.55-0.80) already exceeds the
        # ~0.5 needed to hit that floor at the corners (dist~=1.41 there) -- so "strength"
        # barely differed layout to layout and thumbnails all looked over-darkened at the
        # edges. Raised the floor so corners dim by at most ~35%, and edges stay visible.
        mask = np.clip(1.0 - dist * strength, 0.65, 1.0)
        arr[:, :, 0] *= mask
        arr[:, :, 1] *= mask
        arr[:, :, 2] *= mask
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

    @staticmethod
    def dim_region(img, region, alpha=140):
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        draw.rectangle(region, fill=(0, 0, 0, alpha))
        base = img.convert("RGBA")
        base.alpha_composite(overlay)
        return base.convert("RGB")

    @staticmethod
    def blur_region(img, region, radius=8):
        cropped = img.crop(region).filter(ImageFilter.GaussianBlur(radius))
        img = img.copy()
        img.paste(cropped, region[:2])
        return img


# ═══════════════════════════════════════════════════════════════════════════
# SAFE ZONE ENGINE
# ═══════════════════════════════════════════════════════════════════════════

class _SafeZoneEngine:
    @staticmethod
    def compute(face_data, img_w=THUMB_W, img_h=THUMB_H, margin=SAFE_MARGIN):
        faces = face_data.get("faces", []) if face_data else []
        sw = int(img_w * 0.46)
        bh = int(img_h * 0.40)
        cands = {
            "right": (img_w - sw, margin, img_w - margin, img_h - margin),
            "left": (margin, margin, sw, img_h - margin),
            "bottom": (margin, img_h - bh, img_w - margin, img_h - margin),
            "top": (margin, margin, img_w - margin, bh),
        }

        def _face_overlap(rect, face):
            pad = int(face["w"] * 0.30)
            fx0, fy0 = face["x"] - pad, face["y"] - pad
            fx1, fy1 = face["x"] + face["w"] + pad, face["y"] + face["h"] + pad
            rx0, ry0, rx1, ry1 = rect
            return not (rx1 < fx0 or rx0 > fx1 or ry1 < fy0 or ry0 > fy1)

        def _zone_score(rect):
            rx0, ry0, rx1, ry1 = rect
            area = max(rx1 - rx0, 0) * max(ry1 - ry0, 0)
            if area == 0:
                return 0.0
            hits = sum(1 for f in faces if _face_overlap(rect, f))
            return area * (1.0 - 0.70 * hits)

        best_zone = "right"
        best_score = -1.0
        best_rect = cands["right"]
        for name, rect in cands.items():
            s = _zone_score(rect)
            if s > best_score:
                best_score = s
                best_zone = name
                best_rect = rect
        rx0, ry0, rx1, ry1 = best_rect
        anchor = ((rx0 + rx1) // 2, (ry0 + ry1) // 2)
        align_map = {"left": "left", "right": "left", "top": "center", "bottom": "center"}
        return {"zone": best_zone, "rect": best_rect, "text_anchor": anchor, "align": align_map.get(best_zone, "center"), "usable_area": max(rx1 - rx0, 0) * max(ry1 - ry0, 0)}


# ═══════════════════════════════════════════════════════════════════════════
# ATTENTION GUIDE
# ═══════════════════════════════════════════════════════════════════════════

class _AttentionGuide:
    @staticmethod
    def apply(img, face_data, text_zone, strength=0.65):
        if not _PIL_OK:
            return img
        img = _AttentionGuide._targeted_vignette(img, face_data, strength)
        img = _AttentionGuide._face_contrast_boost(img, face_data)
        img = _AttentionGuide._directional_gradient(img, face_data, text_zone)
        return img

    @staticmethod
    def _targeted_vignette(img, face_data, strength):
        if not _NP_OK:
            return img
        w, h = img.size
        arr = np.array(img.convert("RGB"), dtype=np.float32)
        faces = face_data.get("faces", []) if face_data else []
        if faces:
            lf = max(faces, key=lambda f: f.get("area_ratio", 0))
            cx, cy = lf["cx"] / w, lf["cy"] / h
        else:
            cx, cy = 0.5, 0.5
        Y, X = np.ogrid[:h, :w]
        dist = np.sqrt(((X / w - cx) / 0.85) ** 2 + ((Y / h - cy) / 0.85) ** 2)
        mask = np.clip(1.0 - dist * strength, 0.25, 1.0)
        arr[:, :, 0] *= mask
        arr[:, :, 1] *= mask
        arr[:, :, 2] *= mask
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

    @staticmethod
    def _face_contrast_boost(img, face_data):
        faces = (face_data or {}).get("faces", [])
        if not faces or not _PIL_OK:
            return img
        lf = max(faces, key=lambda f: f.get("area_ratio", 0))
        pad = int(lf["w"] * 0.15)
        box = (max(lf["x"] - pad, 0), max(lf["y"] - pad, 0), min(lf["x"] + lf["w"] + pad, img.width), min(lf["y"] + lf["h"] + pad, img.height))
        if box[2] <= box[0] or box[3] <= box[1]:
            return img
        roi = img.crop(box)
        boosted = ImageEnhance.Contrast(roi).enhance(1.25)
        out = img.copy()
        out.paste(boosted, (box[0], box[1]))
        return out

    @staticmethod
    def _directional_gradient(img, face_data, text_zone):
        if not _PIL_OK:
            return img
        zone = (text_zone or {}).get("zone", "")
        if zone not in ("left", "right"):
            return img
        w, h = img.size
        grad = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(grad)
        if zone == "right":
            for i in range(w):
                t = max((i / w - 0.50) / 0.50, 0.0)
                alpha = int(t * 160)
                draw.line([(i, 0), (i, h)], fill=(0, 0, 0, alpha))
        else:
            for i in range(w):
                t = max((0.50 - i / w) / 0.50, 0.0)
                alpha = int(t * 160)
                draw.line([(i, 0), (i, h)], fill=(0, 0, 0, alpha))
        base = img.convert("RGBA")
        base.alpha_composite(grad)
        return base.convert("RGB")


# ═══════════════════════════════════════════════════════════════════════════
# SMART CROPPER
# ═══════════════════════════════════════════════════════════════════════════

class _SmartCropper:
    @staticmethod
    def crop(img, face_data=None, target_w=THUMB_W, target_h=THUMB_H):
        w, h = img.size
        if (w, h) == (target_w, target_h):
            return img
        scale = max(target_w / w, target_h / h)
        nw = int(w * scale)
        nh = int(h * scale)
        img = img.resize((nw, nh), Image.LANCZOS if _PIL_OK else 1)
        crop_x = _SmartCropper._best_x(nw, target_w, face_data, scale)
        crop_y = _SmartCropper._best_y(nh, target_h, face_data, scale)
        crop_x = max(0, min(crop_x, nw - target_w))
        crop_y = max(0, min(crop_y, nh - target_h))
        return img.crop((crop_x, crop_y, crop_x + target_w, crop_y + target_h))

    @staticmethod
    def _best_x(nw, tw, face_data, scale):
        extra = nw - tw
        if extra <= 0:
            return 0
        if not face_data or not face_data.get("face_detected"):
            return extra // 2
        faces = face_data.get("faces", [])
        if not faces:
            return extra // 2
        lf = max(faces, key=lambda f: f.get("area_ratio", 0))
        fcx = int(lf["cx"] * scale)
        pos = lf.get("position", "center")
        if pos == "left":
            target_x = int(tw * 0.27)
        elif pos == "right":
            target_x = int(tw * 0.73)
        else:
            target_x = tw // 2
        return max(0, fcx - target_x)

    @staticmethod
    def _best_y(nh, th, face_data, scale):
        extra = nh - th
        if extra <= 0:
            return 0
        if not face_data or not face_data.get("face_detected"):
            return extra // 2
        faces = face_data.get("faces", [])
        if not faces:
            return extra // 2
        lf = max(faces, key=lambda f: f.get("area_ratio", 0))
        eye_y = int((lf["y"] + lf["h"] * 0.30) * scale)
        target_y = int(th * 0.30)
        return max(0, eye_y - target_y)


# ═══════════════════════════════════════════════════════════════════════════
# FONT ENGINE
# ═══════════════════════════════════════════════════════════════════════════

class _FontEngine:
    @staticmethod
    def fit_text(text, max_w, max_h, min_size=MIN_FONT_SIZE, max_size=MAX_FONT_SIZE):
        # Phase 1 fix: a caption with underscores instead of spaces (e.g. a filename-
        # style slug that reached the renderer un-normalised) has no whitespace at all,
        # so .split() treated the whole title as ONE unbreakable "word" -- _wrap() can
        # only break between words, so it never wrapped and just overflowed both edges
        # of the frame. Normalising underscores/hyphens to spaces here fixes that at
        # the one place every caption passes through, regardless of where it came from.
        text = text.replace("_", " ").replace("-", " ")
        words = text.split()
        lo, hi = min_size, max_size
        best = (lo, [text], 0, 0)
        while lo <= hi:
            mid = (lo + hi) // 2
            font = _load_font(mid)
            lines, tw, th = _FontEngine._wrap(words, font, max_w)
            if th <= max_h and tw <= max_w:
                best = (mid, lines, tw, th)
                lo = mid + 1
            else:
                hi = mid - 1
        size, lines, tw, th = best
        return _load_font(size), lines, tw, th

    @staticmethod
    def _wrap(words, font, max_w):
        dummy = Image.new("RGB", (1, 1))
        draw = ImageDraw.Draw(dummy)
        lines = []
        cur = []
        for word in words:
            wbb = draw.textbbox((0, 0), word, font=font)
            if wbb[2] - wbb[0] > max_w:
                # a single "word" alone is already wider than the safe area (e.g. an
                # unbreakable slug) -- hard-break it by character so it can never
                # render past the margins, instead of overflowing both edges.
                if cur:
                    lines.append(" ".join(cur))
                    cur = []
                piece = ""
                for ch in word:
                    test_piece = piece + ch
                    pbb = draw.textbbox((0, 0), test_piece, font=font)
                    if pbb[2] - pbb[0] > max_w and piece:
                        lines.append(piece)
                        piece = ch
                    else:
                        piece = test_piece
                if piece:
                    cur = [piece]
                continue
            test = " ".join(cur + [word])
            bb = draw.textbbox((0, 0), test, font=font)
            if bb[2] - bb[0] > max_w and cur:
                lines.append(" ".join(cur))
                cur = [word]
            else:
                cur.append(word)
        if cur:
            lines.append(" ".join(cur))
        max_line_w = 0
        total_h = 0
        for line in lines:
            bb = draw.textbbox((0, 0), line, font=font)
            lw = bb[2] - bb[0]
            lh = bb[3] - bb[1]
            max_line_w = max(max_line_w, lw)
            total_h += lh + int(lh * 0.15)
        return lines, max_line_w, total_h

    @staticmethod
    def draw_text(canvas, lines, font, origin, colour=_WHITE, stroke_width=4, shadow=True, glow=False, line_spacing=1.18, align="left"):
        canvas = canvas.convert("RGBA")
        draw = ImageDraw.Draw(canvas)
        dummy = Image.new("RGB", (1, 1))
        dd = ImageDraw.Draw(dummy)
        x0, y = origin
        for line in lines:
            bb = dd.textbbox((0, 0), line, font=font)
            lw = bb[2] - bb[0]
            lh = bb[3] - bb[1]
            if align == "center":
                x = x0 - lw // 2
            elif align == "right":
                x = x0 - lw
            else:
                x = x0
            if glow:
                glow_col = (colour[0], colour[1], colour[2], 60)
                for gd in range(stroke_width + 6, stroke_width, -2):
                    draw.text((x, y), line, font=font, fill=glow_col, stroke_width=gd, stroke_fill=glow_col)
            if shadow:
                sdx, sdy = stroke_width + 3, stroke_width + 4
                draw.text((x + sdx, y + sdy), line, font=font, fill=(0, 0, 0, 160))
            draw.text((x, y), line, font=font, fill=colour, stroke_width=stroke_width, stroke_fill=(0, 0, 0, 255))
            y += int(lh * line_spacing)
        return canvas.convert("RGB")

    @staticmethod
    def measure_block(lines, font, line_spacing=1.18):
        dummy = Image.new("RGB", (1, 1))
        draw = ImageDraw.Draw(dummy)
        max_w = 0
        total_h = 0
        for line in lines:
            bb = draw.textbbox((0, 0), line, font=font)
            lw = bb[2] - bb[0]
            lh = bb[3] - bb[1]
            max_w = max(max_w, lw)
            total_h += int(lh * line_spacing)
        return max_w, total_h


# ═══════════════════════════════════════════════════════════════════════════
# OVERLAY ENGINE
# ═══════════════════════════════════════════════════════════════════════════

class _OverlayEngine:
    @staticmethod
    def gradient(canvas, top_rgba, bot_rgba, region=None):
        if region is None:
            region = (0, 0, canvas.width, canvas.height)
        x0, y0, x1, y1 = region
        h = y1 - y0
        w = x1 - x0
        grad = Image.new("RGBA", (w, h))
        draw = ImageDraw.Draw(grad)
        for i in range(h):
            t = i / max(h - 1, 1)
            r = int(top_rgba[0] + (bot_rgba[0] - top_rgba[0]) * t)
            g = int(top_rgba[1] + (bot_rgba[1] - top_rgba[1]) * t)
            b = int(top_rgba[2] + (bot_rgba[2] - top_rgba[2]) * t)
            a = int(top_rgba[3] + (bot_rgba[3] - top_rgba[3]) * t)
            draw.line([(0, i), (w, i)], fill=(r, g, b, a))
        base = canvas.convert("RGBA")
        base.alpha_composite(grad, dest=(x0, y0))
        return base.convert("RGB")

    @staticmethod
    def horizontal_gradient(canvas, left_rgba, right_rgba, region=None):
        if region is None:
            region = (0, 0, canvas.width, canvas.height)
        x0, y0, x1, y1 = region
        h = y1 - y0
        w = x1 - x0
        grad = Image.new("RGBA", (w, h))
        draw = ImageDraw.Draw(grad)
        for i in range(w):
            t = i / max(w - 1, 1)
            r = int(left_rgba[0] + (right_rgba[0] - left_rgba[0]) * t)
            g = int(left_rgba[1] + (right_rgba[1] - left_rgba[1]) * t)
            b = int(left_rgba[2] + (right_rgba[2] - left_rgba[2]) * t)
            a = int(left_rgba[3] + (right_rgba[3] - left_rgba[3]) * t)
            draw.line([(i, 0), (i, h)], fill=(r, g, b, a))
        base = canvas.convert("RGBA")
        base.alpha_composite(grad, dest=(x0, y0))
        return base.convert("RGB")

    @staticmethod
    def solid_bar(canvas, region, colour):
        overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        ImageDraw.Draw(overlay).rectangle(region, fill=colour)
        base = canvas.convert("RGBA")
        base.alpha_composite(overlay)
        return base.convert("RGB")

    @staticmethod
    def letterbox(canvas, bar_h=60):
        bar = (0, 0, 0, 230)
        canvas = _OverlayEngine.solid_bar(canvas, (0, 0, THUMB_W, bar_h), bar)
        canvas = _OverlayEngine.solid_bar(canvas, (0, THUMB_H - bar_h, THUMB_W, THUMB_H), bar)
        return canvas

    @staticmethod
    def accent_line(canvas, y, colour, thickness=6, margin=SAFE_MARGIN):
        draw = ImageDraw.Draw(canvas)
        draw.rectangle([margin, y, THUMB_W - margin, y + thickness], fill=colour)
        return canvas


# ═══════════════════════════════════════════════════════════════════════════
# ADAPTIVE TEXT COLOUR
# ═══════════════════════════════════════════════════════════════════════════

def _pick_text_colour(img, region, intent="general_high_ctr"):
    if not _NP_AVAILABLE:
        return _WHITE
    x0, y0, x1, y1 = region
    arr = np.array(img.crop(region).convert("L"), dtype=np.float32)
    mean_brightness = float(arr.mean())
    if intent in ("warning_threat", "urgent_action"):
        return _YELLOW
    if intent == "mystery_unknown":
        return _WHITE
    if mean_brightness > 160:
        return _RED
    return _WHITE


# ═══════════════════════════════════════════════════════════════════════════
# LAYOUT SELECTOR
# ═══════════════════════════════════════════════════════════════════════════

class _LayoutSelector:
    @staticmethod
    def select(face_data, intent, domain, caption_len):
        fd = face_data or {}
        n = fd.get("face_count", 0)
        pos = fd.get("dominant_position", "center")
        dom = fd.get("face_dominant", False)
        eye = fd.get("eye_visible", False)
        ar = fd.get("face_area_ratio", 0.0)
        if n >= 2:
            return "documentary"
        if dom and eye and n == 1:
            if intent in ("warning_threat", "urgent_action"):
                return "warning"
            if pos in ("left", "right"):
                return "reaction"
            return "dramatic"
        if n == 1 and ar >= 0.04:
            if intent in ("warning_threat", "urgent_action"):
                return "warning"
            if pos in ("left", "right"):
                return "reaction"
            return "documentary"
        if intent == "mystery_unknown":
            return "cinematic"
        if intent in ("warning_threat", "urgent_action"):
            return "warning"
        if domain in ("finance", "technology", "conspiracy"):
            return "split"
        return "cinematic"


# ═══════════════════════════════════════════════════════════════════════════
# COMPOSITION SCORER
# ═══════════════════════════════════════════════════════════════════════════

class _CompositionScorer:
    @staticmethod
    def score(img, face_data, layout, text_pos, image_score):
        s = 5.0
        if face_data.get("face_detected"):
            s += 1.5
            if face_data.get("face_count", 0) == 1:
                s += 0.5
        layout_bonus = {"reaction": 1.5, "warning": 1.2, "documentary": 1.0, "cinematic": 1.0, "dramatic": 0.8, "split": 0.6}
        s += layout_bonus.get(layout, 0.5)
        if _NP_AVAILABLE:
            arr = np.array(img.convert("L"), dtype=np.float32)
            if float(arr.std()) > 60:
                s += 0.5
        s += image_score * 0.1
        return round(min(s, 10.0), 2)


# ═══════════════════════════════════════════════════════════════════════════
# LAYOUT RENDERERS
# ═══════════════════════════════════════════════════════════════════════════

def _layout_reaction(img, lines, font, face_data, intent, text_placement=None):
    YELLOW = (255, 230, 30, 255)
    WHITE  = (255, 255, 255, 255)
    w, h   = img.size
    sz     = _SafeZoneEngine.compute(face_data, w, h)
    zone   = sz["zone"]
    rx0, ry0, rx1, ry1 = sz["rect"]

    img = _AttentionGuide.apply(img, face_data, sz, strength=0.60)

    # Directional gradient darkens the text side
    grad_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw_g = ImageDraw.Draw(grad_layer)
    if zone in ("right", "left"):
        x_start = rx0 if zone == "right" else 0
        x_end   = w   if zone == "right" else rx1
        for i_x in range(x_start, x_end):
            t     = abs(i_x - (rx0 if zone == "right" else rx1)) / max(rx1 - rx0, 1)
            alpha = int(min(t * 200, 200))
            draw_g.line([(i_x, 0), (i_x, h)], fill=(0, 0, 0, alpha))
    base = img.convert("RGBA")
    base.alpha_composite(grad_layer)
    img = base.convert("RGB")

    max_w_t = max(rx1 - rx0 - SAFE_MARGIN, 80)
    max_h_t = max(ry1 - ry0 - SAFE_MARGIN, 60)
    font2, lines2, _, th = _FontEngine.fit_text(" ".join(lines), max_w_t, max_h_t)

    # Defaults
    align_map = {"right": "left", "left": "left", "top": "center", "bottom": "center"}
    align        = align_map.get(zone, "left")
    x_anchor     = rx0 + SAFE_MARGIN // 2 if zone in ("right", "left") else w // 2
    y_txt        = ry0 + max(SAFE_MARGIN // 2, (max_h_t - th) // 2)
    stroke_width = 5

    # SmartTextPlacer: use y if it falls inside our safe zone; always take stroke
    if text_placement:
        tp_y = text_placement.get("y")
        if tp_y is not None and ry0 <= tp_y <= ry1 - th:
            y_txt = tp_y
        stroke_width = text_placement.get("stroke_width", stroke_width)

    col = YELLOW if intent in ("warning_threat", "urgent_action") else WHITE
    img = _FontEngine.draw_text(
        img, lines2, font2, (x_anchor, y_txt),
        colour=col, stroke_width=stroke_width,
        shadow=True, glow=True, align=align,
    )
    return img, zone

def _layout_warning(img, lines, font, intent, face_data=None, text_placement=None):
    w, h = img.size

    face_detected = (face_data or {}).get("face_detected", False)
    face_y_ratio  = 0.0
    faces         = (face_data or {}).get("faces", [])
    if faces:
        largest      = max(faces, key=lambda f: f.get("area_ratio", 0))
        face_y_ratio = largest.get("cy", 0) / max(h, 1)

    use_bottom   = face_detected and face_y_ratio < 0.55
    stroke_width = text_placement.get("stroke_width", 5) if text_placement else 5

    if use_bottom:
        bar_h = int(THUMB_H * 0.38)
        bar_y = THUMB_H - bar_h
        img = _OverlayEngine.gradient(
            img, (0, 0, 0, 0), (0, 0, 0, 0),
            region=(0, bar_y - 40, THUMB_W, bar_y),
        )
        img = _OverlayEngine.solid_bar(img, (0, bar_y, THUMB_W, THUMB_H), (20, 0, 0, 225))
        img = _OverlayEngine.accent_line(img, bar_y, (220, 30, 30), thickness=7)
        max_w = THUMB_W - SAFE_MARGIN * 2
        max_h = bar_h - SAFE_MARGIN
        font2, lines2, _, th = _FontEngine.fit_text(" ".join(lines), max_w, max_h)

        default_y = bar_y + max(8, (bar_h - th) // 2)
        if text_placement and bar_y <= text_placement.get("y", 0) <= bar_y + bar_h - th:
            y = text_placement["y"]
        else:
            y = default_y

        img = _FontEngine.draw_text(
            img, lines2, font2, (THUMB_W // 2, y),
            colour=_YELLOW, stroke_width=stroke_width,
            shadow=True, glow=False, align="center",
        )
        return img, "bottom"

    else:
        bar_h = int(THUMB_H * 0.42)
        img = _OverlayEngine.gradient(
            img, (160, 0, 0, 230), (0, 0, 0, 180),
            region=(0, 0, THUMB_W, bar_h),
        )
        img = _OverlayEngine.accent_line(img, bar_h - 8, (220, 30, 30), thickness=7)
        img = _OverlayEngine.gradient(
            img, (0, 0, 0, 0), (0, 0, 0, 160),
            region=(0, THUMB_H - 140, THUMB_W, THUMB_H),
        )
        max_w = THUMB_W - SAFE_MARGIN * 2
        max_h = bar_h - SAFE_MARGIN * 2
        font2, lines2, _, th = _FontEngine.fit_text(" ".join(lines), max_w, max_h)

        default_y = SAFE_MARGIN + max(0, (max_h - th) // 2)
        if text_placement and 0 <= text_placement.get("y", bar_h) < bar_h - th:
            y = text_placement["y"]
        else:
            y = default_y

        img = _FontEngine.draw_text(
            img, lines2, font2, (THUMB_W // 2, y),
            colour=_YELLOW, stroke_width=stroke_width,
            shadow=True, glow=False, align="center",
        )
        return img, "top"


def _layout_documentary(img, lines, font, intent, text_placement=None):
    bar_h = int(THUMB_H * 0.32)
    bar_y = THUMB_H - bar_h
    img = _OverlayEngine.gradient(
        img, (0, 0, 0, 0), (0, 0, 0, 0),
        region=(0, bar_y - 40, THUMB_W, bar_y),
    )
    img = _OverlayEngine.solid_bar(img, (0, bar_y, THUMB_W, THUMB_H), (10, 10, 10, 220))
    col_line = (200, 30, 30) if intent in ("warning_threat", "urgent_action") else (255, 180, 0)
    img = _OverlayEngine.accent_line(img, bar_y, col_line, thickness=6)
    max_w = THUMB_W - SAFE_MARGIN * 2
    max_h = bar_h - SAFE_MARGIN
    font2, lines2, _, th = _FontEngine.fit_text(" ".join(lines), max_w, max_h)

    stroke_width = text_placement.get("stroke_width", 4) if text_placement else 4

    default_y = bar_y + max(8, (bar_h - th) // 2)
    if text_placement and bar_y <= text_placement.get("y", 0) <= bar_y + bar_h - th:
        y = text_placement["y"]
    else:
        y = default_y

    img = _FontEngine.draw_text(
        img, lines2, font2, (THUMB_W // 2, y),
        colour=_WHITE, stroke_width=stroke_width,
        shadow=False, glow=False, align="center",
    )
    return img, "bottom"


def _layout_cinematic(img, lines, font, intent, text_placement=None):
    img   = _ImageEnhancer.vignette(img, strength=0.65)
    bar_h = 55
    img   = _OverlayEngine.letterbox(img, bar_h)
    mid_y = int(THUMB_H * 0.35)
    img   = _OverlayEngine.gradient(
        img, (0, 0, 0, 0), (0, 0, 0, 200),
        region=(0, mid_y, THUMB_W, THUMB_H - bar_h),
    )
    max_w = THUMB_W - SAFE_MARGIN * 4
    max_h = THUMB_H // 2 - SAFE_MARGIN
    font2, lines2, _, th = _FontEngine.fit_text(" ".join(lines), max_w, max_h)

    stroke_width = text_placement.get("stroke_width", 5) if text_placement else 5

    # Cinematic has a free lower-half canvas — SmartTextPlacer drives x, y, align fully
    if text_placement:
        x     = text_placement.get("x", THUMB_W // 2)
        align = text_placement.get("anchor", "center")
        y_raw = text_placement.get("y", THUMB_H // 2 + max(0, (THUMB_H // 2 - bar_h - th) // 2))
        # Clamp: must be below mid_y and above letterbox bar
        y = max(mid_y + 10, min(y_raw, THUMB_H - bar_h - th - 10))
    else:
        x     = THUMB_W // 2
        align = "center"
        y     = THUMB_H // 2 + max(0, (THUMB_H // 2 - bar_h - th) // 2)

    col = _pick_text_colour(img, (0, y, THUMB_W, y + th + 20), intent)
    img = _FontEngine.draw_text(
        img, lines2, font2, (x, y),
        colour=col, stroke_width=stroke_width,
        shadow=True, glow=True, align=align,
    )
    return img, "center"


def _layout_dramatic(img, lines, font, intent, face_data=None, text_placement=None):
    from PIL import ImageEnhance as _IE, ImageStat as _IS
    _stat = _IS.Stat(img)
    _mean_brightness = sum(_stat.mean[:3]) / 3
    if _mean_brightness < 55:
        # Lift dark images so background is visible behind text
        img = _IE.Brightness(img).enhance(55 / max(_mean_brightness, 8))
    img = _ImageEnhancer.vignette(img, strength=0.80)
    img = _OverlayEngine.gradient(img, (0, 0, 0, 80), (0, 0, 0, 210))
    max_w = THUMB_W - SAFE_MARGIN * 2
    max_h = int(THUMB_H * 0.55)
    font2, lines2, _, th = _FontEngine.fit_text(" ".join(lines), max_w, max_h)

    # ── PATCH: adaptive vertical placement ──────────────────────────────────
    y = (THUMB_H - th) // 2  # default center

    # Try to find optimal placement that avoids faces
    if _CV2_OK and face_data and hasattr(_cv2, 'imread'):
        try:
            import numpy as np
            img_np = np.array(img.convert('RGB'))
            img_np = _cv2.cvtColor(img_np, _cv2.COLOR_RGB2BGR)
            placement = _find_best_text_region(img_np, face_data, THUMB_W, THUMB_H)
            # Only use if it keeps text within safe vertical bounds
            if 50 < placement["y"] < THUMB_H - th - 50:
                y = placement["y"]
        except Exception:
            pass
    # ── END PATCH ───────────────────────────────────────────────────────────

    col = _YELLOW if intent in ("warning_threat", "urgent_action") else _WHITE
    img = _FontEngine.draw_text(img, lines2, font2, (THUMB_W // 2, y), colour=col, stroke_width=6, shadow=True, glow=True, align="center")
    return img, "center"


def _layout_split(img, lines, font, intent, text_placement=None):
    split_x = int(THUMB_W * 0.55)
    img = _OverlayEngine.solid_bar(img, (split_x, 0, THUMB_W, THUMB_H), (12, 12, 16, 245))
    img = _OverlayEngine.horizontal_gradient(
        img, (0, 0, 0, 0), (12, 12, 16, 245),
        region=(split_x - 80, 0, split_x + 20, THUMB_H),
    )
    col_line = (200, 30, 30) if intent in ("warning_threat", "urgent_action") else (255, 180, 0)
    draw = ImageDraw.Draw(img)
    draw.rectangle([split_x, 0, split_x + 6, THUMB_H], fill=col_line)

    panel_w = THUMB_W - split_x - SAFE_MARGIN * 2
    font2, lines2, _, th = _FontEngine.fit_text(" ".join(lines), panel_w, THUMB_H - SAFE_MARGIN * 2)

    stroke_width = text_placement.get("stroke_width", 5) if text_placement else 5

    # Split x is structural (must stay in right panel); only y from SmartTextPlacer
    x = split_x + SAFE_MARGIN
    if text_placement:
        y_raw = text_placement.get("y", (THUMB_H - th) // 2)
        y     = max(SAFE_MARGIN, min(y_raw, THUMB_H - th - SAFE_MARGIN))
    else:
        y = max(SAFE_MARGIN, (THUMB_H - th) // 2)

    col = _YELLOW if intent in ("warning_threat", "urgent_action") else _WHITE
    img = _FontEngine.draw_text(
        img, lines2, font2, (x, y),
        colour=col, stroke_width=stroke_width,
        shadow=True, glow=False, align="left",
    )
    return img, "right"


# ═══════════════════════════════════════════════════════════════════════════
# MAIN COMPOSER CLASS
# ═══════════════════════════════════════════════════════════════════════════

class ThumbnailComposer:
    def __init__(self, output_dir="temp_thumbnails"):
        if not _PIL_AVAILABLE:
            raise RuntimeError("Pillow (PIL) is required: pip install Pillow")
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._layout_history: list = []  # ← track recently used layouts
        logger.info("ThumbnailComposer ready | output=%s", self.output_dir)

    def compose(self, image_data, caption, topic, output_path=None, builder_result=None):
        t0 = time.time()
        intent = "general_high_ctr"
        domain = "general"
        if builder_result:
            intent = builder_result.get("search_intent", intent)
            domain = builder_result.get("domain", domain)
        # ── PATCH: expose domain for _load_image → _synthetic_background ──
        self._current_domain = domain
        # ── END PATCH ─────────────────────────────────────────────────────
        face_data = {
            "face_detected": image_data.get("face_detected", False),
            "face_count": image_data.get("face_count", 0),
            "dominant_position": image_data.get("dominant_position", "center"),
            "eye_visible": image_data.get("eye_visible", False),
            "face_area_ratio": image_data.get("face_area_ratio", 0.0),
            "face_dominant": image_data.get("face_dominant", False),
            "faces": image_data.get("faces", []),
        }
        image_score = float(image_data.get("score", 5.0))
        img = self._load_image(image_data, topic)
        img = _SmartCropper.crop(img, face_data)
        img = _ImageEnhancer.enhance(img, intent)
        img = _ImageEnhancer.vignette(img, strength=0.30)
        caption = self._normalise_caption(caption)
        avail_w = THUMB_W - SAFE_MARGIN * 2
        avail_h = int(THUMB_H * 0.55)
        font, lines, _, _ = _FontEngine.fit_text(caption, avail_w, avail_h)
        # ── PATCH: Replace fixed text position with smart placement ──────────────
        _placer = SmartTextPlacer()
        _placement = _placer.select_zone(
            img_w=img.width,
            img_h=img.height,
            face_data=face_data,
            n_lines=len(lines),
        )

        # Contrast-aware shadow/stroke for the selected zone
        try:
            import numpy as _np
            region = _np.array(img.crop((
                max(0, _placement["x"] - 120),
                max(0, _placement["y"] - 30),
                min(img.width, _placement["x"] + 120),
                min(img.height, _placement["y"] + 60),
            )).convert("L"))
            _brightness = float(region.mean())
        except Exception:
            _brightness = 100.0
        _contrast_style = _placer.get_contrast_style(_brightness)

        # Store for use in layout renderers
        text_placement = {
            "x": _placement["x"],
            "y": _placement["y"],
            "anchor": _placement["anchor"],
            "stroke_width": _contrast_style["stroke_width"],
            "shadow_opacity": _contrast_style["shadow_opacity"],
        }

        # Then pass text_placement to layout functions instead of using their internal positioning
        # ── END PATCH ────────────────────────────────────────────────────────────

        safe_zone = _SafeZoneEngine.compute(face_data, THUMB_W, THUMB_H)
        layout = _LayoutSelector.select(face_data, intent, domain, len(caption))
        # ── Diversity nudge: avoid repeating the same layout too often ────────
        import random as _random
        _LAYOUT_ALTERNATIVES = {
            "reaction": "warning",
            "warning": "dramatic",
            "dramatic": "cinematic",
            "cinematic": "documentary",
            "documentary": "reaction",
        }
        if (self._layout_history.count(layout) >= 2
                and layout in _LAYOUT_ALTERNATIVES
                and _random.random() < 0.40):  # 40% swap rate when over-used
            _alt = _LAYOUT_ALTERNATIVES[layout]
            logger.info("Layout diversity swap: %s → %s", layout, _alt)
            layout = _alt
        self._layout_history = (self._layout_history + [layout])[-10:]  # keep last 10
        # ── END diversity nudge ───────────────────────────────────────────────
        logger.info("Layout selected: %s | intent=%s | domain=%s", layout, intent, domain)
        img = _AttentionGuide.apply(img, face_data, safe_zone, strength=0.55)

        # Pass the smart placement to layout functions
        if layout == "reaction":
            img, text_pos = _layout_reaction(img, lines, font, face_data, intent, text_placement)
        else:
            img, text_pos = self._render_layout(img, layout, lines, font, face_data, intent, text_placement)
        img = ImageEnhance.Contrast(img).enhance(1.08)
        out_path = self._make_output_path(image_data, topic, layout, output_path)
        img.convert("RGB").save(out_path, "JPEG", quality=95, optimize=True)
        try:
            from john_video_package.services.thumbnail.thumbnail_scorer import ThumbnailScorer as _TS2
        except ImportError:
            from thumbnail_scorer import ThumbnailScorer as _TS2
        fc_score = _TS2().score_face_composition(face_data)
        comp_score = round(min(_CompositionScorer.score(img, face_data, layout, text_pos, image_score) * 0.70 + fc_score * 0.30, 10.0), 2)
        elapsed = round(time.time() - t0, 2)
        logger.info("Composed thumbnail in %.2fs | layout=%s | face_comp=%.2f | comp_score=%.2f | eye=%s | path=%s", elapsed, layout, fc_score, comp_score, face_data.get("eye_visible"), out_path)
        return {"thumbnail_path": str(out_path), "layout_used": layout, "text_position": text_pos, "image_score": image_score, "composition_score": comp_score, "face_comp_score": fc_score, "safe_zone": safe_zone}

    def _render_layout(self, img, layout, lines, font, face_data, intent, text_placement=None):
        if layout == "reaction":
            return _layout_reaction(img, lines, font, face_data, intent, text_placement=text_placement)
        if layout == "warning":
            return _layout_warning(img, lines, font, intent, face_data=face_data, text_placement=text_placement)
        if layout == "documentary":
            return _layout_documentary(img, lines, font, intent, text_placement=text_placement)
        if layout == "cinematic":
            return _layout_cinematic(img, lines, font, intent, text_placement=text_placement)
        if layout == "dramatic":
            return _layout_dramatic(img, lines, font, intent, face_data=face_data, text_placement=text_placement)
        if layout == "split":
            return _layout_split(img, lines, font, intent, text_placement=text_placement)
        return _layout_dramatic(img, lines, font, intent, face_data=face_data, text_placement=text_placement)

    def _load_image(self, image_data, topic):
        # Try multiple possible field names for local path
        local = (
                image_data.get('local_path') or
                image_data.get('local') or
                image_data.get('file_path') or
                image_data.get('path')
        )

        # If local path exists and file is there, use it
        if local and Path(local).exists():
            try:
                logger.info(f"Loading local image: {local}")
                return Image.open(local).convert("RGB")
            except Exception as exc:
                logger.warning("Could not open local image %s: %s", local, exc)

        # Fallback to URL download
        url = image_data.get('url', '')
        if url and url.startswith("http"):
            try:
                import urllib.request
                import tempfile
                logger.info(f"Downloading image from URL: {url[:80]}...")
                with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
                    urllib.request.urlretrieve(url, tmp.name)
                    img = Image.open(tmp.name).convert("RGB")
                    logger.info(f"Successfully downloaded and loaded image")
                    return img
            except Exception as exc:
                logger.warning("Could not download image from %s: %s", url[:80], exc)
        logger.warning("No valid image source — generating synthetic background.")
        # ── PATCH: pass domain for themed gradient (never black) ──────────
        _domain_hint = getattr(self, "_current_domain", "general")
        return self._synthetic_background(topic, domain=_domain_hint)
        # ── END PATCH ─────────────────────────────────────────────────────

    def _synthetic_background(self, topic, domain: str = "general"):
        # ── PATCH: domain-aware themed gradient (never black) ────────────
        _PALETTE = {
            "health":       {"top": (80, 10, 10),  "bot": (20, 0, 40),  "accent": (200, 40, 40)},
            "medical":      {"top": (10, 40, 80),  "bot": (5, 10, 30),  "accent": (40, 140, 220)},
            "finance":      {"top": (10, 40, 10),  "bot": (5, 20, 5),   "accent": (30, 180, 80)},
            "technology":   {"top": (5, 10, 40),   "bot": (0, 5, 20),   "accent": (60, 100, 255)},
            "tech":         {"top": (5, 10, 40),   "bot": (0, 5, 20),   "accent": (60, 100, 255)},
            "ai":           {"top": (10, 5, 50),   "bot": (0, 0, 25),   "accent": (120, 60, 255)},
            "history":      {"top": (50, 35, 10),  "bot": (20, 12, 5),  "accent": (180, 130, 50)},
            "education":    {"top": (10, 20, 60),  "bot": (5, 10, 30),  "accent": (80, 140, 220)},
            "spirituality": {"top": (50, 30, 10),  "bot": (20, 10, 5),  "accent": (220, 170, 60)},
            "theology":     {"top": (40, 25, 10),  "bot": (15, 8, 3),   "accent": (200, 150, 50)},
            "motivation":   {"top": (60, 25, 0),   "bot": (20, 8, 0),   "accent": (255, 120, 0)},
            "crime":        {"top": (20, 5, 5),    "bot": (5, 0, 0),    "accent": (180, 20, 20)},
            "general":      {"top": (15, 15, 30),  "bot": (5, 5, 15),   "accent": (80, 80, 200)},
        }
        palette = _PALETTE.get(str(domain).lower(), _PALETTE["general"])
        top_c, bot_c, accent = palette["top"], palette["bot"], palette["accent"]

        img = Image.new("RGB", (THUMB_W, THUMB_H))
        draw = ImageDraw.Draw(img)

        # Vertical gradient
        for y in range(THUMB_H):
            t = y / THUMB_H
            r = int(top_c[0] + (bot_c[0] - top_c[0]) * t)
            g = int(top_c[1] + (bot_c[1] - top_c[1]) * t)
            b = int(top_c[2] + (bot_c[2] - top_c[2]) * t)
            draw.line([(0, y), (THUMB_W, y)], fill=(r, g, b))

        if _NP_AVAILABLE:
            try:
                arr = np.zeros((THUMB_H, THUMB_W, 3), dtype=np.float32)
                cx, cy = THUMB_W / 2, THUMB_H / 2
                Y, X = np.ogrid[:THUMB_H, :THUMB_W]
                dist = np.sqrt(((X - cx) / cx) ** 2 + ((Y - cy) / cy) ** 2)
                glow = np.clip(1.0 - dist, 0, 1) ** 2.5 * 80
                arr[:, :, 0] = glow * (accent[0] / 255.0)
                arr[:, :, 1] = glow * (accent[1] / 255.0)
                arr[:, :, 2] = glow * (accent[2] / 255.0)
                base = Image.fromarray(arr.astype(np.uint8), "RGB")
                img = Image.blend(img, base, alpha=0.6)
            except Exception:
                pass  # pure gradient is fine

        # Accent bottom bar
        draw2 = ImageDraw.Draw(img)
        for x in range(THUMB_W):
            t = x / THUMB_W
            r = int(accent[0] * (0.4 + 0.6 * t))
            g = int(accent[1] * (0.4 + 0.6 * t))
            b = int(accent[2] * (0.4 + 0.6 * t))
            draw2.line([(x, THUMB_H - 8), (x, THUMB_H)], fill=(r, g, b))

        return img
        # ── END PATCH ────────────────────────────────────────────────────

    @staticmethod
    def _normalise_caption(caption):
        caption = re.sub(r"[_/\\]+", " ", caption)  # a filename-slug caption
        caption = re.sub(r"[^\w\s'!?.:,-]", "", caption)
        caption = re.sub(r"\s+", " ", caption).strip()
        caption = caption.upper()
        words = caption.split()
        if len(words) > 8:
            caption = " ".join(words[:8])
        return caption

    def _make_output_path(self, image_data, topic, layout, override):
        if override:
            return Path(override)
        slug = re.sub(r"[^\w]+", "_", topic.lower())[:30].strip("_")
        ts = int(time.time())
        fname = f"{slug}_{layout}_{ts}.jpg"
        return self.output_dir / fname

    def compose_batch(self, image_list, caption, topic, builder_result=None, max_count=3):
        results = []
        for img_data in image_list[:max_count]:
            try:
                r = self.compose(img_data, caption, topic, builder_result=builder_result)
                results.append(r)
            except Exception as exc:
                logger.warning("compose_batch: skipping image due to error: %s", exc)
        results.sort(key=lambda x: x.get("composition_score", 0), reverse=True)
        return results


# ═══════════════════════════════════════════════════════════════════════════
# FULL PIPELINE INTEGRATION HELPER
# ═══════════════════════════════════════════════════════════════════════════

def run_full_pipeline(topic, script, hooks, output_dir="temp_thumbnails",
                max_queries=12, max_per_query=8,
                 external_captions=None):  # ── PATCH: accept script-sourced lines
    try:
        from thumbnail_caption_generator import generate_thumbnail_text, extract_caption_lines_from_script
        from thumbnail_query_builder import ThumbnailQueryBuilder
        from stock_image_fetcher import UnifiedStockImageFetcher
        from image_pipeline import ImagePipeline
    except ImportError as e:
        raise RuntimeError(f"Missing pipeline dependency: {e}") from e

        # ── PATCH: build llm_candidates from external lines + script extraction ──
        # Priority order:  external_captions  →  extracted script lines  →  templates
    _script_lines = extract_caption_lines_from_script(script)
    _llm_candidates = list(external_captions or []) + _script_lines
        # ── END PATCH ────────────────────────────────────────────────────────────

    caption = generate_thumbnail_text(topic, script, hooks,
                                          llm_candidates=_llm_candidates or None)
    logger.info("Caption: %s", caption)
    builder = ThumbnailQueryBuilder()
    builder_result = builder.build_queries(topic, script, hooks, caption, max_queries=max_queries)
    queries = builder_result["primary_queries"] + builder_result["secondary_queries"]
    logger.info("Queries generated: %d | intent=%s | domain=%s", len(queries), builder_result["search_intent"], builder_result["domain"])
    try:
        from thumbnail_models import RetrievalContext
    except ImportError:
        from .thumbnail_models import RetrievalContext  # type: ignore
    _retrieval_context = RetrievalContext(
        domain=builder_result.get("domain", "general"),
        subdomain=builder_result.get("subdomain"),
        semantic_profile=builder_result.get("semantic_profile") or builder_result.get("domain", "general"),
        search_intent=builder_result.get("search_intent", "unknown"),
    )
    fetcher = UnifiedStockImageFetcher()
    images = fetcher.fetch_images(queries, context=_retrieval_context, max_per_query=max_per_query)
    fetcher.close()
    logger.info("Images fetched: %d", len(images))
    pipeline = ImagePipeline()
    best_image = pipeline.select(images, topic, script, hooks, builder_result=builder_result)
    # ── PATCH: HARD GUARANTEE — best_image must never be None ─────────────
    if best_image is None:
        logger.warning(" ImagePipeline returned None — invoking Tier 5 failsafe")
        best_image = pipeline._last_resort_visual_fallback(
            topic=topic, script=script,
            domain=builder_result.get("domain", "general") if builder_result else "general",
        )
    # Absolute sentinel — should never be reached after Tier 5
    if best_image is None:
        logger.error(" CRITICAL: Tier 5 failsafe also failed — using empty synthetic")
        best_image = {"local_path": "", "url": "", "score": 5.0,
                      "face_detected": False, "face_count": 0, "dominant_position": "center"}
    # ── END PATCH ─────────────────────────────────────────────────────────
    composer = ThumbnailComposer(output_dir=output_dir)
    result = composer.compose(best_image, caption, topic, builder_result=builder_result)
    logger.info("Pipeline complete → %s", result["thumbnail_path"])
    return result


# ═══════════════════════════════════════════════════════════════════════════
# SMOKE TEST
# ═══════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    print("\n" + "="*70)
    print("  ThumbnailComposer — Standalone Layout Test")
    print("="*70)
    composer = ThumbnailComposer(output_dir="test_thumbnails")
    test_cases = [
        {"caption": "YOUR BODY IS WARNING YOU", "topic": "Type 2 Diabetes", "intent": "warning_threat", "domain": "health", "face_pos": "left", "face_count": 1},
        {"caption": "YOU WERE LIED TO", "topic": "Stock Market Crash", "intent": "revelation_expose", "domain": "finance", "face_pos": "center", "face_count": 0},
        {"caption": "THEY'RE HIDING THIS FROM YOU", "topic": "Spiritual Awakening Signs", "intent": "mystery_unknown", "domain": "spirituality", "face_pos": "center", "face_count": 0},
        {"caption": "STOP DOING THIS TODAY", "topic": "Toxic Relationship Signs", "intent": "warning_threat", "domain": "relationships", "face_pos": "right", "face_count": 1},
    ]
    for tc in test_cases:
        image_data = {"local_path": "", "url": "", "score": 7.5, "face_detected": tc["face_count"] > 0, "face_count": tc["face_count"], "dominant_position": tc["face_pos"], "faces": []}
        builder_result = {"search_intent": tc["intent"], "domain": tc["domain"], "emotion_keywords": ["fear", "urgency"]}
        result = composer.compose(image_data, tc["caption"], tc["topic"], builder_result=builder_result)
        print(f"\n  Topic: {tc['topic']}\n  Caption: {tc['caption']}\n  Layout used: {result['layout_used']}\n  Text position: {result['text_position']}\n  Comp score: {result['composition_score']}\n  Saved to: {result['thumbnail_path']}")
    print("\n" + "="*70)
    print("  Integration example (full pipeline):")
    print("="*70)
    print("""
  from thumbnail_composer import run_full_pipeline
  result = run_full_pipeline(
      topic  = "Type 2 Diabetes",
      script = "Most people think sugar is the problem...",
      hooks  = ["The Sugar Lie Exposed"],
  )
  print(result["thumbnail_path"])
    """)