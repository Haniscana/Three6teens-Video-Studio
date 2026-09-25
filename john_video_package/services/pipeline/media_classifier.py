"""
media_classifier.py
====================
Phase 1A — single authoritative media-type classifier for the ranking
pipeline.

This module is the ONLY place in the codebase that determines, for a
fetched asset:

    mime         -- best-known MIME string (lowercase, no parameters), or
                     None if unknown
    extension    -- lowercase file extension including the dot (e.g.
                     ".png"), or "" if unknown
    media_type   -- one of MediaType.IMAGE / VIDEO / SVG / PDF / UNKNOWN

No other module may re-implement URL-suffix parsing, MIME parsing, or
media-type inference. Validation and Scoring consume `asset["media_type"]`
only — they never call anything in this module themselves.

Classification precedence
--------------------------
1. Explicit MIME       — a MIME string already attached to the asset
                          (e.g. supplied by a provider API response).
2. Provider metadata    — asset["type"] ("image"/"video"), but ONLY for
                          sources whose API contractually guarantees the
                          served format (see _FORMAT_TRUSTED_SOURCES below).
3. URL extension        — parsed from the asset's URL path.
4. UNKNOWN               — safe default when nothing above resolves.

Design note on Precedence 2 (provider metadata)
------------------------------------------------
The forensic audit (Phase 17) established that Wikimedia's raw fetch code
hardcodes `'type': 'image'` on every File-namespace hit -- this is NOT a
format guarantee from the MediaWiki API, it is an assumption written by
our own fetch code, and it is exactly the assumption that let PDFs be
mis-treated as images. Trusting `asset["type"]` uniformly across all
sources would silently reintroduce that bug for any Wikimedia asset whose
MIME happens to be unavailable and whose URL happens to lack a
recognizable suffix.

Pexels, Pixabay, Unsplash, and OpenI are different: their APIs are
contractually format-scoped (a "photos" search endpoint cannot return a
PDF), so `asset["type"]` from those sources IS a real format guarantee.
This also matters practically: Unsplash URLs frequently have no file
extension in the path at all (format is carried in an `fm=` query
parameter instead, e.g. `...?fm=jpg`), so without a trusted Precedence-2
fallback, currently-working Unsplash images would incorrectly degrade to
UNKNOWN and start being rejected -- a regression Invariant 7 forbids.

Wikimedia is therefore deliberately excluded from the provider-metadata
trust set. For Wikimedia assets, classification relies on Precedence 1
(MIME, now requested directly from the MediaWiki API) and Precedence 3
(URL extension, which Wikimedia upload URLs reliably carry) -- never on
the source's own "type" label.

This module performs no network I/O and never raises for missing or
malformed input; unresolvable input degrades to UNKNOWN.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)


class MediaType:
    IMAGE = "IMAGE"
    VIDEO = "VIDEO"
    SVG = "SVG"
    PDF = "PDF"
    UNKNOWN = "UNKNOWN"


# Sources whose fetch API contractually guarantees the media format it
# returns, so asset.get("type") can be trusted as Precedence-2 "provider
# metadata". Wikimedia is intentionally NOT in this set -- see module
# docstring.
_FORMAT_TRUSTED_SOURCES = frozenset({"pexels", "pixabay", "unsplash", "openi"})

_MIME_TO_MEDIA_TYPE: Dict[str, str] = {
    "image/jpeg": MediaType.IMAGE,
    "image/jpg": MediaType.IMAGE,
    "image/png": MediaType.IMAGE,
    "image/webp": MediaType.IMAGE,
    "image/gif": MediaType.IMAGE,
    "image/bmp": MediaType.IMAGE,
    "image/tiff": MediaType.IMAGE,
    "image/svg+xml": MediaType.SVG,
    "application/pdf": MediaType.PDF,
    "video/mp4": MediaType.VIDEO,
    "video/quicktime": MediaType.VIDEO,
    "video/webm": MediaType.VIDEO,
    "video/x-msvideo": MediaType.VIDEO,
    "video/mpeg": MediaType.VIDEO,
    "video/ogg": MediaType.VIDEO,
}

_EXTENSION_TO_MEDIA_TYPE: Dict[str, str] = {
    ".jpg": MediaType.IMAGE, ".jpeg": MediaType.IMAGE, ".png": MediaType.IMAGE,
    ".webp": MediaType.IMAGE, ".gif": MediaType.IMAGE, ".bmp": MediaType.IMAGE,
    ".tif": MediaType.IMAGE, ".tiff": MediaType.IMAGE,
    ".svg": MediaType.SVG,
    ".pdf": MediaType.PDF,
    ".mp4": MediaType.VIDEO, ".mov": MediaType.VIDEO, ".avi": MediaType.VIDEO,
    ".webm": MediaType.VIDEO, ".mpeg": MediaType.VIDEO, ".mpg": MediaType.VIDEO,
    ".ogv": MediaType.VIDEO,
}

_EXTENSION_TO_MIME: Dict[str, str] = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".webp": "image/webp", ".gif": "image/gif", ".bmp": "image/bmp",
    ".tif": "image/tiff", ".tiff": "image/tiff",
    ".svg": "image/svg+xml",
    ".pdf": "application/pdf",
    ".mp4": "video/mp4", ".mov": "video/quicktime", ".avi": "video/x-msvideo",
    ".webm": "video/webm", ".mpeg": "video/mpeg", ".mpg": "video/mpeg",
    ".ogv": "video/ogg",
}


def _extract_extension(url: Optional[str]) -> str:
    """Return a lowercase extension including the dot, or '' if none/invalid."""
    if not url or not isinstance(url, str):
        return ""
    try:
        path = urlsplit(url).path
    except Exception:
        return ""
    if "." not in path:
        return ""
    ext = path.rsplit(".", 1)[-1].lower()
    if not ext or len(ext) > 5 or not ext.isalpha():
        # Reject empty / overlong / non-alphabetic suffixes (e.g. version
        # numbers or IDs that happen to contain a dot) rather than guessing.
        return ""
    return f".{ext}"


def _mime_to_extension(mime: str) -> str:
    for ext, m in _EXTENSION_TO_MIME.items():
        if m == mime:
            return ext
    return ""


def classify(asset: Dict) -> Dict[str, Optional[str]]:
    """
    Classify a single raw asset dict. Never raises. Never mutates the
    input dict. Returns {"mime": ..., "extension": ..., "media_type": ...}.
    """
    if not isinstance(asset, dict):
        return {"mime": None, "extension": "", "media_type": MediaType.UNKNOWN}

    url = asset.get("url") or asset.get("source_url") or ""
    extension = _extract_extension(url)

    # Precedence 1 — explicit MIME already present on the asset.
    raw_mime = asset.get("mime")
    if raw_mime and isinstance(raw_mime, str):
        mime = raw_mime.split(";")[0].strip().lower()
        media_type = _MIME_TO_MEDIA_TYPE.get(mime, MediaType.UNKNOWN)
        if media_type != MediaType.UNKNOWN:
            return {
                "mime": mime,
                "extension": extension or _mime_to_extension(mime),
                "media_type": media_type,
            }
        # MIME present but unrecognized -- fall through to weaker signals,
        # but keep the observed MIME string for diagnostics.
        observed_mime = mime
    else:
        observed_mime = None

    # Precedence 3 (checked before 2 is *applied*, but only trusted signal
    # here is the URL extension itself — this is independent of source).
    ext_media_type = _EXTENSION_TO_MEDIA_TYPE.get(extension, MediaType.UNKNOWN)
    if ext_media_type != MediaType.UNKNOWN:
        return {
            "mime": observed_mime or _EXTENSION_TO_MIME.get(extension),
            "extension": extension,
            "media_type": ext_media_type,
        }

    # Precedence 2 — provider metadata, only for sources with a real
    # format contract. See module docstring for why Wikimedia is excluded.
    source = (asset.get("source") or "").lower()
    provider_type = (asset.get("type") or "").lower()
    if source in _FORMAT_TRUSTED_SOURCES:
        if provider_type == "video":
            return {"mime": observed_mime, "extension": extension, "media_type": MediaType.VIDEO}
        if provider_type == "image":
            return {"mime": observed_mime, "extension": extension, "media_type": MediaType.IMAGE}

        # Precedence 4 — UNKNOWN. Safe degrade; never guess.
        logger.info(
            "MEDIA_CLASSIFY_UNKNOWN source=%s observed_mime=%r extension=%r url=%r",
            source or asset.get("source"), observed_mime, extension, (url or "")[:120],
        )
        return {"mime": observed_mime, "extension": extension, "media_type": MediaType.UNKNOWN}


def classify_assets(assets: Optional[List[Dict]]) -> None:
    """
    In-place classification of a list of raw asset dicts.

    This is the single call site every fetch path uses (Invariant 2:
    classification happens exactly once, in one authoritative
    implementation). Adds/overwrites `mime`, `extension`, `media_type`
    on each dict. Safe to call on an empty/None list or a list containing
    non-dict entries.
    """
    if not assets:
        return
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        result = classify(asset)
        asset["mime"] = result["mime"]
        asset["extension"] = result["extension"]
        asset["media_type"] = result["media_type"]
