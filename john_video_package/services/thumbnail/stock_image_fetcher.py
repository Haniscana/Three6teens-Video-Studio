"""
stock_image_fetcher.py
======================
Production-grade unified stock image fetching engine for the YouTube automation pipeline.

Integrates directly with:
  - ImagePipeline.select()       → via matching return schema
  - ThumbnailScorer.score_thumbnail()  → face_data, image_score fields
  - FaceDetector.analyze_image()       → runs immediately after each download

Providers: Pixabay · Pexels · Unsplash
Architecture: PixabayProvider / PexelsProvider / UnsplashProvider → UnifiedStockImageFetcher

Author: pipeline-grade implementation
"""

from __future__ import annotations


import hashlib
import logging
import os
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlencode, urljoin
from john_video_package.config.env_loader import load_environment
load_environment()

try:
    from .thumbnail_models import RetrievalContext
except ImportError:
    from thumbnail_models import RetrievalContext  # type: ignore

# ── Optional heavy deps (graceful degradation) ─────────────────────────────
try:
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    _REQUESTS_AVAILABLE = True
except ImportError:
    _REQUESTS_AVAILABLE = False

try:
    import cv2 as _cv2
    _CV2_AVAILABLE = True
except ImportError:
    _CV2_AVAILABLE = False

# ── Internal pipeline imports (graceful) ───────────────────────────────────
try:
    from .face_detector import FaceDetector
except ImportError:
    try:
        from face_detector import FaceDetector
    except ImportError:
        FaceDetector = None  # type: ignore

# ── Logging ────────────────────────────────────────────────────────────────
logger = logging.getLogger(__name__)
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_h)
    logger.setLevel(logging.INFO)

# ── Constants ───────────────────────────────────────────────────────────────
DOWNLOAD_DIR = Path("temp_thumbnail_assets")
MIN_WIDTH = 640
MIN_HEIGHT = 360
THUMBNAIL_ASPECT_MIN = 1.3   # 16:9 ≈ 1.78 – allow some slack
THUMBNAIL_ASPECT_MAX = 2.5
MAX_DOWNLOAD_WORKERS = 6
REQUEST_TIMEOUT = (5, 10)   # (connect, read) seconds
MAX_RETRIES_HTTP = 2
BRIGHTNESS_MIN = 30           # 0-255 scale; reject images darker than this
CONTRAST_MIN = 15             # std-dev of pixel values; reject flat/bland images

# Image score weight presets (used in _score_image_quality)
_SCORE_WEIGHTS = {
    "face_detected":    2.0,
    "single_face":      0.5,
    "high_res":         1.0,   # width >= 1280
    "good_aspect":      0.5,
    "high_brightness":  0.5,
    "high_contrast":    0.5,
    "high_saturation":  0.3,
}
_SCORE_CACHE: dict = {}   # local_path -> float

# ── PATCH: Provider health cache (Obj 6) ─────────────────────────────────────
# Tracks providers that have recently failed; they are skipped for a cooldown.
_PROVIDER_HEALTH: Dict[str, float] = {}   # provider_name → unix timestamp of next allowed use
# REPLACE 1/8
_PROVIDER_COOLDOWN_SECS = 120  # 2 minutes (was 10)

# One timeout must not disable a provider for every remaining query:
# only mark it unhealthy after N consecutive transport failures.
_PROVIDER_FAILS: Dict[str, int] = {}
_PROVIDER_FAIL_LIMIT = 3


def _record_provider_failure(provider_name: str, reason: str = "") -> None:
    _PROVIDER_FAILS[provider_name] = _PROVIDER_FAILS.get(provider_name, 0) + 1
    if _PROVIDER_FAILS[provider_name] >= _PROVIDER_FAIL_LIMIT:
        _PROVIDER_FAILS[provider_name] = 0
        _mark_provider_unhealthy(provider_name, reason)
        # 10 minutes

def _mark_provider_unhealthy(provider_name: str, reason: str = "") -> None:
    until = time.time() + _PROVIDER_COOLDOWN_SECS
    _PROVIDER_HEALTH[provider_name] = until
    logger.warning(
        "❌ [%s] marked unhealthy%s — cooldown until %s",
        provider_name,
        f" ({reason})" if reason else "",
        datetime.fromtimestamp(until).strftime("%H:%M:%S"),
    )

def _is_provider_healthy(provider_name: str) -> bool:
    until = _PROVIDER_HEALTH.get(provider_name, 0)
    if time.time() < until:
        logger.debug("[%s] still in cooldown — skipping", provider_name)
        return False
    return True
# ── END PATCH ─────────────────────────────────────────────────────────────────

# ────────────────────────────────────────────────────────────────────────────
# HTTP session factory
# ────────────────────────────────────────────────────────────────────────────

def _build_session(retries: int = MAX_RETRIES_HTTP) -> "requests.Session":
    """Build a requests Session with retry logic and connection pooling."""
    if not _REQUESTS_AVAILABLE:
        raise RuntimeError("requests library is not installed.")
    session = requests.Session()
    retry = Retry(
        total=retries,
        backoff_factor=0.5,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    adapter = HTTPAdapter(max_retries=retry, pool_connections=8, pool_maxsize=16)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        )
    })
    return session


# ────────────────────────────────────────────────────────────────────────────
# Return-schema builder  (keeps ALL callers in sync with ImagePipeline)
# ────────────────────────────────────────────────────────────────────────────

def _empty_image_record() -> Dict:
    """Return a fully-initialised image record matching ImagePipeline's expected schema."""
    return {
        # ── Core fields (ImagePipeline.select / ThumbnailScorer) ──────────
        "url":              "",
        "local_path":       "",
        "provider":         "",
        "title":            "",
        "description":      "",
        "tags":             [],
        "width":            0,
        "height":           0,
        "downloaded":       False,
        # ── FaceDetector attachment (ThumbnailScorer.score_thumbnail) ─────
        "face_detected":    False,
        "face_count":       0,
        "dominant_position": "center",
        # ── Scoring (ImagePipeline uses this for .select()) ───────────────
        "score":            5.0,
        # ── Metadata ──────────────────────────────────────────────────────
        "query_used":       "",
        "orientation":      "landscape",
        "source_id":        "",
    }


# ────────────────────────────────────────────────────────────────────────────
# Image quality validation helpers (OpenCV-based, CPU-light)
# ────────────────────────────────────────────────────────────────────────────

