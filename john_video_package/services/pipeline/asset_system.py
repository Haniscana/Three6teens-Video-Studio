"""
asset_system.py
===============
Production-grade async asset management system.
Handles fetching, filtering, scoring, and selection of video/image assets
from Pexels, Pixabay, and Unsplash for multi-niche content pipelines.

Required env vars:
    PEXELS_API_KEY
    PIXABAY_API_KEY
    UNSPLASH_ACCESS_KEY
    ASSET_DOWNLOAD_DIR   (default: ./assets)
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import time
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

import aiofiles
import aiohttp

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger("asset_system")


# ---------------------------------------------------------------------------
# Constants & Configuration
# ---------------------------------------------------------------------------
DOWNLOAD_DIR = Path(os.getenv("ASSET_DOWNLOAD_DIR", "./assets"))
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

PEXELS_API_KEY    = os.getenv("PEXELS_API_KEY", "")
PIXABAY_API_KEY   = os.getenv("PIXABAY_API_KEY", "")
UNSPLASH_KEY      = os.getenv("UNSPLASH_ACCESS_KEY", "")

REQUEST_TIMEOUT   = aiohttp.ClientTimeout(total=30)
MAX_DOWNLOAD_SIZE = 200 * 1024 * 1024   # 200 MB
MIN_IMAGE_EDGE    = 720                  # pixels
MIN_VIDEO_DURATION = 1.0                 # seconds
MAX_FETCH_PER_SOURCE = 10               # assets per API call


BANNED_KEYWORDS: set[str] = {
    "covid", "coronavirus", "pandemic", "lockdown",
    "party", "celebration", "fireworks", "confetti",
    "birthday cake", "new year", "drunk", "alcohol",
    "nude", "explicit", "adult", "nsfw",
    "war", "violence", "gun", "weapon", "blood",
    "funeral", "coffin", "cemetery",
    "watermark", "shutterstock", "getty",
}

SCENE_TYPE_MODIFIERS: dict[str, list[str]] = {
    "hook":        ["emotional", "dramatic", "close-up", "expressive person"],
    "explanation": ["educational", "diagram", "clean", "professional", "illustrated"],
    "warning":     ["serious", "concerned", "alert", "cautionary", "dark tones"],
    "story":       ["human", "candid", "lifestyle", "authentic person", "real life"],
    "cta":         ["positive", "bright", "action", "motivated", "success"],
}

# Niche → thematic seed words that reinforce topic lock
NICHE_SEEDS: dict[str, list[str]] = {
    "health":      ["wellness", "medical", "doctor", "patient", "clinic"],
    "fitness":     ["gym", "workout", "exercise", "athlete", "training"],
    "finance":     ["money", "investment", "bank", "economy", "chart"],
    "technology":  ["computer", "code", "software", "digital", "innovation"],
    "education":   ["student", "learning", "school", "teacher", "book"],
    "travel":      ["destination", "landscape", "adventure", "tourist", "journey"],
    "food":        ["cooking", "meal", "restaurant", "chef", "ingredients"],
    "business":    ["office", "meeting", "entrepreneur", "corporate", "team"],
    "environment": ["nature", "eco", "sustainability", "green", "climate"],
    "mental_health": ["mindfulness", "therapy", "stress", "calm", "wellbeing"],
}


# ---------------------------------------------------------------------------
# Shared Data Structures
# ---------------------------------------------------------------------------
class MediaType(str, Enum):
    VIDEO = "video"
    IMAGE = "image"


@dataclass
class RawAsset:
    """Intermediate container between API response and final selection."""
    url:          str
    thumb_url:    str
    media_type:   MediaType
    width:        int
    height:       int
    duration:     float            # 0.0 for images
    source:       str              # pexels | pixabay | unsplash
    asset_id:     str              # provider-level unique id
    tags:         list[str]        = field(default_factory=list)
    photographer: str              = ""
    description:  str              = ""
    local_path:   str              = ""
    download_ok:  bool             = False


@dataclass
class ScoredAsset:
    raw:       RawAsset
    score:     dict[str, Any]      # {"total": float, "breakdown": dict}


# Canonical return type — NEVER deviate from this shape
@dataclass
class BestAsset:
    url:        str
    local_path: str
    media_type: str   # "video" | "image"
    duration:   float

    def to_dict(self) -> dict:
        return {
            "url":        self.url,
            "local_path": self.local_path,
            "media_type": self.media_type,
            "duration":   self.duration,
        }


# ---------------------------------------------------------------------------
# 1. QueryBuilder
# ---------------------------------------------------------------------------
class QueryBuilder:
    """
    Generates 3 query levels (build → refine → simplify) for any niche.
    Enforces topic lock and adapts to scene_type.
    """

    # Stop-words stripped before keyword extraction
    _STOP_WORDS: frozenset[str] = frozenset({
        "a", "an", "the", "is", "are", "was", "were", "be", "been",
        "have", "has", "do", "does", "will", "would", "can", "could",
        "should", "may", "might", "shall", "this", "that", "these",
        "those", "and", "or", "but", "if", "of", "in", "on", "at",
        "to", "for", "with", "by", "from", "up", "about", "into",
        "through", "during", "before", "after", "above", "below",
        "between", "each", "more", "most", "other", "some", "such",
        "no", "not", "only", "same", "so", "than", "too", "very",
        "just", "because", "as", "until", "while", "how", "what",
        "when", "where", "who", "which", "you", "your", "we", "our",
    })

    def _extract_keywords(self, text: str, max_kw: int = 5) -> list[str]:
        """
        Naive but reliable keyword extraction:
        tokenise → remove stop-words → rank by length (proxy for specificity).
        """
        text = unicodedata.normalize("NFKD", text.lower())
        tokens = re.findall(r"[a-z]{3,}", text)
        keywords = [t for t in tokens if t not in self._STOP_WORDS]
        # Deduplicate while preserving order
        seen: set[str] = set()
        unique: list[str] = []
        for kw in keywords:
            if kw not in seen:
                seen.add(kw)
                unique.append(kw)
        # Longer words tend to be more specific
        unique.sort(key=len, reverse=True)
        return unique[:max_kw]

    def _scene_modifiers(self, scene_type: str) -> list[str]:
        return SCENE_TYPE_MODIFIERS.get(scene_type.lower(), [])

    def _niche_seeds(self, topic: str) -> list[str]:
        topic_lower = topic.lower()
        for niche_key, seeds in NICHE_SEEDS.items():
            if niche_key in topic_lower or topic_lower in niche_key:
                return seeds[:2]
        # Fallback: use topic words directly
        return topic_lower.split()[:2]

    # ---- Public API --------------------------------------------------------

    def build(self, scene: str, topic: str, index: int = 0) -> str:
        """
        Level 1 — richest query: scene keywords + topic lock + scene_type modifiers.
        index allows rotating between slightly different variants.
        """
        kw   = self._extract_keywords(scene, max_kw=4)
        mods = self._scene_modifiers(scene)
        seeds = self._niche_seeds(topic)

        # Combine uniquely, topic always first (topic lock)
        parts = [topic] + seeds + kw + mods
        parts = list(dict.fromkeys(p for p in parts if p))  # dedup, order-stable
        # Rotate starting position for variety
        if index > 0:
            offset = index % max(len(parts), 1)
            parts = parts[offset:] + parts[:offset]
        return " ".join(parts[:7])

    def refine(self, scene: str, topic: str, index: int = 0) -> str:
        """
        Level 2 — balanced query: fewer scene keywords, still topic-locked.
        """
        kw    = self._extract_keywords(scene, max_kw=2)
        mods  = self._scene_modifiers(scene)[:1]
        seeds = self._niche_seeds(topic)[:1]

        parts = [topic] + seeds + kw + mods
        parts = list(dict.fromkeys(p for p in parts if p))
        if index > 0:
            offset = index % max(len(parts), 1)
            parts = parts[offset:] + parts[:offset]
        return " ".join(parts[:5])

    def simplify(self, scene: str, topic: str, index: int = 0) -> str:
        """
        Level 3 — broadest fallback: topic + one niche seed, no scene noise.
        """
        seeds = self._niche_seeds(topic)[:1]
        parts = [topic] + seeds
        parts = list(dict.fromkeys(p for p in parts if p))
        return " ".join(parts[:3])

    def provider_intent(self, scene: str, topic: str) -> str:
        """
        Req 1 — Provider specialization hint.
        Returns one of: 'cinematic', 'generic', 'medical', 'object'
        Used by callers to route fetches to the optimal provider.
          Pexels      → cinematic / emotional / lifestyle
          Pixabay     → generic b-roll / fallback
          Wikimedia   → medical, educational diagrams, scientific visuals
          Open Images → object-level specificity (devices, anatomy, tools)
        """
        text = (scene + " " + topic).lower()
        _MEDICAL_EDU = {
            "anatomy", "diagram", "medical", "clinical", "pathology", "histology",
            "symptom", "disease", "educational", "scientific", "laboratory",
            "illustration", "schematic", "microscopy", "mri", "ct", "xray",
        }
        _OBJECT_SPECIFIC = {
            "device", "tool", "instrument", "equipment", "anatomy", "object",
            "glucometer", "stethoscope", "syringe", "scalpel", "implant",
        }
        _CINEMATIC = {
            "cinematic", "emotional", "lifestyle", "narrative", "story", "hook",
            "dramatic", "candid", "real life", "authentic", "expressive",
        }
        if any(t in text for t in _OBJECT_SPECIFIC):
            return "object"
        if any(t in text for t in _MEDICAL_EDU):
            return "medical"
        if any(t in text for t in _CINEMATIC):
            return "cinematic"
        return "generic"


# ---------------------------------------------------------------------------
# 2. AssetFetcher
# ---------------------------------------------------------------------------
class AssetFetcher:
    """
    Async fetcher for Pexels, Pixabay, and Unsplash.
    Downloads assets locally and returns structured RawAsset metadata.
    """

    def __init__(self, session: aiohttp.ClientSession):
        self._session = session

    # ---- Helpers -----------------------------------------------------------

    def _url_to_filename(self, url: str, ext: str = "") -> str:
        digest = hashlib.sha1(url.encode()).hexdigest()[:12]
        if not ext:
            path = urlparse(url).path
            ext  = Path(path).suffix or ".bin"
        return f"{digest}{ext}"

    async def _download(self, url: str, dest: Path) -> bool:
        """Stream-download asset to *dest*, return True on success."""
        if dest.exists() and dest.stat().st_size > 0:
            logger.debug("Cache hit: %s", dest)
            return True
        try:
            async with self._session.get(url, timeout=REQUEST_TIMEOUT) as resp:
                if resp.status != 200:
                    logger.warning("Download HTTP %s for %s", resp.status, url)
                    return False
                size = 0
                async with aiofiles.open(dest, "wb") as fh:
                    async for chunk in resp.content.iter_chunked(65536):
                        size += len(chunk)
                        if size > MAX_DOWNLOAD_SIZE:
                            logger.warning("Asset too large, aborting: %s", url)
                            dest.unlink(missing_ok=True)
                            return False
                        await fh.write(chunk)
            return True
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            logger.error("Download failed %s — %s", url, exc)
            dest.unlink(missing_ok=True)
            return False

    # ---- Pexels ------------------------------------------------------------

    async def _fetch_pexels_videos(self, query: str) -> list[RawAsset]:
        if not PEXELS_API_KEY:
            logger.warning("PEXELS_API_KEY not set — skipping Pexels video")
            return []
        url = "https://api.pexels.com/videos/search"
        params = {"query": query, "per_page": MAX_FETCH_PER_SOURCE, "orientation": "landscape"}
        headers = {"Authorization": PEXELS_API_KEY}
        assets: list[RawAsset] = []
        try:
            async with self._session.get(url, params=params, headers=headers,
                                         timeout=REQUEST_TIMEOUT) as resp:
                if resp.status != 200:
                    logger.warning("Pexels video API error %s", resp.status)
                    return []
                data = await resp.json()
        except Exception as exc:
            logger.error("Pexels video fetch failed: %s", exc)
            return []

        for v in data.get("videos", []):
            try:
                # Pick best quality file ≤ MAX_DOWNLOAD_SIZE hint
                files = sorted(v.get("video_files", []),
                               key=lambda f: f.get("width", 0), reverse=True)
                if not files:
                    continue
                best = files[0]
                dl_url   = best.get("link", "")
                width    = best.get("width", 0)
                height   = best.get("height", 0)
                duration = float(v.get("duration", 0))
                asset_id = str(v.get("id", ""))
                thumb    = v.get("image", "")
                tags     = [t.get("title", "") for t in v.get("tags", [])]
                if not dl_url:
                    continue
                ext      = ".mp4"
                fname    = self._url_to_filename(dl_url, ext)
                local_p  = DOWNLOAD_DIR / fname
                ok       = await self._download(dl_url, local_p)
                assets.append(RawAsset(
                    url=dl_url, thumb_url=thumb, media_type=MediaType.VIDEO,
                    width=width, height=height, duration=duration,
                    source="pexels", asset_id=asset_id,
                    tags=tags, photographer=v.get("user", {}).get("name", ""),
                    description=query, local_path=str(local_p) if ok else "",
                    download_ok=ok,
                ))
            except Exception as exc:
                logger.warning("Pexels video parse error: %s", exc)
        return assets

    async def _fetch_pexels_images(self, query: str) -> list[RawAsset]:
        if not PEXELS_API_KEY:
            logger.warning("PEXELS_API_KEY not set — skipping Pexels image")
            return []
        url = "https://api.pexels.com/v1/search"
        params = {"query": query, "per_page": MAX_FETCH_PER_SOURCE,
                  "orientation": "landscape", "size": "large"}
        headers = {"Authorization": PEXELS_API_KEY}
        assets: list[RawAsset] = []
        try:
            async with self._session.get(url, params=params, headers=headers,
                                         timeout=REQUEST_TIMEOUT) as resp:
                if resp.status != 200:
                    logger.warning("Pexels image API error %s", resp.status)
                    return []
                data = await resp.json()
        except Exception as exc:
            logger.error("Pexels image fetch failed: %s", exc)
            return []

        for p in data.get("photos", []):
            try:
                src      = p.get("src", {})
                dl_url   = src.get("original", src.get("large2x", ""))
                if not dl_url:
                    continue
                width    = p.get("width", 0)
                height   = p.get("height", 0)
                asset_id = str(p.get("id", ""))
                fname    = self._url_to_filename(dl_url, ".jpg")
                local_p  = DOWNLOAD_DIR / fname
                ok       = await self._download(dl_url, local_p)
                assets.append(RawAsset(
                    url=dl_url, thumb_url=src.get("tiny", ""),
                    media_type=MediaType.IMAGE,
                    width=width, height=height, duration=0.0,
                    source="pexels", asset_id=asset_id, tags=[],
                    photographer=p.get("photographer", ""),
                    description=p.get("alt", query),
                    local_path=str(local_p) if ok else "",
                    download_ok=ok,
                ))
            except Exception as exc:
                logger.warning("Pexels image parse error: %s", exc)
        return assets

    # ---- Pixabay -----------------------------------------------------------

    async def _fetch_pixabay_videos(self, query: str) -> list[RawAsset]:
        if not PIXABAY_API_KEY:
            logger.warning("PIXABAY_API_KEY not set — skipping Pixabay video")
            return []
        url = "https://pixabay.com/api/videos/"
        params = {"key": PIXABAY_API_KEY, "q": query,
                  "per_page": MAX_FETCH_PER_SOURCE, "video_type": "film"}
        assets: list[RawAsset] = []
        try:
            async with self._session.get(url, params=params,
                                         timeout=REQUEST_TIMEOUT) as resp:
                if resp.status != 200:
                    logger.warning("Pixabay video API error %s", resp.status)
                    return []
                data = await resp.json()
        except Exception as exc:
            logger.error("Pixabay video fetch failed: %s", exc)
            return []

        for v in data.get("hits", []):
            try:
                videos   = v.get("videos", {})
                # Prefer large > medium > small
                best     = (videos.get("large") or videos.get("medium")
                            or videos.get("small") or {})
                dl_url   = best.get("url", "")
                if not dl_url:
                    continue
                width    = best.get("width", 0)
                height   = best.get("height", 0)
                duration = float(v.get("duration", 0))
                asset_id = str(v.get("id", ""))
                tags     = [t.strip() for t in v.get("tags", "").split(",")]
                fname    = self._url_to_filename(dl_url, ".mp4")
                local_p  = DOWNLOAD_DIR / fname
                ok       = await self._download(dl_url, local_p)
                assets.append(RawAsset(
                    url=dl_url, thumb_url=v.get("picture_id", ""),
                    media_type=MediaType.VIDEO,
                    width=width, height=height, duration=duration,
                    source="pixabay", asset_id=asset_id, tags=tags,
                    photographer=v.get("user", ""),
                    description=query,
                    local_path=str(local_p) if ok else "",
                    download_ok=ok,
                ))
            except Exception as exc:
                logger.warning("Pixabay video parse error: %s", exc)
        return assets

    async def _fetch_pixabay_images(self, query: str) -> list[RawAsset]:
        if not PIXABAY_API_KEY:
            logger.warning("PIXABAY_API_KEY not set — skipping Pixabay image")
            return []
        url = "https://pixabay.com/api/"
        params = {"key": PIXABAY_API_KEY, "q": query,
                  "per_page": MAX_FETCH_PER_SOURCE,
                  "image_type": "photo", "orientation": "horizontal",
                  "min_width": MIN_IMAGE_EDGE, "min_height": MIN_IMAGE_EDGE,
                  "safesearch": "true"}
        assets: list[RawAsset] = []
        try:
            async with self._session.get(url, params=params,
                                         timeout=REQUEST_TIMEOUT) as resp:
                if resp.status != 200:
                    logger.warning("Pixabay image API error %s", resp.status)
                    return []
                data = await resp.json()
        except Exception as exc:
            logger.error("Pixabay image fetch failed: %s", exc)
            return []

        for img in data.get("hits", []):
            try:
                dl_url   = img.get("largeImageURL", img.get("webformatURL", ""))
                if not dl_url:
                    continue
                width    = img.get("imageWidth", img.get("webformatWidth", 0))
                height   = img.get("imageHeight", img.get("webformatHeight", 0))
                asset_id = str(img.get("id", ""))
                tags     = [t.strip() for t in img.get("tags", "").split(",")]
                fname    = self._url_to_filename(dl_url, ".jpg")
                local_p  = DOWNLOAD_DIR / fname
                ok       = await self._download(dl_url, local_p)
                assets.append(RawAsset(
                    url=dl_url, thumb_url=img.get("previewURL", ""),
                    media_type=MediaType.IMAGE,
                    width=width, height=height, duration=0.0,
                    source="pixabay", asset_id=asset_id, tags=tags,
                    photographer=img.get("user", ""),
                    description=query,
                    local_path=str(local_p) if ok else "",
                    download_ok=ok,
                ))
            except Exception as exc:
                logger.warning("Pixabay image parse error: %s", exc)
        return assets

    # ---- Unsplash ----------------------------------------------------------

    async def _fetch_unsplash_images(self, query: str) -> list[RawAsset]:
        if not UNSPLASH_KEY:
            logger.warning("UNSPLASH_ACCESS_KEY not set — skipping Unsplash")
            return []
        url = "https://api.unsplash.com/search/photos"
        params = {"query": query, "per_page": MAX_FETCH_PER_SOURCE,
                  "orientation": "landscape"}
        headers = {"Authorization": f"Client-ID {UNSPLASH_KEY}"}
        assets: list[RawAsset] = []
        try:
            async with self._session.get(url, params=params, headers=headers,
                                         timeout=REQUEST_TIMEOUT) as resp:
                if resp.status != 200:
                    logger.warning("Unsplash API error %s", resp.status)
                    return []
                data = await resp.json()
        except Exception as exc:
            logger.error("Unsplash fetch failed: %s", exc)
            return []

        for img in data.get("results", []):
            try:
                urls     = img.get("urls", {})
                dl_url   = urls.get("full", urls.get("regular", ""))
                if not dl_url:
                    continue
                width    = img.get("width", 0)
                height   = img.get("height", 0)
                asset_id = img.get("id", "")
                tags     = [t.get("title", "") for t in img.get("tags", [])]
                desc     = (img.get("description") or
                            img.get("alt_description") or query)
                fname    = self._url_to_filename(dl_url, ".jpg")
                local_p  = DOWNLOAD_DIR / fname
                ok       = await self._download(dl_url, local_p)
                assets.append(RawAsset(
                    url=dl_url, thumb_url=urls.get("thumb", ""),
                    media_type=MediaType.IMAGE,
                    width=width, height=height, duration=0.0,
                    source="unsplash", asset_id=asset_id, tags=tags,
                    photographer=img.get("user", {}).get("name", ""),
                    description=desc,
                    local_path=str(local_p) if ok else "",
                    download_ok=ok,
                ))
            except Exception as exc:
                logger.warning("Unsplash image parse error: %s", exc)
        return assets

    # ---- Public API --------------------------------------------------------

    async def fetch_all(self, query: str,
                        media_type: MediaType = MediaType.VIDEO) -> list[RawAsset]:
        """
        Concurrently fetch from all 3 sources for the given media_type.
        Returns a flat list; failures are swallowed with logging.
        """
        if media_type == MediaType.VIDEO:
            tasks = [
                self._fetch_pexels_videos(query),
                self._fetch_pixabay_videos(query),
                # Unsplash does not offer video; skip silently
            ]
        else:
            tasks = [
                self._fetch_pexels_images(query),
                self._fetch_pixabay_images(query),
                self._fetch_unsplash_images(query),
            ]

        results = await asyncio.gather(*tasks, return_exceptions=True)
        combined: list[RawAsset] = []
        for r in results:
            if isinstance(r, Exception):
                logger.error("Source fetch raised: %s", r)
            elif isinstance(r, list):
                combined.extend(r)
        logger.info("fetch_all('%s', %s) → %d raw candidates",
                    query, media_type.value, len(combined))
        return combined


# ---------------------------------------------------------------------------
# 3. AssetFilter  (HARD FILTER — no scoring, binary accept/reject)
# ---------------------------------------------------------------------------
class AssetFilter:
    """
    Rejects assets that are fundamentally unsuitable BEFORE scoring.
    Every rejection is logged with a reason.
    """

    def __init__(self, topic: str):
        self._topic_tokens: set[str] = {
            t.lower() for t in re.findall(r"[a-z]+", topic.lower())
        }

    # ---- Individual checks -------------------------------------------------

    def _check_download(self, asset: RawAsset) -> Optional[str]:
        if not asset.download_ok or not asset.local_path:
            return "download_failed"
        if not Path(asset.local_path).exists():
            return "local_file_missing"
        return None

    def _check_resolution(self, asset: RawAsset) -> Optional[str]:
        if asset.media_type == MediaType.IMAGE:
            if asset.width < MIN_IMAGE_EDGE or asset.height < MIN_IMAGE_EDGE:
                return f"low_resolution({asset.width}x{asset.height})"
        elif asset.media_type == MediaType.VIDEO:
            if asset.height < 480:
                return f"low_resolution(height={asset.height})"
        return None

    def _check_duration(self, asset: RawAsset) -> Optional[str]:
        if asset.media_type == MediaType.VIDEO:
            if asset.duration < MIN_VIDEO_DURATION:
                return f"too_short({asset.duration:.1f}s)"
        return None

    def _check_banned_keywords(self, asset: RawAsset) -> Optional[str]:
        corpus = " ".join([
            asset.description.lower(),
            " ".join(asset.tags).lower(),
        ])
        for kw in BANNED_KEYWORDS:
            if kw in corpus:
                return f"banned_keyword('{kw}')"
        return None

    def _check_watermark_heuristic(self, asset: RawAsset) -> Optional[str]:
        """
        Heuristic: flag assets whose description/tags mention watermark
        providers, or whose URL contains known stock watermark paths.
        """
        watermark_signals = ["shutterstock", "getty", "watermark",
                             "istockphoto", "dreamstime", "123rf"]
        corpus = (asset.url + " " + asset.description + " " +
                  " ".join(asset.tags)).lower()
        for signal in watermark_signals:
            if signal in corpus:
                return f"watermark_heuristic('{signal}')"
        return None

    def _check_topic_mismatch(self, asset: RawAsset) -> Optional[str]:
        """
        Loose sanity check: if the topic has ≥2 tokens and NONE appear in the
        asset corpus, flag as a probable mismatch.  Single-token topics are
        not checked here (too noisy).
        """
        if len(self._topic_tokens) < 2:
            return None
        corpus = " ".join([
            asset.description.lower(),
            " ".join(asset.tags).lower(),
        ])
        matches = sum(1 for t in self._topic_tokens if t in corpus)
        if matches == 0:
            return "topic_mismatch"
        return None

    # ---- Public API --------------------------------------------------------

    def apply(self, assets: list[RawAsset]) -> list[RawAsset]:
        """
        Filter a list of RawAssets, returning only those that pass ALL checks.
        Logs every rejection with reason + asset_id + source.
        """
        passed: list[RawAsset] = []
        checks = [
            self._check_download,
            self._check_resolution,
            self._check_duration,
            self._check_banned_keywords,
            self._check_watermark_heuristic,
            self._check_topic_mismatch,
        ]
        for asset in assets:
            rejection_reason: Optional[str] = None
            for check in checks:
                reason = check(asset)
                if reason:
                    rejection_reason = reason
                    break
            if rejection_reason:
                logger.info(
                    "REJECTED [%s/%s] reason=%s tags=%s",
                    asset.source, asset.asset_id,
                    rejection_reason,
                    asset.tags[:3],
                )
            else:
                passed.append(asset)

        logger.info("AssetFilter: %d/%d passed hard filter",
                    len(passed), len(assets))
        return passed


# ---------------------------------------------------------------------------
# 4. AssetScorer
# ---------------------------------------------------------------------------
class AssetScorer:
    """
    Multi-dimensional scorer. Returns structured score with breakdown.
    All subscores are in [0, 1]; total is a weighted sum scaled to [0, 10].
    """

    _WEIGHTS = {
        "topic_relevance":  3.0,
        "scene_relevance":  2.5,
        "human_presence":   1.5,
        "visual_quality":   1.5,
        "diversity_bonus":  1.0,   # adjusted externally
    }
    _MAX_SCORE = sum(_WEIGHTS.values())  # 10.0

    # Human-presence vocabulary (broad, niche-agnostic)
    _HUMAN_WORDS: frozenset[str] = frozenset({
        "person", "people", "man", "woman", "human", "face", "child",
        "adult", "girl", "boy", "doctor", "patient", "student", "worker",
        "athlete", "chef", "teacher", "entrepreneur", "family", "couple",
        "crowd", "portrait", "smile", "emotion", "expression", "hands",
    })

    def __init__(self, topic: str, used_asset_ids: dict[str, int]):
        self._topic = topic.lower()
        self._topic_tokens: set[str] = set(re.findall(r"[a-z]+", self._topic))
        self._used: dict[str, int] = used_asset_ids  # asset_id → use-count

    def _corpus(self, asset: RawAsset) -> str:
        return " ".join([
            asset.description.lower(),
            " ".join(asset.tags).lower(),
        ])

    def _score_topic_relevance(self, asset: RawAsset) -> float:
        corpus = self._corpus(asset)
        if not self._topic_tokens:
            return 0.5
        hits = sum(1 for t in self._topic_tokens if t in corpus)
        return min(hits / max(len(self._topic_tokens), 1), 1.0)

    def _score_scene_relevance(self, scene_kw: list[str], asset: RawAsset) -> float:
        if not scene_kw:
            return 0.5
        corpus = self._corpus(asset)
        hits   = sum(1 for kw in scene_kw if kw in corpus)
        return min(hits / len(scene_kw), 1.0)

    def _score_human_presence(self, asset: RawAsset) -> float:
        corpus = self._corpus(asset)
        hits   = sum(1 for hw in self._HUMAN_WORDS if hw in corpus)
        # Normalise: ≥3 hits → max
        return min(hits / 3, 1.0)

    def _score_visual_quality(self, asset: RawAsset) -> float:
        """
        Proxy for quality using resolution + duration (for video).
        No access to pixel content; we rely on metadata signals.
        """
        # Resolution score
        area       = asset.width * asset.height
        ideal_area = 1920 * 1080
        res_score  = min(area / ideal_area, 1.0)
        # Duration utility for video (sweet-spot: 5–30 s)
        if asset.media_type == MediaType.VIDEO:
            dur = asset.duration
            if dur < 2:
                dur_score = 0.1
            elif dur <= 30:
                dur_score = min((dur - 2) / 28, 1.0)
            else:
                # Overly long clips get minor penalty
                dur_score = max(1.0 - (dur - 30) / 120, 0.5)
            return (res_score + dur_score) / 2
        return res_score

    def _score_diversity(self, asset: RawAsset) -> float:
        use_count = self._used.get(asset.asset_id, 0)
        if use_count == 0:
            return 1.0
        if use_count == 1:
            return 0.4   # allow once, penalise
        return 0.0        # block effectively

    def score(self, asset: RawAsset, scene_kw: list[str]) -> dict[str, Any]:
        breakdown = {
            "topic_relevance": self._score_topic_relevance(asset),
            "scene_relevance": self._score_scene_relevance(scene_kw, asset),
            "human_presence":  self._score_human_presence(asset),
            "visual_quality":  self._score_visual_quality(asset),
            "diversity_bonus": self._score_diversity(asset),
        }
        total = sum(
            breakdown[k] * self._WEIGHTS[k]
            for k in breakdown
        )
        # Normalise to 0–10
        total = round((total / self._MAX_SCORE) * 10, 4)
        return {"total": total, "breakdown": breakdown}

    def score_all(self, assets: list[RawAsset],
                  scene_kw: list[str]) -> list[ScoredAsset]:
        scored = []
        for asset in assets:
            s = self.score(asset, scene_kw)
            logger.debug(
                "SCORE [%s/%s] total=%.3f breakdown=%s",
                asset.source, asset.asset_id,
                s["total"],
                {k: round(v, 3) for k, v in s["breakdown"].items()},
            )
            scored.append(ScoredAsset(raw=asset, score=s))
        scored.sort(key=lambda sa: sa.score["total"], reverse=True)
        return scored


# ---------------------------------------------------------------------------
# 5. AssetManager  (Main Entry Point)
# ---------------------------------------------------------------------------
class AssetManager:
    """
    Orchestrates QueryBuilder → AssetFetcher → AssetFilter → AssetScorer.
    Exposes a single async method: get_best_asset().
    Implements retry logic, diversity control, and comprehensive logging.
    """

    def __init__(
        self,
        topic:       str,
        media_type:  MediaType = MediaType.VIDEO,
        session:     Optional[aiohttp.ClientSession] = None,
    ):
        self._topic       = topic
        self._media_type  = media_type
        self._own_session = session is None
        self._session     = session  # may be None until _ensure_session
        self._qb          = QueryBuilder()
        self._used: dict[str, int] = {}    # asset_id → use_count

    # ---- Session lifecycle -------------------------------------------------

    async def _ensure_session(self) -> None:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()

    async def close(self) -> None:
        if self._own_session and self._session and not self._session.closed:
            await self._session.close()

    # ---- Context manager support -------------------------------------------

    async def __aenter__(self) -> "AssetManager":
        await self._ensure_session()
        return self

    async def __aexit__(self, *_) -> None:
        await self.close()

    # ---- Internal helpers --------------------------------------------------

    def _record_use(self, asset_id: str) -> None:
        self._used[asset_id] = self._used.get(asset_id, 0) + 1

    def _build_best_asset(self, scored: ScoredAsset) -> BestAsset:
        raw = scored.raw
        return BestAsset(
            url=raw.url,
            local_path=raw.local_path,
            media_type=raw.media_type.value,
            duration=raw.duration,
        )

    def _validate_best_asset(self, ba: BestAsset) -> None:
        """
        Raise ValueError if the BestAsset would violate the output contract.
        """
        if not isinstance(ba.url, str) or not ba.url:
            raise ValueError("BestAsset.url is empty or not a string")
        if not isinstance(ba.local_path, str) or not ba.local_path:
            raise ValueError("BestAsset.local_path is empty or not a string")
        if ba.media_type not in ("video", "image"):
            raise ValueError(f"BestAsset.media_type invalid: {ba.media_type!r}")
        if not isinstance(ba.duration, (int, float)):
            raise ValueError("BestAsset.duration is not numeric")

    async def _attempt(
        self,
        scene:      str,
        scene_type: str,
        query:      str,
        attempt_no: int,
    ) -> Optional[BestAsset]:
        """
        Single attempt: fetch → filter → score → pick best.
        Returns BestAsset on success, None if no valid candidate found.
        """
        await self._ensure_session()
        fetcher = AssetFetcher(self._session)       # type: ignore[arg-type]
        af      = AssetFilter(self._topic)
        scorer  = AssetScorer(self._topic, self._used)

        logger.info("Attempt #%d | query='%s' | scene_type='%s'",
                    attempt_no, query, scene_type)

        raw_candidates = await fetcher.fetch_all(query, self._media_type)
        if not raw_candidates:
            logger.warning("No raw candidates returned for query='%s'", query)
            return None

        passed = af.apply(raw_candidates)
        if not passed:
            logger.warning("All candidates rejected by hard filter (query='%s')", query)
            return None

        scene_kw = QueryBuilder()._extract_keywords(scene, max_kw=5)
        scored_list = scorer.score_all(passed, scene_kw)
        if not scored_list:
            logger.warning("Scoring produced empty list (query='%s')", query)
            return None

        best_scored = scored_list[0]
        logger.info(
            "SELECTED [%s/%s] score=%.3f | url=%s",
            best_scored.raw.source,
            best_scored.raw.asset_id,
            best_scored.score["total"],
            best_scored.raw.url,
        )
        logger.info("Score breakdown: %s", json.dumps(best_scored.score))

        ba = self._build_best_asset(best_scored)
        self._validate_best_asset(ba)       # raises ValueError if invalid
        self._record_use(best_scored.raw.asset_id)
        return ba

    # ---- Public API --------------------------------------------------------

    async def get_best_asset(
        self,
        scene:      str,
        scene_type: str = "explanation",
        index:      int  = 0,
    ) -> Optional[dict]:
        """
        Main entry point.

        Returns a dict conforming exactly to:
            {
                "url":        str,
                "local_path": str,
                "media_type": "video" | "image",
                "duration":   float,
            }

        Returns None ONLY if ALL three query attempts (build → refine → simplify)
        fail to find any valid asset.  Never raises silently; all errors are
        logged with full context.

        Parameters
        ----------
        scene       : descriptive text of the scene (used for keyword extraction)
        scene_type  : one of hook | explanation | warning | story | cta
        index       : rotation offset for query variety (use scene index from
                      your pipeline)
        """
        query_levels = [
            ("build",    self._qb.build(scene, self._topic, index)),
            ("refine",   self._qb.refine(scene, self._topic, index)),
            ("simplify", self._qb.simplify(scene, self._topic, index)),
        ]

        for attempt_no, (level, query) in enumerate(query_levels, start=1):
            try:
                result = await self._attempt(scene, scene_type, query, attempt_no)
                if result is not None:
                    return result.to_dict()
                logger.warning("Level '%s' produced no result — escalating", level)
            except ValueError as exc:
                # Invalid structure — log and try next level
                logger.error(
                    "Output contract violation at level '%s': %s — escalating",
                    level, exc,
                )
            except Exception as exc:
                logger.exception(
                    "Unexpected error at level '%s' (query='%s'): %s",
                    level, query, exc,
                )

        logger.error(
            "ALL ATTEMPTS FAILED for scene='%s' topic='%s' — returning None",
            scene[:80], self._topic,
        )
        return None


# ---------------------------------------------------------------------------
# Convenience factory (for callers that don't manage sessions themselves)
# ---------------------------------------------------------------------------
async def get_asset(
    scene:      str,
    topic:      str,
    scene_type: str        = "explanation",
    media_type: MediaType  = MediaType.VIDEO,
    index:      int        = 0,
) -> Optional[dict]:
    """
    Thin convenience wrapper.  Creates, uses, and disposes an AssetManager
    in one call.  Returns the canonical BestAsset dict or None.
    """
    async with AssetManager(topic=topic, media_type=media_type) as manager:
        return await manager.get_best_asset(scene=scene,
                                            scene_type=scene_type,
                                            index=index)


# ---------------------------------------------------------------------------
# CLI smoke-test
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import argparse
    import pprint

    parser = argparse.ArgumentParser(description="asset_system smoke-test")
    parser.add_argument("--scene",      default="a doctor explains symptoms to a patient")
    parser.add_argument("--topic",      default="HIV prevention")
    parser.add_argument("--scene-type", default="explanation",
                        choices=["hook", "explanation", "warning", "story", "cta"])
    parser.add_argument("--media-type", default="video",
                        choices=["video", "image"])
    parser.add_argument("--index",      type=int, default=0)
    args = parser.parse_args()

    async def main() -> None:
        result = await get_asset(
            scene=args.scene,
            topic=args.topic,
            scene_type=args.scene_type,
            media_type=MediaType(args.media_type),
            index=args.index,
        )
        if result:
            print("\n✅  Best asset found:")
            pprint.pprint(result)
        else:
            print("\n❌  No asset found after all attempts.")

    asyncio.run(main())