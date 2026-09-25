# search_planner.py
"""
Search Planner — Thin Orchestration Layer
============================================

Architectural role
-------------------
Gives callers a single typed entry point (`SearchPlan`) for thumbnail
search strategy, delegating all query generation to the existing
production component:

    ThumbnailQueryBuilder.build_queries() — domain detection, emotion
    extraction, noun/contrast/metaphor extraction, primary/secondary query
    generation, anti-pattern filtering, dedup, face-boosting, intent
    classification.

None of that is reimplemented here.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

try:
    from .thumbnail_query_builder import (
        ThumbnailQueryBuilder,
        _deduplicate_queries,
        _filter_anti_patterns,
    )
except ImportError:
    from thumbnail_query_builder import (  # type: ignore
        ThumbnailQueryBuilder,
        _deduplicate_queries,
        _filter_anti_patterns,
    )

try:
    from .thumbnail_models import SearchPlan, SubjectGraph
except ImportError:
    from thumbnail_models import SearchPlan, SubjectGraph  # type: ignore


class SearchPlanner:
    """Single production API: content signals -> typed SearchPlan."""

    def __init__(self, query_builder: Optional[ThumbnailQueryBuilder] = None) -> None:
        self._builder = query_builder or ThumbnailQueryBuilder()

    def plan(
        self,
        topic: str,
        script: str = "",
        hooks: Optional[List[str]] = None,
        caption: str = "",
        max_queries: int = 12,
        domain_hint: Optional[Dict[str, Any]] = None,
        subject_graph: Optional[SubjectGraph] = None,
    ) -> SearchPlan:
        """
        Build a SearchPlan for `topic`.

        `subject_graph` is optional and purely additive (Session 2): when
        provided, ThumbnailQueryBuilder.build_queries() still does all the
        actual query generation, scoring, and filtering — unchanged. The
        only difference is what corpus it reasons over: the script is
        enriched with the SubjectGraph's expanded entities/concepts before
        being handed to the builder, so the builder's own noun/contrast/
        emotion extraction now sees "CERN, proton beam, ATLAS detector"
        instead of only the literal topic string. Omitting subject_graph
        reproduces Session 1 behavior exactly.
        """
        effective_script = script
        if subject_graph is not None:
            effective_script = self._enrich_script_with_subject_graph(script, subject_graph)

        result = self._builder.build_queries(
            topic=topic,
            script=effective_script,
            hooks=hooks or [],
            caption=caption,
            max_queries=max_queries,
            domain_hint=domain_hint,
        )

        # ── Query budget fix ────────────────────────────────────────────────
        # ThumbnailQueryBuilder.build_queries() already computes a bounded
        # ~60/40 primary/secondary split of `max_queries` internally
        # (thumbnail_query_builder.py, Step 12). Capping BOTH lists at the
        # full `max_queries` here (prior behavior) let primary_queries and
        # secondary_queries each grow back up to max_queries independently
        # once subject_graph enrichment was added -- up to 2x the intended
        # budget (e.g. 12+12=24 instead of ~12 total). Capping each list at
        # its own pre-enrichment length restores the builder's original,
        # bounded split: subject_graph terms are still prioritized within
        # that budget, they just can no longer expand it.
        _budget_primary = len(result.get("primary_queries", []))
        _budget_secondary = len(result.get("secondary_queries", []))

        primary = list(result.get("primary_queries", []))
        secondary = list(result.get("secondary_queries", []))

        if subject_graph is not None and subject_graph.visual_concepts:
            # SubjectGraph's own visual concepts (e.g. "proton beam",
            # "ATLAS detector") are ranked ahead of the builder's generic
            # queries, since they're topic-specific rather than
            # emotion/template-derived.
            primary = _deduplicate_queries(
                _filter_anti_patterns(list(subject_graph.visual_concepts)) + primary
            )
        if subject_graph is not None and subject_graph.curiosity_triggers:
            secondary = _deduplicate_queries(
                secondary + _filter_anti_patterns(list(subject_graph.curiosity_triggers))
            )

        result["primary_queries"] = primary[:_budget_primary]
        result["secondary_queries"] = secondary[:_budget_secondary]

        return SearchPlan.from_builder_result(result=result)

    @staticmethod
    def _enrich_script_with_subject_graph(script: str, subject_graph: SubjectGraph) -> str:
        """Append SubjectGraph's expanded terms as additional corpus text so
        ThumbnailQueryBuilder's existing noun/contrast/emotion extraction
        reasons over the expanded entity set — without altering the
        builder's extraction logic itself."""
        extra_terms = subject_graph.all_search_terms()
        if not extra_terms:
            return script
        return f"{script}\n\n{' '.join(extra_terms)}".strip()