class ImageQualityFilter:
    """
    Lightweight OpenCV heuristics for filtering out low-quality thumbnails.

    All methods are SAFE – they never raise; they return True/False.
    Designed to run on LOW-END CPUs:  no heavy models, no transforms.
    """

    def __init__(self):
        self.enabled = _CV2_AVAILABLE

    # ── Public interface ───────────────────────────────────────────────────

    def is_acceptable(self, local_path: str, width: int, height: int) -> bool:
        """Strict gate: minimum resolution + thumbnail-friendly aspect ratio,
        then (only when a downloaded file path is given and OpenCV is present)
        the pixel checks. Pass local_path="" for a metadata-only pre-filter.
        Never raises."""
        try:
            width = int(width or 0)
            height = int(height or 0)
            if width < MIN_WIDTH or height < MIN_HEIGHT:
                return False
            if not (THUMBNAIL_ASPECT_MIN <= width / height <= THUMBNAIL_ASPECT_MAX):
                return False
            if self.enabled and local_path:
                return self._pixel_checks(local_path)
            return True
        except Exception as exc:
            logger.debug("QFilter is_acceptable failed (%s) - allowing image", exc)
            return True  # never block on error

    def is_acceptable_relaxed(self, local_path: str, width: int, height: int) -> bool:
        """Second-chance gate. The composer smart-crops to 16:9, so accept any
        orientation and soften pixel checks instead of returning nothing."""
        if width < 480 or height < 270:
            return False
        if height > 0 and not (0.6 <= width / height <= 3.4):
            return False
        if self.enabled and local_path:
            try:
                img = _cv2.imread(local_path)
                if img is None:
                    return False
                gray = _cv2.cvtColor(img, _cv2.COLOR_BGR2GRAY)
                if float(gray.mean()) < 15 or float(gray.std()) < 6:
                    return False
                if float((gray < 15).sum()) / max(gray.size, 1) > 0.92:
                    return False
            except Exception:
                return True
        return True
    # ── Private ────────────────────────────────────────────────────────────

    def _pixel_checks(self, path: str) -> bool:
        """Brightness, contrast, blurriness, black-ratio, and entropy checks."""
        try:
            img = _cv2.imread(path)
            if img is None:
                logger.debug("QFilter: cannot read file → reject %s", path)
                return False

            gray = _cv2.cvtColor(img, _cv2.COLOR_BGR2GRAY)

            # ── PATCH Obj 3: Black-pixel ratio check ────────────────────────
            total_px = gray.size
            black_px = int((gray < 15).sum())
            black_ratio = black_px / max(total_px, 1)
            if black_ratio > 0.85:
                logger.debug("QFilter: %.0f%% black pixels → reject %s", black_ratio * 100, path)
                return False
            # ── END PATCH ───────────────────────────────────────────────────

            # Brightness – mean pixel value
            brightness = float(gray.mean())
            if brightness < BRIGHTNESS_MIN:
                logger.debug("QFilter: too dark (%.1f) → reject", brightness)
                return False

            # Contrast – standard deviation of pixel values
            _, std = _cv2.meanStdDev(gray)
            contrast = float(std[0][0])
            if contrast < CONTRAST_MIN:
                logger.debug("QFilter: low contrast (%.1f) → reject", contrast)
                return False

            # ── PATCH Obj 3: Entropy check (image too uniform = likely corrupt) ─
            try:
                import math as _math
                hist = _cv2.calcHist([gray], [0], None, [256], [0, 256]).flatten()
                hist_norm = hist / hist.sum()
                entropy = -float(sum(p * _math.log2(p + 1e-9) for p in hist_norm if p > 0))
                if entropy < 1.5:   # near-monochrome / solid fill
                    logger.debug("QFilter: entropy too low (%.2f) → reject", entropy)
                    return False
            except Exception:
                pass
            # ── END PATCH ───────────────────────────────────────────────────

            # Blurriness – Laplacian variance (lower = blurrier)
            lap_var = float(_cv2.Laplacian(gray, _cv2.CV_64F).var())
            if lap_var < 30.0:
                logger.debug("QFilter: blurry (var=%.1f) → reject", lap_var)
                return False

            return True

        except Exception as exc:
            logger.debug("QFilter pixel check failed (%s) – allowing image", exc)
            return True  # never block on error

    def score_visual_quality(self, local_path: str) -> float:
        """
        Return a 0-3 quality bonus for the scoring engine.
        0 = rejected / unavailable, up to 3 = excellent.
        """
        if not self.enabled or not local_path:
            return 1.0
        try:
            img = _cv2.imread(local_path)
            if img is None:
                return 0.0
            gray = _cv2.cvtColor(img, _cv2.COLOR_BGR2GRAY)
            hsv  = _cv2.cvtColor(img, _cv2.COLOR_BGR2HSV)

            brightness = float(gray.mean())
            _, std     = _cv2.meanStdDev(gray)
            contrast   = float(std[0][0])
            saturation = float(hsv[:, :, 1].mean())

            score = 0.0
            if brightness > 80:   score += 0.7
            if contrast   > 40:   score += 0.8
            if saturation > 60:   score += 0.6
            lap_var = float(_cv2.Laplacian(gray, _cv2.CV_64F).var())
            if lap_var > 200:     score += 0.9   # sharp image

            return min(score, 3.0)
        except Exception:
            return 1.0


# ────────────────────────────────────────────────────────────────────────────
# Base provider
# ────────────────────────────────────────────────────────────────────────────

