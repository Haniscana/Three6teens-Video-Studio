# thumbnail_intelligence_engine.py
"""
Thumbnail Intelligence Engine — Production Grade v4.0
======================================================
All original class names preserved.  Every module is fully implemented — no stubs.

Pipeline
────────
Topic → NicheDetector → HookEngine → ThumbnailStrategy
      → MultiSourceImageFetcher → ImageRelevanceFilter
      → ScoringEngine + CTROptimizer
      → ProfessionalThumbnailComposer
      → SelectionEngine → MetadataLogger
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import logging.handlers
import os
import random
import re
import time
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import aiohttp
import cv2
import numpy as np
from john_video_package.services.hooks.hook_generator import HookGenerator
from john_video_package.services.hooks.hook_scorer import HookScorer
from john_video_package.services.scoring.emotion_engine import EmotionEngine
from john_video_package.services.scoring.image_scorer import ImageScorer
from john_video_package.services.thumbnail.face_detector import FaceDetector
from john_video_package.services.thumbnail.thumbnail_scorer import ThumbnailScorer
# ── .env loading — delegated to the centralized loader ─────────────────────
from john_video_package.config.env_loader import load_environment
load_environment()
# ============================================================================
# LOGGING
# ============================================================================

def _build_logger(
    log_dir: Optional[Path] = None,
    level: int = logging.INFO,
) -> logging.Logger:
    _dir = log_dir or Path.cwd() / "thumbnails" / "logs"
    _dir.mkdir(parents=True, exist_ok=True)
    log = logging.getLogger("thumbnail")
    if log.handlers:
        return log
    log.setLevel(level)
    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    log.addHandler(ch)
    fh = logging.handlers.RotatingFileHandler(
        _dir / "thumbnail.log",
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    fh.setFormatter(fmt)
    log.addHandler(fh)
    return log


logger = _build_logger()


# ============================================================================
# UTILITIES
# ============================================================================

def stable_hash(value: str, modulo: Optional[int] = None) -> int:
    """MD5-based deterministic integer hash — stable across Python processes."""
    digest = int(hashlib.md5(value.encode("utf-8")).hexdigest(), 16)
    return digest % modulo if modulo is not None else digest


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_write(path: Path, data: Any) -> None:
    """Write JSON atomically using a temp-file rename."""
    tmp = path.with_suffix(".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        tmp.replace(path)
    except Exception as exc:
        logger.error("atomic_write failed for %s: %s", path, exc)
        tmp.unlink(missing_ok=True)


# ============================================================================
# DATA MODELS
# ============================================================================

class Emotion(str, Enum):
    FEAR       = "fear"
    CURIOSITY  = "curiosity"
    URGENCY    = "urgency"
    EXCITEMENT = "excitement"
    HOPE       = "hope"
    GREED      = "greed"
    MYSTERY    = "mystery"


@dataclass
class ThumbnailConcept:
    main_text:        str
    emotion:          str
    position:         str       # "left" | "right" | "center"
    font_scale:       float
    overlay_strength: float
    variation_index:  int
    hook:             str
    color_hex:        str   = "#1a1a2e"
    seed:             int   = 0
    base_score:       int   = 0
    adaptive_bonus:   float = 0.0

    @property
    def score(self) -> int:
        return int(self.base_score + self.adaptive_bonus)


@dataclass
class ImageResult:
    """Raw image record returned by individual provider fetchers."""
    url:             str
    provider:        str
    relevance_score: float
    width:           int = 0
    height:          int = 0
    description:     str = ""


@dataclass
class NormalizedImageCandidate:
    """Provider-agnostic fully-populated image record used for scoring."""
    url:             str
    description:     str
    alt_description: str
    tags:            List[str]
    source:          str    # "unsplash" | "pexels" | "pixabay"


@dataclass
class ThumbnailMetadata:
    topic:          str
    hook:           str
    emotion:        str
    base_score:     int
    adaptive_bonus: float
    variation:      int
    niche:          str
    image_provider: str
    filepath:       str
    concept:        Dict[str, Any]
    experiment_id:  str   = ""
    timestamp:      str   = ""
    ctr_prediction: float = 0.0

    def __post_init__(self) -> None:
        if not self.timestamp:
            self.timestamp = _utcnow()

    @property
    def score(self) -> int:
        return int(self.base_score + self.adaptive_bonus)


@dataclass
class SelectionResult:
    thumbnail:  ThumbnailMetadata
    confidence: float
    rank:       int
    score:      int


@dataclass
class PerformanceRecord:
    experiment_id:      str
    topic:              str
    variation:          int
    hook:               str
    emotion:            str
    layout_position:    str
    base_score:         int
    adaptive_bonus:     float
    ctr_prediction:     float
    image_provider:     str
    filepath:           str
    generation_time_ms: float
    niche:              str
    timestamp:          str
    ctr:    Optional[float] = None
    views:  Optional[int]   = None
    clicks: Optional[int]   = None

    @property
    def score(self) -> int:
        return int(self.base_score + self.adaptive_bonus)


# Canonical dict returned by ImageRelevanceFilter.select_best()
ImageSelectionResult = Dict[str, Any]


# ============================================================================
# MODULE 1 — NICHE DETECTOR
# ============================================================================

class NicheDetector:
    """Classify topic → niche.  Topic matches weight 2×, script matches 1×."""

    NICHE_KEYWORDS: Dict[str, List[str]] = {
        "medical": [
            "hiv","aids","cancer","diabetes","heart","brain","virus","infection",
            "symptom","treatment","diagnosis","pregnancy","surgery","doctor",
            "hospital","disease","health","vaccine","drug","medication","therapy",
            "clinic","patient","anatomy","blood","pressure","stroke","seizure",
            "epilepsy","asthma",
        ],
        "tech": [
            "python","coding","programming","ai","machine learning","cloud",
            "software","app","website","automation","data","algorithm","cyber",
            "security","api","docker","kubernetes","devops","javascript","react",
            "angular","vue","nodejs","database",
        ],
        "finance": [
            "money","invest","stock","crypto","passive income","wealth",
            "financial","budget","saving","retirement","credit","loan","tax",
            "trading","forex","bitcoin","real estate","side hustle",
        ],
        "education": [
            "study","learn","course","exam","student","university","school",
            "teacher","class","test","degree","skill","tutorial","homework",
            "assignment","lecture","graduation",
        ],
        "storytelling": [
            "story","history","true crime","documentary","mystery","conspiracy",
            "legend","myth","drama","narrative","tale",
        ],
        "spiritual": [
            "god","faith","prayer","church","bible","jesus","spiritual",
            "worship","sermon","gospel","scripture","salvation","grace",
            "holy","divine","doubt","belief","soul","heaven","blessing",
            "christian","presence","spirit","sacred","religion","religious",
            "meditation","mindfulness","peace","purpose","meaning","psalm",
            "lord","cross","resurrection","sin","redemption","forgiveness",
        ],
    }

    @classmethod
    def detect(cls, topic: str, script: str = "") -> str:
        topic_lower    = topic.lower()
        combined_lower = f"{topic_lower} {script.lower()}"
        scores: Dict[str, int] = {}
        for niche, keywords in cls.NICHE_KEYWORDS.items():
            score = 0
            for kw in keywords:
                pattern = rf"\b{re.escape(kw)}\b"
                if re.search(pattern, topic_lower):
                    score += 2
                elif re.search(pattern, combined_lower):
                    score += 1
            scores[niche] = score
        best_niche, best_score = max(scores.items(), key=lambda kv: kv[1])
        detected = best_niche if best_score > 0 else "general"
        logger.debug("NicheDetector | '%s' → '%s'", topic, detected)
        return detected


# ============================================================================
# MODULE 2 — HOOK ENGINE
# ============================================================================

class HookEngine:
    """
    Deterministic emotional hook generator (3–5 words per hook).
    Seed: stable_hash(topic + str(i) + emotion.value)

    Ownership note (thumbnail-text migration): this is the single runtime
    authority for on-thumbnail text. topic_classifier.get_caption and
    thumbnail_caption_generator.generate_thumbnail_text were removed as
    dead, unwired duplicates of this responsibility. Do not add another
    parallel caption/hook generator elsewhere in the pipeline.
    """

    HOOK_TEMPLATES: Dict[str, Dict[Emotion, List[str]]] = {
        "medical": {
            Emotion.FEAR:       ["THREE WARNING SIGNS TODAY","THIS VIRUS HIDES WELL",
                                 "SILENT KILLER WATCH OUT","DEADLY SYMPTOM YOU IGNORE"],
            Emotion.CURIOSITY:  ["DOCTOR WON'T TELL YOU","IS THIS YOUR CONDITION",
                                 "TRUTH ABOUT YOUR HEALTH","WHAT DOCTORS KEEP HIDDEN"],
            Emotion.URGENCY:    ["DON'T IGNORE THIS PAIN","SAVE YOUR LIFE NOW",
                                 "ACT BEFORE TOO LATE","GET TESTED RIGHT NOW"],
            Emotion.EXCITEMENT: ["NEW MEDICAL BREAKTHROUGH HERE","LIFE CHANGING DISCOVERY FOUND",
                                 "CURE FINALLY REVEALED TODAY","TREATMENT CHANGES EVERYTHING NOW"],
        },
        "tech": {
            Emotion.FEAR:       ["YOU'RE DOING THIS WRONG","STOP THIS MISTAKE NOW",
                                 "BIG SECURITY RISK HERE","YOUR CODE HAS BUGS"],
            Emotion.CURIOSITY:  ["SECRET TRICK REVEALED NOW","DEVS HATE THIS FEATURE",
                                 "UNKNOWN SHORTCUT FOUND TODAY","HIDDEN API YOU MISSED"],
            Emotion.URGENCY:    ["PATCH THIS CRITICAL BUG","DON'T MISS THIS UPDATE",
                                 "DEPLOY FIX BEFORE BREACH","CRITICAL PATCH NEEDED NOW"],
            Emotion.EXCITEMENT: ["GAME CHANGER JUST DROPPED","MIND BLOWING AI TOOL",
                                 "FUTURE IS HERE NOW","NEW FRAMEWORK CHANGES ALL"],
        },
        "finance": {
            Emotion.FEAR:       ["DON'T LOSE YOUR MONEY","STOP BEING BROKE NOW",
                                 "MARKET CRASH COMING FAST","YOUR SAVINGS AT RISK"],
            Emotion.CURIOSITY:  ["MAKE MONEY FAST TODAY","RICH QUICK LEGAL WAY",
                                 "HOW MILLIONAIRES INVEST THIS","INCOME SECRET REVEALED HERE"],
            Emotion.URGENCY:    ["ACT BEFORE MARKET CRASH","BUY THIS BEFORE EVERYONE",
                                 "TIME SENSITIVE MONEY MOVE","LAST CHANCE TO INVEST"],
            Emotion.EXCITEMENT: ["PASSIVE INCOME SYSTEM WORKS","FINANCIAL FREEDOM PATH OPEN",
                                 "WEALTH BUILDING STARTS TODAY","RETIRE EARLY STARTING NOW"],
        },
        "education": {
            Emotion.FEAR:       ["FAILING EXAMS WATCH THIS","WRONG METHOD HURTS GRADES",
                                 "STOP WASTING STUDY TIME","BAD HABITS KILLING GRADES"],
            Emotion.CURIOSITY:  ["STUDY SMARTER NOT HARDER","TOP ONE PERCENT SECRET",
                                 "LEARN FASTER THIS WAY","BRAIN HACK STUDENTS USE"],
            Emotion.URGENCY:    ["EXAM IS TOMORROW WATCH","CRAM SMARTER RIGHT NOW",
                                 "LAST MINUTE STUDY TRICK","PASS EXAM STARTING NOW"],
            Emotion.EXCITEMENT: ["GRADE BOOST GUARANTEED FAST","ACADEMIC WIN STARTS HERE",
                                 "KNOWLEDGE POWER UNLOCKED NOW","TOP MARKS THIS SEMESTER"],
        },
        "storytelling": {
            Emotion.FEAR:       ["DARK TRUTH FINALLY EXPOSED","WHAT REALLY HAPPENED HERE",
                                 "SHOCKING ENDING YOU MISSED","EVIL PLAN REVEALED NOW"],
            Emotion.CURIOSITY:  ["UNTOLD STORY COMES OUT","YOU WON'T BELIEVE THIS",
                                 "REAL REASON BEHIND IT","SECRET THEY HID FOREVER"],
            Emotion.URGENCY:    ["MUST HEAR THIS TODAY","DON'T SCROLL PAST THIS",
                                 "FINAL CHAPTER AWAITS YOU","LAST EPISODE OUT NOW"],
            Emotion.EXCITEMENT: ["EPIC TALE BEGINS NOW","LEGEND FINALLY REVEALED TODAY",
                                 "HISTORY MADE THIS MOMENT","GREATEST STORY EVER TOLD"],
        },
        "spiritual": {
            Emotion.FEAR:       ["GOD FEELS FAR AWAY","DOUBT STEALING YOUR PEACE",
                                 "FAITH TESTED RIGHT NOW","SILENCE THAT SCARES YOU"],
            Emotion.CURIOSITY:  ["WHY GOD FEELS ABSENT","TRUTH ABOUT DIVINE SILENCE",
                                 "WHAT BIBLE SAYS HERE","REAL REASON FAITH FADES"],
            Emotion.URGENCY:    ["DON'T GIVE UP YET","HOLD ON ONE MORE",
                                 "FAITH SHIFT STARTS NOW","ANSWER YOU NEED TODAY"],
            Emotion.EXCITEMENT: ["PEACE BEYOND YOUR MIND","GOD IS STILL THERE",
                                 "FAITH RESTORED RIGHT NOW","TRUTH SETS YOU FREE"],
        },
        "spiritual": {
            Emotion.FEAR:       ["GOD FEELS FAR AWAY","DOUBT STEALING YOUR PEACE",
                                 "FAITH TESTED RIGHT NOW","SILENCE THAT SCARES YOU"],
            Emotion.CURIOSITY:  ["WHY GOD FEELS ABSENT","TRUTH ABOUT DIVINE SILENCE",
                                 "WHAT BIBLE SAYS HERE","REAL REASON FAITH FADES"],
            Emotion.URGENCY:    ["DON'T GIVE UP YET","HOLD ON ONE MORE",
                                 "FAITH SHIFT STARTS NOW","ANSWER YOU NEED TODAY"],
            Emotion.EXCITEMENT: ["PEACE BEYOND YOUR MIND","GOD IS STILL THERE",
                                 "FAITH RESTORED RIGHT NOW","TRUTH SETS YOU FREE"],
        },
        "spiritual": {
            Emotion.FEAR:       ["GOD FEELS FAR AWAY","DOUBT STEALING YOUR PEACE",
                                 "FAITH TESTED RIGHT NOW","SILENCE THAT SCARES YOU"],
            Emotion.CURIOSITY:  ["WHY GOD FEELS ABSENT","TRUTH ABOUT DIVINE SILENCE",
                                 "WHAT BIBLE SAYS HERE","REAL REASON FAITH FADES"],
            Emotion.URGENCY:    ["DON'T GIVE UP YET","HOLD ON ONE MORE",
                                 "FAITH SHIFT STARTS NOW","ANSWER YOU NEED TODAY"],
            Emotion.EXCITEMENT: ["PEACE BEYOND YOUR MIND","GOD IS STILL THERE",
                                 "FAITH RESTORED RIGHT NOW","TRUTH SETS YOU FREE"],
        },
        "general": {
            Emotion.FEAR:       ["YOU'RE WRONG ABOUT THIS","BIG LIE EXPOSED NOW",
                                 "TRUTH HURTS BUT WATCH","DANGER HIDING IN PLAIN"],
            Emotion.CURIOSITY:  ["THIS CHANGES EVERYTHING TODAY","MUST SEE BEFORE TOMORROW",
                                 "HIDDEN TRUTH REVEALED NOW","SECRET YOU NEVER KNEW"],
            Emotion.URGENCY:    ["DON'T MISS THIS ONE","WATCH BEFORE IT'S GONE",
                                 "LIMITED TIME WATCH NOW","ACT IMMEDIATELY RIGHT NOW"],
            Emotion.EXCITEMENT: ["AMAZING DISCOVERY JUST MADE","INCREDIBLE STORY STARTS HERE",
                                 "BREAKTHROUGH MOMENT ARRIVES NOW","BEST THING YOU'LL SEE"],
        },
    }

    _PERMITTED_EMOTIONS: Tuple[Emotion, ...] = (
        Emotion.FEAR, Emotion.CURIOSITY, Emotion.URGENCY, Emotion.EXCITEMENT
    )

    @classmethod
    def generate_hooks(cls, topic: str, niche: str, count: int = 5) -> List[Dict[str, str]]:
        templates = cls.HOOK_TEMPLATES.get(niche, cls.HOOK_TEMPLATES["general"])
        emotions  = cls._PERMITTED_EMOTIONS
        hooks: List[Dict[str, str]] = []
        for i in range(count):
            emotion_idx = stable_hash(f"{topic}{i}emotion_sel", modulo=len(emotions))
            emotion     = emotions[emotion_idx]
            pool        = templates.get(emotion,
                          cls.HOOK_TEMPLATES["general"].get(emotion, ["MUST WATCH THIS NOW"]))
            tmpl_idx    = stable_hash(f"{topic}{i}{emotion.value}", modulo=len(pool))
            hooks.append({
                "text":    cls._enforce_word_limit(pool[tmpl_idx]),
                "emotion": emotion.value,
            })
        return hooks

    # Added inside class HookEngine, alongside generate_hooks / validate_external_hooks.
    # Pure composition of existing methods — no new templates, scoring, or business logic.

    @classmethod
    def generate_thumbnail_text(
            cls,
            topic: str,
            script: str = "",
            hooks: Optional[List[Dict[str, str]]] = None,
            count: int = 1,
            debug: bool = False,
    ) -> "str | Dict":
        """
        Single-string (or debug-dict) caption entrypoint, composed from the
        existing hook-generation authority. Delegates niche detection to
        NicheDetector and hook text to generate_hooks/validate_external_hooks.
        """
        niche = NicheDetector.detect(topic, script)

        if hooks:
            pool = cls.validate_external_hooks(hooks)
            if not pool:
                pool = cls.generate_hooks(topic, niche, count=count)
        else:
            pool = cls.generate_hooks(topic, niche, count=count)

        winner = pool[0]["text"] if pool else ""

        if debug:
            return {"winner": winner, "candidates": pool}
        return winner


    @classmethod
    def validate_external_hooks(cls, hooks: List[Dict[str, str]]) -> List[Dict[str, str]]:
        valid_emotions = {e.value for e in Emotion}
        result: List[Dict[str, str]] = []
        for hook in hooks:
            text    = hook.get("text", "").strip()
            emotion = hook.get("emotion", "curiosity").lower()
            if emotion not in valid_emotions:
                logger.warning("HookEngine: unknown emotion '%s' → 'curiosity'", emotion)
                emotion = "curiosity"
            words = text.split()
            if len(words) < 3:
                logger.warning("HookEngine: hook too short, skipped: '%s'", text)
                continue
                # REPLACE 1/1
            if len(words) > 5:
                # a sentence cut at word 5 is a fragment ("EVER STOPPED TO CONSIDER WHAT'S"), not a caption
                logger.warning("HookEngine: hook too long (%d words), skipped: '%s'", len(words), text)
                continue
            result.append({"text": text, "emotion": emotion})
        return result

    @staticmethod
    def _enforce_word_limit(text: str) -> str:
        words = text.split()
        if len(words) > 5:
            return " ".join(words[:5])
        if len(words) < 3:
            return text + " NOW"
        return text


# ============================================================================
# MODULE 3 — THUMBNAIL STRATEGY
# ============================================================================

class ThumbnailStrategy:
    """
    Deterministic concept generator.
    Seed: stable_hash(topic + str(variation_index) + emotion)
    """

    _VARIATION_MAP: Dict[int, Dict[str, str]] = {
        0: {"emotion": "fear",       "position": "left"},
        1: {"emotion": "curiosity",  "position": "right"},
        2: {"emotion": "urgency",    "position": "left"},
        3: {"emotion": "excitement", "position": "center"},
        4: {"emotion": "fear",       "position": "right"},
    }

    _EMOTION_COLOR_MAP: Dict[str, str] = {
        "fear":       "#8B0000",
        "curiosity":  "#FF8C00",
        "urgency":    "#CC0000",
        "excitement": "#FFD700",
        "hope":       "#228B22",
        "greed":      "#006400",
        "mystery":    "#4B0082",
    }

    @classmethod
    def generate_concepts(
        cls,
        topic:  str,
        niche:  str,
        hooks:  List[Dict[str, str]],
        count:  int = 3,
    ) -> List[ThumbnailConcept]:
        concepts: List[ThumbnailConcept] = []
        for i, hook_data in enumerate(hooks[:count]):
            emotion       = hook_data.get("emotion", "curiosity")
            variation_cfg = cls._VARIATION_MAP[i % len(cls._VARIATION_MAP)]
            seed          = stable_hash(f"{topic}{i}{emotion}")
            concepts.append(ThumbnailConcept(
                main_text        = hook_data["text"],
                emotion          = emotion,
                position         = variation_cfg["position"],
                font_scale       = round(2.5 + (seed % 8) / 10, 1),
                overlay_strength = round(0.3 + (seed % 3) / 10, 1),
                variation_index  = i + 1,
                hook             = hook_data["text"],
                color_hex        = cls._EMOTION_COLOR_MAP.get(emotion, "#1a1a2e"),
                seed             = seed,
            ))
        return concepts


# ============================================================================
# MODULE 4 — IMAGE PROVIDERS
# ============================================================================

class ImageProvider(ABC):
    """Abstract base for all image API backends."""

    @abstractmethod
    async def fetch(
        self, topic: str, niche: str, session: aiohttp.ClientSession
    ) -> List[ImageResult]:
        ...

    # ── Shared relevance scorer ──────────────────────────────────────────────

    _NICHE_POSITIVE: Dict[str, List[str]] = {
        "medical":      ["medical","health","doctor","hospital","clinic","healthcare","anatomy"],
        "tech":         ["technology","computer","code","digital","software","screen"],
        "finance":      ["money","finance","business","investment","bank","trading"],
        "education":    ["study","learn","school","book","classroom","student"],
        "storytelling": ["story","drama","cinematic","atmosphere","scene"],
        "spiritual":   ["prayer","church","faith","peaceful","light","sky","serene","meditation"],
        "general":      ["abstract","background","minimal","clean"],
    }
    _STOPWORDS = frozenset({"and","of","the","to","for","in","on","at","with","by",
                            "is","are","a","an"})

    def _score_relevance(self, description: str, topic: str, niche: str) -> float:
        if not description:
            return 0.0
        desc    = description.lower()
        t_words = [w.lower() for w in topic.split()
                   if w.lower() not in self._STOPWORDS and len(w) > 3]
        positive = self._NICHE_POSITIVE.get(niche, self._NICHE_POSITIVE["general"])
        t_hits   = sum(2 for w in t_words if w in desc)
        n_hits   = sum(1 for t in positive if t in desc)
        return round(max(0.0, min(1.0, (t_hits + n_hits) / 20.0)), 4)


class UnsplashProvider(ImageProvider):
    _BASE_URL = "https://api.unsplash.com/search/photos"
    _NICHE_TERMS: Dict[str, str] = {
        "medical":      "medical healthcare anatomy clinical",
        "tech":         "technology computer digital code",
        "finance":      "money business finance banking",
        "education":    "study learning education school",
        "storytelling": "dramatic cinematic atmospheric scene",
        "spiritual":   "peaceful prayer faith light serene sky",
        "general":      "abstract clean minimal background",
    }

    def __init__(self, api_key: Optional[str] = None) -> None:
        self.api_key = api_key or os.getenv("UNSPLASH_ACCESS_KEY", "")

    async def fetch(
        self, topic: str, niche: str, session: aiohttp.ClientSession
    ) -> List[ImageResult]:
        if not self.api_key:
            return []
        kws     = [w for w in topic.lower().split()
                   if w not in self._STOPWORDS and len(w) > 3][:3]
        query   = (f"{' '.join(kws)} {self._NICHE_TERMS.get(niche, self._NICHE_TERMS['general'])}"
                   if kws else f"{topic} {self._NICHE_TERMS.get(niche, '')}")
        params  = {"query": query, "orientation": "landscape",
                   "per_page": 15, "content_filter": "high"}
        headers = {"Authorization": f"Client-ID {self.api_key}"}
        try:
            async with session.get(self._BASE_URL, params=params, headers=headers,
                                   timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status != 200:
                    logger.warning("UnsplashProvider: HTTP %d", resp.status)
                    return []
                data    = await resp.json()
                results = []
                for photo in data.get("results", []):
                    desc  = photo.get("description") or photo.get("alt_description") or ""
                    score = self._score_relevance(desc, topic, niche)
                    if score < 0.05:
                        continue
                    results.append(ImageResult(
                        url=photo["urls"]["regular"], provider="unsplash",
                        relevance_score=score, width=photo.get("width", 0),
                        height=photo.get("height", 0), description=desc,
                    ))
                results.sort(key=lambda r: r.relevance_score, reverse=True)
                return results[:10]
        except asyncio.TimeoutError:
            logger.warning("UnsplashProvider: timed out")
        except Exception as exc:
            logger.warning("UnsplashProvider: %s", exc)
        return []


class PexelsProvider(ImageProvider):
    _BASE_URL = "https://api.pexels.com/v1/search"

    def __init__(self, api_key: Optional[str] = None) -> None:
        self.api_key = api_key or os.getenv("PEXELS_API_KEY", "")

    async def fetch(
        self, topic: str, niche: str, session: aiohttp.ClientSession
    ) -> List[ImageResult]:
        if not self.api_key:
            return []
        params  = {"query": topic, "per_page": 10, "orientation": "landscape"}
        headers = {"Authorization": self.api_key}
        try:
            async with session.get(self._BASE_URL, params=params, headers=headers,
                                   timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status != 200:
                    return []
                data    = await resp.json()
                results = []
                for photo in data.get("photos", []):
                    desc  = photo.get("alt", "")
                    score = self._score_relevance(desc, topic, niche)
                    results.append(ImageResult(
                        url=photo["src"]["large"], provider="pexels",
                        relevance_score=score, width=photo.get("width", 0),
                        height=photo.get("height", 0), description=desc,
                    ))
                results.sort(key=lambda r: r.relevance_score, reverse=True)
                return results
        except asyncio.TimeoutError:
            logger.warning("PexelsProvider: timed out")
        except Exception as exc:
            logger.warning("PexelsProvider: %s", exc)
        return []


class PixabayProvider(ImageProvider):
    _BASE_URL = "https://pixabay.com/api/"

    def __init__(self, api_key: Optional[str] = None) -> None:
        self.api_key = api_key or os.getenv("PIXABAY_API_KEY", "")

    async def fetch(
        self, topic: str, niche: str, session: aiohttp.ClientSession
    ) -> List[ImageResult]:
        if not self.api_key:
            return []
        params = {"key": self.api_key, "q": topic, "image_type": "photo",
                  "orientation": "horizontal", "per_page": 10, "safesearch": "true"}
        try:
            async with session.get(self._BASE_URL, params=params,
                                   timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status != 200:
                    return []
                data    = await resp.json()
                results = []
                for photo in data.get("hits", []):
                    desc  = photo.get("tags", "")
                    score = self._score_relevance(desc.replace(",", " "), topic, niche)
                    results.append(ImageResult(
                        url=photo["largeImageURL"], provider="pixabay",
                        relevance_score=score, width=photo.get("imageWidth", 0),
                        height=photo.get("imageHeight", 0), description=desc,
                    ))
                results.sort(key=lambda r: r.relevance_score, reverse=True)
                return results
        except asyncio.TimeoutError:
            logger.warning("PixabayProvider: timed out")
        except Exception as exc:
            logger.warning("PixabayProvider: %s", exc)
        return []


class ImageProviderSelector:
    """
    Legacy sequential fallback selector.
    Preserved for compatibility — new call-sites should use
    MultiSourceImageFetcher + ImageRelevanceFilter.
    """

    def __init__(self, providers: Optional[List[ImageProvider]] = None) -> None:
        self._providers: List[ImageProvider] = providers or [
            UnsplashProvider(), PexelsProvider(), PixabayProvider()
        ]

    async def fetch_best(self, topic: str, niche: str) -> Tuple[Optional[str], str]:
        async with aiohttp.ClientSession() as session:
            for provider in self._providers:
                try:
                    results = await provider.fetch(topic, niche, session)
                    if results:
                        return results[0].url, results[0].provider
                except Exception:
                    continue
        return None, "none"


# ============================================================================
# MODULE 4b — MULTI-SOURCE IMAGE FETCHER
# ============================================================================

class MultiSourceImageFetcher:
    """
    Concurrent multi-provider fetcher with deduplication and normalisation.

    • All providers run in parallel via asyncio.gather(return_exceptions=True).
    • A single provider failure never blocks the others.
    • Results are normalised to NormalizedImageCandidate and capped at MAX_RESULTS.
    """

    MAX_RESULTS      = 15
    PROVIDER_TIMEOUT = 15

    def __init__(self, providers: Optional[List[ImageProvider]] = None) -> None:
        self._providers = providers or [
            UnsplashProvider(), PexelsProvider(), PixabayProvider()
        ]

    async def fetch_all(self, topic: str, niche: str) -> List[NormalizedImageCandidate]:
        async with aiohttp.ClientSession() as session:
            tasks   = [self._safe_fetch(p, topic, niche, session) for p in self._providers]
            batches = await asyncio.gather(*tasks, return_exceptions=True)

        seen_urls: set = set()
        pool: List[NormalizedImageCandidate] = []

        for provider, batch in zip(self._providers, batches):
            pname = provider.__class__.__name__.replace("Provider", "").lower()
            if isinstance(batch, Exception):
                logger.warning("MultiSourceImageFetcher | %s error: %s", pname, batch)
                continue
            if not isinstance(batch, list):
                continue
            before = len(pool)
            for result in batch:
                if result.url in seen_urls or len(pool) >= self.MAX_RESULTS:
                    break
                seen_urls.add(result.url)
                pool.append(self._normalize(result))
            logger.info("MultiSourceImageFetcher | %-8s → fetched=%d accepted=%d",
                        pname, len(batch), len(pool) - before)

        logger.info("MultiSourceImageFetcher | pool=%d (cap=%d)", len(pool), self.MAX_RESULTS)
        return pool

    async def _safe_fetch(
        self, provider: ImageProvider, topic: str, niche: str,
        session: aiohttp.ClientSession,
    ) -> List[ImageResult]:
        try:
            return await asyncio.wait_for(
                provider.fetch(topic, niche, session), timeout=self.PROVIDER_TIMEOUT
            )
        except asyncio.TimeoutError:
            logger.warning("MultiSourceImageFetcher | %s timed out",
                           provider.__class__.__name__)
            return []
        except Exception as exc:
            logger.warning("MultiSourceImageFetcher | %s failed: %s",
                           provider.__class__.__name__, exc)
            return []

    @staticmethod
    def _normalize(r: ImageResult) -> NormalizedImageCandidate:
        if r.provider == "pixabay":
            tags = [t.strip().lower() for t in r.description.split(",") if t.strip()]
            desc = r.description.replace(",", " ")
        else:
            desc = r.description or ""
            tags = [w.lower() for w in desc.split() if len(w) > 3]
        return NormalizedImageCandidate(
            url=r.url, description=desc,
            alt_description=desc if r.provider == "unsplash" else "",
            tags=tags, source=r.provider,
        )


# ============================================================================
# MODULE 4c — IMAGE RELEVANCE FILTER
# ============================================================================

class ImageRelevanceFilter:
    """
    Score, validate, and select the best NormalizedImageCandidate.

    Scoring rubric
    ──────────────
    +3  per topic keyword match
    +2  per niche keyword match
    −5  per blocked-category term
    −3  when tags list is empty
    −8  niche required term missing (medical / education)
    −8  niche prohibited term present (medical / education)

    Acceptance threshold: score ≥ MIN_ACCEPT_SCORE.
    None return → composer uses gradient background.
    Tie-breaking: deterministic via stable_hash(topic) seed.
    """

    MIN_ACCEPT_SCORE = 2

    _BLOCKED: Tuple[str, ...] = (
        "animal","cat","dog","bird","fish","wildlife",
        "food","meal","dish","recipe","cuisine",
        "abstract","texture","pattern","geometric",
        "landscape","mountain","forest","ocean","beach",
        "flower","plant","tree","garden",
    )

    _NICHE_RULES: Dict[str, Dict[str, Tuple[str, ...]]] = {
        "medical": {
            "required": ("person","doctor","patient","health","body","medical",
                         "hospital","clinic","nurse","surgery","anatomy","human"),
            "blocked":  ("animal","dog","cat","food","scenery","landscape",
                         "flower","nature","wildlife"),
        },
        "education": {
            "required": ("student","book","study","learning","classroom","school",
                         "education","university","teacher","lecture"),
            "blocked":  ("animal","wildlife","landscape","flower","food","nature"),
        },
    }

    _NICHE_POSITIVE: Dict[str, Tuple[str, ...]] = {
        "medical":      ("medical","health","doctor","hospital","clinic",
                         "patient","nurse","surgery","anatomy"),
        "tech":         ("technology","computer","code","digital","software",
                         "screen","keyboard","programming"),
        "finance":      ("money","finance","business","investment","bank",
                         "trading","cash","economy"),
        "education":    ("study","learn","school","book","classroom",
                         "student","lecture","university"),
        "storytelling": ("story","drama","cinematic","atmosphere","scene","film"),
        "spiritual":    ("prayer","church","faith","peaceful","light","sky","serene",
                          "meditation","spiritual","sunrise","nature","calm"),
        "general":      ("background","minimal","clean","professional"),
    }

    _STOPWORDS = frozenset({"and","of","the","to","for","in","on","at","with","by",
                            "is","are","a","an","its","your","this","that",
                            "how","what","why","when","does","do"})

    def select_best(
        self,
        candidates: List[NormalizedImageCandidate],
        topic:      str,
        niche:      str,
    ) -> Optional[ImageSelectionResult]:
        if not candidates:
            logger.warning("ImageRelevanceFilter | empty pool → gradient fallback")
            return None

        topic_kws = [w.lower() for w in topic.split()
                     if w.lower() not in self._STOPWORDS and len(w) >= 3]

        scored = [(self._score(c, topic_kws, niche), c) for c in candidates]

        # Deterministic sort: (score DESC, url-hash DESC) — reproducible across runs
        random.seed(stable_hash(topic, modulo=10 ** 6))
        scored.sort(
            key=lambda t: (t[0][0], stable_hash(t[1].url, modulo=10 ** 9)),
            reverse=True,
        )

        (best_score, best_reason), best = scored[0]

        if best_score < self.MIN_ACCEPT_SCORE:
            logger.warning(
                "ImageRelevanceFilter | score=%d < threshold=%d (%s) → gradient fallback",
                best_score, self.MIN_ACCEPT_SCORE, best_reason,
            )
            return None

        logger.info("ImageRelevanceFilter | ✅ score=%d source=%s url=%s",
                    best_score, best.source, best.url)
        return {"url": best.url, "score": best_score,
                "reason": best_reason, "source": best.source}

    def _score(
        self, c: NormalizedImageCandidate, topic_kws: List[str], niche: str
    ) -> Tuple[int, str]:
        score = 0
        parts: List[str] = []
        text  = " ".join(filter(None, [c.description, c.alt_description,
                                        " ".join(c.tags)])).lower()

        topic_hits = [kw for kw in topic_kws if kw in text]
        if topic_hits:
            score += 3 * len(topic_hits)
            parts.append(f"topic({','.join(topic_hits[:3])})")

        niche_positive = self._NICHE_POSITIVE.get(niche, self._NICHE_POSITIVE["general"])
        niche_hits = [t for t in niche_positive if re.search(rf"\b{re.escape(t)}\b", text)]
        if niche_hits:
            score += 2 * len(niche_hits)
            parts.append(f"niche({','.join(niche_hits[:3])})")

        blocked = [t for t in self._BLOCKED if re.search(rf"\b{re.escape(t)}\b", text)]
        if blocked:
            score -= 5 * len(blocked)
            parts.append(f"blocked({','.join(blocked[:3])})")

        if not c.tags:
            score -= 3
            parts.append("no_tags")

        rules = self._NICHE_RULES.get(niche)
        if rules:
            req_hits = [t for t in rules["required"] if re.search(rf"\b{re.escape(t)}\b", text)]
            if not req_hits:
                score -= 8
                parts.append("required_missing")
            else:
                parts.append(f"required_ok({req_hits[0]})")
            nb = [t for t in rules["blocked"] if re.search(rf"\b{re.escape(t)}\b", text)]
            if nb:
                score -= 8
                parts.append(f"niche_blocked({','.join(nb[:2])})")

        return score, "; ".join(parts) or "no_signals"


# ============================================================================
# MODULE 5 — SCORING ENGINE
# ============================================================================

class ScoringEngine:
    """Score thumbnail hook text for click-through potential."""

    POWER_WORDS: frozenset = frozenset({
        "secret","revealed","truth","warning","urgent","breaking","shocking",
        "amazing","incredible","must","never","stop","don't","why","how",
        "proven","scientific","doctor","expert","money","rich","free",
        "limited","today","now","finally","discovered","hidden","exposed",
        "critical","danger","real","trick","hack",
    })
    GENERIC_WORDS: frozenset = frozenset({
        "video","watch","click","here","info","information","basic",
        "simple","easy","stuff","things","maybe","perhaps","some",
    })
    _NICHE_BONUS: Dict[str, List[str]] = {
        "medical":      ["doctor","health","virus","symptom","cancer","blood"],
        "finance":      ["money","rich","wealth","profit","income","invest"],
        "tech":         ["code","ai","tech","software","hack","data"],
        "education":    ["learn","study","exam","skill","grade","course"],
        "storytelling": ["story","mystery","revealed","truth","crime"],
        "spiritual":    ["faith","god","peace","truth","soul","hope"],
    }
    _HIGH_VALUE_EMOTIONS: frozenset = frozenset({"fear","curiosity","urgency"})

    @classmethod
    def compute_base_score(cls, hook: str, emotion: str, niche: str) -> int:
        score      = 0
        hook_lower = hook.lower()
        words      = hook_lower.split()

        for word in words:
            if word in cls.POWER_WORDS:
                score += 3
            elif any(pw in word for pw in cls.POWER_WORDS):
                score += 1

        wc = len(words)
        if 3 <= wc <= 5:
            score += 2
        elif wc == 1:
            score -= 1
        elif wc > 7:
            score -= 2

        if emotion.lower() in cls._HIGH_VALUE_EMOTIONS:
            score += 2
        elif emotion.lower() == "excitement":
            score += 1

        if niche in {"medical", "tech"}:
            score += 2

        for word in words:
            if word in cls.GENERIC_WORDS:
                score -= 3

        if any(re.search(rf"\b{re.escape(t)}\b", hook_lower) for t in cls._NICHE_BONUS.get(niche, [])):
            score += 2

        return max(0, score)

    @classmethod
    def score_concept(
        cls,
        concept:        ThumbnailConcept,
        niche:          str,
        adaptive_bonus: float = 0.0,
    ) -> ThumbnailConcept:
        concept.base_score     = cls.compute_base_score(concept.main_text, concept.emotion, niche)
        concept.adaptive_bonus = max(0.0, adaptive_bonus)
        return concept


# ============================================================================
# MODULE 6 — SELECTION ENGINE
# ============================================================================

class SelectionEngine:
    """Rank and select thumbnails with normalised confidence scores."""

    @classmethod
    def select_best(cls, thumbnails: List[ThumbnailMetadata]) -> Optional[SelectionResult]:
        if not thumbnails:
            return None
        ranked = sorted(thumbnails, key=lambda t: t.score, reverse=True)
        best   = ranked[0]
        if len(ranked) == 1:
            confidence = 1.0
        else:
            score_range = max(1, ranked[0].score - min(t.score for t in ranked))
            confidence  = round(min(1.0, (ranked[0].score - ranked[1].score) / score_range), 4)
        logger.info("SelectionEngine | best='%s' score=%d conf=%.3f",
                    best.hook, best.score, confidence)
        return SelectionResult(thumbnail=best, confidence=confidence, rank=1, score=best.score)

    @classmethod
    def select_ab_set(
        cls, thumbnails: List[ThumbnailMetadata], top_k: int = 3
    ) -> List[SelectionResult]:
        if not thumbnails:
            return []
        ranked    = sorted(thumbnails, key=lambda t: t.score, reverse=True)[:top_k]
        max_score = max(t.score for t in ranked)
        return [
            SelectionResult(
                thumbnail  = t,
                confidence = round(t.score / max(1, max_score), 4),
                rank       = i + 1,
                score      = t.score,
            )
            for i, t in enumerate(ranked)
        ]


# ============================================================================
# MODULE 7 — CTR OPTIMIZER  (heuristic, adaptive, ML-ready)
# ============================================================================

class CTROptimizer:
    """
    Heuristic CTR prediction and adaptive weight system.

    Modes
    ─────
    heuristic_only  dataset < 30   — fixed default weights
    adaptive        dataset ≥ 30   — weights auto-adjusted from history

    Weight update rule (adaptive mode only)
    ────────────────────────────────────────
    emotion avg > global_avg → weight += 0.05  (cap 2.0)
    emotion avg < global_avg → weight -= 0.05  (floor 0.3)

    All disk writes are atomic (tmp-file rename).
    """

    LEARNING_THRESHOLD = 30
    _STEP    = 0.05
    _FLOOR   = 0.3
    _CEILING = 2.0

    _DEFAULT_EMOTION_WEIGHTS: Dict[str, float] = {
        "fear": 1.0, "curiosity": 1.0, "urgency": 1.0,
        "excitement": 0.8, "hope": 0.6, "greed": 0.6, "mystery": 0.7,
    }
    _POSITION_WEIGHTS: Dict[str, float] = {
        "left": 1.0, "right": 0.9, "center": 0.8,
    }

    def __init__(self, storage_path: Optional[Path] = None, workspace=None) -> None:
        self._base = (
                storage_path
                or (workspace.get_logs_dir() / "thumbnails" / "ctr_optimizer" if workspace else None)
                or Path.cwd() / "thumbnails" / "ctr_optimizer"
        )
        self._base.mkdir(parents=True, exist_ok=True)
        self._weights_file = self._base / "emotion_weights.json"
        self._memory_file  = self._base / "experiment_memory.json"
        self.emotion_weights: Dict[str, float] = self._load_weights()
        self._memory: List[Dict[str, Any]]     = self._load_memory()
        logger.info("CTROptimizer | mode=%s dataset=%d",
                    self.get_mode(), len(self._memory))

    def get_mode(self) -> str:
        return "adaptive" if len(self._memory) >= self.LEARNING_THRESHOLD else "heuristic_only"

    def get_adaptive_bonus(self, concept: ThumbnailConcept, niche: str) -> float:
        return self.predict_score(concept, niche)

    def predict_score(self, concept: ThumbnailConcept, niche: str) -> float:
        ew        = self.emotion_weights.get(concept.emotion, 1.0)
        pw        = self._POSITION_WEIGHTS.get(concept.position, 0.9)
        words     = concept.main_text.lower().split()
        power_hit = sum(1 for w in words if w in ScoringEngine.POWER_WORDS)
        hs        = 1.0 + power_hit / max(1, len(words))
        freq      = self._frequency_bonus(concept.emotion, niche)
        contrast  = 0.5 if niche in {"medical", "tech", "spiritual"} else 0.0
        return round(ew * pw * hs + freq + contrast, 4)

    def record(self, record: PerformanceRecord) -> None:
        self._memory.append({
            "experiment_id": record.experiment_id,
            "hook":          record.hook,
            "emotion":       record.emotion,
            "position":      record.layout_position,
            "base_score":    record.base_score,
            "adaptive_bonus":record.adaptive_bonus,
            "score":         record.score,
            "niche":         record.niche,
            "provider":      record.image_provider,
            "timestamp":     record.timestamp,
            "ctr":           record.ctr,
        })
        self._save_memory()
        if self.get_mode() == "adaptive":
            self._adjust_weights()

    def detect_patterns(self, niche: Optional[str] = None) -> Dict[str, Any]:
        records = [r for r in self._memory if niche is None or r.get("niche") == niche]
        if not records:
            return {"dataset_size": 0, "mode": self.get_mode(),
                    "emotion_stats": {}, "niche": niche}
        emotion_map: Dict[str, List[int]] = {}
        for r in records:
            emotion_map.setdefault(r["emotion"], []).append(r.get("score", 0))
        return {
            "dataset_size": len(records),
            "mode":         self.get_mode(),
            "niche":        niche,
            "emotion_stats": {
                e: {"count": len(ss), "avg_score": round(sum(ss) / len(ss), 4)}
                for e, ss in emotion_map.items()
            },
        }

    @property
    def dataset_size(self) -> int:
        return len(self._memory)

    def _frequency_bonus(self, emotion: str, niche: str) -> float:
        niche_records = [r for r in self._memory if r.get("niche") == niche]
        if not niche_records:
            return 0.0
        matching = sum(1 for r in niche_records if r.get("emotion") == emotion)
        return min(1.0, (matching / len(niche_records)) * 2.0)

    def _adjust_weights(self) -> None:
        stats = self.detect_patterns().get("emotion_stats", {})
        if not stats:
            return
        global_avg = sum(s["avg_score"] for s in stats.values()) / max(1, len(stats))
        for emotion, s in stats.items():
            cur = self.emotion_weights.get(emotion, 1.0)
            if s["avg_score"] > global_avg:
                self.emotion_weights[emotion] = min(self._CEILING, cur + self._STEP)
            elif s["avg_score"] < global_avg:
                self.emotion_weights[emotion] = max(self._FLOOR,   cur - self._STEP)
        self._save_weights()
        logger.info("CTROptimizer | weights → %s", self.emotion_weights)

    def _load_weights(self) -> Dict[str, float]:
        if self._weights_file.exists():
            try:
                with open(self._weights_file, "r", encoding="utf-8") as f:
                    return {**self._DEFAULT_EMOTION_WEIGHTS, **json.load(f)}
            except Exception as exc:
                logger.warning("CTROptimizer: weight load failed (%s)", exc)
        return dict(self._DEFAULT_EMOTION_WEIGHTS)

    def _save_weights(self) -> None:
        _atomic_write(self._weights_file, self.emotion_weights)

    def _load_memory(self) -> List[Dict[str, Any]]:
        if self._memory_file.exists():
            try:
                with open(self._memory_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as exc:
                logger.warning("CTROptimizer: memory load failed (%s)", exc)
        return []

    def _save_memory(self) -> None:
        _atomic_write(self._memory_file, self._memory)


# ============================================================================
# MODULE 8 — METADATA LOGGER
# ============================================================================

class MetadataLogger:
    """Atomic, append-safe JSON performance log with cross-restart persistence."""

    def __init__(self, storage_path: Optional[Path] = None, workspace=None) -> None:
        self._dir = (
                storage_path
                or (workspace.get_logs_dir() / "thumbnails" / "performance_logs" if workspace else None)
                or Path.cwd() / "thumbnails" / "performance_logs"
        )
        self._dir.mkdir(parents=True, exist_ok=True)
        self._log_file = self._dir / "performance_log.json"
        self._records: List[PerformanceRecord] = self._load()
        logger.info("MetadataLogger | %d historical records loaded", len(self._records))

    def log(self, record: PerformanceRecord) -> None:
        self._records.append(record)
        self._save()
        logger.debug("MetadataLogger | %s score=%d", record.experiment_id, record.score)

    def get_by_experiment(self, experiment_id: str) -> List[PerformanceRecord]:
        return [r for r in self._records if r.experiment_id == experiment_id]

    def get_historical_patterns(self, niche: Optional[str] = None) -> Dict[str, Any]:
        records = [r for r in self._records if niche is None or r.niche == niche]
        if not records:
            return {"total_records": 0, "niche": niche}
        emotion_map: Dict[str, List[int]] = {}
        for r in records:
            emotion_map.setdefault(r.emotion, []).append(r.score)
        return {
            "total_records": len(records),
            "niche":         niche,
            "emotion_summary": {
                e: {"count": len(ss), "avg_score": round(sum(ss) / len(ss), 4)}
                for e, ss in emotion_map.items()
            },
        }

    @property
    def dataset_size(self) -> int:
        return len(self._records)

    def _load(self) -> List[PerformanceRecord]:
        if not self._log_file.exists():
            return []
        try:
            with open(self._log_file, "r", encoding="utf-8") as f:
                return [PerformanceRecord(**r) for r in json.load(f)]
        except Exception as exc:
            logger.warning("MetadataLogger: load failed (%s) — starting fresh", exc)
            return []

    def _save(self) -> None:
        _atomic_write(self._log_file, [asdict(r) for r in self._records])


# ============================================================================
# MODULE 9 — PROFESSIONAL THUMBNAIL COMPOSER  (OpenCV renderer)
# ============================================================================

class ProfessionalThumbnailComposer:
    """
    Renders attention-engineered thumbnails at YouTube-standard 1280×720.

    Pipeline (in order)
    ────────────────────
    1  _apply_dark_overlay       gradient darkening — vectorised, no per-row loop
    2  _apply_clahe_contrast     local contrast via LAB colour space
    3  _render_context_overlay   niche-specific subtle visual cues
    4  _apply_focus_blur         blur non-text regions, keep text zone sharp
    5  _render_text_with_stroke  multi-line hierarchical text + glow halo
    6  _render_attention_anchor  precision circle/arrow on highlight word
    7  _render_accent_bar        emotion-coloured bottom bar
    8  _apply_vignette           darkened edges for inward focus

    All visual parameters derived from concept.seed — zero external randomness.
    """

    WIDTH        = 1280
    HEIGHT       = 720
    JPEG_QUALITY = 92

    _EMOTION_COLORS_BGR: Dict[str, Tuple[int, int, int]] = {
        "fear":       (0,   0,   220),
        "curiosity":  (0,   140, 255),
        "urgency":    (0,   0,   200),
        "excitement": (0,   215, 255),
        "hope":       (0,   160, 60),
        "greed":      (0,   100, 10),
        "mystery":    (180, 0,   100),
    }
    _DEFAULT_BGR: Tuple[int, int, int] = (255, 255, 255)

    PRIMARY_COLORS_BGR: Dict[str, Tuple[int, int, int]] = {
        "white":  (255, 255, 255),
        "black":  (0,   0,   0),
        "yellow": (0,   255, 255),
        "orange": (0,   165, 255),
        "blue":   (255, 0,   0),
    }

    _HIGHLIGHT_PRIORITY: Tuple[str, ...] = (
        "STOP","FAIL","WRONG","NOW","DONT","NEVER",
        "WARNING","DANGER","TRUTH","REVEALED","SECRET",
        "BAD","WORST","BEST","FREE","RICH","MISS",
        "DEAD","KILL","HURT","SHOCKING","CRITICAL",
        "EXPOSED","HIDDEN","REAL","FAKE",
    )

    def __init__(self, output_dir: Optional[Path] = None, workspace=None) -> None:
        self.output_dir = (
                output_dir
                or (workspace.get_thumbnail_dir() / "output" if workspace else None)
                or Path.cwd() / "thumbnails" / "output"
        )
        self.output_dir.mkdir(parents=True, exist_ok=True)
        # Written by _render_text_with_stroke; read by _render_attention_anchor
        self._last_highlight_bbox: Optional[Tuple[int, int, int, int]] = None

    # ── Public entry point ───────────────────────────────────────────────────

    def _apply_composition_balance(self, img: np.ndarray, zone: str) -> np.ndarray:
        """
        Apply subtle dark overlay on opposite side of text placement
        to create visual balance and draw attention to text.

        Parameters:
        - img: Input image (BGR format)
        - zone: Text placement zone ("left", "right", "top", "bottom", "center")

        Returns:
        - Balanced image with subtle gradient/dark overlay
        """
        h, w, _ = img.shape

        # Create a copy for the overlay
        overlay = img.copy()

        if zone == "left":
            # Darken right side when text is on left
            cv2.rectangle(overlay, (int(w * 0.6), 0), (w, h), (0, 0, 0), -1)
            return cv2.addWeighted(img, 0.85, overlay, 0.15, 0)

        elif zone == "right":
            # Darken left side when text is on right
            cv2.rectangle(overlay, (0, 0), (int(w * 0.4), h), (0, 0, 0), -1)
            return cv2.addWeighted(img, 0.85, overlay, 0.15, 0)

        elif zone == "top":
            # Darken bottom when text is on top
            cv2.rectangle(overlay, (0, int(h * 0.6)), (w, h), (0, 0, 0), -1)
            return cv2.addWeighted(img, 0.85, overlay, 0.15, 0)

        elif zone == "bottom":
            # Darken top when text is on bottom
            cv2.rectangle(overlay, (0, 0), (w, int(h * 0.4)), (0, 0, 0), -1)
            return cv2.addWeighted(img, 0.85, overlay, 0.15, 0)

        else:  # center or unknown
            # Center text - subtle vignette on all sides
            return self._apply_vignette(img, ThumbnailConcept(
                main_text="",
                emotion="curiosity",
                position="center",
                font_scale=1.0,
                overlay_strength=0.3,
                variation_index=0,
                hook="",
                color_hex="#1a1a2e",
                seed=0
            ))

    # ── Background ────────────────────────────────────────────────────────────

    async def _acquire_background(
        self, url: Optional[str], concept: ThumbnailConcept
    ) -> np.ndarray:
        if url:
            img = await self._download_image(url)
            if img is not None:
                return img
        return self._gradient_background(concept.color_hex)

    async def _download_image(self, url: str) -> Optional[np.ndarray]:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                    if resp.status == 200:
                        raw = await resp.read()
                        arr = np.frombuffer(raw, np.uint8)
                        return cv2.imdecode(arr, cv2.IMREAD_COLOR)
        except Exception as exc:
            logger.error("Composer._download_image: %s", exc)
        return None

    def _gradient_background(self, color_hex: str) -> np.ndarray:
        h = color_hex.lstrip("#")
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        img = np.zeros((self.HEIGHT, self.WIDTH, 3), dtype=np.uint8)
        for y in range(self.HEIGHT):
            t      = y / self.HEIGHT
            img[y] = (int(b*(1-t)+40*t), int(g*(1-t)+20*t), int(r*(1-t)+20*t))
        return img

    # ── Effect pipeline ───────────────────────────────────────────────────────

    def _apply_dark_overlay(
        self, img: np.ndarray, concept: ThumbnailConcept
    ) -> np.ndarray:
        """
        Graduated overlay: light at top, heavy at text zone (bottom 40%).
        Fully vectorised — no per-row Python loop.
        """
        s     = concept.overlay_strength
        black = np.zeros_like(img)
        top   = int(self.HEIGHT * 0.4)
        mid   = int(self.HEIGHT * 0.6)
        result = img.copy()
        result[:top]    = cv2.addWeighted(result[:top],    1 - s*0.5, black[:top],    s*0.5, 0)
        result[top:mid] = cv2.addWeighted(result[top:mid], 1 - s*0.8, black[top:mid], s*0.8, 0)
        result[mid:]    = cv2.addWeighted(result[mid:],    1 - s*1.5, black[mid:],    s*1.5, 0)
        return result

    @staticmethod
    def _apply_clahe_contrast(img: np.ndarray) -> np.ndarray:
        lab     = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        clahe   = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        return cv2.cvtColor(cv2.merge((clahe.apply(l), a, b)), cv2.COLOR_LAB2BGR)

    def _render_context_overlay(
        self, img: np.ndarray, topic: str, concept: ThumbnailConcept
    ) -> np.ndarray:
        topic_lower  = topic.lower()
        niche = next((n for n, kws in NicheDetector.NICHE_KEYWORDS.items()
                      if any(re.search(rf"\b{re.escape(kw)}\b", topic_lower) for kw in kws)), "general")
        pattern_type = stable_hash(f"context_{concept.seed}", modulo=5)
        overlay      = np.zeros_like(img, dtype=np.uint8)

        if niche == "education" and pattern_type < 3:
            for y in range(0, self.HEIGHT, 40):
                if y > self.HEIGHT * 0.4:
                    cv2.line(overlay, (0, y), (self.WIDTH, y), (200, 200, 200), 1)
        elif niche == "medical" and pattern_type < 3:
            cx, cy = self.WIDTH // 2, self.HEIGHT // 2
            cv2.line(overlay, (cx-60, cy), (cx+60, cy), (180, 100, 100), 2)
            cv2.line(overlay, (cx, cy-60), (cx, cy+60), (180, 100, 100), 2)
        elif niche == "tech" and pattern_type < 3:
            for x in range(0, self.WIDTH, 80):
                cv2.line(overlay, (x, 0), (x, self.HEIGHT), (100, 100, 150), 1)
            for y in range(0, self.HEIGHT, 80):
                cv2.line(overlay, (0, y), (self.WIDTH, y), (100, 100, 150), 1)
        elif niche == "finance" and pattern_type < 2:
            for i in range(-self.HEIGHT, self.WIDTH, 60):
                cv2.line(overlay, (i, 0), (i+self.HEIGHT, self.HEIGHT), (150, 150, 100), 1)

        return cv2.addWeighted(img, 1-0.12, overlay, 0.12, 0)

    def _choose_text_style(self, text: str):
        import random

        styles = [
            {"primary": (255, 255, 255), "accent": (0, 255, 255)},  # white + cyan
            {"primary": (255, 255, 0), "accent": (255, 0, 255)},  # yellow + pink
            {"primary": (0, 255, 0), "accent": (255, 255, 255)},  # green + white
            {"primary": (255, 255, 255), "accent": (255, 165, 0)},  # white + orange
            {"primary": (200, 200, 255), "accent": (138, 43, 226)},  # indigo vibe
            {"primary": (255, 255, 255), "accent": (0, 0, 0)},  # white + black
        ]

        return random.choice(styles)

    def _clean_text(self, text: str) -> str:
        """
        Cleans text to prevent broken rendering like:
        - you??re
        - Belie???
        - weird unicode artifacts
        """

        if not text:
            return ""

        # Normalize quotes
        text = text.replace("’", "'").replace("“", '"').replace("”", '"')

        # Remove non-ascii garbage
        text = text.encode("ascii", "ignore").decode("ascii")

        import re

        # Keep only safe characters
        text = re.sub(r"[^A-Za-z0-9:,'!? ]+", "", text)

        # Collapse spaces
        text = re.sub(r"\s+", " ", text).strip()

        return text.upper()

    def _split_text_hierarchy(self, text: str):
        words = text.split()

        if len(words) <= 3:
            return [text]

        mid = len(words) // 2
        return [
            " ".join(words[:mid]),
            " ".join(words[mid:])
        ]

    def _apply_focus_blur(
        self, img: np.ndarray, concept: ThumbnailConcept
    ) -> np.ndarray:
        h, w = img.shape[:2]
        mask = np.zeros((h, w), dtype=np.uint8)
        top  = int(h * 0.55)
        if concept.position == "left":
            x0, x1 = 0, int(w * 0.6)
        elif concept.position == "right":
            x0, x1 = int(w * 0.4), w
        else:
            x0, x1 = int(w * 0.2), int(w * 0.8)
        cv2.rectangle(mask, (x0, top), (x1, h), 255, -1)
        blurred = cv2.GaussianBlur(img, (21, 21), 0)
        sharp   = cv2.bitwise_and(img,     img,     mask=mask)
        soft    = cv2.bitwise_and(blurred, blurred, mask=cv2.bitwise_not(mask))
        return cv2.add(sharp, soft)

    def _apply_vignette(
        self, img: np.ndarray, concept: ThumbnailConcept
    ) -> np.ndarray:
        rows, cols = img.shape[:2]
        kx   = cv2.getGaussianKernel(cols, cols * 0.4)
        ky   = cv2.getGaussianKernel(rows, rows * 0.4)
        mask = (ky * kx.T) / (ky * kx.T).max()
        s    = 0.3 + (concept.seed % 3) / 10.0
        mask = 1.0 - mask * s
        for i in range(3):
            img[:, :, i] = (img[:, :, i] * mask).clip(0, 255).astype(np.uint8)
        return img

    def _apply_composition_balance(self, img: np.ndarray, zone: str) -> np.ndarray:
        """
        Apply subtle dark overlay on opposite side of text placement
        to create visual balance and draw attention to text.

        Parameters:
        - img: Input image (BGR format)
        - zone: Text placement zone ("left", "right", "top", "bottom", "center")

        Returns:
        - Balanced image with subtle gradient/dark overlay
        """
        h, w, _ = img.shape

        # Create a copy for the overlay
        overlay = img.copy()

        if zone == "left":
            # Darken right side when text is on left
            cv2.rectangle(overlay, (int(w * 0.6), 0), (w, h), (0, 0, 0), -1)
            return cv2.addWeighted(img, 0.85, overlay, 0.15, 0)

        elif zone == "right":
            # Darken left side when text is on right
            cv2.rectangle(overlay, (0, 0), (int(w * 0.4), h), (0, 0, 0), -1)
            return cv2.addWeighted(img, 0.85, overlay, 0.15, 0)

        elif zone == "top":
            # Darken bottom when text is on top
            cv2.rectangle(overlay, (0, int(h * 0.6)), (w, h), (0, 0, 0), -1)
            return cv2.addWeighted(img, 0.85, overlay, 0.15, 0)

        elif zone == "bottom":
            # Darken top when text is on bottom
            cv2.rectangle(overlay, (0, 0), (w, int(h * 0.4)), (0, 0, 0), -1)
            return cv2.addWeighted(img, 0.85, overlay, 0.15, 0)

        else:  # center or unknown
            # Center text - subtle vignette on all sides
            return self._apply_vignette(img, ThumbnailConcept(
                main_text="",
                emotion="curiosity",
                position="center",
                font_scale=1.0,
                overlay_strength=0.3,
                variation_index=0,
                hook="",
                color_hex="#1a1a2e",
                seed=0
            ))

    # ── Text rendering ────────────────────────────────────────────────────────

    def _render_modern_text(self, img, concept):
        import cv2

        text = self._clean_text(concept.main_text)  # 🔥 ADD THIS LINE
        lines = self._split_text_hierarchy(text)
        style = self._choose_text_style(text)

        # HARD LIMIT - prevents garbage thumbnails
        if len(lines) > 2:
            lines = lines[:2]

        h, w, _ = img.shape
        y = int(h * 0.65)

        font = cv2.FONT_HERSHEY_DUPLEX
        max_width = int(w * 0.85)

        for i, line in enumerate(lines):
            scale = 2.4 if i == 0 else 2.8
            thickness = 6 if i == 0 else 8

            # Auto scale down
            while True:
                (tw, th), _ = cv2.getTextSize(line, font, scale, thickness)
                if tw <= max_width or scale <= 1.2:
                    break
                scale -= 0.1

            x = (w - tw) // 2

            # Shadow
            cv2.putText(img, line, (x + 4, y + 4),
                        font, scale, (0, 0, 0), thickness + 2, cv2.LINE_AA)

            # Main text
            color = style["primary"] if i == 0 else style["accent"]
            cv2.putText(img, line, (x, y),
                        font, scale, color, thickness, cv2.LINE_AA)

            y += th + 30

        return img

    def _render_text_with_stroke(
            self, img: np.ndarray, concept: ThumbnailConcept
    ) -> np.ndarray:
        """
        Multi-line, hierarchical text renderer.
        """
        zone = "bottom"
        face_data = getattr(self, "_face_data", {})

        if isinstance(face_data, dict):
            faces = face_data.get("faces", [])
        elif isinstance(face_data, list):
            faces = face_data
        else:
            faces = []

        if faces:
            zone = self._compute_safe_text_zone(faces)

        text = self._clean_text(concept.main_text)
        words = text.upper().split()

        # Use safe truncation instead of hard slice
        words = self._safe_truncate(words, max_words=6)

        # Add padding for very short hooks
        if len(words) == 1:
            words = words + ["NOW", "WATCH"]
        elif len(words) == 2:
            words = words + ["NOW"]

    def _safe_truncate(self, words, max_words=6):
        if len(words) <= max_words:
            return words
        return words[:max_words]

        hl_word, hl_idx = self._detect_highlight_word(words)
        text_zone = img[int(self.HEIGHT * 0.55):, :]
        base_color = self._pick_text_color(text_zone)
        accent_color = self._EMOTION_COLORS_BGR.get(concept.emotion, self._DEFAULT_BGR)

        font = cv2.FONT_HERSHEY_SIMPLEX
        total_chars = sum(len(w) for w in words)
        base_scale = concept.font_scale
        if total_chars > 18:
            base_scale = min(base_scale, 2.3)
        if total_chars > 22:
            base_scale = min(base_scale, 2.0)
        base_scale = round(base_scale, 2)

        hl_scale = round(base_scale * 1.3, 2)
        base_thick = 7
        hl_thick = 9
        stroke_r = 4
        word_gap = int(base_scale * 14)
        margin = 80

        lines = self._balance_lines(words, font, base_scale, base_thick, concept)
        n_lines = len(lines)
        (_, ref_h), _ = cv2.getTextSize("A", font, hl_scale, hl_thick)
        line_pitch = int(ref_h * 1.60) + 10

        if zone == "top":
            start_y = margin + line_pitch
        elif zone == "center":
            start_y = int(self.HEIGHT * 0.5)
        else:
            start_y = (self.HEIGHT - margin) - (n_lines - 1) * line_pitch

        global_idx = 0
        for li, line_words in enumerate(lines):
            line_y = start_y + li * line_pitch

            # 1. Compute width FIRST
            line_w = 0
            for idx_in_line, w in enumerate(line_words):
                is_hl = (global_idx + idx_in_line == hl_idx)
                ws, wt = (hl_scale, hl_thick) if is_hl else (base_scale, base_thick)
                (ww, _), _ = cv2.getTextSize(w, font, ws, wt)
                line_w += ww
            line_w += word_gap * max(0, len(line_words) - 1)

            # 2. Compute X position
            if concept.position == "left":
                line_x = margin
            elif concept.position == "right":
                line_x = max(margin, self.WIDTH - line_w - margin)
            else:
                line_x = max(margin, (self.WIDTH - line_w) // 2)
            line_x = max(margin, min(line_x, self.WIDTH - line_w - margin))

            # 3. Face avoidance AFTER width/position known
            faces = getattr(self, "_face_data", {}).get("faces", [])

            if faces:
                if self._intersects_face(line_x, line_y - line_pitch, line_w, line_pitch, faces):

                    # Try alternative zones
                    if zone == "top":
                        line_y = int(self.HEIGHT * 0.75)
                    elif zone == "bottom":
                        line_y = int(self.HEIGHT * 0.25)
                    elif zone == "left":
                        line_x = int(self.WIDTH * 0.65)
                    elif zone == "right":
                        line_x = int(self.WIDTH * 0.1)

            cursor = line_x
            for w in line_words:
                is_hl = (global_idx == hl_idx)
                ws = hl_scale if is_hl else base_scale
                wt = hl_thick if is_hl else base_thick
                (ww, wh), _ = cv2.getTextSize(w, font, ws, wt)

                # Multi-directional black stroke
                for dx in range(-stroke_r, stroke_r + 1):
                    for dy in range(-stroke_r, stroke_r + 1):
                        if dx or dy:
                            cv2.putText(img, w, (cursor + dx, line_y + dy),
                                        font, ws, (0, 0, 0), wt + 3, cv2.LINE_AA)
                # Drop shadow
                cv2.putText(img, w, (cursor + 4, line_y + 4),
                            font, ws, (0, 0, 0), wt, cv2.LINE_AA)

                if is_hl:
                    img = self._render_word_glow(img, w, cursor, line_y,
                                                 font, ws, accent_color, wt)
                    cv2.putText(img, w, (cursor, line_y),
                                font, ws, accent_color, wt, cv2.LINE_AA)
                    self._last_highlight_bbox = (
                        cursor + ww // 2,
                        line_y - wh // 2,
                        ww, wh,
                    )
                else:
                    cv2.putText(img, w, (cursor, line_y),
                                font, ws, base_color, wt, cv2.LINE_AA)

                cursor += ww + word_gap
                global_idx += 1

        logger.debug("Composer._render_text_with_stroke | lines=%d hl='%s' bbox=%s",
                     n_lines, hl_word, self._last_highlight_bbox)
        return img

    def _intersects_face(self, x, y, w, h, faces):
        for f in faces:
            f = self._expand_face_box(f)

            if (
                    x < f["x"] + f["w"] and
                    x + w > f["x"] and
                    y < f["y"] + f["h"] and
                    y + h > f["y"]
            ):
                return True
        return False

    def _compute_safe_text_zone(self, face_data: dict):
        """
        Decide safe region for text AND expand face zones (padding).
        """

        if not face_data.get("face_detected"):
            return "bottom"

        faces = face_data.get("faces", [])

        if not faces:
            return "bottom"

        # 🔥 Expand face regions (padding)
        padded_faces = []
        for f in faces:
            pad_w = int(f["w"] * 0.6)
            pad_h = int(f["h"] * 0.6)

            padded_faces.append({
                "x1": max(0, f["x"] - pad_w),
                "y1": max(0, f["y"] - pad_h),
                "x2": min(self.WIDTH, f["x"] + f["w"] + pad_w),
                "y2": min(self.HEIGHT, f["y"] + f["h"] + pad_h),
                "cy": f["cy"]
            })

        # 🔥 Determine average vertical face position
        avg_y = sum(f["cy"] for f in faces) / len(faces)

        # 🔥 Zone decision
        if avg_y > self.HEIGHT * 0.6:
            return "top"

        if avg_y < self.HEIGHT * 0.4:
            return "bottom"

        return "bottom"

    def _render_wrapped_text(
        self,
        img:            np.ndarray,
        text:           str,
        concept:        ThumbnailConcept,
        font:           int,
        base_scale:     float,
        base_thickness: int,
        stroke:         int,
        margin:         int,
    ) -> np.ndarray:
        """Overflow fallback: word-wrapped, adaptive colour, LINE_AA throughout."""
        words   = text.split()
        lines:  List[str] = []
        current: List[str] = []
        max_w   = self.WIDTH - margin * 2
        scale   = round(base_scale * 0.78, 2)
        thick   = max(4, base_thickness - 2)

        for word in words:
            test = " ".join(current + [word])
            (tw, _), _ = cv2.getTextSize(test, font, scale, thick)
            if tw <= max_w:
                current.append(word)
            else:
                if current:
                    lines.append(" ".join(current))
                current = [word]
        if current:
            lines.append(" ".join(current))
        lines = lines[:3]

        base_color = self._pick_text_color(img[int(self.HEIGHT * 0.55):, :])
        (_, rh), _ = cv2.getTextSize("A", font, scale, thick)
        pitch      = int(rh * 1.55) + 8
        start_y    = self.HEIGHT - margin - (len(lines) - 1) * pitch

        for i, line in enumerate(lines):
            (tw, _), _ = cv2.getTextSize(line, font, scale, thick)
            ly = start_y + i * pitch
            if concept.position == "left":
                x = margin
            elif concept.position == "right":
                x = max(margin, self.WIDTH - tw - margin)
            else:
                x = max(margin, (self.WIDTH - tw) // 2)
            x = max(margin, min(x, self.WIDTH - tw - margin))

            for dx in range(-stroke, stroke + 1):
                for dy in range(-stroke, stroke + 1):
                    if dx or dy:
                        cv2.putText(img, line, (x+dx, ly+dy),
                                    font, scale, (0,0,0), thick+2, cv2.LINE_AA)
            cv2.putText(img, line, (x+3, ly+3), font, scale, (0,0,0), thick, cv2.LINE_AA)
            color = self._EMOTION_COLORS_BGR.get(concept.emotion, base_color)
            cv2.putText(img, line, (x, ly), font, scale, color, thick, cv2.LINE_AA)
        return img

    def _render_attention_anchor(
        self, img: np.ndarray, concept: ThumbnailConcept
    ) -> np.ndarray:
        """
        Circle or directional arrow — precisely aligned to highlight word bbox.
        Falls back to zone placement when no bbox is available.
        anchor_type = stable_hash("anchor_" + str(seed)) % 2
        0 → double-ring circle
        1 → directional arrow from uncrowded canvas side
        """
        color       = self._EMOTION_COLORS_BGR.get(concept.emotion, self._DEFAULT_BGR)
        anchor_type = stable_hash(f"anchor_{concept.seed}", modulo=2)
        bbox        = self._last_highlight_bbox

        if bbox is not None:
            cx, cy, ww, wh = bbox
            radius = max(ww // 2, wh // 2) + 24
            if anchor_type == 0:
                cv2.circle(img, (cx, cy), radius+10, color, 5, cv2.LINE_AA)
                cv2.circle(img, (cx, cy), radius-6,  color, 2, cv2.LINE_AA)
            else:
                hw, hh = ww//2, wh//2
                if concept.position == "left":
                    p0, p1 = (cx+hw+100, cy), (cx+hw+22, cy)
                elif concept.position == "right":
                    p0, p1 = (cx-hw-100, cy), (cx-hw-22, cy)
                else:
                    p0, p1 = (cx, cy-hh-90), (cx, cy-hh-20)
                cv2.arrowedLine(img, p0, p1, color, 8, cv2.LINE_AA, tipLength=0.35)
        else:
            fy = self.HEIGHT - 175
            if concept.position == "left":
                cx = self.WIDTH - 150
            elif concept.position == "right":
                cx = 150
            else:
                cx = (self.WIDTH - 150) if (concept.seed % 2 == 0) else 150
            if anchor_type == 0:
                cv2.circle(img, (cx, fy), 46, color, 5, cv2.LINE_AA)
                cv2.circle(img, (cx, fy), 30, color, 2, cv2.LINE_AA)
            else:
                d  = 1 if cx < self.WIDTH // 2 else -1
                cv2.arrowedLine(img, (cx-d*85, fy), (cx-d*20, fy),
                                color, 8, cv2.LINE_AA, tipLength=0.35)
        return img

    def _render_accent_bar(
        self, img: np.ndarray, concept: ThumbnailConcept
    ) -> np.ndarray:
        color = self._EMOTION_COLORS_BGR.get(concept.emotion, self._DEFAULT_BGR)
        bar_h = 10
        bar_y = self.HEIGHT - bar_h
        cv2.rectangle(img, (0, bar_y), (self.WIDTH, self.HEIGHT), color, -1)
        cap_h = bar_h * 5
        cv2.line(img, (0, bar_y-cap_h), (0, self.HEIGHT), color, 4, cv2.LINE_AA)
        cv2.line(img, (self.WIDTH-1, bar_y-cap_h),
                 (self.WIDTH-1, self.HEIGHT), color, 4, cv2.LINE_AA)
        return img

    # ── Text helpers ──────────────────────────────────────────────────────────

    def _detect_highlight_word(self, words: List[str]) -> Tuple[str, int]:
        priority = set(self._HIGHLIGHT_PRIORITY)
        for i, w in enumerate(words):
            if w.upper().replace("'", "") in priority:
                return w, i
        longest = max(range(len(words)), key=lambda i: len(words[i]))
        if len(words[longest]) >= 4:
            return words[longest], longest
        return words[-1], len(words) - 1

    def _get_attention_zone(self, face_data):
        """
        Decide BEST place for text based on face position.
        """

        if not face_data or not face_data.get("faces"):
            return "center"

        face = face_data["faces"][0]  # main face
        pos = face.get("position", "center")

        if pos == "left":
            return "right"  # text opposite face
        elif pos == "right":
            return "left"
        else:
            # face center → push text top or bottom
            return "top"

    def _expand_face_box(self, face, padding=40):
        return {
            "x": face["x"] - padding,
            "y": face["y"] - padding,
            "w": face["w"] + padding * 2,
            "h": face["h"] + padding * 2,
        }

    def _balance_lines(
        self,
        words:     List[str],
        font:      int,
        scale:     float,
        thickness: int,
        concept:   ThumbnailConcept,
    ) -> List[List[str]]:
        """Split into 2 balanced lines minimising pixel-width difference."""
        n = len(words)
        if n <= 2:
            return [words]
        gap = int(scale * 14)

        def _px(ws: List[str]) -> int:
            return (sum(cv2.getTextSize(w, font, scale, thickness)[0][0] for w in ws)
                    + gap * (len(ws) - 1))

        best_split, best_diff = None, float("inf")
        for sp in range(1, n):
            l1, l2 = words[:sp], words[sp:]
            if len(l1) > 3 or len(l2) > 3:
                continue
            diff = abs(_px(l1) - _px(l2))
            if diff < best_diff or (diff == best_diff and concept.seed % 2 == 0):
                best_diff, best_split = diff, sp

        if best_split is not None:
            return [words[:best_split], words[best_split:]]
        mid = n // 2
        return [words[:mid], words[mid:]]

    def _pick_text_color(self, region: np.ndarray) -> Tuple[int, int, int]:
        try:
            if region is None or region.size == 0:
                return self.PRIMARY_COLORS_BGR["white"]
            brightness = float(np.mean(cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)))
        except Exception:
            return self.PRIMARY_COLORS_BGR["white"]
        return (20, 20, 20) if brightness > 175 else self.PRIMARY_COLORS_BGR["white"]

    def _render_word_glow(
        self,
        img:       np.ndarray,
        word:      str,
        x:         int,
        y:         int,
        font:      int,
        scale:     float,
        color:     Tuple[int, int, int],
        thickness: int,
    ) -> np.ndarray:
        """Blur-blend glow halo. Sharp word is drawn AFTER this call."""
        glow = np.zeros_like(img, dtype=np.uint8)
        cv2.putText(glow, word, (x, y), font, scale, color, thickness+10, cv2.LINE_AA)
        return cv2.addWeighted(img, 1.0, cv2.GaussianBlur(glow, (31, 31), 0), 0.55, 0)


    async def compose_thumbnail(
        self,
        background_url: Optional[str],
        concept,
        topic: str,
        image_provider: str = "unknown",
    ):
        """
        Public entry point called by ProfessionalThumbnailEngine.generate_thumbnails().

        Downloads (or generates gradient) background, runs the full rendering
        pipeline, saves JPEG, and returns (filepath, meta_dict).

        Returns
        -------
        (str | None, dict)
            filepath  — absolute path to the saved JPEG, or None on failure
            meta      — dict with at least 'generation_time_ms'
        """
        import time as _time
        import re as _re
        import aiohttp as _aiohttp

        _t0 = _time.perf_counter()

        try:
            # ── 1. Acquire background image ──────────────────────────────────
            bg_img = None

            if background_url and background_url.startswith("http"):
                try:
                    _to = _aiohttp.ClientTimeout(total=15, connect=5)
                    _ua = (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/124.0.0.0 Safari/537.36"
                    )
                    async with _aiohttp.ClientSession() as _sess:
                        async with _sess.get(
                            background_url,
                            headers={"User-Agent": _ua},
                            timeout=_to,
                        ) as _resp:
                            if _resp.status == 200:
                                _raw = await _resp.read()
                                import numpy as _np
                                import cv2 as _cv2
                                _arr = _np.frombuffer(_raw, dtype=_np.uint8)
                                bg_img = _cv2.imdecode(_arr, _cv2.IMREAD_COLOR)
                except Exception as _dl_err:
                    logger.warning(
                        "compose_thumbnail: background download failed (%s) — using gradient",
                        _dl_err,
                    )

            if bg_img is None:
                # Gradient fallback — colour driven by concept emotion
                _color_map = {
                    "fear": "#1a0000", "urgency": "#1a0a00",
                    "curiosity": "#000d1a", "hope": "#001a0d",
                    "excitement": "#1a1000", "mystery": "#0d001a",
                }
                _hex = _color_map.get(getattr(concept, "emotion", ""), "#1a1a2e")
                bg_img = self._gradient_background(_hex)

            import cv2
            import numpy as np

            # ── 2. Resize to YouTube thumbnail dimensions ─────────────────────
            composed = cv2.resize(bg_img, (self.WIDTH, self.HEIGHT))

            # ── 3. Full rendering pipeline ────────────────────────────────────
            composed = self._apply_dark_overlay(composed, concept)
            composed = self._apply_clahe_contrast(composed)
            composed = self._render_context_overlay(composed, topic, concept)
            self._face_data = {}            # no face detector here — safe default
            composed = self._apply_focus_blur(composed, concept)

            _emotion = getattr(concept, "emotion", "neutral")
            if _emotion in ("fear", "urgency"):
                composed = self._render_text_with_stroke(composed, concept)
            elif _emotion in ("curiosity", "hope"):
                composed = self._render_modern_text(composed, concept)
            else:
                composed = self._render_text_with_stroke(composed, concept)

            import random as _random
            _rng = _random.Random(getattr(concept, "seed", 0))
            if _rng.random() < 0.3:
                composed = self._render_attention_anchor(composed, concept)
            if _rng.random() < 0.3:
                composed = self._render_accent_bar(composed, concept)

            composed = self._apply_vignette(composed, concept)

            # ── 4. Save output ────────────────────────────────────────────────
            _slug = _re.sub(r"[^\w]", "_", getattr(concept, "main_text", topic))[:30]
            _seed_val = getattr(concept, "seed", 0)
            _filename = f"{_slug}_{_seed_val % 9999:04d}_v{getattr(concept, 'variation_index', 0)}.jpg"
            _out_path = self.output_dir / _filename

            _ok = cv2.imwrite(
                str(_out_path),
                composed,
                [cv2.IMWRITE_JPEG_QUALITY, self.JPEG_QUALITY],
            )

            if not _ok:
                logger.error("compose_thumbnail: imwrite failed → %s", _out_path)
                return None, {"generation_time_ms": 0.0}

            _elapsed_ms = (_time.perf_counter() - _t0) * 1000
            logger.info(
                "compose_thumbnail: ✅ %s (%.0f ms) | provider=%s emotion=%s",
                _filename, _elapsed_ms, image_provider, _emotion,
            )
            return str(_out_path), {"generation_time_ms": _elapsed_ms}

        except Exception as _exc:
            logger.error("compose_thumbnail: pipeline failed — %s", _exc)
            return None, {"generation_time_ms": 0.0}

# ============================================================================
# PIPELINE ORCHESTRATOR — PROFESSIONAL THUMBNAIL ENGINE
# ============================================================================

class ProfessionalThumbnailEngine:
    """
    Orchestrates the complete pipeline from topic to ranked ThumbnailMetadata.

    Steps
    ─────
    1  NicheDetector
    2  HookEngine
    3  ThumbnailStrategy
    4  MultiSourceImageFetcher + ImageRelevanceFilter  (replaces single provider)
    5  ScoringEngine + CTROptimizer
    6  ProfessionalThumbnailComposer
    7  MetadataLogger + CTROptimizer.record
    """
    GENERIC_PHRASES = [
        "you need to know",
        "this will shock you",
        "stop doing this",
        "must watch",
        "you won't believe"
    ]

    def __init__(
            self,
            storage_path: Optional[Path] = None,
            output_dir: Optional[Path] = None,
            workspace=None,
    ) -> None:
        base = (
                storage_path
                or (workspace.get_logs_dir() / "thumbnails" if workspace else None)
                or Path.cwd() / "thumbnails"
        )

        # Legacy selector preserved for any external call-sites
        self._image_selector = ImageProviderSelector()

        # Active multi-provider pipeline
        self._multi_fetcher = MultiSourceImageFetcher()
        self._image_filter = ImageRelevanceFilter()

        self._composer = ProfessionalThumbnailComposer(
            output_dir=output_dir or (workspace.get_thumbnail_dir() / "output" if workspace else base / "output")
        )
        self._scoring_engine = ScoringEngine()
        self._selection_engine = SelectionEngine()
        self._ctr_optimizer = CTROptimizer(storage_path=base / "ctr_optimizer")
        self._metadata_logger = MetadataLogger(storage_path=base / "performance_logs")
        self.hook_generator = HookGenerator()
        self.hook_scorer = HookScorer()
        self.emotion_engine = EmotionEngine()
        self.image_scorer = ImageScorer()
        self.face_detector = FaceDetector()
        self.thumbnail_scorer = ThumbnailScorer()



    @staticmethod
    def _make_experiment_id(topic: str) -> str:
        date_str = datetime.now(timezone.utc).strftime("%Y%m%d")
        return hashlib.md5(f"{topic}_{date_str}".encode()).hexdigest()[:12]

    def _is_hook_relevant(self, hook: str, topic: str) -> bool:
        """Check if hook shares at least one word with topic."""
        topic_words = set(topic.lower().split())
        hook_words = set(hook.lower().split())
        return len(topic_words & hook_words) >= 1

    async def generate_thumbnails(
        self,
        topic:          str,
        script:         str = "",
        niche:          Optional[str] = None,
        count:          int = 3,
        video_path:     Optional[str] = None,
        external_hooks: Optional[List[Dict[str, str]]] = None,
    ) -> List[ThumbnailMetadata]:
        topic = topic.strip()
        if not topic:
            raise ValueError("generate_thumbnails: 'topic' must be non-empty")
        count = max(1, min(count, 5))

        logger.info("━━━ PIPELINE START | topic='%s' count=%d ━━━", topic, count)

        detected_niche = niche or NicheDetector.detect(topic, script)
        logger.info("[1/7] NicheDetector → '%s'", detected_niche)

        if external_hooks:
            hooks = HookEngine.validate_external_hooks(external_hooks)[:count]
        else:
            hooks = HookEngine.generate_hooks(topic, detected_niche, count=count)
        if not hooks:
            logger.error("Pipeline aborted: no valid hooks")
            return []
        logger.info("[2/7] HookEngine → %d hooks", len(hooks))

        concepts = ThumbnailStrategy.generate_concepts(topic, detected_niche, hooks, count=count)
        logger.info("[3/7] ThumbnailStrategy → %d concepts", len(concepts))

        candidates = await self._multi_fetcher.fetch_all(topic, detected_niche)
        selected   = self._image_filter.select_best(candidates, topic, detected_niche)
        if selected:
            background_url = selected["url"]
            provider_name  = selected["source"]
            logger.info("[4/7] ImagePipeline → score=%d source=%s",
                        selected["score"], selected["source"])
        else:
            background_url = None
            provider_name  = "gradient_fallback"
            logger.warning("[4/7] ImagePipeline → no valid image, gradient fallback")

        for concept in concepts:
            bonus = self._ctr_optimizer.get_adaptive_bonus(concept, detected_niche)
            self._scoring_engine.score_concept(concept, detected_niche, bonus)
        logger.info("[5/7] ScoringEngine → scored %d concepts", len(concepts))

        experiment_id = self._make_experiment_id(topic)
        thumbnails: List[ThumbnailMetadata] = []

        for concept in concepts:
            logger.info("  ▸ Composing v%d: '%s' (%s)",
                        concept.variation_index, concept.main_text, concept.emotion)
            filepath, composer_meta = await self._composer.compose_thumbnail(
                background_url=background_url,
                concept=concept,
                topic=topic,
                image_provider=provider_name,
            )
            if not filepath:
                continue

            ctr_prediction = self._ctr_optimizer.predict_score(concept, detected_niche)

            metadata = ThumbnailMetadata(
                topic          = topic,
                hook           = concept.main_text,
                emotion        = concept.emotion,
                base_score     = concept.base_score,
                adaptive_bonus = concept.adaptive_bonus,
                variation      = concept.variation_index,
                niche          = detected_niche,
                image_provider = provider_name,
                filepath       = filepath,
                concept        = {
                    "main_text":        concept.main_text,
                    "emotion":          concept.emotion,
                    "position":         concept.position,
                    "font_scale":       concept.font_scale,
                    "overlay_strength": concept.overlay_strength,
                    "seed":             concept.seed,
                },
                experiment_id  = experiment_id,
                ctr_prediction = ctr_prediction,
            )
            thumbnails.append(metadata)

            perf = PerformanceRecord(
                experiment_id     = experiment_id,
                topic             = topic,
                variation         = concept.variation_index,
                hook              = concept.main_text,
                emotion           = concept.emotion,
                layout_position   = concept.position,
                base_score        = concept.base_score,
                adaptive_bonus    = concept.adaptive_bonus,
                ctr_prediction    = ctr_prediction,
                image_provider    = provider_name,
                filepath          = filepath,
                generation_time_ms= composer_meta.get("generation_time_ms", 0.0),
                niche             = detected_niche,
                timestamp         = _utcnow(),
            )
            self._metadata_logger.log(perf)
            self._ctr_optimizer.record(perf)

        logger.info("━━━ PIPELINE END | %d thumbnails | exp=%s | mode=%s ━━━",
                    len(thumbnails), experiment_id, self._ctr_optimizer.get_mode())
        return thumbnails

    # ── STEP 1 helper ────────────────────────────────────────────────────────
    def _get_background_images(
        self,
        topic: str,
        niche: Optional[str] = None,
    ) -> List[str]:
        """
        Fetch remote images via the multi-source pipeline and cache them as
        local JPEG files.  Returns a list of absolute local file paths.

        Gracefully returns [] on any network or event-loop failure so that
        callers can detect the empty result and bail early.
        """
        import urllib.request

        effective_niche = niche or NicheDetector.detect(topic)
        candidates: List[NormalizedImageCandidate] = []

        try:
            try:
                loop = asyncio.get_event_loop()
            except RuntimeError:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)

            if loop.is_running():
                # Already inside an async context (e.g. Jupyter / FastAPI).
                # Spawning a fresh loop in a thread avoids the "cannot run
                # nested event loop" error.
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    candidates = pool.submit(
                        asyncio.run,
                        self._multi_fetcher.fetch_all(topic, effective_niche),
                    ).result(timeout=30)
            else:
                candidates = loop.run_until_complete(
                    self._multi_fetcher.fetch_all(topic, effective_niche)
                )
        except Exception as exc:
            logger.warning("_get_background_images: fetch failed — %s", exc)
            return []

        bg_cache = self._composer.output_dir / "bg_cache"
        bg_cache.mkdir(parents=True, exist_ok=True)

        topic_slug = re.sub(r"[^\w]", "_", topic)[:20]   # pre-computed — no backslash inside f-string

        paths: List[str] = []
        for cand in candidates[:5]:          # cap at 5 images
            try:
                fname = f"{topic_slug}_{stable_hash(cand.url, modulo=99999):05d}.jpg"
                dest  = bg_cache / fname
                if not dest.exists():
                    urllib.request.urlretrieve(cand.url, str(dest))
                paths.append(str(dest))
            except Exception as exc:
                logger.warning("_get_background_images: download failed — %s", exc)

        return paths

    # ── STEP 2 helper ────────────────────────────────────────────────────────
    def _create_thumbnail(
            self,
            image_path: str,
            text: str,
    ) -> Optional[str]:
        try:
            import random

            seed = stable_hash(f"{image_path}{text}")

            clean_text = self._composer._clean_text(text)

            concept = ThumbnailConcept(
                main_text=clean_text,
                emotion=self._infer_emotion_from_text(text),  # 🔥 dynamic
                position="center",
                font_scale=2.5,
                overlay_strength=0.4,
                variation_index=1,
                hook=text,
                color_hex=None,  # ✅ FIXED
                seed=seed,
            )

            # ✅ LOAD IMAGE
            img = cv2.imread(image_path)

            # ✅ FACE DATA (SAFE)
            face_data = self.face_detector.analyze_image(image_path) or {}

            if img is None:
                logger.warning(
                    "_create_thumbnail: cv2.imread failed for %s — using gradient",
                    image_path
                )
                bg = self._composer._gradient_background("#222222")
            else:
                bg = cv2.resize(img, (self._composer.WIDTH, self._composer.HEIGHT))

            composed = bg.copy()

            # ✅ CORE PIPELINE
            composed = self._composer._apply_dark_overlay(composed, concept)
            composed = self._composer._apply_clahe_contrast(composed)
            composed = self._composer._render_context_overlay(composed, text, concept)

            # ✅ PASS FACE DATA
            self._composer._face_data = face_data

            composed = self._composer._apply_focus_blur(composed, concept)

            # 🔥 INTELLIGENT TEXT RENDERING (FIXED)
            if concept.emotion in ["fear", "urgency"]:
                composed = self._composer._render_text_with_stroke(composed, concept)
            else:
                if concept.emotion in ["curiosity", "hope"]:
                    composed = self._composer._render_modern_text(composed, concept)
                else:
                    composed = self._composer._render_text_with_stroke(composed, concept)

            # 🔥 OPTIONAL STYLE ELEMENTS
            if random.random() < 0.3:
                composed = self._composer._render_attention_anchor(composed, concept)

            if random.random() < 0.3:
                composed = self._composer._render_accent_bar(composed, concept)

            composed = self._composer._apply_vignette(composed, concept)

            # ✅ SAVE OUTPUT
            slug = re.sub(r"[^\w]", "_", text)[:30]
            filename = f"{slug}_{seed % 9999:04d}_thumb.jpg"
            out_path = self._composer.output_dir / filename

            ok = cv2.imwrite(
                str(out_path),
                composed,
                [cv2.IMWRITE_JPEG_QUALITY, self._composer.JPEG_QUALITY],
            )

            if not ok:
                logger.error("_create_thumbnail: imwrite failed → %s", out_path)
                return None

            logger.info("_create_thumbnail: ✅ %s", filename)
            return str(out_path)

        except Exception as exc:
            logger.error("_create_thumbnail: composition failed — %s", exc)
            return None

    def _infer_emotion_from_text(self, text: str) -> str:
        text = text.lower()

        if any(re.search(rf"\b{re.escape(w)}\b", text) for w in ["kill", "danger", "deadly", "fatal"]):
            return "fear"

        if any(re.search(rf"\b{re.escape(w)}\b", text) for w in ["secret", "truth", "hidden"]):
            return "curiosity"

        if any(re.search(rf"\b{re.escape(w)}\b", text) for w in ["now", "urgent", "stop"]):
            return "urgency"

        return "curiosity"
    # ── Public sync entry-point (A/B-test ready) ─────────────────────────────
    # ── Public sync entry-point (A/B-test ready) ─────────────────────────────
    def generate_thumbnail(
            self,
            topic: str,
            niche: Optional[str] = None,
            return_multiple: bool = False,
    ):
        """
        Emotion-aware, hook-ranked thumbnail generator.

        Parameters
        ----------
        topic            : content subject (required).
        niche            : optional pre-detected niche string.
        return_multiple  : when True returns a list of up to 3 ranked thumbnail
                           dicts; when False (default) returns only the top
                           thumbnail path for backward compatibility.

        Returns
        -------
        str | List[dict] | None
            • ``None``               — no images could be fetched.
            • ``str``                — path to the best thumbnail (default).
            • ``List[dict]``         — up to 3 dicts, each with keys:
                                       ``thumbnail``, ``score``, ``hook``,
                                       ``image``  (when return_multiple=True).
        """
        # ── STEP 1 — fetch background images ─────────────────────────────────
        images = self._get_background_images(topic, niche)

        # 🔥 FIX 5 — Handle 403 / empty image failures with fallback
        if not images:
            print("⚠️ No images from API — using fallback local images")
            # Try fallback local images
            fallback_dir = Path("assets/used_images")
            if fallback_dir.exists():
                import glob
                images = glob.glob(str(fallback_dir / "*"))
                images = [str(p) for p in images if p.lower().endswith(('.jpg', '.png', '.jpeg'))]
                print(f"✅ Found {len(images)} fallback images")

            if not images:
                return None

        # 1. Emotion analysis
        emotion_weights = self.emotion_engine.analyze_topic(topic)

        # 2. Generate & rank hooks
        hooks = self.hook_generator.generate_hooks(topic)
        hooks = [self._composer._clean_text(h) for h in hooks]
        ranked_hooks = self.hook_scorer.rank_hooks(hooks)
        ranked_hooks = self.hook_scorer.diversify_hooks(ranked_hooks)

        top_hooks = [h[0] for h in ranked_hooks[:3]]

        # 🔥 FIX 2 — Filter hooks for relevance
        filtered_hooks = [h for h in top_hooks if self._is_hook_relevant(h, topic)]

        if not filtered_hooks:
            print("⚠️ No relevant hooks found — using all hooks as fallback")
            filtered_hooks = top_hooks  # fallback

        print(f"✅ Filtered hooks: {filtered_hooks}")

        # 3. Score images + hooks
        scored_candidates: List[Dict[str, Any]] = []

        for img_path in images:
            image_data = {
                "title": topic,
                "description": topic,
                "tags": [niche or ""],
            }

            image_score = self.image_scorer.score_image(
                image_data=image_data,
                topic=topic,
                niche=niche or "",
                emotion_weights=emotion_weights,
            )

            face_data = self.face_detector.analyze_image(img_path)

            for hook_text in filtered_hooks:
                hook_score = self.hook_scorer.score_hook(hook_text)

                # 🔥 FIX 3 — Penalize generic hooks
                hook_lower = hook_text.lower()
                for generic in self.GENERIC_PHRASES:
                    if generic in hook_lower:
                        hook_score -= 1.5
                        print(f"⚠️ Penalized generic hook: '{hook_text}' (-1.5)")
                        break

                final_score = self.thumbnail_scorer.score_thumbnail(
                    image_score=image_score,
                    hook_score=hook_score,
                    emotion_weights=emotion_weights,
                    face_data=face_data,
                )

                scored_candidates.append({
                    "image": img_path,
                    "hook": hook_text,
                    "score": final_score,
                })

        # 4. Sort and pick top 3 (stable sort preserves order on equal scores)
        scored_candidates.sort(key=lambda x: x["score"], reverse=True)
        unique_images = set()
        filtered_candidates = []

        for c in scored_candidates:
            if c["image"] not in unique_images:
                filtered_candidates.append(c)
                unique_images.add(c["image"])

            if len(filtered_candidates) == 3:
                break

        top_candidates = filtered_candidates

        # 🔥 FIX 4 — Handle empty output (betrayal case)
        if not top_candidates:
            print("⚠️ No scored candidates — fallback triggered")
            # Create emergency fallback candidate
            if images:
                emergency_candidate = {
                    "image": images[0],
                    "hook": f"{topic[:30].upper()} NOW",
                    "score": 0.0
                }
                top_candidates = [emergency_candidate]
            else:
                return None

        # ── STEP 2 — build thumbnails from top candidates ────────────────────
        thumbnails: List[Dict[str, Any]] = []

        for candidate in top_candidates:
            thumb = self._create_thumbnail(
                image_path=candidate["image"],
                text=candidate["hook"],
            )

            if thumb:
                thumbnails.append({
                    "thumbnail": thumb,
                    "score": candidate["score"],
                    "hook": candidate["hook"],
                    "image": candidate["image"],
                })

        # ── STEP 3 — backward-compatible return ──────────────────────────────
        if not thumbnails:
            # 🔥 FIX 4 — Final fallback: create gradient thumbnail with topic
            print("⚠️ No thumbnails created — creating emergency gradient thumbnail")
            emergency_text = f"{topic[:25].upper()} NOW"
            emergency_thumb = self._create_emergency_thumbnail(emergency_text)
            if emergency_thumb:
                thumbnails = [{
                    "thumbnail": emergency_thumb,
                    "score": 0.0,
                    "hook": emergency_text,
                    "image": None
                }]
            else:
                return None

        if return_multiple:
            return thumbnails

        return thumbnails[0]["thumbnail"]

    def _create_emergency_thumbnail(self, text: str) -> Optional[str]:
        """Create emergency gradient-based thumbnail when all else fails."""
        try:
            seed = stable_hash(text)
            clean_text = self._composer._clean_text(text)

            concept = ThumbnailConcept(
                main_text=clean_text,
                emotion="curiosity",
                position="center",
                font_scale=2.0,
                overlay_strength=0.5,
                variation_index=0,
                hook=text,
                color_hex="#1a1a2e",
                seed=seed,
            )

            # Create gradient background
            bg = self._composer._gradient_background(concept.color_hex)

            # Apply effects
            composed = bg.copy()
            composed = self._composer._apply_dark_overlay(composed, concept)
            composed = self._composer._apply_clahe_contrast(composed)
            composed = self._composer._render_text_with_stroke(composed, concept)
            composed = self._composer._render_accent_bar(composed, concept)
            composed = self._composer._apply_vignette(composed, concept)

            # Save
            slug = re.sub(r"[^\w]", "_", text)[:30]
            filename = f"emergency_{slug}_{seed % 9999:04d}.jpg"
            out_path = self._composer.output_dir / filename
            cv2.imwrite(str(out_path), composed, [cv2.IMWRITE_JPEG_QUALITY, 92])

            return str(out_path)
        except Exception as exc:
            logger.error(f"Emergency thumbnail failed: {exc}")
            return None

    def select_best(self, thumbnails: List[ThumbnailMetadata]) -> Optional[SelectionResult]:
        return self._selection_engine.select_best(thumbnails)

    def select_ab_set(
        self, thumbnails: List[ThumbnailMetadata], top_k: int = 3
    ) -> List[SelectionResult]:
        return self._selection_engine.select_ab_set(thumbnails, top_k)

    def get_experiment_results(self, experiment_id: str) -> List[PerformanceRecord]:
        return self._metadata_logger.get_by_experiment(experiment_id)

    def get_historical_patterns(self, niche: Optional[str] = None) -> Dict[str, Any]:
        return self._metadata_logger.get_historical_patterns(niche)

    @property
    def optimizer_mode(self) -> str:
        return self._ctr_optimizer.get_mode()

    @property
    def dataset_size(self) -> int:
        return self._metadata_logger.dataset_size


# ============================================================================
# PUBLIC API — UNIFIED THUMBNAIL GENERATOR
# ============================================================================

class UnifiedThumbnailGenerator:
    """
    Stable public surface.  All external code should use this class.

    Fallback chain for create_thumbnail:
      1. ProfessionalThumbnailEngine (full pipeline)
      2. Emergency gradient composite (guaranteed success)
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        self.config  = config or {}
        self._engine = ProfessionalThumbnailEngine()

    def _create_thumbnail(self, image_path: str, text: str) -> Optional[str]:
        try:
            seed = stable_hash(f"{image_path}{text}")
            clean_text = self._composer._clean_text(text)
            emotion = self._infer_emotion_from_text(clean_text)

            concept = ThumbnailConcept(
                main_text=text,
                emotion=emotion,
                position="center",
                font_scale=2.5,
                overlay_strength=0.4,
                variation_index=1,
                hook=text,
                color_hex=None,
                seed=seed,
            )

            # Load image
            img = cv2.imread(image_path) if image_path else None
            face_data = self.face_detector.analyze_image(image_path) if image_path else {}

            if img is None:
                bg = self._composer._gradient_background("#222222")
            else:
                bg = cv2.resize(img, (self._composer.WIDTH, self._composer.HEIGHT))

            composed = bg.copy()

            # Store face data for text avoidance
            self._composer._face_data = face_data or {}

            composed = self._composer._apply_dark_overlay(composed, concept)
            composed = self._composer._apply_clahe_contrast(composed)
            composed = self._composer._render_context_overlay(composed, text, concept)
            composed = self._composer._apply_focus_blur(composed, concept)

            # ✅ ONLY ONE TEXT RENDER (NO DUPLICATES)
            if emotion in ["curiosity", "hope"]:
                composed = self._composer._render_modern_text(composed, concept)
            else:
                composed = self._composer._render_text_with_stroke(composed, concept)

            # Optional styling
            import random
            if random.random() < 0.3:
                composed = self._composer._render_attention_anchor(composed, concept)

            if random.random() < 0.3:
                composed = self._composer._render_accent_bar(composed, concept)

            composed = self._composer._apply_vignette(composed, concept)

            # Save
            slug = re.sub(r"[^\w]", "_", text)[:30]
            filename = f"{slug}_{seed % 9999:04d}_thumb.jpg"
            out_path = self._composer.output_dir / filename

            ok = cv2.imwrite(
                str(out_path),
                composed,
                [cv2.IMWRITE_JPEG_QUALITY, self._composer.JPEG_QUALITY],
            )

            if not ok:
                return None

            return str(out_path)

        except Exception as exc:
            logger.error(f"_create_thumbnail failed: {exc}")
            return None

    async def generate_ab_test_thumbnails(
        self,
        topic:  str,
        script: str = "",
        count:  int = 3,
    ) -> Tuple[List[ThumbnailMetadata], str]:
        thumbnails    = await self._engine.generate_thumbnails(
            topic=topic, script=script, count=count
        )
        experiment_id = thumbnails[0].experiment_id if thumbnails else ""
        return thumbnails, experiment_id

    def get_experiment_results(self, experiment_id: str) -> List[PerformanceRecord]:
        return self._engine.get_experiment_results(experiment_id)

    def get_historical_patterns(self, niche: Optional[str] = None) -> Dict[str, Any]:
        return self._engine.get_historical_patterns(niche)

    def get_ab_selection(
        self, thumbnails: List[ThumbnailMetadata], top_k: int = 3
    ) -> List[SelectionResult]:
        return self._engine.select_ab_set(thumbnails, top_k)

    @property
    def optimizer_mode(self) -> str:
        return self._engine.optimizer_mode

    @property
    def dataset_size(self) -> int:
        return self._engine.dataset_size


