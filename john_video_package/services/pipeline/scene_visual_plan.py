"""
scene_visual_plan.py
====================
Structured Visual Planning System for the documentary video pipeline.

Replaces flat query lists with a rich SceneVisualPlan that carries:
  - preferred_media  (video | image | mixed)
  - weighted query tiers  (primary > supporting > image > fallback)
  - forbidden_visuals     (semantic rejection list)
  - required_visuals      (must-have visual elements)
  - era / genre / tone    (used by scoring and era-filtering)

Usage (at script-processing time, BEFORE retrieval):
    planner = VisualPlanner()
    plan = await planner.plan(scene_text, topic)
    scene_data["visual_plan"] = plan

Query weights used at retrieval time:
    primary_queries    → 1.0   (fire first, highest priority)
    image_queries      → 0.7   (fire for image sources)
    supporting_queries → 0.6   (fire after primary)
    fallback_queries   → 0.2   (fire ONLY if all above yield zero results)

Model configuration:
    VISUAL_PLANNER_MODELS is an ordered preference list.
    The planner tries each in turn and stops at the first success.
    Swap or reorder freely — the system is model-agnostic.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
try:
    from .scene_director import VisualDirection
    from .query_synthesizer import SearchPlan, SearchStrategy
    from .medical_ontology import all_known_organs, all_known_conditions, MEDICAL_ONTOLOGY
except ImportError:
    from scene_director import VisualDirection
    from query_synthesizer import SearchPlan, SearchStrategy
    from .medical_ontology import all_known_organs, all_known_conditions, MEDICAL_ONTOLOGY

import aiohttp
__all__ = ["SceneVisualPlan", "VisualPlanner"]

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Model configuration — swap freely, order = preference
# ---------------------------------------------------------------------------
VISUAL_PLANNER_MODELS: List[str] = [
    # Free tier models that actually respond — paid models removed (402 = no credits)
    "meta-llama/llama-3.3-70b-instruct:free",
    "meta-llama/llama-3.1-70b-instruct:free",
    "google/gemini-2.0-flash-exp:free",
    "mistralai/mistral-7b-instruct:free",
    "meta-llama/llama-3.1-8b-instruct:free",
]

# Timeout for planner API call (seconds).  Keep aggressive — retrieval can't stall.
PLANNER_TIMEOUT = 12

# The visual planner system prompt (provided by you, embedded here verbatim)
_VISUAL_PLANNER_SYSTEM_PROMPT = """\
You are an elite multimodal stock footage planner for an automated AI documentary video engine.

Your job is to analyze narration and generate highly relevant visual search plans for:
* Videos
* Images
* Historical media
* Editorial visuals
* Documentary-style visuals

Your outputs will be used across:
* Pexels
* Pixabay
* Unsplash
* Wikimedia Commons
* Openverse/Open Images
* General stock engines

IMPORTANT:
This system must select the BEST VISUAL ASSET, not always a video.
A strong image is often better than a weak video.

Examples:
GOOD:
historical image of Moses
biblical illustration
high-quality Wikimedia historical image
medical diagram
scientific illustration

BAD:
irrelevant cinematic ocean footage
city lights timelapse
generic drone shot
sad random person
abstract filler footage

PRIMARY OBJECTIVE:
Generate retrieval-friendly search queries that maximize SEMANTIC RELEVANCE.
You are NOT a summarizer. You are a cinematic visual planner.

You think like: documentary editor, historical researcher, stock media curator, visual storyteller.

For every scene:
1. Understand the REAL meaning.
2. Infer visual intent.
3. Infer genre.
4. Infer emotional tone.
5. Infer historical era.
6. Infer best visual modality: video | image | mixed
7. Generate diversified search queries.
8. Prevent irrelevant visual drift.

CRITICAL RULES:
1. NEVER produce generic keywords.
BAD: ["pressure", "change", "people"]
GOOD: ["soccer player exhausted during match", "biblical crowd crossing desert", "doctor treating emergency patient"]

2. THINK VISUALLY, NOT ABSTRACTLY
If narration says "pressure":
sports pressure → "football team struggling in match"
war pressure → "soldiers preparing for battle"
biblical suffering → "ancient crowd walking desert"
medical pressure → "doctor emergency room stress"

3. IMAGE-FIRST INTELLIGENCE
Prefer images when: historical content, biblical content, educational explanation, scientific concepts,
anatomy, ancient civilizations, rare historical events, maps, diagrams, symbolic educational scenes.
Wikimedia and Openverse should be strongly favored for biblical scenes, historical figures,
ancient civilizations, medical diagrams, educational explanation.

4. VIDEO IS NOT ALWAYS BETTER
A weak video must NEVER outrank a highly relevant image.

5. QUERY DIVERSIFICATION
Generate PRIMARY QUERIES (most accurate direct visuals),
SUPPORTING QUERIES (alternative angles/context),
IMAGE QUERIES (high-quality still image retrieval),
FALLBACK QUERIES (contextual backups — NEVER generic).

6. AVOID VISUAL FILLER
Avoid: ocean footage, city lights, random skyline, unrelated nurse clips,
sunsets, abstract drone footage, generic emotional faces — unless directly relevant.

7. RESPECT TIME PERIOD
biblical → robes, desert, tribal groups, ancient architecture
historical → era-correct clothing and environments
modern → phones, hospitals, cities
future → technology, robotics, advanced visuals

