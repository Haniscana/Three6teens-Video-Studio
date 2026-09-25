# composition_intelligence_engine.py
"""
Composition Intelligence Engine — Pre-Render Decision Layer
=============================================================

Architectural role
-------------------
Sits after SubjectIntelligenceEngine and ThumbnailConceptEngine, before any
rendering:

    SubjectGraph + ThumbnailConcept + SearchPlan
            ↓
    CompositionIntelligenceEngine.plan()
            ↓
    CompositionPlan
            ↓
    ThumbnailComposer (Session 5+ consumes it)

Single responsibility: given semantic inputs, decide WHERE and HOW visual
elements should be arranged. Zero rendering — no PIL, no OpenCV, no image
loading, no downloading.

Why this is not a duplication of ThumbnailComposer internals
------------------------------------------------------------
ThumbnailComposer._LayoutSelector and SmartTextPlacer are *reactive*: they
examine the actual loaded pixel image (face positions, brightness regions,
detected objects) to make placement decisions at render time.

This engine is *proactive*: it reasons from the topic's semantic meaning
(what the image SHOULD show, based on SubjectGraph/ThumbnailConcept) to
produce composition *intent* before any image is loaded. These are
complementary layers — the composer can use CompositionPlan to guide its
layout selection rather than deriving all intent from scratch.

Repository reuse
-----------------
- SubjectGraph / ThumbnailConcept / SearchPlan / CompositionPlan — imported
  from thumbnail_models (no duplication).
- No NicheDetector, HookEngine, ThumbnailStrategy, ThumbnailQueryBuilder, or
  ThumbnailReuseCache logic is repeated here. Those remain their modules'
  sole responsibility.
- No hardcoded topic rules. Reasoning is driven by the semantic fields already
  present in SubjectGraph (scientific_concepts, historical_concepts,
  professions, entities, visual_concepts, preferred_render_styles) and
  ThumbnailConcept (emotion, position, hook text).
"""

from __future__ import annotations

import logging
from typing import List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    pass

try:
    from .thumbnail_models import (
        CameraFraming,
        CompositionPlan,
        CompositionStyle,
        DiversityProfile,
        FocusStrategy,
        HeroRegion,
        NegativeSpace,
        SearchPlan,
        SubjectGraph,
        TextRegion,
        VisualHierarchy,
    )
    from john_video_package.services.video.professional_thumbnail_engine import ThumbnailConcept
except ImportError:
    try:
        from thumbnail_models import (  # type: ignore
            CameraFraming,
            CompositionPlan,
            CompositionStyle,
            DiversityProfile,
            FocusStrategy,
            HeroRegion,
            NegativeSpace,
            SearchPlan,
            SubjectGraph,
            TextRegion,
            VisualHierarchy,
        )
        from john_video_package.services.video.professional_thumbnail_engine import ThumbnailConcept
    except ImportError:
        from ..video.professional_thumbnail_engine import ThumbnailConcept  # type: ignore

logger = logging.getLogger(__name__)


