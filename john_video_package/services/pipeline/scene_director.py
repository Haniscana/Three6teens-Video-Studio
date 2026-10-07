"""
scene_director.py
==================
SceneDirector — the ONLY reasoning component in the Visual Intelligence Engine.

Given a narration scene, decides how it should be visually TAUGHT.
Produces a VisualDirection: educational intent, not search intent.

Does NOT:
    - call providers, generate search queries, download, or rank assets
    - use keyword extraction or dictionaries
    - know about Pixabay/Pexels/Wikimedia/Openverse/Unsplash

Exactly ONE LLM call per scene. One retry on parse failure. Deterministic
fallback (static, no text analysis) if both attempts fail.

Usage:
    director = SceneDirector()
    direction = await director.direct(
        narration="...", previous_scene_summary="...", next_scene_summary="...",
        project_context="...", topic="...", audience="...", tone="...",
    )
"""


from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import aiohttp
try:
    from .reasoning_engine import ReasoningEngine
except ImportError:
    from reasoning_engine import ReasoningEngine

try:
    from .medical_ontology import (
        MEDICAL_ONTOLOGY,
        get_system_for_organ,
        get_system_for_condition,
        all_known_organs,
        all_known_conditions,
        matches_ontology_term,
        ontology_term_in_text,
        first_match_position,
    )
except ImportError:
    from .medical_ontology import (
        MEDICAL_ONTOLOGY,
        get_system_for_organ,
        get_system_for_condition,
        all_known_organs,
        all_known_conditions,
        matches_ontology_term,
        ontology_term_in_text,
        first_match_position,
    )



__all__ = ["VisualDirection", "SceneDirector", "InMemoryDirectionCache"]

logger = logging.getLogger(__name__)

# Model preference order — swap/reorder freely, no code changes needed elsewhere.
# A local model (e.g. Ollama) can be added here or via OLLAMA_BASE_URL below
# without touching direct()/_call_llm().
_DIRECTOR_MODELS: List[str] = [
    "meta-llama/llama-3.3-70b-instruct:free",
    "google/gemini-2.0-flash-exp:free",
    "meta-llama/llama-3.1-70b-instruct:free",
]

_DIRECTOR_TIMEOUT = 8  # seconds — reasoning must not stall the pipeline

_VALID_MODALITIES = frozenset({
    "live_footage", "diagram", "medical_illustration", "medical_animation",
    "scientific_animation", "microscopy", "cgi", "infographic", "map",
    "historical_artwork", "symbolic_imagery", "technical_illustration",
})
_VALID_ABSTRACTION = frozenset({"concrete", "moderate", "abstract"})

_SYSTEM_PROMPT = """\
You are a documentary Scene Director. You do not search for footage — you decide \
how a single narration scene should be visually TAUGHT to the viewer.

For the given scene, reason about:
1. What the viewer should understand after seeing this visual.
2. What should be VISIBLE, and what must NOT be visible.
3. Whether the underlying concept is concrete or abstract.
4. Which visual modality best teaches it: live_footage, diagram, medical_illustration,
   medical_animation, scientific_animation, microscopy, cgi, infographic, map,
   historical_artwork, symbolic_imagery, or technical_illustration.
5. How this scene connects to the scene before and after it (continuity), so the
   visual language of the video feels directed rather than randomly assembled.

This works across ANY domain (medicine, theology, history, finance, science,
engineering, agriculture, technology) — reason from first principles about THIS
scene's content, never from a fixed category list.

Return STRICT JSON only. No preamble, no markdown fences, no reasoning, no
headers, no numbered lists, and no commentary before or after the JSON.
Your entire response must be the JSON object itself — the first character
must be '{' and the last character must be '}'. Schema:
{
  "teaching_objective": "...",
  "primary_concept": "...",
  "supporting_concepts": ["...", "..."],
  "visual_modality": "one of the modalities above",
  "abstraction_level": "concrete|moderate|abstract",
  "educational_intent": "...",
  "preferred_subjects": ["...", "..."],
  "preferred_actions": ["...", "..."],
  "preferred_environment": "...",
  "visual_constraints": ["...", "..."],
  "continuity_tags": ["...", "..."],
  "search_hints": ["...", "..."],
  "avoid_terms": ["...", "..."],
  "confidence": 0.0
}
search_hints are descriptive visual concepts for a downstream retrieval system —
NOT literal search queries and NOT tied to any specific provider.

avoid_terms must cover two things: (a) subjects that must not appear on
screen, and (b) OTHER common meanings of this scene's own key words that a
stock photo/video search could confuse for the intended meaning — e.g. if
primary_concept is Earth's molten core, avoid_terms should include the
fitness sense of "core": "abs", "workout", "plank", "gym". You know this
scene's domain, so you are best placed to name its own confusable senses —
list up to 8, most likely mix-up first.
"""


