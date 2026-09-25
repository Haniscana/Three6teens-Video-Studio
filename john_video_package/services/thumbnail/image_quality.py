# image_quality.py
"""
CPU-only image quality + composition measurements (OpenCV + geometry, no ML).

quality      0..1  sharpness, resolution, exposure, contrast, colour
composition  0..1  how much clean, low-clutter space exists for headline text
                   (left / right / bottom zones) that does not sit on a face

The stock fetcher already hard-rejects clearly bad files (ImageQualityFilter);
this module supplies the *graded* signal the final ranking was missing.
Never raises: on any problem measure() returns None and callers use a neutral
value.
"""
from __future__ import annotations

import logging
import os
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    import cv2
    import numpy as np
    _CV2_OK = True
except ImportError:
    _CV2_OK = False

logger = logging.getLogger(__name__)

_MEASURE_WIDTH = 640
_SMALL = (192, 108)
_CACHE_MAX = 256
_cache: "OrderedDict[tuple, Dict[str, Any]]" = OrderedDict()

# text zones as normalised (x0, y0, x1, y1)
TEXT_ZONES: Dict[str, Tuple[float, float, float, float]] = {
    "left":   (0.03, 0.12, 0.45, 0.88),
    "right":  (0.55, 0.12, 0.97, 0.88),
    "bottom": (0.05, 0.62, 0.95, 0.95),
}


def _clip01(x: float) -> float:
    return max(0.0, min(1.0, float(x)))


def quality_score(lap_var: float, width: int, brightness: float,
                  contrast: float, saturation: float) -> float:
    sharp = _clip01((lap_var - 30.0) / 220.0)
    res = _clip01((width - 640.0) / 1280.0)
    if 90.0 <= brightness <= 170.0:
        expo = 1.0
    elif brightness < 90.0:
        expo = _clip01((brightness - 30.0) / 60.0)
    else:
        expo = _clip01((235.0 - brightness) / 65.0)
    con = _clip01((contrast - 25.0) / 35.0)
    sat = _clip01((saturation - 40.0) / 60.0)
    return round(0.35 * sharp + 0.20 * res + 0.20 * expo + 0.15 * con + 0.10 * sat, 3)


def _face_boxes_norm(faces: Optional[Sequence[Dict]], w: int, h: int) -> List[Tuple[float, float, float, float]]:
    boxes = []
    for f in faces or []:
        try:
            boxes.append((f["x"] / w, f["y"] / h, (f["x"] + f["w"]) / w, (f["y"] + f["h"]) / h))
        except Exception:
            continue
    return boxes


def zone_scores(gray_small, face_boxes: Sequence[Tuple[float, float, float, float]]) -> Dict[str, float]:
    """Score each text zone 0..1 (higher = calmer + not covering a face)."""
    sw, sh = gray_small.shape[1], gray_small.shape[0]
    edges = cv2.Canny(cv2.GaussianBlur(gray_small, (3, 3), 0), 60, 140)
    out: Dict[str, float] = {}
    for name, (x0, y0, x1, y1) in TEXT_ZONES.items():
        xs, xe, ys, ye = int(x0 * sw), int(x1 * sw), int(y0 * sh), int(y1 * sh)
        g = gray_small[ys:ye, xs:xe]
        e = edges[ys:ye, xs:xe]
        if g.size == 0:
            out[name] = 0.0
            continue
        edge_density = float((e > 0).mean())
        std = float(g.std())
        base = 0.65 * (1.0 - min(1.0, edge_density / 0.12)) + 0.35 * (1.0 - min(1.0, std / 64.0))
        covered = 0.0
        for (fx0, fy0, fx1, fy1) in face_boxes:
            ix0, iy0, ix1, iy1 = max(x0, fx0), max(y0, fy0), min(x1, fx1), min(y1, fy1)
            fa = max((fx1 - fx0) * (fy1 - fy0), 1e-9)
            inter = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
            covered = max(covered, inter / fa)
        out[name] = round(_clip01(base * (1.0 - 0.8 * covered)), 3)
    return out


def measure(path: str, faces: Optional[Sequence[Dict]] = None) -> Optional[Dict[str, Any]]:
    """Return {'quality', 'composition', 'text_zone', 'zones', 'sharpness',
    'brightness', 'contrast', 'saturation', 'width', 'height'} or None."""
    if not _CV2_OK or not path:
        return None
    try:
        st = os.stat(path)
        key = (path, st.st_mtime_ns, st.st_size)
    except OSError:
        return None
    try:
        base = _cache.get(key)
        if base is None:
            img = cv2.imread(path)
            if img is None:
                return None
            h, w = img.shape[:2]
            work = img
            if w > _MEASURE_WIDTH:
                s = _MEASURE_WIDTH / float(w)
                work = cv2.resize(img, (_MEASURE_WIDTH, max(1, int(h * s))), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
            hsv = cv2.cvtColor(work, cv2.COLOR_BGR2HSV)
            lap = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            bright = float(gray.mean())
            contrast = float(gray.std())
            sat = float(hsv[:, :, 1].mean())
            base = {
                "width": w, "height": h,
                "sharpness": round(lap, 1), "brightness": round(bright, 1),
                "contrast": round(contrast, 1), "saturation": round(sat, 1),
                "quality": quality_score(lap, w, bright, contrast, sat),
                "_gray_small": cv2.resize(gray, _SMALL, interpolation=cv2.INTER_AREA),
            }
            _cache[key] = base
            if len(_cache) > _CACHE_MAX:
                _cache.popitem(last=False)
        else:
            _cache.move_to_end(key)

        zones = zone_scores(base["_gray_small"], _face_boxes_norm(faces, base["width"], base["height"]))
        best = max(zones, key=zones.get)
        out = {k: v for k, v in base.items() if not k.startswith("_")}
        out.update({"composition": zones[best], "text_zone": best, "zones": zones})
        return out
    except Exception as exc:
        logger.debug("image_quality.measure failed for %s: %s", path, exc)
        return None