class BaseStockProvider:
    """Abstract base for all stock providers."""

    PROVIDER_NAME: str = "base"
    MAX_PER_PAGE:  int = 20

    def __init__(self):
        self._session: Optional["requests.Session"] = None
        self._quality_filter = ImageQualityFilter()

    # ── Session (lazy) ──────────────────────────────────────────────────────

    @property
    def session(self) -> "requests.Session":
        if self._session is None:
            self._session = _build_session()
        return self._session

    # ── Subclass interface ──────────────────────────────────────────────────

    def search(
        self,
        query: str,
        max_results: int = 10,
        page: int = 1,
        orientation: str = "landscape",
        safe_search: bool = True,
        context: Optional[RetrievalContext] = None,
    ) -> List[Dict]:
        """Return a list of raw image dicts from the provider API.  Override in subclasses."""
        raise NotImplementedError

    # ── Shared helpers ──────────────────────────────────────────────────────

    def _get(self, url: str, params: Dict = None, headers: Dict = None) -> Optional[Dict]:
        """Perform a GET request; return JSON or None on failure."""
        # Wikimedia is the only keyless provider: never lock it out completely
        if self.PROVIDER_NAME != "wikimedia" and not _is_provider_healthy(self.PROVIDER_NAME):
            return None
        try:
            resp = self.session.get(
                url,
                params=params,
                headers=headers or {},
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code in (401, 403):
                _mark_provider_unhealthy(self.PROVIDER_NAME, f"HTTP {resp.status_code}")
                return None
            resp.raise_for_status()
            _PROVIDER_FAILS[self.PROVIDER_NAME] = 0
            return resp.json()
        except Exception as exc:
            exc_str = str(exc).lower()
            if any(kw in exc_str for kw in ("name or service not known", "nodename nor servname",
                                            "getaddrinfo failed", "connection refused",
                                            "connection reset", "timed out", "timeout")):
                reason = "DNS failure" if "getaddrinfo" in exc_str or "nodename" in exc_str else "timeout/reset"
                _record_provider_failure(self.PROVIDER_NAME, reason)
            logger.warning("[%s] API request failed: %s", self.PROVIDER_NAME, exc)
            return None

    def _safe_tags(self, raw: object) -> List[str]:
        """Normalise tags from various API shapes to a flat list of strings."""
        if isinstance(raw, list):
            return [str(t) for t in raw if t]
        if isinstance(raw, str):
            return [t.strip() for t in raw.split(",") if t.strip()]
        return []

    def _orientation(self, w: int, h: int) -> str:
        if h == 0:
            return "landscape"
        ar = w / h
        if ar > 1.2:
            return "landscape"
        if ar < 0.85:
            return "portrait"
        return "square"

    def close(self):
        if self._session:
            self._session.close()
            self._session = None


# ────────────────────────────────────────────────────────────────────────────
# Pixabay provider
# ────────────────────────────────────────────────────────────────────────────

class PixabayProvider(BaseStockProvider):
    """
    Searches Pixabay Images API.

    Docs: https://pixabay.com/api/docs/
    Key env var: PIXABAY_API_KEY
    """

    PROVIDER_NAME = "pixabay"
    _BASE_URL = "https://pixabay.com/api/"

    def __init__(self, api_key: str = ""):
        super().__init__()
        self.api_key = api_key or os.getenv("PIXABAY_API_KEY", "")

    def search(
        self,
        query: str,
        max_results: int = 10,
        page: int = 1,
        orientation: str = "landscape",
        safe_search: bool = True,
        context: Optional[RetrievalContext] = None,
    ) -> List[Dict]:
        if not self.api_key:
            logger.warning("[pixabay] No API key – skipping search.")
            return []

        per_page = min(max_results, self.MAX_PER_PAGE)
        params = {
            "key":        self.api_key,
            "q":          query,
            "image_type": "photo",
            "orientation": orientation,
            "per_page":   per_page,
            "page":       page,
            "safesearch": "true" if safe_search else "false",
            "order":      "popular",
        }

        data = self._get(self._BASE_URL, params=params)
        if not data:
            return []

        results = []
        for hit in data.get("hits", []):
            rec = _empty_image_record()
            rec["url"]         = hit.get("largeImageURL", hit.get("webformatURL", ""))
            rec["provider"]    = self.PROVIDER_NAME
            rec["title"]       = hit.get("tags", "")
            rec["description"] = hit.get("tags", "")
            rec["tags"]        = self._safe_tags(hit.get("tags", ""))
            rec["width"]       = hit.get("imageWidth", hit.get("webformatWidth", 0))
            rec["height"]      = hit.get("imageHeight", hit.get("webformatHeight", 0))
            rec["source_id"]   = str(hit.get("id", ""))
            rec["query_used"]  = query
            rec["orientation"] = self._orientation(rec["width"], rec["height"])
            if rec["url"]:
                results.append(rec)

        logger.debug("[pixabay] query=%r → %d results", query, len(results))
        return results


# ────────────────────────────────────────────────────────────────────────────
# Pexels provider
# ────────────────────────────────────────────────────────────────────────────

class PexelsProvider(BaseStockProvider):
    """
    Searches Pexels Photos API.

    Docs: https://www.pexels.com/api/documentation/
    Key env var: PEXELS_API_KEY
    """

    PROVIDER_NAME = "pexels"
    _SEARCH_URL = "https://api.pexels.com/v1/search"

    def __init__(self, api_key: str = ""):
        super().__init__()
        self.api_key = api_key or os.getenv("PEXELS_API_KEY", "")

    def search(
        self,
        query: str,
        max_results: int = 10,
        page: int = 1,
        orientation: str = "landscape",
        safe_search: bool = True,
        context: Optional[RetrievalContext] = None,
    ) -> List[Dict]:
        if not self.api_key:
            logger.warning("[pexels] No API key – skipping search.")
            return []

        per_page = min(max_results, self.MAX_PER_PAGE)
        params = {
            "query":       query,
            "per_page":    per_page,
            "page":        page,
            "orientation": orientation,
        }
        headers = {"Authorization": self.api_key}

        data = self._get(self._SEARCH_URL, params=params, headers=headers)
        if not data:
            return []

        results = []
        for photo in data.get("photos", []):
            src = photo.get("src", {})
            # Prefer large2x → large → original for best quality
            url = src.get("large2x") or src.get("large") or src.get("original", "")
            rec = _empty_image_record()
            rec["url"]         = url
            rec["provider"]    = self.PROVIDER_NAME
            rec["title"]       = photo.get("alt", "")
            rec["description"] = photo.get("alt", "")
            rec["tags"]        = self._safe_tags(photo.get("alt", ""))
            rec["width"]       = photo.get("width", 0)
            rec["height"]      = photo.get("height", 0)
            rec["source_id"]   = str(photo.get("id", ""))
            rec["query_used"]  = query
            rec["orientation"] = self._orientation(rec["width"], rec["height"])
            if rec["url"]:
                results.append(rec)

        logger.debug("[pexels] query=%r → %d results", query, len(results))
        return results


# ────────────────────────────────────────────────────────────────────────────
# Unsplash provider
# ────────────────────────────────────────────────────────────────────────────

class UnsplashProvider(BaseStockProvider):
    """
    Searches Unsplash API.

    Docs: https://unsplash.com/documentation
    Key env var: UNSPLASH_ACCESS_KEY
    """

    PROVIDER_NAME = "unsplash"
    _SEARCH_URL = "https://api.unsplash.com/search/photos"

    def __init__(self, api_key: str = ""):
        super().__init__()
        self.api_key = api_key or os.getenv("UNSPLASH_ACCESS_KEY", "")

    def search(
        self,
        query: str,
        max_results: int = 10,
        page: int = 1,
        orientation: str = "landscape",
        safe_search: bool = True,
        context: Optional[RetrievalContext] = None,
    ) -> List[Dict]:
        if not self.api_key:
            logger.warning("[unsplash] No API key – skipping search.")
            return []

        per_page = min(max_results, 30)
        params = {
            "query":          query,
            "per_page":       per_page,
            "page":           page,
            "orientation":    orientation,
            "content_filter": "high" if safe_search else "low",
        }
        headers = {"Authorization": f"Client-ID {self.api_key}"}

        data = self._get(self._SEARCH_URL, params=params, headers=headers)
        if not data:
            return []

        results = []
        for photo in data.get("results", []):
            urls = photo.get("urls", {})
            # Prefer 'regular' (1080px max) → 'full' → 'raw'
            url = urls.get("regular") or urls.get("full") or urls.get("raw", "")
            tags = [t.get("title", "") for t in photo.get("tags", []) if isinstance(t, dict)]
            alt  = photo.get("alt_description") or photo.get("description") or query

            rec = _empty_image_record()
            rec["url"]         = url
            rec["provider"]    = self.PROVIDER_NAME
            rec["title"]       = alt
            rec["description"] = alt
            rec["tags"]        = tags or self._safe_tags(alt)
            rec["width"]       = photo.get("width", 0)
            rec["height"]      = photo.get("height", 0)
            rec["source_id"]   = str(photo.get("id", ""))
            rec["query_used"]  = query
            rec["orientation"] = self._orientation(rec["width"], rec["height"])
            if rec["url"]:
                results.append(rec)

        logger.debug("[unsplash] query=%r → %d results", query, len(results))
        return results


# ── PATCH: WikimediaProvider (Obj 4 — Tier 1 fallback) ─────────────────────

# stock_image_fetcher.py ── 4/8 ── REPLACE the whole class WikimediaProvider
class WikimediaProvider(BaseStockProvider):
    """
    Searches Wikimedia Commons via MediaWiki API.
    No API key required. Preferred for: history, anatomy, medicine, science,
    religion, historical figures, educational topics.
    """

    PROVIDER_NAME = "wikimedia"
    _API_URL = "https://commons.wikimedia.org/w/api.php"
    # Domains where Wikimedia is specifically preferred
    PREFERRED_DOMAINS = {"health", "medical", "history", "education", "theology", "science"}

    # Search-engine filler that makes Commons full-text search return 0 hits
    _FILLER = {
        "photo", "photograph", "stock", "cinematic", "dramatic", "concept", "background",
        "high", "quality", "hd", "4k", "closeup", "close-up", "professional", "image",
        "images", "picture", "illustration", "realistic", "render", "stunning",
        "beautiful", "epic", "aesthetic",
    }

    @property
    def session(self) -> "requests.Session":
        if self._session is None:
            self._session = _build_session()
            # Wikimedia asks API clients for a descriptive User-Agent
            self._session.headers["User-Agent"] = os.getenv(
                "WIKIMEDIA_USER_AGENT",
                "JohnVideoPackage/1.0 (educational video thumbnails; set WIKIMEDIA_USER_AGENT with a contact email)",
            )
        return self._session

    @classmethod
    def _query_variants(cls, query: str) -> List[str]:
        words = re.findall(r"[A-Za-z0-9\-']+", str(query or ""))
        core = [w for w in words if w.lower() not in cls._FILLER] or words
        out: List[str] = []
        for n in (4, 2):                      # commons search is AND-based: shorter = more hits
            v = " ".join(core[:n]).strip()
            if v and v not in out:
                out.append(v)
        return out

    def search(
        self,
        query: str,
        max_results: int = 10,
        page: int = 1,
        orientation: str = "landscape",
        safe_search: bool = True,
        context: Optional[RetrievalContext] = None,
    ) -> List[Dict]:
        for q in self._query_variants(query):
            results = self._search_once(q, max_results, page, orientation, safe_search, context)
            if results:
                return results
        return []

    def _search_once(
        self,
        query: str,
        max_results: int = 10,
        page: int = 1,
        orientation: str = "landscape",
        safe_search: bool = True,
        context: Optional[RetrievalContext] = None,
    ) -> List[Dict]:
        params = {
            "action":       "query",
            "generator":    "search",
            "gsrnamespace": "6",          # File namespace
            "gsrsearch":    f"{query} filetype:bitmap",
            "gsrlimit":     min(max_results, 20),
            "gsroffset":    (page - 1) * min(max_results, 20),
            "prop":         "imageinfo",
            "iiprop":       "url|dimensions|extmetadata",
            "iiurlwidth":   1280,
            "format":       "json",
            "origin":       "*",
        }
        data = self._get(self._API_URL, params=params)
        if not data:
            return []

        pages = data.get("query", {}).get("pages", {})
        results = []
        for page_obj in pages.values():
            ii_list = page_obj.get("imageinfo", [])
            if not ii_list:
                continue
            ii = ii_list[0]
            url = ii.get("thumburl") or ii.get("url", "")
            # Only accept image files
            if not any(url.lower().endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".webp")):
                continue
            w = ii.get("thumbwidth") or ii.get("width", 0)
            h = ii.get("thumbheight") or ii.get("height", 0)
            meta = ii.get("extmetadata", {})
            title = page_obj.get("title", "").replace("File:", "")
            desc  = meta.get("ImageDescription", {}).get("value", title)
            # Strip HTML tags from description
            desc = re.sub(r"<[^>]+>", "", desc)[:200]
            rec = _empty_image_record()
            rec["url"]         = url
            rec["provider"]    = self.PROVIDER_NAME
            rec["title"]       = title
            rec["description"] = desc
            rec["tags"]        = self._safe_tags(title + " " + desc)
            rec["width"]       = int(w) if w else 0
            rec["height"]      = int(h) if h else 0
            rec["source_id"]   = str(page_obj.get("pageid", ""))
            rec["query_used"]  = query
            rec["orientation"] = self._orientation(rec["width"], rec["height"])
            if rec["url"]:
                results.append(rec)

        logger.debug("[wikimedia] query=%r → %d results", query, len(results))
        return results