8. FORBIDDEN VISUALS
List specific visual patterns that must be rejected for this scene.
Be precise — e.g. "modern office buildings", "smartphones", "city skyline timelapse".

9. STAY IN THIS SCENE'S OWN DOMAIN
Only use vocabulary from the genre you infer for THIS scene's narration.
Do NOT blend in words from other domains (spiritual, medical, sports, financial,
historical) unless the narration itself explicitly references them.
Example: a scene about sunlight and atmosphere is SCIENCE — do not append
words like "spiritual", "prayer", "medical", or "hospital" to its queries.

Return STRICT JSON ONLY. No preamble, no markdown fences.

FORMAT:
{
  "scene_understanding": "...",
  "visual_intent": "...",
  "genre": "...",
  "emotional_tone": "...",
  "visual_era": "...",
  "preferred_media": "video|image|mixed",
  "required_visuals": [],
  "forbidden_visuals": [],
  "primary_queries": [],
  "supporting_queries": [],
  "image_queries": [],
  "fallback_queries": []
}
"""


# ---------------------------------------------------------------------------
# Data Structure
# ---------------------------------------------------------------------------

@dataclass
class SceneVisualPlan:
    """
    Structured visual plan for one scene.
    Produced by VisualPlanner.plan() and attached to scene_data["visual_plan"].

    Query tier weights (used by the retrieval loop):
        primary_queries    → 1.0
        image_queries      → 0.7
        supporting_queries → 0.6
        fallback_queries   → 0.2  (rescue only — never fires first)
    """
    scene_understanding: str = ""
    visual_intent: str = ""
    genre: str = ""
    emotional_tone: str = ""
    visual_era: str = ""                          # e.g. "biblical", "modern", "ancient", "future"
    preferred_media: str = "mixed"                # "video" | "image" | "mixed"
    visual_modality: str = "live_footage"          # raw AI-classified modality from
                                                    # VisualDirection.visual_modality (scene_director.py);
                                                    # stays at default for keyword-fallback/legacy-JSON
                                                    # plans, which have no LLM modality classification

    required_visuals: List[str] = field(default_factory=list)
    forbidden_visuals: List[str] = field(default_factory=list)

    primary_queries: List[str] = field(default_factory=list)
    supporting_queries: List[str] = field(default_factory=list)
    image_queries: List[str] = field(default_factory=list)
    fallback_queries: List[str] = field(default_factory=list)

    # Metadata
    source: str = "ai"    # "ai" | "keyword_fallback"

    # ------------------------------------------------------------------
    # Convenience helpers
    # ------------------------------------------------------------------

    def weighted_queries(self) -> List[Tuple[str, float]]:
        """
        Returns all queries as (query, weight) tuples, sorted by weight descending.
        Use this in the retrieval loop to fire high-weight queries first.
        """
        out: List[Tuple[str, float]] = []
        for q in self.primary_queries:
            out.append((q, 1.0))
        for q in self.image_queries:
            out.append((q, 0.7))
        for q in self.supporting_queries:
            out.append((q, 0.6))
        for q in self.fallback_queries:
            out.append((q, 0.2))
        # Deduplicate while preserving first occurrence and highest weight
        seen: Dict[str, float] = {}
        result: List[Tuple[str, float]] = []
        for q, w in out:
            if q not in seen:
                seen[q] = w
                result.append((q, w))
        return result

    def all_queries_flat(self, max_total: int = 18) -> List[str]:
        """Flat ordered list for backward-compatible use (primary first)."""
        wq = self.weighted_queries()
        return [q for q, _ in wq[:max_total]]

    def is_era_restricted(self) -> bool:
        """True when the plan forbids modern-era content."""
        return self.visual_era.lower() in (
            "biblical", "ancient", "medieval", "historical",
            "bronze age", "iron age", "antiquity",
        )

    def prefers_image(self) -> bool:
        return self.preferred_media == "image"

    def prefers_video(self) -> bool:
        return self.preferred_media == "video"

    def to_dict(self) -> dict:
        return {
            "scene_understanding": self.scene_understanding,
            "visual_intent": self.visual_intent,
            "genre": self.genre,
            "emotional_tone": self.emotional_tone,
            "visual_era": self.visual_era,
            "preferred_media": self.preferred_media,
            "visual_modality": self.visual_modality,
            "required_visuals": self.required_visuals,
            "forbidden_visuals": self.forbidden_visuals,
            "primary_queries": self.primary_queries,
            "supporting_queries": self.supporting_queries,
            "image_queries": self.image_queries,
            "fallback_queries": self.fallback_queries,
            "source": self.source,
        }


# ---------------------------------------------------------------------------
# Keyword-based fallback planner (no API required)
# ---------------------------------------------------------------------------

class _KeywordFallbackPlanner:
    """
    Produces a SceneVisualPlan purely from keyword matching.
    Used when: no API key, all models fail, or timeout fires.
    Always returns a valid plan — never raises.
    """

    _DOMAIN_RULES: List[Tuple[List[str], str, str, str]] = [
        # (trigger_keywords, genre, visual_era, preferred_media)
        (
            ["biblical", "moses", "israelite", "exodus", "pharaoh", "jesus", "christ",
             "apostle", "scripture", "gospel", "old testament", "new testament",
             "crucifixion", "resurrection", "passover", "sinai", "judea", "galilee"],
            "biblical", "biblical", "image",
        ),
        (
            ["ancient", "roman", "greek", "egypt", "pharaoh", "empire", "civilization",
             "medieval", "crusade", "viking", "renaissance", "century",
             "colony", "colonial", "colonist", "settlement", "settler", "settlers",
             "expedition", "voyage", "explorer", "frontier", "pioneer", "fort"],
            "historical", "historical", "image",
        ),
        (
            ["medical", "doctor", "patient", "hospital", "diagnosis", "surgery",
             "anatomy", "disease", "symptom", "treatment", "clinical", "virus",
             "cancer", "diabetes", "hiv", "cardiac", "neuro"],
            "medical", "modern", "mixed",
        ),
        (
            ["football", "soccer", "basketball", "tennis", "athlete", "sport",
             "match", "game", "player", "team", "coach", "stadium", "tournament"],
            "sports", "modern", "video",
        ),
        (
            ["god", "faith", "prayer", "church", "spiritual", "worship", "soul",
             "divine", "sacred", "meditation", "temple", "mosque", "holy"],
            "spiritual", "mixed", "mixed",
        ),
        (
            ["science", "physics", "chemistry", "biology", "space", "galaxy",
             "quantum", "dna", "gene", "evolution", "cosmos", "neuron"],
            "science", "modern", "mixed",
        ),
        (
            ["finance", "money", "invest", "stock", "market", "economy",
             "wealth", "budget", "crypto", "business", "startup"],
            "finance", "modern", "video",
        ),
    ]

    _ERA_FORBIDDEN: Dict[str, List[str]] = {
        "biblical": [
            "smartphone", "car", "skyscraper", "modern building", "office",
            "laptop", "television", "drone footage", "contemporary cityscape",
            "modern church", "podcast studio", "led screen",
        ],
        "historical": [
            "smartphone", "car", "modern technology", "office building",
            "contemporary city", "laptop", "drone",
        ],
        "ancient": [
            "smartphone", "car", "skyscraper", "modern", "office", "laptop",
        ],
    }

    def _detect_domain(self, text: str, topic: str) -> Tuple[str, str, str]:
        combined = (text + " " + topic).lower()
        for keywords, genre, era, media in self._DOMAIN_RULES:
            if any(re.search(rf'\b{re.escape(kw)}\b', combined) for kw in keywords):
                return genre, era, media
        return "general", "modern", "mixed"

    def _extract_nouns(self, text: str, max_n: int = 4) -> List[str]:
        stop = {
            "that", "this", "with", "from", "have", "been", "will", "when",
            "what", "they", "your", "also", "just", "very", "more", "some",
            "their", "there", "about", "would", "could", "should", "those",
        }
        words = [w.lower() for w in re.findall(r'\b[a-zA-Z]{4,}\b', text)
                 if w.lower() not in stop]
        # Deduplicate preserving order
        seen: set = set()
        unique = [w for w in words if not (w in seen or seen.add(w))]  # type: ignore
        return unique[:max_n]

    def build(self, scene_text: str, topic: str) -> SceneVisualPlan:
        genre, era, preferred_media = self._detect_domain(scene_text, topic)
        topic_nouns = self._extract_nouns(topic, 3)
        scene_nouns = self._extract_nouns(scene_text, 6)
        scene_only_nouns = [w for w in scene_nouns if w not in topic_nouns][:4]
        combined_nouns = list(dict.fromkeys(topic_nouns + scene_nouns))

        primary: List[str] = []
        if scene_only_nouns:
            primary.append(f"{topic} {scene_only_nouns[0]}")
            if len(scene_only_nouns) >= 2:
                primary.append(f"{topic} {scene_only_nouns[0]} {scene_only_nouns[1]}")
        if combined_nouns:
            primary.append(" ".join(combined_nouns[:4]))
            if topic.strip() and combined_nouns:
                primary.append(f"{topic} {combined_nouns[0]}")
        if not primary:
            primary = [topic or scene_text[:60]]

        _sn0 = scene_only_nouns[0] if scene_only_nouns else (combined_nouns[0] if combined_nouns else "")

        supporting: List[str] = []
        if genre == "biblical":
            supporting = [
                f"ancient {topic} {_sn0} biblical illustration".strip(),
                f"historical {topic} {_sn0} desert scene".strip(),
                f"{topic} {_sn0} ancient artwork".strip(),
            ]
        elif genre == "historical":
            supporting = [
                f"historical illustration {topic} {_sn0}".strip(),
                f"ancient {topic} {_sn0} period artwork".strip(),
                f"{topic} {_sn0} historical reenactment".strip(),
            ]
        elif genre == "medical":
            supporting = [
                f"{topic} {_sn0} medical diagram anatomy".strip(),
                f"{topic} {_sn0} clinical illustration".strip(),
                f"{topic} {_sn0} educational medical".strip(),
            ]
        elif genre == "sports":
            supporting = [
                f"{topic} {_sn0} match gameplay footage".strip(),
                f"{topic} {_sn0} player in action".strip(),
                f"{topic} stadium crowd".strip(),
            ]
        elif genre == "spiritual":
            supporting = [
                f"{topic} {_sn0} peaceful contemplation".strip(),
                f"{topic} {_sn0} ancient sacred place".strip(),
                f"prayer meditation {topic} {_sn0}".strip(),
            ]
        else:
            supporting = [
                f"{topic} {_sn0} documentary footage".strip(),
                f"{topic} {_sn0} close up detail".strip(),
            ]

        image_queries: List[str] = []
        if era in ("biblical", "historical", "ancient"):
            image_queries = [
                f"{topic} {_sn0} historical illustration".strip(),
                f"{topic} {_sn0} ancient artwork painting".strip(),
                f"{topic} biblical era illustration",
                f"{' '.join(combined_nouns[:3])} historical image",
            ]
        elif genre == "medical":
            image_queries = [
                f"{topic} {_sn0} anatomy diagram labeled".strip(),
                f"{topic} {_sn0} medical illustration educational".strip(),
                f"{topic} clinical diagram",
            ]
        elif genre == "science":
            image_queries = [
                f"{topic} {_sn0} scientific diagram illustration".strip(),
                f"{topic} educational infographic",
            ]
        else:
            image_queries = [
                f"{topic} {_sn0} high quality image".strip(),
                f"{topic} documentary photograph",
            ]

        fallback: List[str] = []
        if topic:
            fallback = [
                topic,
                f"{topic} {_sn0}".strip() if _sn0 else f"{topic} documentary",
                f"{genre} {topic}" if genre != "general" else f"{topic} visual",
            ]
        else:
            fallback = [scene_text[:40]]

        forbidden = self._ERA_FORBIDDEN.get(era, [])

        return SceneVisualPlan(
            scene_understanding=f"Keyword-classified as {genre}/{era}",
            visual_intent=f"Show {genre} content for: {topic}",
            genre=genre,
            emotional_tone="neutral",
            visual_era=era,
            preferred_media=preferred_media,
            required_visuals=[],
            forbidden_visuals=forbidden,
            primary_queries=primary,
            supporting_queries=supporting,
            image_queries=image_queries,
            fallback_queries=fallback,
            source="keyword_fallback",
        )


# Static translation table only — not reasoning, not query generation.
# Mirrors query_synthesizer.py's asset-type semantics for legacy compatibility.
_MODALITY_TO_MEDIA: Dict[str, str] = {
    "live_footage": "video", "medical_animation": "video",
    "scientific_animation": "video", "cgi": "video",
    "diagram": "image", "medical_illustration": "image",
    "technical_illustration": "image", "symbolic_imagery": "image",
    "historical_artwork": "image", "infographic": "image",
    "map": "image", "microscopy": "image",
}

_KNOWN_LEGACY_GENRES = {"biblical", "historical", "medical", "sports", "spiritual", "general", "science"}


def _bucket_search_plan_queries(search_plan: "SearchPlan") -> Tuple[List[str], List[str], List[str], List[str]]:
    """Deterministic transform of SearchPlan.strategies into legacy query tiers.
    Uses only existing priority/expected_asset_type/strategy_type — generates
    no new queries, invents no new phrases."""
    strategies = sorted(search_plan.strategies, key=lambda s: s.priority)
    fallback_strats = [s for s in strategies if s.strategy_type == "fallback_semantic"]
    non_fallback = [s for s in strategies if s.strategy_type != "fallback_semantic"]
    image_only = [s for s in non_fallback if s.expected_asset_type == "image"]
    primary_source = non_fallback[:1]
    supporting_source = non_fallback[1:]

    def _flat(strats, limit):
        out: List[str] = []
        for s in strats:
            for p in s.phrases:
                if p not in out:
                    out.append(p)
        return out[:limit]

    return (_flat(primary_source, 6), _flat(supporting_source, 6),
            _flat(image_only, 6), _flat(fallback_strats, 4))


# ---------------------------------------------------------------------------
# Main Visual Planner
# ---------------------------------------------------------------------------

def _build_term_system_membership() -> Dict[str, frozenset]:
    """Term -> set of systems that term belongs to (organs + conditions).
    Built once from MEDICAL_ONTOLOGY's existing organs/conditions lists —
    reuses the source-of-truth ontology graph as-is. A term may legitimately
    belong to more than one system (e.g. 'hippocampus' is both neurological
    and psychiatric), so this is deliberately a term -> set-of-systems
    mapping rather than a term -> single-system dictionary."""
    membership: Dict[str, set] = {}
    for system, data in MEDICAL_ONTOLOGY.items():
        for term in list(data.get("organs", [])) + list(data.get("conditions", [])):
            key = term.replace("_", " ")
            membership.setdefault(key, set()).add(system)
    return {k: frozenset(v) for k, v in membership.items()}


_TERM_SYSTEM_MEMBERSHIP: Dict[str, frozenset] = _build_term_system_membership()


def _find_ontology_anchor(text: str, system: Optional[str] = None) -> Optional[str]:
    """Scans text for the most specific known ontology term (organ or
    condition), word-boundary matched to avoid substring false-positives
    (e.g. 'colon' inside 'colony'). Reuses all_known_organs()/
    all_known_conditions() only — invents no new terms.

    When `system` is provided (the scene's primary physiological system,
    e.g. from direction.ontology_intent.get("system")) and is known
    (not None/"unknown"), prefers ontology terms belonging to that system
    — using the term -> set-of-systems membership map so multi-system
    terms (like 'hippocampus') remain valid anchors for every system they
    actually belong to. If a primary system is known and no same-system
    anchor exists in the text, returns None rather than injecting an
    unrelated-system term.

    When `system` is None/"unknown"/absent, preserves the original
    behavior: the longest (most specific) match across all systems."""
    import re
    text_l = text.lower()
    hits = [
        t.replace("_", " ") for t in (all_known_organs() | all_known_conditions())
        if re.search(rf'\b{re.escape(t.replace("_", " "))}\b', text_l)
    ]
    if not hits:
        return None

    if system and system != "unknown":
        same_system_hits = [
            h for h in hits if system in _TERM_SYSTEM_MEMBERSHIP.get(h, frozenset())
        ]
        return max(same_system_hits, key=len) if same_system_hits else None

    return max(hits, key=len)


def _semantic_query_intelligence(
    primary: List[str], supporting: List[str],
    image_q: List[str], fallback: List[str],
    semantic_context: str, forbidden_terms: List[str],
    primary_concept: str = "",
    primary_system: Optional[str] = None,
) -> Tuple[List[str], List[str], List[str], List[str]]:
    """Deterministic, non-AI refinement of already-generated provider phrases.
    Falls back to the original lists unchanged on any error.

    Stage 1 (single semantic authority): the anchor fallback uses
    SceneDirector's own primary_concept rather than independently
    reclassifying semantic_context via detect_category(). Semantic
    reasoning about what this scene IS happens once, in SceneDirector;
    this function only decides how to phrase already-decided concepts.

    `primary_system` threads the scene's already-established ontology
    system (from direction.ontology_intent.get("system")) into ontology
    anchor selection, so unrelated-system terms occurring in narration
    can't hijack the anchor. See _find_ontology_anchor().

    PRIMARY VISUAL TARGET ordering (Patch J): SceneDirector's
    primary_concept is the sole semantic authority for the scene's
    intended visual target (LLM-reasoned, domain-general — not just
    medical). It must dominate the deterministic ontology-anchor scan,
    not be overridden by it: _find_ontology_anchor() only knows a closed
    organ/condition vocabulary and, left unchecked first, could pick a
    different same-system term incidentally present in the narration
    over an already-correct primary_concept. The anchor scan is used
    only when primary_concept is unset (the static SceneDirector
    fallback path, where no AI reasoning occurred)."""
    try:
        pc = (primary_concept or "").strip()
        anchor = pc or _find_ontology_anchor(semantic_context, primary_system)

        # "-term" operators broke Pixabay (0 hits) and often excluded on-topic words;
        # avoid_terms are enforced by ValidationLayer instead.
        neg_suffix = ""

        def _refine(queries: List[str]) -> List[str]:
            seen, out = set(), []
            for q in queries:
                q_clean = " ".join((q or "").split())
                if not q_clean:
                    continue
                key = q_clean.lower()
                if key in seen:
                    continue
                seen.add(key)
                if anchor and anchor.lower() not in key:
                    q_clean = f"{q_clean} {anchor}"
                if neg_suffix:
                    q_clean = f"{q_clean}{neg_suffix}"
                out.append(q_clean)
            return out

        return (_refine(primary) or primary, _refine(supporting) or supporting,
                _refine(image_q) or image_q, _refine(fallback) or fallback)
    except Exception:
        return primary, supporting, image_q, fallback

class VisualPlanner:
    """
    Calls OpenRouter (or xAI) to generate a SceneVisualPlan for each scene.

    Drop-in usage:
        planner = VisualPlanner()
        plan = await planner.plan(scene_text="...", topic="...")
        scene_data["visual_plan"] = plan

    The plan is then consumed by:
        - intelligent_orchestrator.py  → weighted query assembly
        - asset_selector.py            → preferred_media signal + forbidden filtering
        - scoring_engine.py            → VIDEO_PRIORITY_MULTIPLIER override
    """

    def __init__(self):
        self._keyword_fallback = _KeywordFallbackPlanner()
        self._cache: Dict[str, SceneVisualPlan] = {}
        self._api_key: Optional[str] = None  # retained for _try_ai_plan(), no longer called
        self._base_url: Optional[str] = None  # retained for _try_ai_plan(), no longer called

        self._rate_limit_until: float = 0.0
        self._rate_limit_cooldown: float = 60.0

        self._topic_plan_cache: Dict[str, "SceneVisualPlan"] = {}

    def _resolve_api(self) -> None:
        """Determine which API key and base URL to use."""
        if os.getenv("OPENROUTER_API_KEY"):
            self._api_key = os.getenv("OPENROUTER_API_KEY")
            self._base_url = "https://openrouter.ai/api/v1"
        elif os.getenv("XAI_API_KEY"):
            self._api_key = os.getenv("XAI_API_KEY")
            self._base_url = "https://api.x.ai/v1"
        elif os.getenv("GROK_API_KEY"):
            self._api_key = os.getenv("GROK_API_KEY")
            self._base_url = "https://api.x.ai/v1"
        else:
            self._api_key = None
            self._base_url = None

    def _cache_key(self, scene_text: str, topic: str) -> str:
        combined = f"{scene_text}|{topic}"
        import hashlib
        return hashlib.md5(combined.encode()).hexdigest()

    def _get_models(self) -> List[str]:
        """Return model list appropriate for the configured API."""
        if self._base_url and "x.ai" in self._base_url:
            # xAI endpoint — use Grok models
            return ["grok-3-mini", "grok-3"]
        return VISUAL_PLANNER_MODELS

    def _build_from_direction_and_searchplan(
            self,
            direction: "VisualDirection",
            search_plan: "SearchPlan",
            prebuilt_queries: Optional[List[str]] = None,
    ) -> SceneVisualPlan:
        """Pure deterministic transform. No randomness, no external calls,
        no model inference. Translates existing objects into the legacy
        SceneVisualPlan shape."""
        primary, supporting, image_q, fallback = _bucket_search_plan_queries(search_plan)
        _semantic_context = " ".join(filter(None, [
            direction.primary_concept,
            " ".join(getattr(direction, "supporting_concepts", None) or []),
            getattr(direction, "teaching_objective", None),
            getattr(direction, "educational_intent", None),
            " ".join(primary), " ".join(supporting),
        ]))
        primary, supporting, image_q, fallback = _semantic_query_intelligence(
            primary, supporting, image_q, fallback,
            semantic_context=_semantic_context,
            forbidden_terms=list(direction.avoid_terms),
            primary_concept=direction.primary_concept,
            primary_system=(direction.ontology_intent or {}).get("system"),
        )
        logger.debug(
            "[SemanticLineage] primary_concept=%r -> search_plan(%d strategies) -> "
            "SceneVisualPlan primary_queries=%r",
            direction.primary_concept, len(search_plan.strategies), primary[:2],
        )

        if prebuilt_queries and len(prebuilt_queries) >= 2:
            primary = prebuilt_queries[:4] or primary
            supporting = prebuilt_queries[4:8] or supporting
            fallback = prebuilt_queries[8:12] or fallback
            source = "script_inline"
        else:
            source = "ai" if direction.source == "ai" else "keyword_fallback"

        preferred_media = _MODALITY_TO_MEDIA.get(direction.visual_modality, "mixed")
        genre = (direction.primary_concept or "general").strip() or "general"

        # MIGRATION-ASSERT: surfaces the known genre-mapping gap (see task
        # review) in logs during Shadow Mode / Replay Validation, non-fatal.
        if genre.lower() not in _KNOWN_LEGACY_GENRES:
            logger.debug(
                "[MIGRATION-ASSERT] genre='%s' not a legacy category — "
                "asset_selector.py domain-bonus branches will not match this scene",
                genre,
            )

        plan = SceneVisualPlan(
            scene_understanding=direction.teaching_objective,
            visual_intent=direction.educational_intent,
            genre=genre,
            emotional_tone="neutral",  # confirmed dead field — static safe default
            visual_era="modern",  # TODO(visual_era): replace once
            # VisualDirection.visual_era is approved &
            # implemented upstream (see architecture audit).
            # "modern" is the safest placeholder: it applies
            # zero era-suppression penalty in asset_selector.py.
            preferred_media=preferred_media,
            visual_modality=direction.visual_modality,
            required_visuals=[],  # confirmed dead field
            forbidden_visuals=list(direction.avoid_terms),
            primary_queries=primary or [genre],
            supporting_queries=supporting,
            image_queries=image_q,
            fallback_queries=fallback or [genre],
            source=source,
        )

        if not plan.primary_queries:  # MIGRATION-ASSERT
            logger.warning("[MIGRATION-ASSERT] SceneVisualPlan produced zero primary_queries | genre=%s", genre)
        if not plan.source:  # MIGRATION-ASSERT
            logger.warning("[MIGRATION-ASSERT] SceneVisualPlan.source unpopulated")

        return plan

    async def plan(
            self,
            scene_text: str,
            topic: str,
            force_refresh: bool = False,
            prebuilt_queries: Optional[List[str]] = None,
            direction: Optional["VisualDirection"] = None,  # NEW — optional, backward compatible
            search_plan: Optional["SearchPlan"] = None,  # NEW — optional, backward compatible
    ) -> SceneVisualPlan:
        """
        Generate a SceneVisualPlan for one scene. Deterministic compatibility
        adapter — performs zero AI inference and zero HTTP requests.

        If direction/search_plan are supplied (from SceneDirector/QuerySynthesizer,
        already computed by the caller), transforms them deterministically.
        Otherwise (existing callers, unchanged), falls back to the deterministic
        keyword planner — never to an AI call. Never raises.
        """
        if prebuilt_queries and len(prebuilt_queries) >= 2 and direction is None:
            _fb = _KeywordFallbackPlanner()
            _base_plan = _fb.build(scene_text, topic)
            _base_plan.primary_queries = prebuilt_queries[:4]
            _base_plan.supporting_queries = prebuilt_queries[4:8]
            _base_plan.fallback_queries = prebuilt_queries[8:12]
            _base_plan.source = "script_inline"
            logger.info(
                "[VisualPlanner] using script-inline queries | genre=%s era=%s queries=%d",
                _base_plan.genre, _base_plan.visual_era, len(prebuilt_queries)
            )
            return _base_plan

        cache_key = self._cache_key(scene_text, topic)
        if not force_refresh and cache_key in self._cache:
            logger.debug("[VisualPlanner] cache hit for scene")
            return self._cache[cache_key]

        if direction is not None and search_plan is not None:
            plan = self._build_from_direction_and_searchplan(direction, search_plan, prebuilt_queries)
        else:
            # No VisualDirection available (caller not yet updated, or SceneDirector's
            # shadow pass failed for this scene) — deterministic keyword fallback.
            # NOT an AI call. _try_ai_plan() below is retained but never invoked.
            plan = self._keyword_fallback.build(scene_text, topic)
            logger.info("[VisualPlanner] deterministic keyword build used | genre=%s | era=%s",
                        plan.genre, plan.visual_era)

        self._cache[cache_key] = plan
        _topic_slug = topic.lower().strip()[:60].replace(" ", "_")
        if plan.source not in ("keyword_fallback", "script_inline"):
            self._topic_plan_cache.setdefault(_topic_slug, plan)
        logger.info(
            "[VisualPlanner] plan ready | genre=%s | era=%s | preferred=%s | "
            "primary=%d | image=%d | supporting=%d | fallback=%d | source=%s",
            plan.genre, plan.visual_era, plan.preferred_media,
            len(plan.primary_queries), len(plan.image_queries),
            len(plan.supporting_queries), len(plan.fallback_queries),
            plan.source,
        )
        return plan

    async def plan_batch(
        self,
        scenes: List[Dict],
        topic: str,
        concurrency: int = 3,
    ) -> List[SceneVisualPlan]:
        """
        Plan all scenes concurrently with a semaphore to avoid API hammering.
        scenes: list of scene dicts with a "text" key.
        Returns plans in the same order as scenes.
        """
        sem = asyncio.Semaphore(concurrency)

        async def _plan_one(scene: Dict) -> SceneVisualPlan:
            async with sem:
                text = scene.get("text", scene.get("narration", ""))
                return await self.plan(text, topic)

        tasks = [_plan_one(s) for s in scenes]
        return list(await asyncio.gather(*tasks, return_exceptions=False))

    # ------------------------------------------------------------------
    # Internal — AI call
    # ------------------------------------------------------------------

        # AFTER — in _try_ai_plan, before the model loop
    async def _try_ai_plan(self, scene_text: str, topic: str) -> Optional[SceneVisualPlan]:
        """
        Attempt to generate a visual plan using AI models.
        Returns SceneVisualPlan on success, None on failure (triggers keyword fallback).

        Includes rate-limit cooldown to prevent hammering APIs during 429 windows.
        """
        import time as _time
        import asyncio
        import aiohttp

        # PATCH E: skip AI calls entirely while in 429 cooldown
        if hasattr(self, '_rate_limit_until') and _time.monotonic() < self._rate_limit_until:
            _remaining = self._rate_limit_until - _time.monotonic()
            logger.info(
                "[VisualPlanner] cooldown active (%.0fs remaining) — keyword fallback",
                _remaining
            )
            return None

        # Initialize rate-limit attributes if not present
        if not hasattr(self, '_rate_limit_cooldown'):
            self._rate_limit_cooldown = 120.0  # 2 minutes default
        if not hasattr(self, '_rate_limit_until'):
            self._rate_limit_until = 0.0

        # Build user prompt with scene context
        user_prompt = (
            f'TOPIC: "{topic}"\n\n'
            f'NARRATION:\n"{scene_text[:500]}"\n\n'
            f'Return STRICT JSON only. No preamble. No markdown fences.'
        )

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        # Try each model in priority order
        for model in self._get_models():
            try:
                payload = {
                    "model": model,
                    "max_tokens": 800,
                    "temperature": 0.3,
                    "messages": [
                        {"role": "system", "content": _VISUAL_PLANNER_SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt},
                    ],
                }

                async with aiohttp.ClientSession() as session:
                    async with session.post(
                            f"{self._base_url}/chat/completions",
                            json=payload,
                            headers=headers,
                            timeout=aiohttp.ClientTimeout(total=PLANNER_TIMEOUT),
                    ) as resp:

                        # ── SUCCESS: 200 OK ──────────────────────────────────────────
                        if resp.status == 200:
                            data = await resp.json()
                            raw = data["choices"][0]["message"]["content"].strip()
                            plan = self._parse_response(raw, model)
                            if plan:
                                logger.info("[VisualPlanner] success using model: %s", model)
                                return plan
                            else:
                                logger.warning("[VisualPlanner] parse failed for model %s — trying next", model)
                                continue

                        # ── MODEL NOT FOUND: try next model ──────────────────────────
                        elif resp.status == 404:
                            logger.debug("[VisualPlanner] model 404: %s — trying next", model)
                            continue

                        # ── RATE LIMIT: activate cooldown and abort all models ────────
                        elif resp.status == 429:
                            self._rate_limit_until = _time.monotonic() + self._rate_limit_cooldown
                            logger.warning(
                                "[VisualPlanner] HTTP 429 from %s — engaging %.0fs cooldown, falling back to keyword planner",
                                model, self._rate_limit_cooldown
                            )
                            return None  # Abort all AI attempts for this scene

                        # ── AUTH ERROR: API key invalid or expired ────────────────────
                        elif resp.status == 401:
                            logger.error("[VisualPlanner] HTTP 401 — API key invalid or expired")
                            return None  # Don't retry; abort immediately

                        # ── SERVER ERROR: try next model ─────────────────────────────
                        elif resp.status >= 500:
                            logger.warning("[VisualPlanner] HTTP %d server error on %s — trying next", resp.status,
                                           model)
                            continue

                        # ── OTHER ERRORS: log and continue to next model ──────────────
                        else:
                            logger.warning("[VisualPlanner] HTTP %d from model %s — trying next", resp.status, model)
                            continue

            except asyncio.TimeoutError:
                logger.warning("[VisualPlanner] timeout on model %s (%.1fs)", model, PLANNER_TIMEOUT)
                continue

            except aiohttp.ClientConnectorError as e:
                logger.warning("[VisualPlanner] connection error on %s: %s", model, e)
                continue

            except Exception as exc:
                logger.warning("[VisualPlanner] unexpected error on model %s: %s", model, exc)
                continue

        # ── ALL MODELS FAILED ─────────────────────────────────────────────────────────
        logger.warning("[VisualPlanner] all models failed — falling back to keyword planner")
        return None

    def _parse_response(self, raw: str, model: str) -> Optional[SceneVisualPlan]:
        """Parse the JSON response from the AI into a SceneVisualPlan."""
        try:
            # Strip any accidental markdown fences
            cleaned = re.sub(r'^```(?:json)?\s*', '', raw, flags=re.MULTILINE)
            cleaned = re.sub(r'\s*```$', '', cleaned, flags=re.MULTILINE).strip()

            data: dict = json.loads(cleaned)

            preferred = data.get("preferred_media", "mixed")
            if preferred not in ("video", "image", "mixed"):
                preferred = "mixed"

            primary = [str(q) for q in data.get("primary_queries", []) if q][:6]
            supporting = [str(q) for q in data.get("supporting_queries", []) if q][:6]
            image_q = [str(q) for q in data.get("image_queries", []) if q][:6]
            fallback = [str(q) for q in data.get("fallback_queries", []) if q][:4]

            # Validate: need at least 2 primary queries to be useful
            if len(primary) < 2:
                logger.warning("[VisualPlanner] model %s returned < 2 primary queries — discarding", model)
                return None

            return SceneVisualPlan(
                scene_understanding=str(data.get("scene_understanding", "")),
                visual_intent=str(data.get("visual_intent", "")),
                genre=str(data.get("genre", "general")),
                emotional_tone=str(data.get("emotional_tone", "neutral")),
                visual_era=str(data.get("visual_era", "modern")),
                preferred_media=preferred,
                required_visuals=[str(v) for v in data.get("required_visuals", [])],
                forbidden_visuals=[str(v) for v in data.get("forbidden_visuals", [])],
                primary_queries=primary,
                supporting_queries=supporting,
                image_queries=image_q,
                fallback_queries=fallback,
                source="ai",
            )

        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            logger.warning("[VisualPlanner] JSON parse error (model=%s): %s | raw=%s",
                           model, exc, raw[:200])
            return None


# ---------------------------------------------------------------------------
# Era-aware asset filter  (used by asset_selector and scoring_engine)
# ---------------------------------------------------------------------------

# Signals that indicate a modern-era asset
_MODERN_ERA_SIGNALS: frozenset = frozenset({
    "smartphone", "mobile phone", "cell phone", "iphone", "android",
    "laptop", "computer screen", "tablet", "social media",
    "skyscraper", "modern building", "office tower", "glass building",
    "traffic", "highway", "car", "automobile", "vehicle",
    "drone footage", "aerial modern city", "cityscape timelapse",
    "contemporary", "modern office", "coworking", "startup",
    "led screen", "neon sign", "podcast", "youtube",
})


def apply_era_filter(asset: Dict, plan: "SceneVisualPlan") -> float:
    """
    Return a multiplier (0.0–1.0) based on era compatibility.

    - Returns 0.05 (near-rejection) if asset contains modern signals
      and plan is era-restricted (biblical/ancient/historical).
    - Returns 1.0 otherwise (no change).

    Usage in _score_asset():
        era_mult = apply_era_filter(asset, plan)
        raw *= era_mult
    """
    if not plan or not plan.is_era_restricted():
        return 1.0

    asset_text = " ".join([
        str(asset.get("title", "")),
        str(asset.get("tags", "")),
        str(asset.get("description", "")),
    ]).lower()

    if any(sig in asset_text for sig in _MODERN_ERA_SIGNALS):
        logger.debug(
            "[EraFilter] Modern signal in %s-era scene → suppressing asset: %s",
            plan.visual_era, asset.get("url", "?")[:60],
        )
        return 0.05

    return 1.0


def apply_forbidden_filter(asset: Dict, plan: "SceneVisualPlan") -> float:
    """
    Return 0.0 if the asset matches any forbidden_visual in the plan.
    Return 1.0 otherwise.

    Usage in _score_asset():
        if apply_forbidden_filter(asset, plan) == 0.0:
            return 0.0   # hard reject before further scoring
    """
    if not plan or not plan.forbidden_visuals:
        return 1.0

    asset_text = " ".join([
        str(asset.get("title", "")),
        str(asset.get("tags", "")),
        str(asset.get("description", "")),
    ]).lower()

    for forbidden in plan.forbidden_visuals:
        if forbidden.lower() in asset_text:
            logger.debug(
                "[ForbiddenFilter] rejected asset matching '%s' | url=%s",
                forbidden, asset.get("url", "?")[:60],
            )
            return 0.0

    return 1.0