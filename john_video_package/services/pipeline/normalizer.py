"""
normalizer.py
=============
Deterministic data standardization layer for the Medical Educational
Visual Intelligence Engine.

Converts raw asset payloads from Pexels, Pixabay, and Unsplash into a
single, consistent schema before any validation or scoring occurs.

Used by: ValidationLayer, AssetSelector, SceneMatcher (indirectly)
DO NOT:  perform validation, reject assets, or call external APIs here.
"""

import re
import logging
from typing import Any, Dict, List
import hashlib


logger = logging.getLogger(__name__)


class AssetNormalizer:
    """
    Converts raw API responses from Pexels, Pixabay, and Unsplash into
    a unified, embedding-ready asset schema.

    This class is intentionally stateless and deterministic.
    Every public method is a pure transformation — no I/O, no state mutation.
    """

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def normalize(self, asset: dict) -> dict:
        """
        Normalize a single raw asset dict into the standard schema.

        Parameters
        ----------
        asset : dict
            Raw payload from any supported stock-media API.
            Must contain a ``_source`` key injected by the fetcher
            (``"pexels"``, ``"pixabay"``, or ``"unsplash"``).
            Must contain a ``_endpoint`` key (``"image"`` or ``"video"``)
            so the normalizer can resolve source-specific URL fields.

        Returns
        -------
        dict
            Fully populated standard asset dict.  ``valid`` may be
            ``False`` if critical fields are unresolvable, but the dict
            is always returned — never raised or dropped here.
        """
        if not isinstance(asset, dict):
            logger.warning("normalize() received a non-dict value; returning empty invalid asset.")
            return self._empty_invalid_asset()

        source   = self._detect_source(asset)
        endpoint = asset.get("_endpoint", "image")          # "image" | "video"
        # FIX: capture raw 'type' before normalizing so video assets aren't
        # silently reclassified when _endpoint is absent (inline fetchers).
        incoming_type = asset.get("type", "")

        asset_id  = self._extract_id(asset, source)
        duration  = self._extract_duration(asset, source, endpoint, incoming_type)
        type_field = self._detect_type(endpoint, duration, incoming_type)  # renamed from media_type

        raw_tags    = self._extract_raw_tags(asset, source)
        tags        = self._normalize_tags(raw_tags)

        raw_title   = self._extract_raw_title(asset, source)
        title       = self._clean_title(raw_title, tags)

        description = self._extract_description(asset, source, title, tags)

        # ── Phase 1A / Invariant 5: media metadata ──────────────────────────
        # These fields were set exactly once, upstream, by media_classifier.py
        # (via asset_selector.py's fetch aggregators). Normalizer only copies
        # them through unchanged -- it must never alter or re-derive them.
        # Deliberately a *distinct* field from `type_field` above: `type`
        # remains the pipeline's existing image/video routing signal, and
        # `media_type` is the new IMAGE/VIDEO/SVG/PDF/UNKNOWN classification.
        mime = asset.get("mime")
        extension = asset.get("extension", "")
        media_type = asset.get("media_type", "UNKNOWN")

        url, thumb_url = self._extract_urls(asset, source, type_field)

        # FIX (dimension-sentinel collapse): a fetcher may set width/height
        # explicitly to None to mean "genuinely unknown -- skip dimension
        # validation" (e.g. asset_selector.py's Pixabay video
        # invalid_dimensions fix, which reads dimensions from the chosen
        # video-quality variant and falls back to None when absent). The
        # previous `or 0` treated that explicit None the same as a
        # missing/zero value and silently coerced it to 0. VIE's
        # _check_dimensions() treats None as "unknown, not invalid" but
        # treats 0 as INVALID (dim <= 0) -- so this coercion was silently
        # re-triggering invalid_dimensions rejections the upstream fix was
        # meant to prevent. Preserve an explicit None; only fall through to
        # imageWidth/0 when the key is genuinely absent (not just falsy).
        width = (
            None if "width" in asset and asset["width"] is None
            else self._safe_int(asset.get("width") or asset.get("imageWidth") or 0)
        )
        height = (
            None if "height" in asset and asset["height"] is None
            else self._safe_int(asset.get("height") or asset.get("imageHeight") or 0)
        )

        asset_text     = self._build_asset_text(title, tags, description)
        embedding_text = self._build_embedding_text(title, description, tags)

        valid = self._compute_validity(url, title, tags, description)

        normalized = {
            "asset_id": asset_id,
            "source": source,
            "type": type_field,  # renamed from media_type
            "title": title,
            "tags": tags,
            "description": description,
            "width": width,
            "height": height,
            "duration": duration,
            "url": url,
            "thumb_url": thumb_url,
            "asset_text": asset_text,
            "embedding_text": embedding_text,
            "valid": valid,
            "license": asset.get("license"),
            "attribution": asset.get("attribution"),
            "source_url": asset.get("source_url", url),
            # ── Phase 1A / Invariant 5: media metadata fields ──
            "mime": mime,
            "extension": extension,
            "media_type": media_type,
        }

        logger.debug(
            "Normalized asset id=%s source=%s type=%s media_type=%s valid=%s",
            asset_id, source, type_field, media_type, valid,
        )
        return normalized

    # ------------------------------------------------------------------
    # Source detection
    # ------------------------------------------------------------------

    def _detect_source(self, asset: Dict) -> str:
        url = str(asset.get("url", "")).lower()
        src = str(asset.get("source", "")).lower()

        # 🔥 TRUST EXPLICIT SOURCE FIRST
        if src:
            return src

        # 🔥 FALLBACK DETECTION
        if "pexels" in url:
            return "pexels"
        if "pixabay" in url:
            return "pixabay"
        if "unsplash" in url:
            return "unsplash"
        if "wikimedia" in url or "commons" in url:
            return "wikimedia"
        if "nih.gov" in url or "openi" in url:
            return "openi"

        return "unknown"

    # ------------------------------------------------------------------
    # ID extraction
    # ------------------------------------------------------------------

    def _extract_id(self, asset: dict, source: str) -> str:
        """Return a stringified unique identifier for the asset.

        No provider fetcher currently populates `id`/`photo_id` on the raw
        dict (only `filename`/`url`) — falls back to a deterministic
        fingerprint of the URL so `asset_id` is never empty, mirroring the
        existing fallback in candidate_collector.py's normalize_raw_asset.
        """
        raw_id = asset.get("id") or asset.get("photo_id") or ""
        if raw_id:
            return str(raw_id)

        url = asset.get("url", "")
        if url:
            return "fp_" + hashlib.md5(
                url.split("?")[0].encode()
            ).hexdigest()[:16]

        return ""
    # ------------------------------------------------------------------
    # Type detection
    # ------------------------------------------------------------------

    def _detect_type(self, endpoint: str, duration: float, incoming_type: str = "") -> str:
        """Resolve to 'video' or 'image'.
        FIX: also checks the raw 'type' field so assets fetched with
        type='video' are never silently downgraded to images.
        """
        if endpoint == "video" or duration > 0.0 or incoming_type == "video":
            return "video"
        return "image"

    # ------------------------------------------------------------------
    # Title extraction & cleaning
    # ------------------------------------------------------------------

    def _extract_raw_title(self, asset: dict, source: str) -> str:
        """Pull the best available title string for each source."""
        if source == "pexels":
            # Pexels images expose "alt"; videos rarely have a title field
            return (
                asset.get("alt")
                or asset.get("title")
                or ""
            )
        if source == "pixabay":
            # Pixabay does not provide a title; tags are the primary signal
            return asset.get("title") or ""
        if source == "unsplash":
            # description or alt_description are the closest to a title
            return (
                asset.get("description")
                or asset.get("alt_description")
                or ""
            )
        return asset.get("title") or ""

    _PUNCT_RE = re.compile(r"[^\w\s]")
    _SPACE_RE = re.compile(r"\s{2,}")

    def _clean_title(self, raw: str, tags: List[str]) -> str:
        """
        Lowercase, strip punctuation noise, collapse whitespace.
        Falls back through: raw title → tags joined → empty string.
        """
        if raw and raw.strip():
            cleaned = raw.lower()
            cleaned = self._PUNCT_RE.sub(" ", cleaned)
            cleaned = self._SPACE_RE.sub(" ", cleaned).strip()
            return cleaned

        if tags:
            return " ".join(tags[:5])

        return ""

    # ------------------------------------------------------------------
    # Tag normalization
    # ------------------------------------------------------------------

    def _extract_raw_tags(self, asset: dict, source: str) -> Any:
        """Return whatever the API provides as tags (string, list, or None)."""
        if source == "pexels":
            # Pexels does not expose tags in its REST response;
            # some wrappers attach them under 'tags'.
            return asset.get("tags") or []
        if source == "pixabay":
            # Pixabay delivers tags as a comma-separated string
            return asset.get("tags") or ""
        if source == "unsplash":
            # Unsplash tags is a list of {"title": "..."} objects or plain strings
            raw = asset.get("tags") or []
            if isinstance(raw, list):
                return [
                    t["title"] if isinstance(t, dict) else str(t)
                    for t in raw
                ]
            return raw
        if source in ("wikimedia", "openi"):
            # asset_selector.py populates 'tags' as a comma-separated string
            # (page title + cleaned Wikimedia Categories, when available).
            # Consume it as-is; _normalize_tags() already splits on ",".
            return asset.get("tags") or ""
        return asset.get("tags") or []

    def _normalize_tags(self, raw: Any) -> List[str]:
        """
        Coerce any tag representation into a clean, deduplicated list[str].

        Handles:
          - comma-separated string  → split on ","
          - space-separated string  → split on " "
          - list of strings         → direct
          - list of dicts           → already extracted upstream
          - None / empty            → []
        """
        if not raw:
            return []

        # Flatten to a raw list of strings
        if isinstance(raw, str):
            # Try comma-split first; fall back to space-split
            if "," in raw:
                parts = raw.split(",")
            else:
                parts = raw.split()
        elif isinstance(raw, list):
            parts = [str(t) for t in raw]
        else:
            parts = [str(raw)]

        cleaned: List[str] = []
        seen: set = set()
        for part in parts:
            tag = part.strip().lower()
            if tag and tag not in seen:
                seen.add(tag)
                cleaned.append(tag)

        return cleaned

    # ------------------------------------------------------------------
    # Description normalization
    # ------------------------------------------------------------------

    def _extract_description(
        self,
        asset: dict,
        source: str,
        title: str,
        tags: List[str],
    ) -> str:
        """
        Return a description string.
        Fallback chain: raw description → title → joined tags → "".
        """
        raw = ""

        if source == "pexels":
            raw = asset.get("description") or asset.get("alt") or ""
        elif source == "pixabay":
            raw = asset.get("description") or ""
        elif source == "unsplash":
            raw = (
                asset.get("description")
                or asset.get("alt_description")
                or ""
            )
        elif source in ("wikimedia", "openi"):
            # asset_selector.py populates 'description' from Wikimedia's
            # extmetadata ImageDescription (HTML-cleaned) when available.
            # Falls through to the existing title/tags fallback chain below
            # if Wikimedia metadata was absent for this asset.
            raw = asset.get("description") or ""

        if raw and raw.strip():
            return raw.strip()
        if title:
            return title
        if tags:
            return " ".join(tags)
        return ""

    # ------------------------------------------------------------------
    # Text signal generation
    # ------------------------------------------------------------------

    @staticmethod
    def _build_asset_text(title: str, tags: List[str], description: str) -> str:
        """
        Concatenated lowercase text used for downstream medical validation.
        Format: ``<title> <tags…> <description>``
        """
        parts = [title, " ".join(tags), description]
        return " ".join(p for p in parts if p).lower()

    @staticmethod
    def _build_embedding_text(title: str, description: str, tags: List[str]) -> str:
        """
        Pipe-delimited text optimised for semantic embedding models.
        Format: ``<title> | <description> | <tags…>``
        """
        return f"{title} | {description} | {' '.join(tags)}"

    # ------------------------------------------------------------------
    # URL resolution
    # ------------------------------------------------------------------

    def _extract_urls(
        self, asset: dict, source: str, media_type: str
    ) -> tuple:
        """
        Return (url, thumb_url) tuples resolved per source/type rules.
        Falls back to empty strings — never raises.
        """
        url = ""
        thumb_url = ""

        try:
            if source == "pexels":
                url, thumb_url = self._pexels_urls(asset, media_type)
            elif source == "pixabay":
                url, thumb_url = self._pixabay_urls(asset, media_type)
            elif source == "unsplash":
                url, thumb_url = self._unsplash_urls(asset)
            elif source in ("wikimedia", "openi"):
                url = asset.get("url", "") or asset.get("source_url", "")
                thumb_url = asset.get("thumb_url", "") or url
        except Exception as exc:
            logger.warning("URL extraction failed for source=%s: %s", source, exc)

        return url, thumb_url

    def _pexels_urls(self, asset: dict, media_type: str) -> tuple:
        if media_type == "video":
            video_files = asset.get("video_files") or []
            if video_files and isinstance(video_files, list):
                # Prefer HD quality; fall back to first available
                hd = next(
                    (v.get("link", "") for v in video_files if v.get("quality") == "hd"),
                    None,
                )
                url = hd or video_files[0].get("link", "")
            else:
                url = asset.get("url", "")
            thumb_url = (asset.get("image") or "")   # Pexels video thumbnail
        else:
            src = asset.get("src") or {}
            url = src.get("large") or src.get("original") or asset.get("url", "")
            thumb_url = src.get("small") or src.get("tiny") or ""
        return url, thumb_url

    @staticmethod
    def _sanitize_url(url: str) -> str:
        """Collapse repeated slashes after the scheme — guards against vvideo/ and video// artefacts."""
        if not url:
            return url
        # Protect scheme (https://) then collapse duplicate slashes in the path
        scheme_end = url.find("://")
        if scheme_end == -1:
            return re.sub(r"/{2,}", "/", url)
        scheme = url[: scheme_end + 3]  # e.g. "https://"
        rest = re.sub(r"/{2,}", "/", url[scheme_end + 3:])
        return scheme + rest

    def _pixabay_urls(self, asset: dict, media_type: str) -> tuple:
        if media_type == "video":
            videos = asset.get("videos") or {}
            large = videos.get("large") or {}
            medium = videos.get("medium") or {}
            url = large.get("url") or medium.get("url") or asset.get("pageURL", "") or asset.get("url", "")
            thumb_url = asset.get("userImageURL") or asset.get("previewURL") or ""
        else:
            url = asset.get("largeImageURL") or asset.get("webformatURL") or asset.get("url", "")
            thumb_url = asset.get("previewURL") or asset.get("webformatURL") or ""
        return self._sanitize_url(url), self._sanitize_url(thumb_url)

    def _unsplash_urls(self, asset: dict) -> tuple:
        urls = asset.get("urls") or {}
        url       = urls.get("regular") or urls.get("raw") or ""
        thumb_url = urls.get("small") or urls.get("thumb") or ""
        return url, thumb_url

    # ------------------------------------------------------------------
    # Duration extraction
    # ------------------------------------------------------------------

    def _extract_duration(self, asset: dict, source: str, endpoint: str, incoming_type: str = "") -> float:
        """
        Extract video duration in seconds.
        Returns 0.0 for images or when the field is absent/invalid.
        FIX: also respects the raw 'type' field so a video asset whose
        '_endpoint' was not set (common for inline fetchers) still gets
        its duration extracted correctly instead of being forced to 0.0.
        """
        if endpoint != "video" and incoming_type != "video":
            return 0.0

        raw = None
        if source == "pexels":
            raw = asset.get("duration")
        elif source == "pixabay":
            raw = asset.get("duration")
        elif source == "unsplash":
            # Unsplash is photo-only; no duration field
            raw = None

        try:
            val = float(raw) if raw is not None else 0.0
            return max(0.0, val)
        except (TypeError, ValueError):
            return 0.0

    # ------------------------------------------------------------------
    # Validity flag
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_validity(
        url: str,
        title: str,
        tags: List[str],
        description: str,
    ) -> bool:
        """
        Mark invalid ONLY when the asset has no usable URL
        or is completely devoid of metadata.

        ValidationLayer owns detailed rejection logic — this flag is a
        coarse guard against empty shell objects.
        """
        if not url:
            return False
        if not title and not tags and not description:
            return False
        return True

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _safe_int(value: Any, default: int = 0) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _empty_invalid_asset() -> dict:
        """Return a fully-keyed but invalid schema for non-dict inputs."""
        return {
            "asset_id":       "",
            "source":         "",
            "type":           "image",
            "title":          "",
            "tags":           [],
            "description":    "",
            "width":          0,
            "height":         0,
            "duration":       0.0,
            "url":            "",
            "thumb_url":      "",
            "asset_text":     "",
            "embedding_text": "",
            "valid":          False,
            "mime":           None,
            "extension":      "",
            "media_type":     "UNKNOWN",
        }