# typography_intelligence_engine.py
"""
Typography Intelligence Engine — Pre-Render Planning Layer
============================================================

Architectural role
-------------------
Sits immediately after CompositionPlan is finalised:

    CompositionPlan  ─┐
    ThumbnailConcept  ├──► TypographyIntelligenceEngine ──► TypographyPlan
    SubjectGraph     ─┘

Design philosophy
------------------
This engine emulates the reasoning of an experienced YouTube thumbnail
designer, not a rule-table. Typography decisions emerge from:

  - Communication goal (what does the viewer need to understand in 0.5s?)
  - Composition (where is the hero? what space is available?)
  - Audience psychology (fear vs curiosity vs hope drive different type styles)
  - Visual hierarchy already established by CompositionIntelligenceEngine

Every decision is explainable and deterministic for identical inputs, but
varied across topics — avoiding fixed rules like "always top", "always 3
words", "always white".

Repository-reuse decisions
---------------------------
  thumbnail_caption_generator._extract_signals() classifies is_warning,
  is_urgency, is_surprise, is_hidden_truth, is_misconception, is_mistake_based
  from topic+script text. These map directly to HeadlineStrategy — reused
  rather than re-derived here.

  ThumbnailConcept.emotion already encodes the emotional register chosen
  by ThumbnailStrategy. Typography personality and emphasis derive from
  this rather than re-running emotion detection.

  CompositionPlan.primary_text_region, .safe_text_regions, .hero_region,
  .negative_space, .focus_strategy are consumed directly. Placement is
  never recomputed from scratch — this engine only adds typographic
  interpretation on top of spatial decisions already made.

No rendering logic. No PIL. No OpenCV. No font files.
"""

from __future__ import annotations

import logging
from typing import List, Optional

try:
    from .thumbnail_models import (
        BadgeStrategy,
        CompositionPlan,
        CompositionStyle,
        EmphasisStrategy,
        FocusStrategy,
        HeadlineStrategy,
        HeroRegion,
        NegativeSpace,
        ReadabilityTargets,
        SearchPlan,
        SubjectGraph,
        TextAlignment,
        TextPresence,
        TextRegion,
        TypographyLayer,
        TypographyLayout,
        TypographyPersonality,
        TypographyPlan,
    )
except ImportError:
    from thumbnail_models import (  # type: ignore
        BadgeStrategy,
        CompositionPlan,
        CompositionStyle,
        EmphasisStrategy,
        FocusStrategy,
        HeadlineStrategy,
        HeroRegion,
        NegativeSpace,
        ReadabilityTargets,
        SearchPlan,
        SubjectGraph,
        TextAlignment,
        TextPresence,
        TextRegion,
        TypographyLayer,
        TypographyLayout,
        TypographyPersonality,
        TypographyPlan,
    )

# ThumbnailConcept lives in services/video/ — guarded import
try:
    from john_video_package.services.video.professional_thumbnail_engine import ThumbnailConcept
except ImportError:
    try:
        from ..video.professional_thumbnail_engine import ThumbnailConcept  # type: ignore
    except ImportError:
        ThumbnailConcept = None  # type: ignore

# Reuse existing signal extraction — not re-derived here
try:
    from john_video_package.services.thumbnail.thumbnail_caption_generator import _extract_signals
except ImportError:
    try:
        from thumbnail_caption_generator import _extract_signals  # type: ignore
    except ImportError:
        _extract_signals = None  # type: ignore

logger = logging.getLogger(__name__)