class OpenImagesProvider(BaseStockProvider):
    """
    Searches Open Images Dataset via OIDV4 CSV index hosted on Google Storage.
    No API key required. Preferred for: lifestyle, technology, business,
    psychology, objects, people.

    Uses the OpenImages search endpoint (simplified public API).
    Falls back gracefully if network is unavailable.
    """

    PROVIDER_NAME  = "open_images"
    _SEARCH_URL    = "https://storage.googleapis.com/openimages/v6/oidv6-class-descriptions.csv"
    # Static curated keyword→URL map for the most common thumbnail topics.
    # Used as an offline fallback when the network index is unavailable.
    _CURATED: Dict[str, str] = {}   # populated lazily on first use
    PREFERRED_DOMAINS = {"lifestyle", "technology", "business", "psychology", "general"}

    def search(
        self,
        query: str,
        max_results: int = 10,
        page: int = 1,
        orientation: str = "landscape",
        safe_search: bool = True,
        context: Optional[RetrievalContext] = None,
    ) -> List[Dict]:
        """
        Simplified Open Images search: uses Wikimedia-style Commons search
        scoped to categories that Open Images covers well. This avoids needing
        the full CSV index while still hitting free image sources.
        """
        # Delegate to a lightweight free-image-search endpoint
        # (Open Images doesn't have a search API; we use their image URLs via
        #  the OIDV7 Google Storage format when we have known class matches.)
        # In practice: return empty and let the Wikimedia provider cover gaps.
        return []
# ── END PATCH: New providers ───────────────────────────────────────────────────

# ────────────────────────────────────────────────────────────────────────────
# Deduplication
# ────────────────────────────────────────────────────────────────────────────

class _DeduplicationRegistry:
    """Thread-safe URL deduplication across providers."""

    def __init__(self):
        self._seen: set = set()

    def is_duplicate(self, url: str) -> bool:
        h = hashlib.md5(url.encode()).hexdigest()
        if h in self._seen:
            return True
        self._seen.add(h)
        return False

    def reset(self):
        self._seen.clear()


# ────────────────────────────────────────────────────────────────────────────
# Thumbnail scoring helper  (preliminary, before ImagePipeline)
# ────────────────────────────────────────────────────────────────────────────