class CompositionIntelligenceEngine:
    """
    Single production API:
        plan(subject_graph, concept, search_plan) -> CompositionPlan

    Deterministic, stateless, unit-testable, no I/O.
    """

    def plan(
        self,
        subject_graph: Optional[SubjectGraph],
        concept: Optional[ThumbnailConcept],
        search_plan: Optional[SearchPlan],
    ) -> CompositionPlan:
        """
        Produce a CompositionPlan from available semantic inputs.

        Degrades gracefully: if all inputs are None, returns a sensible
        fallback plan rather than raising — matching the guaranteed-path
        philosophy of _guaranteed_thumbnail_generation().
        """
        try:
            return self._plan_from_inputs(subject_graph, concept, search_plan)
        except Exception as exc:
            logger.warning("CompositionIntelligenceEngine: planning failed (%s), using fallback", exc)
            return self._fallback_plan()

    # ── Core reasoning ───────────────────────────────────────────────────────

    def _plan_from_inputs(
        self,
        sg: Optional[SubjectGraph],
        concept: Optional[ThumbnailConcept],
        sp: Optional[SearchPlan],
    ) -> CompositionPlan:

        # ── Derive semantic signals from available inputs ──────────────────
        has_sg       = sg is not None
        has_concept  = concept is not None

        domain       = (sg.domain if has_sg else None) or (sp.domain if sp else None) or "general"
        emotion      = getattr(concept, "emotion", None) or ""
        hook_text    = getattr(concept, "main_text", None) or getattr(concept, "hook", None) or ""
        render_styles = (sg.preferred_render_styles if has_sg else []) or []

        sci_depth    = len(sg.scientific_concepts) if has_sg else 0
        hist_depth   = len(sg.historical_concepts) if has_sg else 0
        has_people   = bool(sg.professions if has_sg else False)
        has_location = bool(sg.locations if has_sg else False)
        visual_concepts = (sg.visual_concepts if has_sg else []) or []
        primary_subject = (sg.primary_subject if has_sg else "") or hook_text or "subject"
        related = (sg.related_subjects[:2] if has_sg else []) or []
        confidence  = (sg.confidence if has_sg else 0.3)
        source      = "subject_graph" if (has_sg and confidence >= 0.5) else ("concept" if has_concept else "fallback")

        # ── Camera framing ────────────────────────────────────────────────
        camera = self._infer_camera(domain, emotion, sci_depth, hist_depth, has_people, has_location, visual_concepts)

        # ── Hero region ───────────────────────────────────────────────────
        hero_region = self._infer_hero_region(camera, emotion, domain, render_styles)

        # ── Composition style ─────────────────────────────────────────────
        style = self._infer_style(domain, sci_depth, hist_depth, render_styles, emotion)

        # ── Focus strategy ────────────────────────────────────────────────
        focus = self._infer_focus(has_people, related, sci_depth, visual_concepts, domain)

        # ── Negative space ────────────────────────────────────────────────
        neg_space = self._infer_negative_space(style, focus, camera)

        # ── Text regions ──────────────────────────────────────────────────
        primary_text, safe_regions = self._infer_text_regions(hero_region, emotion, style, has_people)

        # ── Visual hierarchy ──────────────────────────────────────────────
        hierarchy = self._infer_hierarchy(primary_subject, related, visual_concepts, domain)

        # ── Support description ───────────────────────────────────────────
        support_desc = related[0] if related else (visual_concepts[1] if len(visual_concepts) > 1 else "")

        reasoning = (
            f"domain={domain}, emotion={emotion or 'none'}, sci_depth={sci_depth}, "
            f"hist_depth={hist_depth}, has_people={has_people}, camera={camera.value}, "
            f"style={style.value}, focus={focus.value}, hero_region={hero_region.value}, "
            f"primary_text={primary_text.value}, neg_space={neg_space.value}, "
            f"source={source}, confidence={confidence:.2f}"
        )

        logger.info("🎨 CompositionPlan: %s", reasoning)

        return CompositionPlan(
            hero_region=hero_region,
            safe_text_regions=safe_regions,
            primary_text_region=primary_text,
            visual_hierarchy=hierarchy,
            negative_space=neg_space,
            camera_framing=camera,
            composition_style=style,
            focus_strategy=focus,
            hero_description=primary_subject,
            support_description=support_desc,
            reasoning=reasoning,
            confidence=confidence,
            source=source,
        )

    # ── Inference helpers — each reasons from semantic signals, no topic lists ─

    def _infer_camera(
        self,
        domain: str,
        emotion: str,
        sci_depth: int,
        hist_depth: int,
        has_people: bool,
        has_location: bool,
        visual_concepts: List[str],
    ) -> CameraFraming:
        # Scientific/technical subjects with no people → wide or medium to show apparatus/environment
        if sci_depth >= 2 and not has_people:
            return CameraFraming.WIDE_ESTABLISHING

        # Historical depth with locations → wide establishing for scale/era
        if hist_depth >= 2 and has_location:
            return CameraFraming.WIDE_ESTABLISHING

        # Strong fear/urgency emotion + people → close-up for visceral reaction
        if emotion in ("fear", "urgency") and has_people:
            return CameraFraming.CLOSE_UP

        # Visual concepts suggesting macro subject (anatomy, cells, etc.)
        vc_lower = " ".join(visual_concepts).lower()
        if any(w in vc_lower for w in ("cell", "molecule", "atom", "micro", "tissue", "nerve")):
            return CameraFraming.MACRO

        # Medical domain with no explicit people → medium (clinical but personal)
        if domain == "health" and not has_people:
            return CameraFraming.MEDIUM

        # Finance/conspiracy/tech with data visualizations → medium
        if domain in ("finance", "conspiracy", "technology") and not has_people:
            return CameraFraming.MEDIUM

        # People-focused, low emotional intensity → portrait
        if has_people and emotion not in ("fear", "urgency"):
            return CameraFraming.PORTRAIT

        # Curiosity/mystery emotion → over-the-shoulder (implies hidden knowledge)
        if emotion == "curiosity":
            return CameraFraming.OVER_THE_SHOULDER

        return CameraFraming.MEDIUM

    def _infer_hero_region(
        self,
        camera: CameraFraming,
        emotion: str,
        domain: str,
        render_styles: List[str],
    ) -> HeroRegion:
        if camera == CameraFraming.WIDE_ESTABLISHING:
            return HeroRegion.WIDE_SCENE

        if camera == CameraFraming.CLOSE_UP:
            # People close-ups with urgency/fear: anchor right so text sits left
            if emotion in ("urgency", "fear"):
                return HeroRegion.RIGHT_THIRD
            return HeroRegion.CENTER

        if camera == CameraFraming.MACRO:
            return HeroRegion.CENTER

        # Scientific/3D renders — subject often centered for symmetry
        if render_styles and render_styles[0] in ("3d_visualization", "scientific_illustration"):
            return HeroRegion.CENTER

        # Asymmetrical: fear/urgency → subject right (text reads left-to-right first)
        if emotion in ("fear", "urgency"):
            return HeroRegion.RIGHT_THIRD

        # Curiosity → left third (leaves mystery space on right)
        if emotion == "curiosity":
            return HeroRegion.LEFT_THIRD

        # Medical domain → right third (leaves left for text/diagnosis framing)
        if domain == "health":
            return HeroRegion.RIGHT_THIRD

        return HeroRegion.CENTER

    def _infer_style(
        self,
        domain: str,
        sci_depth: int,
        hist_depth: int,
        render_styles: List[str],
        emotion: str,
    ) -> CompositionStyle:
        # Explicit render-style preference from SubjectGraph takes priority
        if render_styles:
            primary = render_styles[0]
            if primary in ("scientific_illustration", "3d_visualization"):
                return CompositionStyle.MEDICAL if domain == "health" else CompositionStyle.INFOGRAPHIC
            if primary == "illustration":
                return CompositionStyle.DOCUMENTARY

        # Domain-specific styles take priority over generic sci_depth path —
        # medical topics naturally have high scientific concept counts but
        # should still render as medical, not infographic.
        if domain == "health":
            return CompositionStyle.MEDICAL

        if sci_depth >= 2:
            return CompositionStyle.INFOGRAPHIC

        if hist_depth >= 2:
            return CompositionStyle.DOCUMENTARY

        if emotion in ("fear", "urgency"):
            return CompositionStyle.DRAMATIC

        if domain in ("finance", "technology"):
            return CompositionStyle.ASYMMETRICAL

        if domain in ("spirituality", "motivation"):
            return CompositionStyle.CINEMATIC

        return CompositionStyle.CINEMATIC

    def _infer_focus(
        self,
        has_people: bool,
        related: List[str],
        sci_depth: int,
        visual_concepts: List[str],
        domain: str,
    ) -> FocusStrategy:
        # Two distinct related subjects → dual comparison (before/after, old/new)
        if len(related) >= 2 and not has_people:
            return FocusStrategy.DUAL_COMPARISON

        # Scientific/medical with visual apparatus + subject → foreground/background
        if sci_depth >= 1 and visual_concepts:
            return FocusStrategy.FOREGROUND_BACKGROUND

        # Non-person objects prominent in visual concepts → object emphasis
        if visual_concepts and not has_people:
            return FocusStrategy.OBJECT_EMPHASIS

        # Wide establishing shots → environment
        if domain in ("history", "conspiracy") and not has_people:
            return FocusStrategy.ENVIRONMENT_EMPHASIS

        return FocusStrategy.SINGLE_SUBJECT

    def _infer_negative_space(
        self,
        style: CompositionStyle,
        focus: FocusStrategy,
        camera: CameraFraming,
    ) -> NegativeSpace:
        # Close-up/macro fills most of frame — minimal space left
        if camera in (CameraFraming.CLOSE_UP, CameraFraming.MACRO):
            return NegativeSpace.MINIMAL

        # Infographic/split comparison needs reading room
        if style == CompositionStyle.INFOGRAPHIC:
            return NegativeSpace.LARGE

        if focus == FocusStrategy.DUAL_COMPARISON:
            return NegativeSpace.MODERATE

        # Dramatic/cinematic — subject dominates
        if style in (CompositionStyle.DRAMATIC, CompositionStyle.CINEMATIC):
            return NegativeSpace.MINIMAL

        return NegativeSpace.MODERATE

    def _infer_text_regions(
        self,
        hero_region: HeroRegion,
        emotion: str,
        style: CompositionStyle,
        has_people: bool,
    ) -> tuple[TextRegion, List[TextRegion]]:
        """
        Returns (primary_text_region, [all_safe_regions]).
        Text goes where the hero is NOT — standard composition rule.
        """
        # Hero right → text left
        if hero_region == HeroRegion.RIGHT_THIRD:
            primary = TextRegion.LEFT
            safe = [TextRegion.LEFT, TextRegion.UPPER_LEFT, TextRegion.LOWER_LEFT]

        # Hero left → text right
        elif hero_region == HeroRegion.LEFT_THIRD:
            primary = TextRegion.RIGHT
            safe = [TextRegion.RIGHT, TextRegion.UPPER_RIGHT, TextRegion.LOWER_RIGHT]

        # Full frame / close-up / center — text must fit around subject
        elif hero_region in (HeroRegion.FULL_FRAME, HeroRegion.WIDE_SCENE):
            # Wide/full: bottom bar is the safest since subject fills frame
            primary = TextRegion.BOTTOM
            safe = [TextRegion.BOTTOM, TextRegion.TOP]

        elif hero_region == HeroRegion.CENTER:
            # Subject centered → text top or bottom; emotion dictates which
            if emotion in ("fear", "urgency"):
                primary = TextRegion.TOP  # urgency reads top-down
                safe = [TextRegion.TOP, TextRegion.UPPER_LEFT, TextRegion.UPPER_RIGHT]
            else:
                primary = TextRegion.BOTTOM
                safe = [TextRegion.BOTTOM, TextRegion.LOWER_LEFT, TextRegion.LOWER_RIGHT]

        elif hero_region == HeroRegion.UPPER_THIRD:
            primary = TextRegion.BOTTOM
            safe = [TextRegion.BOTTOM, TextRegion.LOWER_LEFT, TextRegion.LOWER_RIGHT]

        elif hero_region == HeroRegion.LOWER_THIRD:
            primary = TextRegion.TOP
            safe = [TextRegion.TOP, TextRegion.UPPER_LEFT, TextRegion.UPPER_RIGHT]

        else:
            primary = TextRegion.BOTTOM
            safe = [TextRegion.BOTTOM, TextRegion.TOP]

        # Infographic style — center label works
        if style == CompositionStyle.INFOGRAPHIC:
            safe = list({primary, TextRegion.CENTER, *safe})

        return primary, safe

    def _infer_hierarchy(
        self,
        primary_subject: str,
        related: List[str],
        visual_concepts: List[str],
        domain: str,
    ) -> VisualHierarchy:
        support = related[0] if related else (visual_concepts[0] if visual_concepts else "")
        background = related[1] if len(related) > 1 else (visual_concepts[1] if len(visual_concepts) > 1 else "")
        return VisualHierarchy(
            hero=primary_subject,
            support=support,
            background=background,
            effects="depth_of_field" if domain not in ("health", "technology") else "vignette",
            text="caption_overlay",
        )

    # ── Fallback ─────────────────────────────────────────────────────────────

    @staticmethod
    def _fallback_plan() -> CompositionPlan:
        return CompositionPlan(
            hero_region=HeroRegion.CENTER,
            safe_text_regions=[TextRegion.BOTTOM, TextRegion.TOP],
            primary_text_region=TextRegion.BOTTOM,
            visual_hierarchy=VisualHierarchy(hero="subject", text="caption_overlay"),
            negative_space=NegativeSpace.MODERATE,
            camera_framing=CameraFraming.MEDIUM,
            composition_style=CompositionStyle.CINEMATIC,
            focus_strategy=FocusStrategy.SINGLE_SUBJECT,
            hero_description="subject",
            support_description="",
            reasoning="fallback — no semantic inputs available",
            confidence=0.0,
            source="fallback",
        )