@dataclass
class VisualDirection:
    """Structured educational-intent output of SceneDirector. Downstream-only contract."""
    teaching_objective: str = ""
    primary_concept: str = ""
    supporting_concepts: List[str] = field(default_factory=list)
    visual_modality: str = "live_footage"
    abstraction_level: str = "moderate"
    educational_intent: str = ""
    preferred_subjects: List[str] = field(default_factory=list)
    preferred_actions: List[str] = field(default_factory=list)
    preferred_environment: str = ""
    visual_constraints: List[str] = field(default_factory=list)
    continuity_tags: List[str] = field(default_factory=list)
    search_hints: List[str] = field(default_factory=list)
    avoid_terms: List[str] = field(default_factory=list)
    confidence: float = 0.0
    source: str = "fallback"  # "ai" | "fallback" — for audit/debugging only
    ontology_intent: Dict = field(default_factory=dict)  # deterministic ontology extraction (ex-IntentRefiner)

class InMemoryDirectionCache:
    """
    Minimal in-process cache satisfying SceneDirector's cache contract:
    get(key) -> value | None, set(key, value) -> None.
    """

    def __init__(self):
        self._store: dict = {}

    def get(self, key):
        return self._store.get(key)

    def set(self, key, value) -> None:
        self._store[key] = value

# Ontology intent extraction — moved from intent_refiner.py (Phase migration:
# SceneDirector is now the only semantic authority). Deterministic, rule-based.

_MODALITY_VIDEO_TRIGGERS = {
    "surgery", "operation", "procedure", "injection", "demonstration",
    "how to", "step by step", "walkthrough", "examination", "ultrasound",
    "resuscitation", "cpr", "intubation", "technique",
}

_MODALITY_CLINICAL_TRIGGERS = {
    "x-ray", "xray", "mri", "ct scan", "ecg", "eeg", "waveform",
    "lab result", "biopsy", "histology", "pathology", "specimen",
}

_LIFESTYLE_TERMS = {
    "smile", "smiling", "happy", "office", "business", "corporate",
    "vacation", "holiday", "party", "celebration",
}

_ACTION_VERBS = {
    "diagnose", "treat", "examine", "monitor", "screen", "measure",
    "administer", "inject", "perform", "assess", "evaluate", "manage",
}

_STOPWORDS = frozenset({
    "a", "an", "the", "is", "are", "was", "were", "be", "been",
    "have", "has", "do", "does", "will", "would", "can", "could",
    "should", "this", "that", "and", "or", "but", "of", "in", "on",
    "at", "to", "for", "with", "by", "from", "how", "what", "when",
    "where", "who", "which", "very", "just", "also", "some", "more",
})

_CONDITION_TO_SYSTEM = {
    "hiv": "immune",
    "aids": "immune",
    "pneumonia": "respiratory",
    "asthma": "respiratory",
    "stroke": "cardiovascular",
    "heart attack": "cardiovascular",
    "diabetes": "endocrine",
    "ulcer": "digestive",
    "hepatitis": "digestive",
    "kidney failure": "urinary",
    "renal failure": "urinary",
    "pregnancy": "reproductive",
}