# ============================================================================
# EXAMPLE USAGE
# ============================================================================

async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    generator = UnifiedThumbnailGenerator()
    topic     = "HIV Symptoms and Treatment"

    print(f"\n{'═' * 68}")
    print("  Thumbnail Intelligence Engine v4.0")
    print(f"{'═' * 68}")

    thumbnails, experiment_id = await generator.generate_ab_test_thumbnails(
        topic=topic, count=3
    )

    print(f"\n  Experiment ID  : {experiment_id}")
    print(f"  Optimizer Mode : {generator.optimizer_mode}")
    print(f"  Dataset Size   : {generator.dataset_size}")
    print(f"  Thumbnails     : {len(thumbnails)}")
    print(f"{'─' * 68}")

    for t in thumbnails:
        print(f"\n  ▸ Variation {t.variation}")
        print(f"      Hook           : {t.hook}")
        print(f"      Emotion        : {t.emotion}")
        print(f"      Base Score     : {t.base_score}")
        print(f"      Adaptive Bonus : {t.adaptive_bonus:.4f}")
        print(f"      Total Score    : {t.score}")
        print(f"      CTR Prediction : {t.ctr_prediction:.4f}")
        print(f"      Provider       : {t.image_provider}")
        print(f"      File           : {t.filepath}")

    ab_set = generator.get_ab_selection(thumbnails, top_k=3)
    print(f"\n{'─' * 68}")
    print("  SelectionEngine A/B Rankings")
    for r in ab_set:
        print(f"  [{r.rank}] score={r.score:>3d}  conf={r.confidence:.3f}"
              f"  '{r.thumbnail.hook}'")

    patterns = generator.get_historical_patterns(niche="medical")
    print(f"\n  Historical records (medical): {patterns.get('total_records', 0)}")
    for emotion, stats in patterns.get("emotion_summary", {}).items():
        print(f"    {emotion:>12s}: count={stats['count']}  avg={stats['avg_score']:.2f}")

    print(f"\n{'═' * 68}\n")


if __name__ == "__main__":
    asyncio.run(main())