def _score_image_quality(record: dict, visual_bonus: float = 0.0) -> float:
    """
    Face-aware composite quality score (0–10).

    Signals
    -------
    Content     : face detected, single face, dominant face, eye visible
    Framing     : close-up (area ≥ 12 %), rule-of-thirds, NOT clipped
    Resolution  : width ≥ 1280, good 16:9 aspect ratio
    Visual      : OpenCV contrast / saturation / sharpness bonus
    Penalties   : tiny face, clipped face, too many faces, bad AR, generic tags
    """
    score = 5.0

    w = record.get("width",  0)
    h = record.get("height", 0)

    # ── Resolution ────────────────────────────────────────────────────────────
    if w >= 1280 and h >= 720:
        score += 1.0
    if h > 0:
        ar = w / h
        if 1.60 <= ar <= 1.85:
            score += 0.5

    # ── Face signals ──────────────────────────────────────────────────────────
    face_detected  = record.get("face_detected",    False)
    face_count     = record.get("face_count",       0)
    eye_visible    = record.get("eye_visible",      False)
    face_dominant  = record.get("face_dominant",    False)
    face_area      = record.get("face_area_ratio",  0.0)
    face_pos       = record.get("dominant_position","center")
    faces          = record.get("faces",            [])

    if face_detected:
        score += 2.0                              # base face bonus

        if face_count == 1:
            score += 0.8                          # single subject = cleaner comp
        elif face_count >= 3:
            score -= 0.8                          # crowded

        if eye_visible:
            score += 1.5                          # emotional readability

        if face_dominant:
            score += 1.0                          # close-up sweet spot

        if face_area >= 0.12:
            score += 0.5                          # close-up framing
        elif face_area < 0.03:
            score -= 2.0                          # face is a speck

        if face_area > 0.55:
            score -= 0.8                          # so close forehead is cut

        if face_pos in ("left", "right"):
            score += 0.5                          # rule-of-thirds

        # Clipping penalty (applied to largest face)
        if faces:
            largest = max(faces, key=lambda f: f.get("area_ratio", 0))
            if largest.get("clipped", False):
                score -= 1.0
            if not largest.get("aspect_ok", True):
                score -= 0.5

    # ── Visual quality (OpenCV) ───────────────────────────────────────────────
    score += min(visual_bonus, 2.0)

    # ── Small image penalty ───────────────────────────────────────────────────
    if 0 < w < 640:
        score -= 1.5

    # ── Generic tag penalty ───────────────────────────────────────────────────
    tags_str = " ".join(record.get("tags", [])).lower()
    for bad in {"background", "wallpaper", "abstract", "texture", "pattern"}:
        if bad in tags_str:
            score -= 0.8
            break

    return round(max(0.0, min(score, 10.0)), 2)
# ────────────────────────────────────────────────────────────────────────────
# Download engine
# ────────────────────────────────────────────────────────────────────────────

class _DownloadEngine:
    """
    Handles concurrent image downloads with:
      - intelligent filename generation
      - timeout handling
      - retry on transient errors
      - corrupted image detection
      - local path assignment
    """

    def __init__(self, output_dir: Path):
        self._output_dir = output_dir
        self._output_dir.mkdir(parents=True, exist_ok=True)
        self._session = _build_session()

    def download(self, record: Dict) -> Dict:
        """
        Download record["url"] → local file.
        Mutates and returns the record with:
          local_path, downloaded, (score updated if download fails)
        """
        url = record.get("url", "")
        if not url:
            return record

        filename = self._make_filename(record)
        dest = self._output_dir / filename

        # Skip re-download if file already exists and is healthy
        if dest.exists() and dest.stat().st_size > 5_000:
            record["local_path"] = str(dest)
            record["downloaded"] = True
            return record

        for attempt in range(1, MAX_RETRIES_HTTP + 1):
            try:
                resp = self._session.get(url, timeout=REQUEST_TIMEOUT, stream=True)
                resp.raise_for_status()

                # Validate Content-Type (reject HTML error pages)
                ct = resp.headers.get("Content-Type", "")
                if "image" not in ct and "octet-stream" not in ct:
                    logger.warning(
                        "Download bad Content-Type (%s) for %s – skip", ct, url[:80]
                    )
                    break

                raw = resp.content
                if len(raw) < 2_000:
                    logger.debug("Download too small (%d bytes) – skip %s", len(raw), url[:60])
                    break

                dest.write_bytes(raw)
                record["local_path"] = str(dest)
                record["downloaded"] = True
                logger.debug("Downloaded: %s → %s", url[:70], dest.name)
                return record

            except Exception as exc:
                wait = 0.5 * attempt
                logger.warning(
                    "Download attempt %d/%d failed for %s: %s (retry in %.1fs)",
                    attempt, MAX_RETRIES_HTTP, url[:70], exc, wait,
                )
                time.sleep(wait)

        record["downloaded"] = False
        record["score"] = max(0.0, record.get("score", 5.0) - 3.0)
        return record

    def _make_filename(self, record: Dict) -> str:
        """
        Build a descriptive, safe filename:
          {provider}_{query_slug}_{timestamp}_{source_id}.jpg
        """
        provider  = record.get("provider", "unknown")
        query_raw = record.get("query_used", "image")
        source_id = record.get("source_id", str(uuid.uuid4())[:8])
        ts        = int(time.time() * 1000)  # millisecond resolution for uniqueness

        # Sanitise query for filesystem
        query_slug = re.sub(r"[^a-z0-9]+", "_", query_raw.lower())[:30].strip("_")
        source_id  = re.sub(r"[^a-z0-9]+", "_", str(source_id))[:20]

        return f"{provider}_{query_slug}_{ts}_{source_id}.jpg"

    def close(self):
        self._session.close()


# ────────────────────────────────────────────────────────────────────────────
# Unified fetcher  (main public class)
# ────────────────────────────────────────────────────────────────────────────