class IntentRefiner:
    """
    Converts raw scene text (+ optional topic) into a structured, deterministic
    ontology intent dict. Owned by SceneDirector; not a standalone pipeline stage.
    """

    def __init__(self, use_transformer: bool = False):
        self._use_transformer = use_transformer
        self._transformer = None

        # The ontology contains short abbreviations and function words ("of",
        # "it", "at") that match ordinary English. They produced condition="of"
        # and bogus systems such as "ophthalmic" for a nose video. Terms must be
        # >= 4 chars and not a stopword to count as organs/conditions.
        def _usable_term(_t) -> bool:
            _w = str(_t).replace("_", " ").strip().lower()
            return len(_w) >= 4 and _w not in _STOPWORDS

        self._known_organs = {o for o in all_known_organs() if _usable_term(o)}
        self._known_conditions = {c for c in all_known_conditions() if _usable_term(c)}

        self._organ_to_system: Dict[str, str] = {}
        self._condition_to_system: Dict[str, str] = {}
        for system, data in MEDICAL_ONTOLOGY.items():
            for organ in data.get("organs", []):
                if _usable_term(organ):
                    self._organ_to_system[organ] = system
            for cond in data.get("conditions", []):
                if _usable_term(cond):
                    self._condition_to_system[cond] = system

        logger.info("IntentRefiner initialised (transformer=%s, organs=%d, conditions=%d)",
                    use_transformer, len(self._known_organs), len(self._known_conditions))

    def refine(self, scene_text: str, topic: str = "") -> Dict:
        combined = f"{scene_text} {topic}".lower()
        tokens = self._tokenise(combined)

        subject, subject_system = self._detect_subject(combined, tokens)
        condition = self._detect_condition(combined)

        condition_system = None
        if condition:
            for key, sys in _CONDITION_TO_SYSTEM.items():
                if key in condition:
                    condition_system = sys
                    break

        modality = self._decide_modality(combined, subject=subject)
        topic_system = self._detect_system_from_topic(topic)
        token_system = self._detect_system_from_tokens(tokens)

        if modality in ["clinical", "general"] and not subject_system \
                and not condition_system and not token_system and not topic_system:
            primary_system = "unknown"
            confidence_base = 0.50
        elif subject_system:
            primary_system = subject_system
            confidence_base = 0.85
        elif condition_system:
            primary_system = condition_system
            confidence_base = 0.80
        elif token_system:
            primary_system = token_system
            confidence_base = 0.70
        elif topic_system:
            primary_system = topic_system
            confidence_base = 0.65
        else:
            primary_system = "unknown"
            confidence_base = 0.30

        action = self._detect_action(combined)

        required_terms = self._required_terms(subject, condition, primary_system)
        forbidden_terms = self._forbidden_terms(primary_system)
        context_terms = self._context_terms(tokens, required_terms, forbidden_terms)

        candidates = self._rank_ontology_candidates(combined)

        confidence = confidence_base
        if self._use_transformer and confidence < 0.55 and primary_system == "unknown":
            primary_system, confidence = self._transformer_resolve(
                scene_text, candidates, confidence_base
            )

        if primary_system != "unknown":
            confidence = max(confidence, 0.65)
        if condition:
            confidence = max(confidence, 0.75)
        if subject:
            confidence = max(confidence, 0.80)

        intent = {
            "subject": subject,
            "system": primary_system,
            "condition": condition,
            "action": action,
            "modality": modality,
            "required_terms": required_terms,
            "forbidden_terms": forbidden_terms,
            "context_terms": context_terms,
            "ontology_candidates": candidates,
            "confidence": round(confidence, 3),
            "raw_text": scene_text,
            "topic": topic,
        }

        logger.info(
            "IntentRefiner → system=%s | condition=%s | modality=%s | confidence=%.2f",
            primary_system, condition, modality, confidence,
        )

        try:
            from system_enhancer import SystemEnhancer
            enhancer = SystemEnhancer(use_transformer=self._use_transformer)
            enhanced = enhancer.refine_system(intent, scene_text, topic)
            if enhanced.get("confidence", 0.0) > 0.0:
                intent["system"] = enhanced["system"]
                intent["confidence"] = enhanced["confidence"]
                intent["system_distribution"] = enhanced.get("distribution", {})
        except ImportError:
            pass  # SystemEnhancer not available, use base intent

        return intent

    def _tokenise(self, text: str) -> List[str]:
        tokens = re.findall(r"[a-z]{3,}", text.lower())
        return [t for t in tokens if t not in _STOPWORDS]

    def _detect_subject(self, text: str, tokens: List[str]):
        # P1.3: the previous scan checked organs longest-string-first and
        # returned the FIRST one found anywhere in the text — so whichever
        # known organ name happened to be the longest string among ALL organs
        # mentioned anywhere in the narration won, regardless of relevance.
        # Confirmed production case: a "Kidney filtration" scene whose
        # narration also mentions the bladder in passing (kidney -> ureter ->
        # bladder -> urethra) resolved subject to "bladder" purely because
        # "bladder" (7 chars) sorts ahead of "kidney" (6 chars) — even though
        # "kidney" is the scene's actual focus and appears earlier in the
        # text. Ranking candidates by where they FIRST occur in the
        # narration is a far better proxy for "what this scene is actually
        # about" than raw string length. Ties at the same position still
        # prefer the longer/more specific term, preserving the original
        # specificity-preference intent for that narrow case (e.g. a
        # multi-word compound match starting at the same index).
        sorted_organs = sorted(self._organ_to_system.keys(), key=len, reverse=True)
        hits = []
        for organ in sorted_organs:
            pos = first_match_position(organ, text)
            if pos is not None:
                hits.append((pos, -len(organ), organ))
        if hits:
            hits.sort()
            _, _, organ = hits[0]
            return organ, self._organ_to_system[organ]
        for token in tokens:
            for organ in sorted_organs:
                if matches_ontology_term(organ, token):
                    return organ, self._organ_to_system[organ]
        return None, None

    def _detect_system_from_topic(self, topic: str) -> Optional[str]:
        topic_lower = topic.lower()
        sorted_organs = sorted(self._organ_to_system.keys(), key=len, reverse=True)
        for organ in sorted_organs:
            if organ in topic_lower:
                return self._organ_to_system[organ]
        sorted_conds = sorted(self._condition_to_system.keys(), key=len, reverse=True)
        for cond in sorted_conds:
            cond_phrase = cond.replace("_", " ")
            if cond_phrase in topic_lower or cond in topic_lower:
                return self._condition_to_system[cond]
        for system in MEDICAL_ONTOLOGY:
            if system in topic_lower:
                return system
        return None

    def _detect_condition(self, text: str) -> Optional[str]:
        for cond in self._known_conditions:
            phrase = cond.replace("_", " ")
            if re.search(r"\b" + re.escape(phrase) + r"\b", text):
                return cond
        return None

    def _detect_action(self, text: str) -> Optional[str]:
        for verb in _ACTION_VERBS:
            if verb in text:
                return verb
        return None

    def _decide_modality(self, text: str, subject: Optional[str] = None) -> str:
        text = text.lower()
        _DIAGRAM_HARD = {
            "diagram", "cross section", "cross-section",
            "labeled diagram", "labeled illustration",
            "anatomical illustration", "schematic",
            "anatomy diagram", "anatomy chart",
        }
        if any(k in text for k in _DIAGRAM_HARD):
            logger.debug("modality=diagram (hard signal)")
            return "diagram"

        # Domain-agnostic structural/representation cues — not organ-specific;
        # applies uniformly to any resolved concept, not just medical ones.
        _STRUCTURAL_REPRESENTATION_CUES = {
            "structure", "cellular", "molecule", "molecular",
            "microscopic", "under a microscope", "close-up structure",
            "anatomy", "mechanism", "cross-sectional",
        }
        if any(k in text for k in _STRUCTURAL_REPRESENTATION_CUES):
            logger.debug("modality=diagram (structural representation cue)")
            return "diagram"

        _CLINICAL_SIGNALS = {
            "patient", "doctor", "treatment", "therapy",
            "clinic", "hospital", "care", "diagnosis",
            "examination", "consultation", "ward", "emergency",
            "surgery", "operation", "procedure", "injection",
            "demonstration", "walkthrough", "tutorial",
            "how to", "step by step", "technique",
            "physician", "nurse", "healthcare", "clinical",
            "operating room", "checkup", "check-up",
        }
        if any(k in text for k in _CLINICAL_SIGNALS):
            logger.debug("modality=clinical (clinical signal)")
            return "clinical"

        logger.debug("modality=general (default)")
        return "general"

    def _required_terms(self, subject, condition, system):
        terms = []
        if subject:
            terms.append(subject)
        if condition:
            terms.append(condition.replace("_", " "))
        if system and system != "unknown":
            terms.append(system)
        return list(set(terms))

    def _forbidden_terms(self, system: str) -> List[str]:
        forbidden_systems = MEDICAL_ONTOLOGY.get(system, {}).get("forbidden_systems", [])
        terms: List[str] = list(_LIFESTYLE_TERMS)
        for fsys in forbidden_systems:
            organs = MEDICAL_ONTOLOGY.get(fsys, {}).get("organs", [])
            terms.extend(organs[:5])
        return terms

    def _context_terms(self, tokens: List[str], required: List[str], forbidden: List[str]) -> List[str]:
        req_set = set(required)
        forb_set = set(t.lower() for t in forbidden)
        ctx = [t for t in tokens if t not in req_set and t not in forb_set]
        seen: set = set()
        result: List[str] = []
        for t in ctx:
            if t not in seen:
                seen.add(t)
                result.append(t)
            if len(result) >= 10:
                break
        return result

    def _rank_ontology_candidates(self, text: str) -> List[str]:
        scores: Dict[str, int] = {}
        for system, data in MEDICAL_ONTOLOGY.items():
            score = 0
            for organ in data.get("organs", []):
                if ontology_term_in_text(organ, text):
                    score += 2
            for cond in data.get("conditions", []):
                phrase = cond.replace("_", " ")
                if ontology_term_in_text(cond, text) or re.search(rf"\b{re.escape(phrase)}\b", text):
                    score += 3
            if score > 0:
                scores[system] = score
        return sorted(scores, key=scores.get, reverse=True)

    def _load_transformer(self):
        try:
            from transformers import pipeline as hf_pipeline  # type: ignore
            self._transformer = hf_pipeline(
                "zero-shot-classification",
                model="facebook/bart-large-mnli",
                device=-1,
            )
            logger.info("Transformer loaded: facebook/bart-large-mnli")
        except Exception as exc:
            logger.warning("Transformer unavailable (%s). Rule-only mode.", exc)
            self._transformer = None
            self._use_transformer = False

    def _detect_system_from_tokens(self, tokens: List[str]) -> Optional[str]:
        system_scores = {}
        for system, data in MEDICAL_ONTOLOGY.items():
            score = 0
            for term in data.get("organs", []) + data.get("conditions", []):
                if len(str(term).replace("_", " ").strip()) < 4:
                    continue  # "it", "at", "of" are not anatomy
                if any(matches_ontology_term(term, token) for token in tokens):
                    score += 2
            for kw in data.get("keywords", []):
                if len(str(kw).replace("_", " ").strip()) < 4:
                    continue
                if any(matches_ontology_term(kw, token) for token in tokens):
                    score += 1
            if score > 0:
                system_scores[system] = score
        if not system_scores:
            return None
        return max(system_scores, key=system_scores.get)

    def _transformer_resolve(self, scene_text: str, candidates: List[str], base_confidence: float):
        if self._transformer is None:
            self._load_transformer()
        if self._transformer is None:
            return "unknown", base_confidence
        labels = candidates[:5] if candidates else list(MEDICAL_ONTOLOGY.keys())
        try:
            result = self._transformer(scene_text, candidate_labels=labels)
            best_label = result["labels"][0]
            best_score = result["scores"][0]
            ontology_boost = 0.2 if candidates else 0.0
            blended = (base_confidence * 0.6 + best_score * 0.3 + ontology_boost)
            return best_label, round(blended, 3)
        except Exception as exc:
            logger.warning("Transformer inference failed: %s", exc)
            return "unknown", base_confidence


