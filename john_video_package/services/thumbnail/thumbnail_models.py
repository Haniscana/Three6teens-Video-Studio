# thumbnail_models.py
"""
Thumbnail Intelligence — Shared Typed Models
=============================================

This module does NOT define new business logic or duplicate existing
dataclasses. It does two things:

1. Re-exports the existing production dataclasses (`ThumbnailConcept`,
   `ThumbnailMetadata`, `SelectionResult`, `PerformanceRecord`, `ImageResult`,
   `NormalizedImageCandidate`) that already live in
   `professional_thumbnail_engine.py`, via a *lazy* import (PEP 562
   module-level `__getattr__`). This gives every Batch-1 module one canonical
   import path for models without forcing every consumer to eagerly import
   `professional_thumbnail_engine`'s heavy runtime dependencies (aiohttp,
   cv2, numpy, john_video_package.services.hooks.*) just to reference a type.

2. Defines the two models that genuinely do not exist anywhere yet:
   `SearchPlan` (typed wrapper around ThumbnailQueryBuilder's dict output)
   and `DiversityProfile` (typed wrapper around ThumbnailReuseCache's
   reasoning).

No new scoring, detection, or generation logic belongs here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Dict, List, Optional

if TYPE_CHECKING:
    # Only used for static type checking — never imported at runtime here.
    from john_video_package.services.video.professional_thumbnail_engine import (  # noqa: F401
        ImageResult,
        NormalizedImageCandidate,
        PerformanceRecord,
        SelectionResult,
        ThumbnailConcept,
        ThumbnailMetadata,
    )

# ── Lazy re-export of existing dataclasses (no duplication, no eager coupling) ──

_REEXPORTED = {
    "ThumbnailConcept",
    "ThumbnailMetadata",
    "SelectionResult",
    "PerformanceRecord",
    "ImageResult",
    "NormalizedImageCandidate",
}

__all__ = sorted(_REEXPORTED | {"SearchPlan", "DiversityProfile", "SubjectGraph", "RetrievalContext"})


def __getattr__(name: str) -> Any:
    """
       PEP 562 lazy attribute access. Importing `thumbnail_models` is cheap;
       the heavy module is only pulled in the moment one of its dataclasses
       is actually referenced.
       """
    if name in _REEXPORTED:
        try:
            from john_video_package.services.video import professional_thumbnail_engine as _engine
        except ImportError:
            from ..video import professional_thumbnail_engine as _engine  # type: ignore
        value = getattr(_engine, name)
        globals()[name] = value  # cache for subsequent lookups
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# ============================================================================
# NEW MODELS — genuine gaps, no existing equivalent
# ============================================================================

@dataclass
class SearchPlan:
    """
    Typed wrapper around ThumbnailQueryBuilder.build_queries()'s dict output.
    """
    primary_queries:      List[str]
    secondary_queries:    List[str]
    emotion_keywords:     List[str]
    visual_concepts:      List[str]
    search_intent:        str
    domain:               str
    subdomain:            Optional[str] = None
    semantic_profile:     Optional[str] = None
    semantic_weight:      float = 0.35
    face_weight:          float = 0.30
    subject_kind:         str = "people"   # "people" | "object" (literal-scene topics)
    allow_faces:          bool = True

    @classmethod
    def from_builder_result(cls, result: Dict[str, Any]) -> "SearchPlan":
        """Construct from ThumbnailQueryBuilder.build_queries()'s raw dict."""
        return cls(
            primary_queries=list(result.get("primary_queries", [])),
            secondary_queries=list(result.get("secondary_queries", [])),
            emotion_keywords=list(result.get("emotion_keywords", [])),
            visual_concepts=list(result.get("visual_concepts", [])),
            search_intent=result.get("search_intent", "unknown"),
            domain=result.get("domain", "general"),
            subdomain=result.get("subdomain"),
            semantic_profile=result.get("semantic_profile"),
            semantic_weight=result.get("semantic_weight", 0.35),
            face_weight=result.get("face_weight", 0.30),
            subject_kind=result.get("subject_kind", "people"),
            allow_faces=result.get("allow_faces", True),
        )


@dataclass(frozen=True)
class RetrievalContext:
    """
    Immutable transport object carrying semantic metadata from
    SearchPlanner through to UnifiedStockImageFetcher.fetch_images().

    Not yet consumed by the fetcher — this commit only transports the
    context; provider routing, scoring, and query generation are
    unchanged.
    """
    domain:           str
    subdomain:        Optional[str]
    semantic_profile: str
    search_intent:    str