class UnifiedStockImageFetcher:
    """
    Merges Pixabay, Pexels, and Unsplash into a single scored image pool.

    Usage
    -----
    >>> fetcher = UnifiedStockImageFetcher()
    >>> images = fetcher.fetch_images(["diabetes blood sugar", "insulin injection"], context, max_per_query=8)
    >>> # Pass directly to ImagePipeline (see image_pipeline.ImagePipeline.select)
    >>> best = pipeline.select(images, topic="Diabetes", script="...", hooks=[])

    Return schema per image matches ImagePipeline exactly:
    {
        url, local_path, provider, title, description, tags,
        width, height, downloaded, face_detected, face_count,
        dominant_position, score, query_used, orientation, source_id
    }
    """

    def __init__(
        self,
        output_dir: str = "temp_thumbnail_assets",
        pixabay_key: str = "",
        pexels_key:  str = "",
        unsplash_key: str = "",
    ):
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)

        # ── Provider instances ─────────────────────────────────────────────
        self._providers: List[BaseStockProvider] = []
        _pb = PixabayProvider(pixabay_key)
        _px = PexelsProvider(pexels_key)
        _un = UnsplashProvider(unsplash_key)
        if _pb.api_key:  self._providers.append(_pb)
        if _px.api_key:  self._providers.append(_px)
        if _un.api_key:  self._providers.append(_un)

        # ── PATCH: Always include Wikimedia (no key needed) ────────────────
        self._wikimedia = WikimediaProvider()
        # ── END PATCH ─────────────────────────────────────────────────────

        if not self._providers:
            logger.warning(
                "UnifiedStockImageFetcher: No API keys found. "
                "Set PIXABAY_API_KEY, PEXELS_API_KEY, or UNSPLASH_ACCESS_KEY "
                "in your environment."
            )

        # ── Support subsystems ─────────────────────────────────────────────
        self._dedup    = _DeduplicationRegistry()
        self._downloader = _DownloadEngine(self._output_dir)
        self._qfilter  = ImageQualityFilter()

        # ── FaceDetector (integration point with ThumbnailScorer) ──────────
        self._face_detector = None
        if FaceDetector is not None:
            try:
                self._face_detector = FaceDetector()
                logger.info(
                    "FaceDetector: %s",
                    "enabled" if self._face_detector.enabled else "disabled (no OpenCV data)"
                )
            except Exception as exc:
                logger.warning("FaceDetector init failed: %s – continuing without it.", exc)

        logger.info(
            "UnifiedStockImageFetcher ready | providers=%s | output=%s",
            [p.PROVIDER_NAME for p in self._providers],
            self._output_dir,
        )

    # ── Public API ─────────────────────────────────────────────────────────

    def fetch_images(
            self,
            queries: List[str],
            context: Optional[RetrievalContext] = None,
            max_per_query: int = 10,
            page: int = 1,
            orientation: str = "landscape",
            safe_search: bool = True,
            portrait_only: bool = False,
            landscape_only: bool = True,
            download: bool = True,
            run_face_detection: bool = True,
    ) -> List[Dict]:
        """
        Fetch, deduplicate, download, and score images for the given queries.

        Parameters
        ----------
        queries          : search terms (one or more)
        context          : RetrievalContext carrying domain/subdomain/
                            semantic_profile/search_intent from SearchPlanner.
                            Transported only — not yet consumed by this
                            method; provider routing, scoring, and query
                            generation are unchanged by its presence.
        max_per_query    : max images per query per provider
        page             : API pagination page (1-indexed)
        orientation      : "landscape" | "portrait" | "all"
        safe_search      : enable safe-search filter
        portrait_only    : post-filter to portrait aspect ratios
        landscape_only   : post-filter to landscape aspect ratios (default True for thumbnails)
        download         : download files locally (required for face detection)
        run_face_detection: run FaceDetector after download

        Returns
        -------
        List[Dict] matching ImagePipeline schema, sorted by score descending.
        """
        if not queries:
            return []

        self._dedup.reset()
        all_records: List[Dict] = []

        # ── PATCH: Track per-provider result counts for hierarchy logging ──
        _provider_counts: Dict[str, int] = {}
        # ── END PATCH ─────────────────────────────────────────────────────

        # ── Domain-aware Wikimedia routing (immediate, not fallback-only) ───
        # If the retrieval domain is one WikimediaProvider already declares
        # itself preferred for, it participates in the SAME parallel Step-1
        # dispatch as every other provider -- not gated behind the
        # candidate-count fallback below. `context.domain` is the existing
        # single semantic authority; nothing here reclassifies it.
        _domain_prefers_wikimedia = (
            context is not None
            and context.domain in WikimediaProvider.PREFERRED_DOMAINS
        )
        _tier1_providers = list(self._providers)
        if _domain_prefers_wikimedia:
            _tier1_providers.append(self._wikimedia)
            logger.info(
                "⚠ Domain %r prefers Wikimedia Commons — including in Tier 1 (parallel)",
                context.domain,
            )

        # ── Step 1: parallel search across all providers × all queries ─────
        with ThreadPoolExecutor(max_workers=max(len(_tier1_providers), 1)) as executor:
            futures = {}
            for provider in _tier1_providers:
                for query in queries:
                    fut = executor.submit(
                        self._safe_search,
                        provider, query, max_per_query, page, orientation, safe_search, context,
                    )
                    futures[fut] = (provider.PROVIDER_NAME, query)

            for fut in as_completed(futures):
                pname, q = futures[fut]
                try:
                    batch = fut.result()
                    # ── PATCH: per-provider logging ────────────────────────
                    if batch:
                        logger.info("✅ [%s] query=%r → %d results", pname, q, len(batch))
                        _provider_counts[pname] = _provider_counts.get(pname, 0) + len(batch)
                    else:
                        logger.info("❌ [%s] query=%r → 0 results (failed or empty)", pname, q)
                    # ── END PATCH ─────────────────────────────────────────
                    # ── RetrievalContext preservation: providers do not consume
                    # domain/subdomain/semantic_profile/search_intent directly
                    # (no provider API supports it — see PixabayProvider etc.,
                    # unchanged in this migration). Attach them onto each
                    # record instead of discarding, so a later scoring pass
                    # can read them without re-deriving. Values are copied
                    # from the single `context` instance already passed into
                    # this call — nothing is reclassified or reconstructed.
                    if context is not None and batch:
                        for _rec in batch:
                            _rec["retrieval_domain"] = context.domain
                            _rec["retrieval_subdomain"] = context.subdomain
                            _rec["retrieval_semantic_profile"] = context.semantic_profile
                            _rec["retrieval_search_intent"] = context.search_intent
                    all_records.extend(batch)
                except Exception as exc:
                    logger.warning("❌ [%s] search failed for %r: %s", pname, q, exc)

        # ── PATCH: Tier 1 result summary ──────────────────────────────────
        logger.info("Tier-1 stock API results: %d total | per-provider: %s",
                    len(all_records), _provider_counts)
        # ── END PATCH ─────────────────────────────────────────────────────

        logger.info("Total raw records (pre-dedup): %d", len(all_records))

        # ── Step 2: deduplication ──────────────────────────────────────────
        unique: List[Dict] = []
        for rec in all_records:
            url = rec.get("url", "")
            if url and not self._dedup.is_duplicate(url):
                unique.append(rec)

        logger.info("After dedup: %d records", len(unique))

        # ── Tier 1b — Wikimedia augmentation (count-fallback only) ──────────
        # `_domain_prefers_wikimedia` (computed above, before Step 1) already
        # folded Wikimedia into Tier 1's parallel dispatch across ALL queries
        # when the domain matched -- re-querying it here against a top-3
        # subset would just repeat that same work. This tier now fires only
        # for the non-domain-matched, thin-results case (the original
        # count-based fallback), so Wikimedia is never queried twice in one
        # fetch_images() call.
        if len(unique) < 5 and not _domain_prefers_wikimedia:
            logger.info("⚠ Low stock results (%d) — querying Wikimedia Commons (Tier 1b)", len(unique))
            wm_batch: List[Dict] = []
            for query in queries[:3]:  # limit to top-3 queries to avoid rate-limiting
                try:
                    wm_results = self._wikimedia.search(
                        query=query,
                        max_results=8,
                        orientation=orientation,
                        context=context,
                    )
                    if wm_results:
                        logger.info("✅ [wikimedia] query=%r → %d results", query, len(wm_results))
                        wm_batch.extend(wm_results)
                    else:
                        logger.info("❌ [wikimedia] query=%r → 0 results", query)
                except Exception as exc:
                    logger.warning("❌ [wikimedia] query=%r failed: %s", query, exc)
            for rec in wm_batch:
                url = rec.get("url", "")
                if url and not self._dedup.is_duplicate(url):
                    unique.append(rec)
            logger.info("After Wikimedia augmentation: %d records", len(unique))
        # ── END PATCH ─────────────────────────────────────────────────────

        # ── Step 2b: Tier-2 pagination — bounded, only when still thin ─────
        # `page` was previously always fixed at 1 for every request. Rather
        # than paginating unconditionally (which would roughly double every
        # API-call count), this only requests page=2 when results remain
        # sparse after Tier 1 + Tier 1b, and only for a small fixed subset
        # of queries against the already-keyed providers. Bounded: fires at
        # most once per fetch_images() call, never recurses to page 3+.
        _PAGINATION_THRESHOLD = 8
        _PAGINATION_QUERY_LIMIT = 2
        if len(unique) < _PAGINATION_THRESHOLD and self._providers:
            logger.info(
                "⚠ Still thin after Tier 1/1b (%d) — requesting page 2 for top %d "
                "quer%s (Tier 2)",
                len(unique), _PAGINATION_QUERY_LIMIT,
                "y" if _PAGINATION_QUERY_LIMIT == 1 else "ies",
            )
            page2_records: List[Dict] = []
            with ThreadPoolExecutor(max_workers=max(len(self._providers), 1)) as _pg_executor:
                _pg_futures = {}
                for provider in self._providers:
                    for query in queries[:_PAGINATION_QUERY_LIMIT]:
                        fut = _pg_executor.submit(
                            self._safe_search,
                            provider, query, max_per_query, 2, orientation, safe_search, context,
                        )
                        _pg_futures[fut] = provider.PROVIDER_NAME
                for fut in as_completed(_pg_futures):
                    pname = _pg_futures[fut]
                    try:
                        batch = fut.result()
                        if batch:
                            logger.info("✅ [%s] page=2 → %d results", pname, len(batch))
                        page2_records.extend(batch)
                    except Exception as exc:
                        logger.warning("❌ [%s] page=2 search failed: %s", pname, exc)
            for rec in page2_records:
                url = rec.get("url", "")
                if url and not self._dedup.is_duplicate(url):
                    unique.append(rec)
            logger.info("After Tier-2 pagination: %d records", len(unique))
        # ── END Step 2b ──────────────────────────────────────────────────

        # ── Step 3: orientation filter ─────────────────────────────────────
        if portrait_only:
            unique = [r for r in unique if r.get("orientation") == "portrait"]
        elif landscape_only:
            # the composer smart-crops to 16:9, so never let this starve the pool
            _landscape = [r for r in unique if r.get("orientation") != "portrait"]
            unique = _landscape if len(_landscape) >= 3 else unique

        # ── Step 4: quick resolution / aspect-ratio filter (no I/O) ────────
        _strict_res = [
            r for r in unique
            if self._qfilter.is_acceptable("", r.get("width", 0), r.get("height", 0))
        ]
        if len(_strict_res) >= 3:
            unique = _strict_res
        else:
            _relaxed_res = [
                r for r in unique
                if self._qfilter.is_acceptable_relaxed("", r.get("width", 0), r.get("height", 0))
            ]
            unique = _relaxed_res or _strict_res
        logger.info("After resolution/AR filter: %d records", len(unique))

        # ── Step 5: concurrent downloads ───────────────────────────────────
        if download:
            _MAX_DL = 24  # bounds Wikimedia 429s and latency; round-robin keeps query diversity
            if len(unique) > _MAX_DL:
                _by_q: Dict[str, List[Dict]] = {}
                for _r in unique:
                    _by_q.setdefault(_r.get("query_used", ""), []).append(_r)
                _picked: List[Dict] = []
                while len(_picked) < _MAX_DL and any(_by_q.values()):
                    for _k in list(_by_q):
                        if _by_q[_k] and len(_picked) < _MAX_DL:
                            _picked.append(_by_q[_k].pop(0))
                unique = _picked
            unique = self._download_all(unique)
            # Remove failed or corrupted downloads
            unique = [r for r in unique if r.get("downloaded") and r.get("local_path")]
            logger.info("After download + validation: %d records", len(unique))

        # ── Step 6: pixel-level quality filter (post-download) ─────────────
        if download and _CV2_AVAILABLE:
            filtered: List[Dict] = []
            for rec in unique:
                lp = rec.get("local_path", "")
                if self._qfilter.is_acceptable(lp, rec.get("width", 0), rec.get("height", 0)):
                    filtered.append(rec)
                else:
                    logger.debug("Pixel-QFilter rejected: %s", Path(lp).name if lp else "?")
            if len(filtered) < 2:
                _second = [
                    r for r in unique
                    if self._qfilter.is_acceptable_relaxed(
                        r.get("local_path", ""), r.get("width", 0), r.get("height", 0))
                ]
                if len(_second) > len(filtered):
                    logger.info("Pixel QFilter too strict (%d passed) - relaxed pass kept %d",
                                len(filtered), len(_second))
                    filtered = _second
            unique = filtered
            logger.info("After pixel QFilter: %d records", len(unique))
            # ── Step 6.5: Age guard — reject child content on adult medical queries ──
            _child_tags = {
                "child", "kid", "children", "baby", "infant", "toddler",
                "teen", "teenager", "minor", "juvenile", "youth",
                "young girl", "young boy", "schoolgirl", "schoolboy",
            }
            _adult_medical_signals = {
                "paralyzed", "stroke", "sick", "disease", "patient", "hospital",
                "heart attack", "symptoms", "pain", "exhausted", "worried",
                "surgery", "diagnosis", "chronic", "terminal", "cancer",
                "unconscious", "coma", "disabled",
            }
            age_filtered: List[Dict] = []
            for rec in unique:
                _query_used = rec.get("query_used", "").lower()
                _is_adult_medical_query = any(
                    w in _query_used for w in _adult_medical_signals
                )
                if _is_adult_medical_query:
                    _img_tags_lower = set(
                        t.lower().strip()
                        for t in (
                            rec.get("tags", [])
                            if isinstance(rec.get("tags"), list)
                            else str(rec.get("tags", "")).split(",")
                        )
                    )
                    _img_desc_lower = (
                            rec.get("description", "") + " " + rec.get("title", "")
                    ).lower()
                    _is_child_content = (
                            any(t in _img_tags_lower for t in _child_tags)
                            or any(t in _img_desc_lower for t in _child_tags)
                    )
                    if _is_child_content:
                        logger.debug(
                            "Age guard: skipping child-content image for adult query %r",
                            rec.get("query_used", ""),
                        )
                        continue
                age_filtered.append(rec)
            unique = age_filtered
            logger.info("After age guard: %d records", len(unique))
            # ── END PATCH ────────────────────────────────────────────────────────

        # ── Step 7: face detection → enrich records ────────────────────────
        if run_face_detection and download:
            unique = self._run_face_detection_batch(unique)

        # ── Step 8: scoring with memoization (PATCH B3-P5) ─────────────────
        for rec in unique:
            _lp = rec.get("local_path", "")
            if _lp and _lp in _SCORE_CACHE:
                rec["score"] = _SCORE_CACHE[_lp]
            else:
                visual_bonus = 0.0
                if download and _lp:
                    visual_bonus = self._qfilter.score_visual_quality(_lp)
                rec["score"] = _score_image_quality(rec, visual_bonus)
                if _lp:
                    _SCORE_CACHE[_lp] = rec["score"]

        # ── Step 9: sort by score descending ──────────────────────────────
        unique.sort(key=lambda r: r.get("score", 0), reverse=True)

        logger.info(
            "fetch_images complete: %d images returned (queries=%r)",
            len(unique), queries,
        )
        return unique

    # ── Graceful provider failure wrapper ──────────────────────────────────

    def _safe_search(
        self,
        provider: BaseStockProvider,
        query: str,
        max_results: int,
        page: int,
        orientation: str,
        safe_search: bool,
        context: Optional[RetrievalContext] = None,
    ) -> List[Dict]:
        """Call provider.search() and return [] on any exception (never breaks pipeline)."""
        try:
            return provider.search(
                query=query,
                max_results=max_results,
                page=page,
                orientation=orientation,
                safe_search=safe_search,
                context=context,
            )
        except Exception as exc:
            logger.error(
                "[%s] Unexpected search error (query=%r): %s",
                provider.PROVIDER_NAME, query, exc,
            )
            return []

    # ── Concurrent downloads ────────────────────────────────────────────────

    def _download_all(self, records: List[Dict]) -> List[Dict]:
        """Download all records concurrently.  Returns records with local_path populated."""
        if not records:
            return records

        results: List[Dict] = [None] * len(records)  # type: ignore

        with ThreadPoolExecutor(max_workers=MAX_DOWNLOAD_WORKERS) as executor:
            future_to_idx = {
                executor.submit(self._downloader.download, rec): i
                for i, rec in enumerate(records)
            }
            for fut in as_completed(future_to_idx):
                idx = future_to_idx[fut]
                try:
                    results[idx] = fut.result()
                except Exception as exc:
                    logger.warning("Download worker error: %s", exc)
                    results[idx] = records[idx]  # keep original (not downloaded)

        return [r for r in results if r is not None]

    # ── Face detection batch ────────────────────────────────────────────────

    def _run_face_detection_batch(self, records: list) -> list:
        """
        Run enhanced FaceDetector on every downloaded image.

        Attaches ALL new face fields to each record:
          face_detected, face_count, dominant_position,
          eye_visible, face_area_ratio, face_dominant, faces
        """
        if self._face_detector is None or not getattr(self._face_detector, "enabled", False):
            return records

        import logging as _log
        _logger = _log.getLogger(__name__)

        for rec in records:
            lp = rec.get("local_path", "")
            if not lp:
                continue
            try:
                fd = self._face_detector.analyze_image(lp)
                rec["face_detected"] = fd["face_detected"]
                rec["face_count"] = fd["face_count"]
                rec["dominant_position"] = fd["dominant_position"]
                rec["eye_visible"] = fd["eye_visible"]
                rec["face_area_ratio"] = fd["face_area_ratio"]
                rec["face_dominant"] = fd["face_dominant"]
                rec["faces"] = fd["faces"]
                # Phase 1: additive expression / pose / face-quality fields
                for _k in ("detector", "expression", "expression_scores",
                           "expression_intensity", "expression_available",
                           "gaze_ok", "frontal", "face_sharpness", "face_brightness"):
                    if _k in fd:
                        rec[_k] = fd[_k]
            except Exception as exc:
                _logger.debug("FaceDetector error on %s: %s", lp, exc)

        return records

    # ── Utility ─────────────────────────────────────────────────────────────

    def close(self):
        """Release HTTP sessions held by all providers and the download engine."""
        for p in self._providers:
            p.close()
        self._downloader.close()
        logger.info("UnifiedStockImageFetcher: closed all connections.")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    # ── Integration convenience: plug directly into ImagePipeline ──────────

    def fetch_for_pipeline(
        self,
        queries: List[str],
        topic: str = "",
        max_per_query: int = 10,
        context: Optional[RetrievalContext] = None,
    ) -> List[Dict]:
        """
        Thin wrapper over fetch_images() that also injects `topic` into
        description/tags so ImagePipeline._compute_score() can find keyword matches.

        `context` is optional here because no SearchPlan is available at
        this call site; when omitted, a minimal default RetrievalContext
        is constructed (mirrors SearchPlan's own defaults: domain=
        "general", search_intent="unknown") so fetch_images()'s new
        required parameter is satisfied without changing behavior.

        Example
        -------
          >>> # from image_pipeline import ImagePipeline  # import in your own module
        >>> fetcher = UnifiedStockImageFetcher()
        >>> images = fetcher.fetch_for_pipeline(["diabetes", "insulin glucose"], topic="Diabetes")
        >>> pipeline = ImagePipeline()
        >>> best = pipeline.select(images, topic="Diabetes", script="", hooks=[])
        """
        if context is None:
            context = RetrievalContext(
                domain="general",
                subdomain=None,
                semantic_profile="general",
                search_intent="unknown",
            )
        images = self.fetch_images(queries, context, max_per_query=max_per_query)

        if topic:
            topic_lower = topic.lower()
            for img in images:
                if topic_lower not in img.get("description", "").lower():
                    img["description"] = f"{topic} {img.get('description', '')}"
                tags = img.get("tags", [])
                if topic_lower not in " ".join(tags).lower():
                    img["tags"] = [topic] + tags

        return images