class TypographyIntelligenceEngine:
    """
    Single production API:
        plan(composition_plan, concept, subject_graph, search_plan,
             topic, script) -> TypographyPlan

    Deterministic, stateless, no I/O, no rendering.
    """

    def plan(
        self,
        composition_plan: Optional[CompositionPlan],
        concept: Optional[object],          # ThumbnailConcept
        subject_graph: Optional[SubjectGraph],
        search_plan: Optional[SearchPlan],
        topic: str = "",
        script: str = "",
    ) -> TypographyPlan:
        try:
            return self._plan_from_inputs(
                composition_plan, concept, subject_graph, search_plan, topic, script
            )
        except Exception as exc:
            logger.warning("TypographyIntelligenceEngine: planning failed (%s), using fallback", exc)
            return self._fallback_plan(composition_plan)

    # ── Main reasoning path ───────────────────────────────────────────────────

    def _plan_from_inputs(
        self,
        cp: Optional[CompositionPlan],
        concept: Optional[object],
        graph: Optional[SubjectGraph],
        search_plan: Optional[SearchPlan],
        topic: str,
        script: str,
    ) -> TypographyPlan:

        # ── Extract upstream signals ─────────────────────────────────────────
        emotion    = getattr(concept, "emotion", "curiosity") or "curiosity"
        domain     = (graph.domain if graph else None) or (
            search_plan.domain if search_plan else "general"
        )
        style      = cp.composition_style if cp else CompositionStyle.ASYMMETRICAL
        hero       = cp.hero_region if cp else HeroRegion.CENTER
        neg_space  = cp.negative_space if cp else NegativeSpace.MODERATE
        focus      = cp.focus_strategy if cp else FocusStrategy.SINGLE_SUBJECT
        primary_tr = cp.primary_text_region if cp else TextRegion.BOTTOM
        safe_trs   = list(cp.safe_text_regions) if cp else [TextRegion.BOTTOM]

        # Reuse existing signal classifier — never re-derive
        signals: dict = {}
        if _extract_signals and (topic or script):
            corpus = f"{topic} {script}".lower()
            try:
                signals = _extract_signals(topic, script, corpus)
            except Exception:
                signals = {}

        subject_count = (
            1 + len(graph.related_subjects) if graph else 1
        )
        has_science = bool(graph.scientific_concepts) if graph else False
        has_history = bool(graph.historical_concepts) if graph else False

        # ── 1. Text presence ─────────────────────────────────────────────────
        text_presence = self._decide_text_presence(
            style, focus, neg_space, signals, subject_count
        )

        # ── 2. Headline strategy ─────────────────────────────────────────────
        headline_strategy = self._decide_headline_strategy(emotion, signals, domain)

        # ── 3. Typography personality ────────────────────────────────────────
        personality = self._decide_personality(
            domain, style, emotion, has_science, has_history
        )

        # ── 4. Alignment ─────────────────────────────────────────────────────
        alignment = self._decide_alignment(primary_tr, hero, style)

        # ── 5. Emphasis ──────────────────────────────────────────────────────
        emphasis = self._decide_emphasis(emotion, style, neg_space, signals)

        # ── 6. Badge ─────────────────────────────────────────────────────────
        badge = self._decide_badge(signals, domain, emotion, headline_strategy)

        # ── 7. Word / line budget ────────────────────────────────────────────
        max_words, preferred_lines = self._decide_word_budget(
            text_presence, neg_space, style, personality, domain
        )

        # ── 8. Layout ────────────────────────────────────────────────────────
        layout = self._decide_layout(
            text_presence, focus, safe_trs, badge, subject_count
        )

        # ── 9. Layers ────────────────────────────────────────────────────────
        layers = self._build_layers(
            text_presence, headline_strategy, badge, layout,
            primary_tr, safe_trs, alignment, emphasis, max_words
        )

        # ── 10. Collision regions (derived from CompositionPlan) ─────────────
        collision_regions = self._derive_collision_regions(hero, safe_trs)

        # ── 11. Readability ──────────────────────────────────────────────────
        readability = self._estimate_readability(
            max_words, preferred_lines, neg_space, emphasis, style
        )

        confidence = (graph.confidence if graph else 0.4) * (
            cp.confidence if cp else 0.5
        )

        reasoning = self._build_reasoning(
            headline_strategy, personality, emphasis, badge,
            layout, signals, emotion, domain
        )

        result = TypographyPlan(
            text_presence=text_presence,
            headline_strategy=headline_strategy,
            layers=layers,
            primary_placement=primary_tr,
            alignment=alignment,
            typography_personality=personality,
            emphasis_strategy=emphasis,
            badge_strategy=badge,
            layout_strategy=layout,
            max_words=max_words,
            preferred_lines=preferred_lines,
            readability_targets=readability,
            collision_regions=collision_regions,
            reasoning=reasoning,
            confidence=round(min(max(confidence, 0.1), 1.0), 3),
        )

        logger.info(
            "📝 TypographyPlan: presence=%s strategy=%s personality=%s "
            "emphasis=%s badge=%s layout=%s placement=%s words≤%d confidence=%.2f",
            result.text_presence.value,
            result.headline_strategy.value,
            result.typography_personality.value,
            result.emphasis_strategy.value,
            result.badge_strategy.value,
            result.layout_strategy.value,
            result.primary_placement.value,
            result.max_words,
            result.confidence,
        )
        return result

    # ── Decision methods ──────────────────────────────────────────────────────

    def _decide_text_presence(
        self,
        style: CompositionStyle,
        focus: FocusStrategy,
        neg_space: NegativeSpace,
        signals: dict,
        subject_count: int,
    ) -> TextPresence:
        """
        Reasons about *how much* text belongs, not where.
        Wide scenes and environment-emphasis shots read better with less text.
        Comparison focus suggests labels. Minimal style → minimal text.
        """
        if style == CompositionStyle.MINIMALIST:
            return TextPresence.MINIMAL

        if focus == FocusStrategy.DUAL_COMPARISON:
            return TextPresence.COMPARISON

        if neg_space == NegativeSpace.MINIMAL:
            # Very little safe space — one headline at most
            return TextPresence.HEADLINE_ONLY

        if focus == FocusStrategy.ENVIRONMENT_EMPHASIS:
            # Scenic shots lose clarity with dense text
            return TextPresence.MINIMAL

        if signals.get("is_warning") or signals.get("is_urgency"):
            # Warning/urgency: headline + supporting context raises stakes
            return TextPresence.HEADLINE_SUPPORT

        if signals.get("is_hidden_truth") or signals.get("is_surprise"):
            return TextPresence.HEADLINE_SUPPORT

        if neg_space == NegativeSpace.LARGE:
            return TextPresence.HEADLINE_SUPPORT

        return TextPresence.HEADLINE_ONLY

    def _decide_headline_strategy(
        self,
        emotion: str,
        signals: dict,
        domain: str,
    ) -> HeadlineStrategy:
        """
        Derives strategy from reused upstream signals + emotion.
        Priority order mirrors how a thumbnail designer would reason:
        explicit content signals first, then emotional register, then domain.
        """
        if signals.get("is_warning"):
            return HeadlineStrategy.WARNING
        if signals.get("is_hidden_truth") or signals.get("is_misconception"):
            return HeadlineStrategy.REVELATION
        if signals.get("is_urgency"):
            return HeadlineStrategy.WARNING
        if signals.get("is_surprise"):
            return HeadlineStrategy.REVELATION

        if emotion == "curiosity":
            return HeadlineStrategy.CURIOSITY
        if emotion == "fear":
            return HeadlineStrategy.WARNING
        if emotion == "urgency":
            return HeadlineStrategy.WARNING
        if emotion in ("excitement", "hope"):
            return HeadlineStrategy.EMOTIONAL_HOOK

        if domain in ("health", "medical"):
            return HeadlineStrategy.EDUCATIONAL_HOOK
        if domain in ("science", "technology"):
            return HeadlineStrategy.EDUCATIONAL_HOOK
        if domain in ("history",):
            return HeadlineStrategy.STATEMENT
        if domain in ("spirituality", "religion"):
            return HeadlineStrategy.EMOTIONAL_HOOK

        return HeadlineStrategy.STATEMENT

    def _decide_personality(
        self,
        domain: str,
        style: CompositionStyle,
        emotion: str,
        has_science: bool,
        has_history: bool,
    ) -> TypographyPersonality:
        """
        Personality is the typographic register — not a font file.
        Determined by the intersection of domain, style, and emotion.
        A science topic with dramatic emotion still uses SCIENTIFIC — the
        scientific identity wins over the emotional register for credibility.
        """
        if style == CompositionStyle.MEDICAL or domain in ("health",):
            return TypographyPersonality.MEDICAL

        if has_science or domain in ("science",):
            return TypographyPersonality.SCIENTIFIC

        if has_history or domain in ("history",):
            return TypographyPersonality.HISTORICAL

        if domain in ("technology",):
            return TypographyPersonality.TECHNOLOGY

        if domain in ("spirituality", "religion"):
            return TypographyPersonality.SPIRITUAL

        if domain in ("motivation", "productivity"):
            return TypographyPersonality.MOTIVATIONAL

        if style == CompositionStyle.DOCUMENTARY:
            return TypographyPersonality.DOCUMENTARY

        if style == CompositionStyle.MINIMALIST:
            return TypographyPersonality.MINIMAL

        if emotion in ("fear", "urgency") or style == CompositionStyle.DRAMATIC:
            return TypographyPersonality.DRAMATIC

        if domain in ("finance",):
            return TypographyPersonality.NEWS

        return TypographyPersonality.DRAMATIC

    def _decide_alignment(
        self,
        placement: TextRegion,
        hero: HeroRegion,
        style: CompositionStyle,
    ) -> TextAlignment:
        """
        Alignment follows placement logic — text anchored to a side aligns
        toward the available space. Centered frames → center alignment.
        Minimalist/infographic → center for clean geometry.
        """
        if style in (CompositionStyle.MINIMALIST, CompositionStyle.INFOGRAPHIC):
            return TextAlignment.CENTER

        if placement in (TextRegion.LEFT, TextRegion.UPPER_LEFT, TextRegion.LOWER_LEFT):
            return TextAlignment.LEFT

        if placement in (TextRegion.RIGHT, TextRegion.UPPER_RIGHT, TextRegion.LOWER_RIGHT):
            return TextAlignment.RIGHT

        if placement in (TextRegion.TOP, TextRegion.BOTTOM, TextRegion.CENTER):
            # Center-anchored text looks intentional in the middle
            return TextAlignment.CENTER

        # Default: left (most natural reading start for Western audiences)
        return TextAlignment.LEFT

    def _decide_emphasis(
        self,
        emotion: str,
        style: CompositionStyle,
        neg_space: NegativeSpace,
        signals: dict,
    ) -> EmphasisStrategy:
        """
        Emphasis draws the eye to the most important word.
        Fear/urgency → hard emphasis (glow or background box).
        Minimal space → shadow only (non-intrusive).
        Science/documentary → stroke only (readable, not loud).
        Curiosity → one keyword (mystery word stands out).
        """
        if neg_space == NegativeSpace.MINIMAL:
            return EmphasisStrategy.SHADOW

        if style == CompositionStyle.MINIMALIST:
            return EmphasisStrategy.NONE

        if style in (CompositionStyle.SCIENTIFIC, CompositionStyle.MEDICAL,
                     CompositionStyle.DOCUMENTARY):
            return EmphasisStrategy.OUTLINE_ONLY

        if emotion in ("fear", "urgency") or signals.get("is_warning"):
            return EmphasisStrategy.GLOW

        if signals.get("is_hidden_truth") or signals.get("is_surprise"):
            return EmphasisStrategy.ONE_KEYWORD

        if emotion == "curiosity":
            return EmphasisStrategy.ONE_KEYWORD

        if style == CompositionStyle.DRAMATIC:
            return EmphasisStrategy.GLOW

        return EmphasisStrategy.SHADOW

    def _decide_badge(
        self,
        signals: dict,
        domain: str,
        emotion: str,
        headline_strategy: HeadlineStrategy,
    ) -> BadgeStrategy:
        """
        Badges add authority or urgency signals. Not every thumbnail needs one.
        Overuse dilutes credibility — badges are earned by content signals,
        not assigned by default.
        """
        if signals.get("is_warning") and emotion in ("fear", "urgency"):
            return BadgeStrategy.WARNING

        if signals.get("is_hidden_truth"):
            return BadgeStrategy.EXPOSED

        if headline_strategy == HeadlineStrategy.REVELATION:
            return BadgeStrategy.REVEALED

        if domain in ("technology",) and signals.get("is_surprise"):
            return BadgeStrategy.BREAKING

        # Most topics: no badge — let the headline carry the hook
        return BadgeStrategy.NONE

    def _decide_word_budget(
        self,
        presence: TextPresence,
        neg_space: NegativeSpace,
        style: CompositionStyle,
        personality: TypographyPersonality,
        domain: str,
    ) -> tuple[int, int]:
        """
        Returns (max_words, preferred_lines).
        Word budget is driven by available space and reading context —
        not hardcoded to "3-4 words always". Mobile-first thumbnails
        genuinely benefit from fewer words; infographic/educational content
        can carry more.
        """
        if presence == TextPresence.NONE:
            return 0, 0
        if presence == TextPresence.MINIMAL:
            return 3, 1
        if presence == TextPresence.BADGE_ONLY:
            return 2, 1

        # Base budget from space
        base_words = {
            NegativeSpace.LARGE:    8,
            NegativeSpace.MODERATE: 5,
            NegativeSpace.MINIMAL:  3,
        }.get(neg_space, 5)

        # Personality adjustments — educational/scientific can carry more context
        if personality in (TypographyPersonality.EDUCATIONAL,
                            TypographyPersonality.SCIENTIFIC,
                            TypographyPersonality.DOCUMENTARY):
            base_words = min(base_words + 2, 10)
        elif personality in (TypographyPersonality.DRAMATIC,
                              TypographyPersonality.NEWS):
            base_words = min(base_words, 4)  # punchy, not verbose

        # Style cap
        if style == CompositionStyle.INFOGRAPHIC:
            base_words = min(base_words + 3, 12)

        preferred_lines = 1 if base_words <= 4 else 2
        return base_words, preferred_lines

    def _decide_layout(
        self,
        presence: TextPresence,
        focus: FocusStrategy,
        safe_trs: List[TextRegion],
        badge: BadgeStrategy,
        subject_count: int,
    ) -> TypographyLayout:
        """
        Layout describes how text blocks relate to each other spatially.
        Driven by presence + focus + available safe regions.
        """
        if presence in (TextPresence.NONE, TextPresence.MINIMAL):
            return TypographyLayout.SINGLE_HEADLINE

        if presence == TextPresence.COMPARISON:
            return TypographyLayout.COMPARISON

        if focus == FocusStrategy.DUAL_COMPARISON:
            return TypographyLayout.COMPARISON

        # Multiple safe regions → stacked or split
        if len(safe_trs) >= 3:
            if badge != BadgeStrategy.NONE:
                return TypographyLayout.MULTI_BLOCK
            return TypographyLayout.STACKED

        if len(safe_trs) == 2:
            return TypographyLayout.SPLIT

        # Badge + headline in one corner
        if badge != BadgeStrategy.NONE:
            return TypographyLayout.CORNER_ANCHORED

        return TypographyLayout.SINGLE_HEADLINE

    def _build_layers(
        self,
        presence: TextPresence,
        strategy: HeadlineStrategy,
        badge: BadgeStrategy,
        layout: TypographyLayout,
        primary_tr: TextRegion,
        safe_trs: List[TextRegion],
        alignment: TextAlignment,
        emphasis: EmphasisStrategy,
        max_words: int,
    ) -> List[TypographyLayer]:
        """
        Constructs the ordered layer list. Each layer is a distinct text
        element. Headline is always first and non-optional when text is present.
        Additional layers are optional and only generated when presence/layout
        supports them.
        """
        layers: List[TypographyLayer] = []

        if presence == TextPresence.NONE:
            return layers

        # Badge (floating corner, rendered before headline visually)
        if badge != BadgeStrategy.NONE:
            badge_tr = TextRegion.UPPER_LEFT
            # Place badge opposite to primary text if possible
            if primary_tr in (TextRegion.UPPER_LEFT, TextRegion.LEFT, TextRegion.TOP):
                badge_tr = TextRegion.UPPER_RIGHT
            layers.append(TypographyLayer(
                role="badge", placement=badge_tr,
                alignment=TextAlignment.CENTER,
                max_words=1, emphasis=EmphasisStrategy.BACKGROUND_BOX,
                optional=True,
            ))

        # Headline — core layer
        headline_words = min(max_words, 5)
        layers.append(TypographyLayer(
            role="headline", placement=primary_tr,
            alignment=alignment, max_words=headline_words,
            emphasis=emphasis, optional=False,
        ))

        # Subtitle — only when presence and layout support it
        if presence == TextPresence.HEADLINE_SUPPORT and len(safe_trs) >= 2:
            subtitle_tr = safe_trs[1] if safe_trs[1] != primary_tr else (
                safe_trs[2] if len(safe_trs) > 2 else primary_tr
            )
            layers.append(TypographyLayer(
                role="subtitle", placement=subtitle_tr,
                alignment=alignment, max_words=max(max_words - 3, 3),
                emphasis=EmphasisStrategy.SHADOW, optional=True,
            ))

        # Comparison labels
        if presence == TextPresence.COMPARISON:
            layers.append(TypographyLayer(
                role="label_left", placement=TextRegion.LEFT,
                alignment=TextAlignment.LEFT, max_words=2,
                emphasis=EmphasisStrategy.BACKGROUND_BOX, optional=False,
            ))
            layers.append(TypographyLayer(
                role="label_right", placement=TextRegion.RIGHT,
                alignment=TextAlignment.RIGHT, max_words=2,
                emphasis=EmphasisStrategy.BACKGROUND_BOX, optional=False,
            ))

        return layers

    def _derive_collision_regions(
        self,
        hero: HeroRegion,
        safe_trs: List[TextRegion],
    ) -> List[TextRegion]:
        """
        Collision regions are where text must NOT go — everything not in
        safe_text_regions and particularly near the hero. Derived directly
        from CompositionPlan, not recomputed.
        """
        all_regions = set(TextRegion)
        safe_set = set(safe_trs)
        return [r for r in all_regions if r not in safe_set]

    def _estimate_readability(
        self,
        max_words: int,
        preferred_lines: int,
        neg_space: NegativeSpace,
        emphasis: EmphasisStrategy,
        style: CompositionStyle,
    ) -> ReadabilityTargets:
        """
        Estimates readability confidence per context. Fewer words, more
        space, and strong emphasis all improve mobile/compression scores.
        Infographic layouts are desktop-optimised and may lose detail small.
        """
        base = 0.9 if max_words <= 4 else (0.75 if max_words <= 7 else 0.6)

        # Emphasis helps with compression
        if emphasis in (EmphasisStrategy.GLOW, EmphasisStrategy.STROKE,
                        EmphasisStrategy.BACKGROUND_BOX):
            base = min(base + 0.05, 1.0)

        # Infographic/multi-block reads poorly at thumbnail size
        if style == CompositionStyle.INFOGRAPHIC:
            small_penalty = 0.15
        else:
            small_penalty = 0.05

        mobile = round(min(base * (1.0 if neg_space != NegativeSpace.MINIMAL else 0.85), 1.0), 2)
        return ReadabilityTargets(
            mobile=mobile,
            desktop=round(min(base + 0.05, 1.0), 2),
            tablet=round(min(base + 0.02, 1.0), 2),
            small_thumbnail=round(max(base - small_penalty, 0.3), 2),
            high_compression=round(max(base - 0.1, 0.3), 2),
        )

    def _build_reasoning(
        self,
        strategy: HeadlineStrategy,
        personality: TypographyPersonality,
        emphasis: EmphasisStrategy,
        badge: BadgeStrategy,
        layout: TypographyLayout,
        signals: dict,
        emotion: str,
        domain: str,
    ) -> str:
        active_signals = [k for k, v in signals.items() if v]
        return (
            f"strategy={strategy.value} personality={personality.value} "
            f"emphasis={emphasis.value} badge={badge.value} "
            f"layout={layout.value} emotion={emotion} domain={domain} "
            f"signals=[{', '.join(active_signals) or 'none'}]"
        )

    @staticmethod
    def _fallback_plan(cp: Optional[CompositionPlan]) -> TypographyPlan:
        placement = cp.primary_text_region if cp else TextRegion.BOTTOM
        safe = list(cp.safe_text_regions) if cp else [TextRegion.BOTTOM]
        return TypographyPlan(
            text_presence=TextPresence.HEADLINE_ONLY,
            headline_strategy=HeadlineStrategy.STATEMENT,
            layers=[TypographyLayer(
                role="headline", placement=placement,
                alignment=TextAlignment.CENTER, max_words=4,
                emphasis=EmphasisStrategy.SHADOW, optional=False,
            )],
            primary_placement=placement,
            alignment=TextAlignment.CENTER,
            typography_personality=TypographyPersonality.DRAMATIC,
            emphasis_strategy=EmphasisStrategy.SHADOW,
            badge_strategy=BadgeStrategy.NONE,
            layout_strategy=TypographyLayout.SINGLE_HEADLINE,
            max_words=4,
            preferred_lines=1,
            readability_targets=ReadabilityTargets(),
            collision_regions=[r for r in TextRegion if r not in safe],
            reasoning="fallback: planning error",
            confidence=0.2,
            source="typography_intelligence_engine_fallback",
        )