@dataclass
class SubjectGraph:
    """
    Typed semantic-expansion result for a video topic. NOT a graph database —
    a flat typed model carrying the entities/concepts a topic implies, for
    SearchPlanner to reason over instead of literal keyword expansion.

    Produced by SubjectIntelligenceEngine. Every list defaults to empty
    (rather than None) so SearchPlanner can iterate fields unconditionally.
    """
    primary_subject:     str
    related_subjects:    List[str] = field(default_factory=list)
    supporting_concepts: List[str] = field(default_factory=list)
    visual_concepts:      List[str] = field(default_factory=list)
    locations:            List[str] = field(default_factory=list)
    entities:              List[str] = field(default_factory=list)
    professions:           List[str] = field(default_factory=list)
    events:                 List[str] = field(default_factory=list)
    scientific_concepts:    List[str] = field(default_factory=list)
    historical_concepts:    List[str] = field(default_factory=list)
    curiosity_triggers:      List[str] = field(default_factory=list)
    preferred_render_styles: List[str] = field(default_factory=list)  # ranked, e.g. ["photograph","illustration"]
    domain:                  str = "general"
    confidence:               float = 0.5
    source:                   str = "fallback"  # "llm" | "fallback"

    def all_search_terms(self) -> List[str]:
        """Flatten every entity/concept field into one deduplicated, ordered
        list — the raw material SearchPlanner turns into actual queries."""
        seen: Dict[str, None] = {}
        for term in (
            [self.primary_subject]
            + self.related_subjects
            + self.supporting_concepts
            + self.entities
            + self.scientific_concepts
            + self.historical_concepts
            + self.events
            + self.locations
            + self.professions
        ):
            t = (term or "").strip()
            if t and t.lower() not in seen:
                seen[t.lower()] = None
        return list(seen.keys())


@dataclass
class DiversityProfile:
    """
    Typed wrapper around ThumbnailReuseCache's reasoning for a single
    candidate image. ThumbnailReuseCache itself remains the sole source of
    truth for the algorithm (hash matching, perceptual-hash matching,
    Jaccard topic similarity, archetype tracking); this model just gives
    callers a structured result instead of reaching into cache internals.
    """
    visual_archetype: str
    reuse_penalty:    float
    is_hard_blocked:  bool
    image_hash:       str
    evaluated_topic:  str
    evaluated_niche:  str
    extra: Dict[str, Any] = field(default_factory=dict)


# ── Session 4: Composition Intelligence additions ─────────────────────────────

from enum import Enum


class HeroRegion(str, Enum):
    CENTER       = "center"
    LEFT_THIRD   = "left_third"
    RIGHT_THIRD  = "right_third"
    UPPER_THIRD  = "upper_third"
    LOWER_THIRD  = "lower_third"
    FULL_FRAME   = "full_frame"
    CLOSE_UP     = "close_up"
    WIDE_SCENE   = "wide_scene"


class TextRegion(str, Enum):
    TOP          = "top"
    BOTTOM       = "bottom"
    LEFT         = "left"
    RIGHT        = "right"
    UPPER_LEFT   = "upper_left"
    UPPER_RIGHT  = "upper_right"
    LOWER_LEFT   = "lower_left"
    LOWER_RIGHT  = "lower_right"
    CENTER       = "center"


class NegativeSpace(str, Enum):
    MINIMAL      = "minimal"
    MODERATE     = "moderate"
    LARGE        = "large"


class CameraFraming(str, Enum):
    PORTRAIT              = "portrait"
    MEDIUM                = "medium"
    CLOSE_UP              = "close_up"
    MACRO                 = "macro"
    AERIAL                = "aerial"
    OVER_THE_SHOULDER     = "over_the_shoulder"
    FIRST_PERSON          = "first_person"
    WIDE_ESTABLISHING     = "wide_establishing"


class CompositionStyle(str, Enum):
    CINEMATIC      = "cinematic"
    DOCUMENTARY    = "documentary"
    INFOGRAPHIC    = "infographic"
    MEDICAL        = "medical"
    DRAMATIC       = "dramatic"
    MINIMALIST     = "minimalist"
    SYMMETRICAL    = "symmetrical"
    ASYMMETRICAL   = "asymmetrical"


class FocusStrategy(str, Enum):
    SINGLE_SUBJECT         = "single_subject"
    DUAL_COMPARISON        = "dual_comparison"
    FOREGROUND_BACKGROUND  = "foreground_background"
    OBJECT_EMPHASIS        = "object_emphasis"
    ENVIRONMENT_EMPHASIS   = "environment_emphasis"


