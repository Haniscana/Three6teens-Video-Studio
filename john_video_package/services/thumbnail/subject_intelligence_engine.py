# subject_intelligence_engine.py
# Complete rewritten file with all patches applied

"""
Subject Intelligence Engine — Semantic Expansion Layer
=========================================================

Architectural role
-------------------
Sits between ThumbnailConceptEngine and SearchPlanner:

    topic --> SubjectIntelligenceEngine --> SubjectGraph --> SearchPlanner --> SearchPlan

It does NOT search, does NOT contact stock-image providers, and does NOT
generate final queries. Its only job is semantic expansion: turning a
literal topic string ("Large Hadron Collider") into the entities, concepts,
and visual alternatives a knowledgeable human would associate with it
(CERN, proton beam, ATLAS detector, underground tunnel...) so SearchPlanner
has something richer than the literal topic string to work with.

Repository-reuse decisions (read this before modifying)
----------------------------------------------------------
A full repository check turned up no existing entity-expansion / ontology /
knowledge-graph component:

  - topic_classifier.py / thumbnail_query_builder._detect_domain() only
    classify a topic into one of 8 fixed domain buckets — a different,
    coarser responsibility than entity expansion. We REUSE domain detection
    (via topic_classifier.classify_topic) rather than re-deriving it, since
    SubjectGraph.domain must agree with the rest of the pipeline's domain
    classification.

  - thumbnail_query_builder._extract_key_nouns() is genuine linguistic-
    structure extraction, reused unchanged for the no-LLM fallback path.
    It cannot do entity expansion on its own (it can only surface words
    already present in the input text), which is exactly why it's used as
    the FALLBACK rather than the primary mechanism.

  - intelligent_orchestrator._generate_scene_queries() contains the only
    existing LLM-call pattern in the repo: an OpenRouter/xAI model cascade
    (Kimi K2 -> Nemotron Ultra -> Gemma) with JSON-array parsing and
    graceful degradation to a non-LLM fallback. It is NOT extracted as a
    reusable module — it's a private async method coupled to several other
    instance methods on the orchestrator class — so it can't be imported
    without duplicating that coupling. This engine follows the same *shape*
    (model cascade, strict JSON contract, guaranteed fallback) as a
    deliberate consistency choice, not a copy of its code.

No hardcoded per-domain entity dictionaries exist in this module. Domain
only selects which *render-style ranking* to suggest (see
_RENDER_STYLE_BY_DOMAIN below, which is a styling preference list, not an
entity list) — every actual entity/concept comes from the LLM or, when
unavailable, from linguistic extraction of the input text itself.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Optional

try:
    import aiohttp
    _AIOHTTP_OK = True
except ImportError:
    _AIOHTTP_OK = False

try:
    from .thumbnail_query_builder import _extract_key_nouns
except ImportError:
    from thumbnail_query_builder import _extract_key_nouns  # type: ignore

try:
    from .topic_classifier import classify_topic
except ImportError:
    from topic_classifier import classify_topic  # type: ignore

try:
    from .thumbnail_models import SubjectGraph
except ImportError:
    from thumbnail_models import SubjectGraph  # type: ignore

logger = logging.getLogger(__name__)

# Model cascade — mirrors intelligent_orchestrator._generate_scene_queries's
# existing fallback order for consistency, not duplication (different prompt,
# different output schema, isolated module).
# 2026-09-23: previous slugs (kimi-k2, nemotron-ultra-253b, gemma-3-27b) are dead
# (402/404) -- OpenRouter's free catalog rotates often. "openrouter/free" goes first:
# it's OpenRouter's own router that auto-picks a currently-live free model instead of
# a slug that can rot, so this cascade should survive future rotations better than a
# fixed list alone. Two currently-live named models follow as a fallback.
_LLM_MODEL_CASCADE = [
    "openrouter/free",
    "qwen/qwen3.8-27b:free",
    "z-ai/glm-5.2:free",
]

# Render-style *preference ranking* per domain — NOT an entity list. This is
# the one legitimately domain-shaped piece of config the spec itself asked
# for ("Illustration / Scientific rendering / Photography / 3D
# visualization ... rank them appropriately"), so it's an explicit, narrow
# styling table rather than a disguised entity dictionary.
_RENDER_STYLE_BY_DOMAIN: Dict[str, List[str]] = {
    "health":       ["photograph", "scientific_illustration", "3d_visualization"],
    "technology":   ["3d_visualization", "photograph", "illustration"],
    "history":      ["photograph", "illustration", "3d_visualization"],
    "spirituality": ["photograph", "illustration"],
    "psychology":   ["photograph", "illustration"],
    "conspiracy":   ["photograph", "illustration"],
    "finance":      ["photograph", "illustration"],
    "motivation":   ["photograph"],
    "general":      ["photograph", "illustration"],
}
# Science/research topics lean harder on illustration+3D than the coarse
# 8-bucket domain taxonomy captures; SubjectGraph.domain stays the
# classifier's value, but render style additionally checks this signal.
_SCIENTIFIC_RENDER_STYLES = ["3d_visualization", "scientific_illustration", "photograph"]


class SubjectIntelligenceEngine:
    """
    Single production API: topic (+ optional script) -> SubjectGraph.

    Dependency injection
    ---------------------
    `api_key` / `base_url` can be injected for testing or to point at a
    specific provider; otherwise resolved from the same env vars the
    orchestrator already uses (OPENROUTER_API_KEY / XAI_API_KEY /
    GROK_API_KEY), so no new credential wiring is required.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout_seconds: int = 10,
    ) -> None:
        # Phase 1 fix: the previous version picked _api_key and _base_url from two
        # INDEPENDENT env-var checks instead of tracking which key was actually
        # selected. If only GROK_API_KEY was set (no OPENROUTER_API_KEY, no
        # XAI_API_KEY), _base_url still resolved to OpenRouter -- sending the Grok
        # key to OpenRouter's endpoint. Every request 401'd, every model in the
        # cascade "failed", on every single run: this is why SubjectIntelligenceEngine
        # (and downstream domain/subject detection) never once used the LLM path and
        # always fell back to keyword/regex extraction. Fixed by resolving key and
        # endpoint together, from whichever one env var is actually present.
        if api_key:
            self._api_key, self._key_source = api_key, "explicit"
        elif os.getenv("OPENROUTER_API_KEY"):
            self._api_key, self._key_source = os.getenv("OPENROUTER_API_KEY"), "openrouter"
        elif os.getenv("XAI_API_KEY"):
            self._api_key, self._key_source = os.getenv("XAI_API_KEY"), "xai"
        elif os.getenv("GROK_API_KEY"):
            self._api_key, self._key_source = os.getenv("GROK_API_KEY"), "xai"  # GROK_API_KEY pairs with x.ai's endpoint
        else:
            self._api_key, self._key_source = "", None

        _endpoint_by_source = {
            "explicit": "https://openrouter.ai/api/v1",
            "openrouter": "https://openrouter.ai/api/v1",
            "xai": "https://api.x.ai/v1",
            None: "https://openrouter.ai/api/v1",
        }
        self._base_url = base_url or _endpoint_by_source[self._key_source]
        self._timeout = timeout_seconds
        if not self._api_key:
            logger.info(
                "SubjectIntelligenceEngine: no OPENROUTER_API_KEY / XAI_API_KEY / "
                "GROK_API_KEY set -- will use linguistic-extraction fallback only")

    async def expand(self, topic: str, script: str = "") -> SubjectGraph:
        """
        Produce a SubjectGraph for `topic`. Always returns a usable graph —
        falls back to deterministic linguistic extraction if the LLM is
        unavailable or fails, exactly mirroring the guaranteed-fallback
        pattern already used elsewhere in this pipeline.
        """
        topic = (topic or "").strip()
        if not topic:
            raise ValueError("SubjectIntelligenceEngine.expand: 'topic' must be non-empty")

        domain = classify_topic(topic, script)["domain"]

        graph: Optional[SubjectGraph] = None
        if self._api_key and _AIOHTTP_OK:
            graph = await self._expand_via_llm(topic, script, domain)

        if graph is None:
            graph = self._expand_via_linguistic_fallback(topic, script, domain)

        return graph

    # ── LLM expansion ────────────────────────────────────────────────────────

    async def _expand_via_llm(self, topic: str, script: str, domain: str) -> Optional[SubjectGraph]:
        prompt = (
            "You are a domain-agnostic semantic expansion engine for a thumbnail "
            "image search system. Given a video topic, identify the real-world "
            "entities, concepts, and visual alternatives a knowledgeable person "
            "would associate with it — works for medicine, science, history, "
            "technology, finance, law, or any other field, with no special-cased "
            "domain logic.\n\n"
            f'TOPIC: "{topic}"\n'
            f'SCRIPT EXCERPT: "{(script or "")[:400]}"\n\n'
            "Return ONLY a JSON object with this exact schema, nothing else:\n"
            "{\n"
            '  "primary_subject": str,\n'
            '  "related_subjects": [str, ...],\n'
            '  "supporting_concepts": [str, ...],\n'
            '  "visual_concepts": [str, ...],\n'
            '  "locations": [str, ...],\n'
            '  "entities": [str, ...],\n'
            '  "professions": [str, ...],\n'
            '  "events": [str, ...],\n'
            '  "scientific_concepts": [str, ...],\n'
            '  "historical_concepts": [str, ...],\n'
            '  "curiosity_triggers": [str, ...],\n'
            '  "confidence": float (0.0-1.0)\n'
            "}\n"
            "Every list may be empty if not applicable to this topic. Do not "
            "invent unrelated entities; stay grounded in what this topic "
            "actually implies."
        )

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        model_list = _LLM_MODEL_CASCADE if "openrouter" in self._base_url else ["grok-3-mini"]

        for model in model_list:
            payload = {
                "model": model,
                "max_tokens": 600,
                "messages": [{"role": "user", "content": prompt}],
            }
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.post(
                        f"{self._base_url}/chat/completions",
                        json=payload,
                        headers=headers,
                        timeout=aiohttp.ClientTimeout(total=self._timeout),
                    ) as resp:
                        if resp.status != 200:
                            _body = await resp.text()
                            logger.warning(
                                "SubjectIntelligenceEngine: model %s HTTP %s (source=%s, base_url=%s): %s",
                                model, resp.status, self._key_source, self._base_url, _body[:200])
                            continue
                        data = await resp.json()
                        raw = data["choices"][0]["message"]["content"].strip()
                        raw = raw.replace("```json", "").replace("```", "").strip()
                        parsed = json.loads(raw)
                        return self._graph_from_llm_payload(parsed, topic, domain)
            except Exception as exc:
                logger.warning("SubjectIntelligenceEngine: model %s failed: %s", model, exc)
                continue

        logger.warning("SubjectIntelligenceEngine: all LLM models failed, falling back to linguistic extraction")
        return None

    def _graph_from_llm_payload(self, parsed: Dict[str, Any], topic: str, domain: str) -> SubjectGraph:
        def _list(key: str) -> List[str]:
            val = parsed.get(key, [])
            return [str(v).strip() for v in val if str(v).strip()] if isinstance(val, list) else []

        return SubjectGraph(
            primary_subject=str(parsed.get("primary_subject") or topic).strip(),
            related_subjects=_list("related_subjects"),
            supporting_concepts=_list("supporting_concepts"),
            visual_concepts=_list("visual_concepts"),
            locations=_list("locations"),
            entities=_list("entities"),
            professions=_list("professions"),
            events=_list("events"),
            scientific_concepts=_list("scientific_concepts"),
            historical_concepts=_list("historical_concepts"),
            curiosity_triggers=_list("curiosity_triggers"),
            preferred_render_styles=self._render_styles(domain, parsed.get("scientific_concepts")),
            domain=domain,
            confidence=float(parsed.get("confidence", 0.6) or 0.6),
            source="llm",
        )

    # ── Deterministic fallback (no LLM available / LLM failed) ─────────────────

    def _expand_via_linguistic_fallback(self, topic: str, script: str, domain: str) -> SubjectGraph:
        """
        Reuses thumbnail_query_builder._extract_key_nouns — genuine
        linguistic-structure extraction, no hardcoded entity lists. This
        cannot invent entities absent from the text (e.g. won't produce
        "CERN" from "Large Hadron Collider" alone), which is an honest,
        bounded degradation versus the LLM path, not a silent approximation
        of it.
        """
        corpus = f"{topic} {script}".strip()
        nouns = _extract_key_nouns(corpus, exclude=[topic.lower()])

        return SubjectGraph(
            primary_subject=topic,
            related_subjects=nouns[:5],
            supporting_concepts=nouns[5:8],
            visual_concepts=[],
            locations=[],
            entities=[],
            professions=[],
            events=[],
            scientific_concepts=[],
            historical_concepts=[],
            curiosity_triggers=[],
            preferred_render_styles=self._render_styles(domain, None),
            domain=domain,
            confidence=0.3,
            source="fallback",
        )

    @staticmethod
    def _render_styles(domain: str, scientific_concepts: Optional[List[str]]) -> List[str]:
        if scientific_concepts:
            return list(_SCIENTIFIC_RENDER_STYLES)
        return list(_RENDER_STYLE_BY_DOMAIN.get(domain, _RENDER_STYLE_BY_DOMAIN["general"]))