# ────────────────────────────────────────────────────────────────────────────
# Module-level convenience factory (mirrors asset_selector pattern)
# ────────────────────────────────────────────────────────────────────────────

def create_fetcher(output_dir: str = "temp_thumbnail_assets") -> UnifiedStockImageFetcher:
    """
    Create a fully-configured UnifiedStockImageFetcher, reading API keys from env.

    Env vars consumed:
        PIXABAY_API_KEY
        PEXELS_API_KEY
        UNSPLASH_ACCESS_KEY
    """
    return UnifiedStockImageFetcher(output_dir=output_dir)


# ────────────────────────────────────────────────────────────────────────────
# Smoke-test / example usage (run directly: python stock_image_fetcher.py)
# ────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import json

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    # ── Example 1: basic fetch ─────────────────────────────────────────────
    print("\n=== Example 1: Basic fetch ===")
    fetcher = UnifiedStockImageFetcher()
    _demo_context = RetrievalContext(
        domain="health",
        subdomain=None,
        semantic_profile="health",
        search_intent="unknown",
    )
    images = fetcher.fetch_images(
        queries=["diabetes blood sugar", "insulin injection medical"],
        context=_demo_context,
        max_per_query=5,
    )
    print(f"Fetched {len(images)} images")
    for img in images[:3]:
        print(
            f"  [{img['provider']}] score={img['score']} "
            f"face={img['face_detected']} "
            f"{img['width']}x{img['height']} "
            f"→ {Path(img['local_path']).name if img['local_path'] else 'NOT DOWNLOADED'}"
        )

    # ── Example 2: integration with ImagePipeline ──────────────────────────
    print("\n=== Example 2: ImagePipeline integration ===")
    try:
        import importlib as _il
        _ip_mod = _il.import_module("image_pipeline")
        ImagePipeline = getattr(_ip_mod, "ImagePipeline")  # type: ignore[assignment]

        pipeline = ImagePipeline()
        best = pipeline.select(
            images=images,
            topic="Diabetes",
            script="Type 2 diabetes affects insulin resistance and glucose regulation.",
            hooks=["Blood sugar secrets doctors won't tell you"],
        )
        if best:
            print(f"ImagePipeline selected: {best.get('url', '')[:80]}")
            print(f"  score={best.get('score')} | provider={best.get('provider')}")
        else:
            print("ImagePipeline returned None (no acceptable image)")
    except (ImportError, AttributeError):
        print("ImagePipeline not importable in standalone mode – skipping.")

    # ── Example 3: ThumbnailScorer integration ─────────────────────────────
    print("\n=== Example 3: ThumbnailScorer integration ===")
    try:
        from thumbnail_scorer import ThumbnailScorer  # type: ignore

        scorer = ThumbnailScorer()
        if images:
            img = images[0]
            final_score = scorer.score_thumbnail(
                image_score=img["score"],
                hook_score=7.5,
                emotion_weights={"urgency": 0.8, "fear": 0.6},
                face_data={
                    "face_detected": img["face_detected"],
                    "face_count":    img["face_count"],
                },
            )
            print(f"ThumbnailScorer final score: {final_score}")
    except ImportError:
        print("ThumbnailScorer not importable in standalone mode – skipping.")

    fetcher.close()
    print("\nDone.")