@dataclass
class VisualHierarchy:
    hero:       str
    support:    str = ""
    background: str = ""
    effects:    str = ""
    text:       str = ""


@dataclass
class CompositionPlan:
    """
    Pre-render composition decisions. No rendering logic — pure planning data.
    Consumed by ThumbnailComposer in Session 5+.
    """
    hero_region:          HeroRegion
    safe_text_regions:    List[TextRegion]
    primary_text_region:  TextRegion
    visual_hierarchy:     VisualHierarchy
    negative_space:       NegativeSpace
    camera_framing:       CameraFraming
    composition_style:    CompositionStyle
    focus_strategy:       FocusStrategy
    hero_description:     str
    support_description:  str
    reasoning:            str
    confidence:           float
    source:               str


# ── Session 5: Typography Intelligence additions ──────────────────────────────

class HeadlineStrategy(str, Enum):
    NONE             = "none"
    CURIOSITY        = "curiosity"
    WARNING          = "warning"
    QUESTION         = "question"
    STATEMENT        = "statement"
    COMPARISON       = "comparison"
    STATISTIC        = "statistic"
    EMOTIONAL_HOOK   = "emotional_hook"
    EDUCATIONAL_HOOK = "educational_hook"
    REVELATION       = "revelation"


class TextPresence(str, Enum):
    NONE             = "none"
    MINIMAL          = "minimal"
    HEADLINE_ONLY    = "headline_only"
    HEADLINE_SUPPORT = "headline_support"
    COMPARISON       = "comparison_labels"
    BADGE_ONLY       = "badge_only"


class TextAlignment(str, Enum):
    LEFT      = "left"
    CENTER    = "center"
    RIGHT     = "right"
    JUSTIFIED = "justified"


class TypographyPersonality(str, Enum):
    DRAMATIC      = "dramatic"
    EDUCATIONAL   = "educational"
    SCIENTIFIC    = "scientific"
    LUXURY        = "luxury"
    NEWS          = "news"
    MEDICAL       = "medical"
    HISTORICAL    = "historical"
    TECHNOLOGY    = "technology"
    DOCUMENTARY   = "documentary"
    GAMING        = "gaming"
    MINIMAL       = "minimal"
    SPIRITUAL     = "spiritual"
    MOTIVATIONAL  = "motivational"


class EmphasisStrategy(str, Enum):
    NONE            = "none"
    ONE_KEYWORD     = "one_keyword"
    MULTI_KEYWORD   = "multi_keyword"
    OUTLINE_ONLY    = "outline_only"
    GLOW            = "glow"
    BACKGROUND_BOX  = "background_box"
    UNDERLINE       = "underline"
    STROKE          = "stroke"
    GRADIENT        = "gradient"
    SHADOW          = "shadow"


class BadgeStrategy(str, Enum):
    NONE     = "none"
    NEW      = "new"
    WARNING  = "warning"
    BREAKING = "breaking"
    YEAR     = "year"
    LIVE     = "live"
    EXPOSED  = "exposed"
    REVEALED = "revealed"
    MUST_SEE = "must_see"


class TypographyLayout(str, Enum):
    SINGLE_HEADLINE  = "single_headline"
    STACKED          = "stacked"
    SPLIT            = "split"
    COMPARISON       = "comparison"
    VERTICAL         = "vertical"
    CORNER_ANCHORED  = "corner_anchored"
    MULTI_BLOCK      = "multi_block"
    WRAPPED          = "wrapped"


@dataclass
class ReadabilityTargets:
    mobile:           float = 1.0
    desktop:          float = 1.0
    tablet:           float = 1.0
    small_thumbnail:  float = 1.0
    high_compression: float = 1.0


@dataclass
class TypographyLayer:
    role:        str
    placement:   TextRegion
    alignment:   TextAlignment
    max_words:   int
    emphasis:    EmphasisStrategy
    optional:    bool = True


@dataclass
class TypographyPlan:
    text_presence:          TextPresence
    headline_strategy:      HeadlineStrategy
    layers:                 List[TypographyLayer]
    primary_placement:      TextRegion
    alignment:              TextAlignment
    typography_personality: TypographyPersonality
    emphasis_strategy:      EmphasisStrategy
    badge_strategy:         BadgeStrategy
    layout_strategy:        TypographyLayout
    max_words:              int
    preferred_lines:        int
    readability_targets:    ReadabilityTargets
    collision_regions:      List[TextRegion]
    reasoning:              str
    confidence:             float
    source:                 str = "typography_intelligence_engine"