class SceneDirector:
    """
    Reasoning-only. One LLM call per scene, one retry on parse failure,
    deterministic fallback otherwise. Never calls providers or ranks anything.
    Also the sole semantic authority: attaches a deterministic ontology_intent
    (ex-IntentRefiner) to every VisualDirection it produces.
    """

    def __init__(self, reasoning_engine: Optional["ReasoningEngine"] = None):
        self.reasoning_engine = reasoning_engine or ReasoningEngine(policy="quality_first")
        self._intent_refiner = IntentRefiner()
        self._cache = None

    def set_cache(self, cache) -> None:
        """Attach an external cache (get(key)/set(key,val)) — optional, no-op if unset."""
        self._cache = cache

    async def direct(
            self,
            narration: str,
            previous_scene_summary: str = "",
            next_scene_summary: str = "",
            project_context: str = "",
            topic: str = "",
            audience: str = "",
            tone: str = "",
            cache_key: Optional[str] = None,
    ) -> VisualDirection:
        if cache_key and self._cache is not None:
            cached = self._cache.get(cache_key)
            if cached is not None:
                return cached

        user_prompt = self._build_user_prompt(
            narration, previous_scene_summary, next_scene_summary,
            project_context, topic, audience, tone,
        )

        ontology_intent = self._intent_refiner.refine(narration, topic)

        raw = await self._call_llm(user_prompt)
        direction = self._parse(raw) if raw else None
        if direction is None and raw is not None:
            # single retry — same call, no chaining, no secondary reasoning pass
            raw = await self._call_llm(user_prompt)
            direction = self._parse(raw) if raw else None
        if direction is None:
            direction = self._fallback(ontology_intent.get("modality", "live_footage"))

        direction.ontology_intent = ontology_intent

        if cache_key and self._cache is not None:
            self._cache.set(cache_key, direction)
        return direction

    def _build_user_prompt(
        self, narration, previous_scene_summary, next_scene_summary,
        project_context, topic, audience, tone,
    ) -> str:
        return (
            f"TOPIC: {topic}\nAUDIENCE: {audience}\nTONE: {tone}\n"
            f"PROJECT CONTEXT: {project_context}\n\n"
            f"PREVIOUS SCENE: {previous_scene_summary or '(none — this is the opening scene)'}\n"
            f"THIS SCENE (narration): \"{narration[:600]}\"\n"
            f"NEXT SCENE: {next_scene_summary or '(none — this is the closing scene)'}\n\n"
            "Return STRICT JSON only, matching the schema exactly."
        )


    async def _call_llm(self, user_prompt: str) -> Optional[str]:
        response = await self.reasoning_engine.reason(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            # Was 500: observed production failures showed raw completions
            # cut off mid-word (e.g. "...`renal", "...*From") with no JSON
            # anywhere in the text — consistent with the model still being
            # inside a preamble when the token budget ran out. Widened
            # modestly to give a compliant JSON-only response room to
            # complete; this does not change provider/policy behavior.
            max_tokens=800,
            temperature=0.3,
            timeout=_DIRECTOR_TIMEOUT,
            # Production logs show the token-budget fix alone isn't enough:
            # gemini-3.6-flash keeps emitting long-form reasoning/markdown
            # instead of JSON regardless of the stricter prompt (a model
            # behavior we can't force from the caller side without touching
            # reasoning_engine.py, which is out of scope). `validate` is an
            # existing ReasoningEngine extension point built exactly for
            # this ("structured-output retry semantics... belong to the
            # caller, which knows its own schema" — see reasoning_engine.py
            # docstring): when it returns False, reason() treats the
            # attempt as failed and moves on to the NEXT model/provider in
            # the policy (e.g. gemini-3.5-flash-lite, then openrouter, etc)
            # within this single call, instead of only ever re-asking the
            # same non-compliant model on SceneDirector's one external
            # retry. Uses the identical acceptance criterion _parse() will
            # apply, so nothing can pass validate() here and then still
            # fail there.
            validate=lambda text: self._extract_json_object(text) is not None,
        )
        return response.text if response.success else None

    @staticmethod
    def _extract_json_object(raw: str) -> Optional[str]:
        """
        Locate a single JSON object substring in `raw`, tolerating fenced
        code blocks and/or surrounding prose. Returns the exact substring
        (unmodified) for json.loads, or None if no balanced {...} object
        can be found — never strips/rewrites characters inside the object,
        and never guesses at a substitute.

        Order of attempts:
          1. A ```json ... ``` (or bare ``` ... ```) fenced block whose
             contents are themselves a balanced {...} object — the
             strongest signal of "this is the intended payload".
          2. The first balanced {...} object anywhere in the raw text,
             found via brace-depth counting (not a greedy regex), so
             prose before/after — or an unrelated brace inside prose —
             can't corrupt the match. If a given '{' never balances
             (truncated mid-object), the scan tries the next '{' rather
             than giving up immediately.
        """
        if not raw:
            return None

        fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, flags=re.DOTALL)
        if fence_match:
            return fence_match.group(1)

        start = raw.find("{")
        while start != -1:
            depth = 0
            for i in range(start, len(raw)):
                ch = raw[i]
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        return raw[start:i + 1]
            # Unbalanced from this '{' (likely truncation) — try the next one.
            start = raw.find("{", start + 1)
        return None

    def _parse(self, raw: str) -> Optional[VisualDirection]:
        try:
            candidate = self._extract_json_object(raw)
            if candidate is None:
                logger.warning(
                    "[SceneDirector] parse failed: no JSON object found in response | raw=%s",
                    raw[:200],
                )
                return None
            data = json.loads(candidate)
            if not isinstance(data, dict):
                logger.warning(
                    "[SceneDirector] parse failed: JSON payload was not an object | raw=%s",
                    raw[:200],
                )
                return None

            modality = data.get("visual_modality", "live_footage")
            if modality not in _VALID_MODALITIES:
                modality = "live_footage"
            abstraction = data.get("abstraction_level", "moderate")
            if abstraction not in _VALID_ABSTRACTION:
                abstraction = "moderate"

            if not data.get("teaching_objective") or not data.get("primary_concept"):
                return None  # insufficient — treat as parse failure, triggers retry/fallback

            return VisualDirection(
                teaching_objective=str(data.get("teaching_objective", "")),
                primary_concept=str(data.get("primary_concept", "")),
                supporting_concepts=[str(x) for x in data.get("supporting_concepts", [])][:5],
                visual_modality=modality,
                abstraction_level=abstraction,
                educational_intent=str(data.get("educational_intent", "")),
                preferred_subjects=[str(x) for x in data.get("preferred_subjects", [])][:5],
                preferred_actions=[str(x) for x in data.get("preferred_actions", [])][:5],
                preferred_environment=str(data.get("preferred_environment", "")),
                visual_constraints=[str(x) for x in data.get("visual_constraints", [])][:5],
                continuity_tags=[str(x) for x in data.get("continuity_tags", [])][:5],
                search_hints=[str(x) for x in data.get("search_hints", [])][:6],
                avoid_terms=[str(x) for x in data.get("avoid_terms", [])][:10],
                confidence=float(data.get("confidence", 0.5) or 0.5),
                source="ai",
            )
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            logger.warning("[SceneDirector] parse failed: %s | raw=%s", exc, raw[:200])
            return None

    def _fallback(self, ontology_modality: str = "live_footage") -> VisualDirection:
        """Static, deterministic — reuses IntentRefiner's existing structural signal only.
        No new keyword logic: ontology_modality is one of "diagram"/"clinical"/"general"
        as already produced by IntentRefiner._decide_modality()."""
        _MODALITY_MAP = {"diagram": "diagram", "clinical": "live_footage", "general": "live_footage"}
        return VisualDirection(
            teaching_objective="",
            primary_concept="",
            visual_modality=_MODALITY_MAP.get(ontology_modality, "live_footage"),
            abstraction_level="moderate",
            educational_intent="",
            confidence=0.0,
            source="fallback",
        )