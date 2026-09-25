"""
scoring_engine.py
=================
Scoring Engine — ranks ONLY validated assets.
Also contains:
  - FailureSimulator (mandatory post-scoring safety layer)
  - StochasticRanker (controlled variability for educational variety)
  - FallbackController (ontology-safe fallback when no valid assets found)

Integration order (orchestrator only):
    assets = ValidationLayer().validate(assets, intent)
    assets = ScoringEngine().score(assets, intent)
    assets = FailureSimulator().evaluate(assets, intent)
    assets = StochasticRanker().rank(assets)
    # If assets is empty:
    assets = FallbackController().recover(fetch_fn, intent)
"""

from __future__ import annotations

import logging
import random
import re
import math
from typing import Any, Callable, Dict, List, Optional, Tuple

from .medical_ontology import (
    MEDICAL_ONTOLOGY,
    are_systems_compatible,
    is_system_forbidden,
    get_system_for_organ,
    all_known_organs,
)

logger = logging.getLogger(__name__)

try:
    from .category_classifier import (
        ENTITY_EXPANSION_MAP, PROVIDER_PRIORITY, TOPIC_PASS_KEYWORDS,
        word_match, word_match_count, provider_priority_for,
    )
except ImportError:
    from category_classifier import (
        ENTITY_EXPANSION_MAP, PROVIDER_PRIORITY, TOPIC_PASS_KEYWORDS,
        word_match, word_match_count, provider_priority_for,
    )

try:
    from .media_classifier import MediaType
except ImportError:
    from media_classifier import MediaType
try:
    from .scene_visual_plan import apply_era_filter, apply_forbidden_filter
except ImportError:
    from scene_visual_plan import apply_era_filter, apply_forbidden_filter

_SCORE_ENTITY_COVERAGE = 15.0
_PENALTY_ZERO_ENTITY_COVERAGE = 6.0
_PENALTY_LIFESTYLE_NO_ENTITY = 8.0
_SEMANTIC_FLOOR_PENALTY = 10.0
_PENALTY_ZERO_COVERAGE_NONMEDICAL = 12.0
_DOMAIN_BONUS_WEIGHT = 4.0
_PROVIDER_PRIORITY_BONUS = 1.0
_MEDICAL_DIVERSITY_MARGIN = 1.5


def _domain_topic_bonus(text: str, topic_category: str) -> float:
    keywords = TOPIC_PASS_KEYWORDS.get(topic_category, set())
    if not keywords:
        return 0.0
    hits = sum(1 for kw in keywords if kw in text)
    if hits == 0:
        return 0.0
    return min(hits, 3) * (_DOMAIN_BONUS_WEIGHT / 3.0)

def _entity_set_for_intent(intent: Dict) -> set:
    entities = set()
    subj = (intent.get("subject") or "").lower().strip()
    cond = (intent.get("condition") or "").lower().strip()
    if subj:
        entities.add(subj)
        entities.update(ENTITY_EXPANSION_MAP.get(subj, []))
    if cond:
        entities.add(cond)
        entities.update(ENTITY_EXPANSION_MAP.get(cond, []))
    entities.update(t.lower() for t in intent.get("required_terms", []) if t)
    sys_data = MEDICAL_ONTOLOGY.get(intent.get("system", "unknown"), {})
    entities.update(sys_data.get("organs", [])[:5])
    entities.update(sys_data.get("conditions", [])[:5])
    return {e for e in entities if e}


def _entity_coverage(text: str, intent: Dict) -> Tuple[float, int, int]:
    entities = _entity_set_for_intent(intent)
    if not entities:
        return 0.0, 0, 0
    hits = sum(1 for e in entities if e in text)
    return hits / len(entities), hits, len(entities)


def _provider_priority_bonus(asset_source: str, topic_category: str, visual_modality: str = "") -> float:
    ranked = provider_priority_for(topic_category, visual_modality)
    src = (asset_source or "").lower()
    if src in ranked:
        return (len(ranked) - ranked.index(src)) * _PROVIDER_PRIORITY_BONUS
    return 0.0

# ---------------------------------------------------------------------------
# Scoring constants
# ---------------------------------------------------------------------------
_SCORE_SYSTEM_MATCH     =  12.0
_SCORE_CONNECTED_MATCH  =   8.0
_SCORE_DIAGRAM_CLARITY  =   8.0
_SCORE_SEMANTIC_SIM     =   4.0
_PENALTY_LIFESTYLE      = -10.0

_DIAGRAM_TERMS = frozenset({
    "diagram", "illustration", "anatomy", "schematic", "medical",
    "clinical", "educational", "cross-section", "render", "model",
    "infographic",
})

_LIFESTYLE_TERMS = frozenset({
    "smiling", "smile", "happy", "office", "business", "vacation",
    "holiday", "party", "celebration", "nature", "landscape",
    "pregnancy", "pregnant", "family", "friends", "handshake",
})
_MEDICAL_QUALIFIERS = frozenset({
    "medical", "clinical", "anatomy", "diagram",
    "illustration", "healthcare", "doctor", "nurse", "patient",
    "hospital", "clinic", "lab", "scan",
    "ultrasound", "mri", "xray", "ct", "pathology",
    "surgical", "therapeutic",
})
# FailureSimulator risk threshold
_RISK_THRESHOLD = 0.60
VIDEO_PRIORITY_MULTIPLIER = 1.05      # Strong video preference multiplier (non-medical)
# PATCH G2: For medical topics, images and videos compete on equal footing.
# A good medical image should beat a mediocre video.
MEDICAL_VIDEO_MULTIPLIER   = 1.0     # No multiplier for medical videos — equal footing with images
MEDICAL_PRECISION_MULTIPLIER = 3.5   # Boost for medically precise images — raised from 3.0
MEDICAL_GENERIC_VIDEO_PENALTY = 0.35 # Stronger suppression of generic stock clips — was 0.5

_GENERIC_CINEMATIC_FILLER_TERMS = frozenset({
    "ocean", "waves", "coastline", "seashore", "beach waves", "ocean drone",
    "drone city", "city drone", "aerial city", "city lights", "skyline",
    "city skyline", "night skyline", "sunset timelapse", "timelapse city",
    "cinematic establishing", "establishing shot", "aerial establishing",
    "generic b-roll", "stock footage background", "ambient loop",
    "drone footage", "aerial drone", "4k nature loop",
})

# Topics where cinematic/ocean/nature footage IS appropriate
_CINEMATIC_OK_DOMAINS = frozenset({
    "travel", "nature", "ocean", "sea", "climate", "environment", "geography",
    "coast", "beach", "landscape", "weather", "earth", "planet", "world",
    "adventure", "explore", "tourism",
})

def _is_cinematic_ok(topic: str) -> bool:
    """Return True if cinematic/ocean filler is topically appropriate."""
    t = topic.lower()
    return word_match(t, _CINEMATIC_OK_DOMAINS)
# PATCH G3: expanded generic filler penalty list
_GENERIC_MEDICAL_VIDEO_TERMS = frozenset({
    "smiling", "smile", "handshake", "hallway", "corridor", "happy doctor",
    "happy nurse", "walking doctor", "nurse station", "office building",
    "waiting room", "reception", "cheerful", "diverse team", "team meeting",
    # NEW — common stock clichés that add no medical value
    "doctor walking", "doctor typing", "nurse typing", "people talking",
    "office laptop", "hospital corridor", "random clinic", "b-roll",
    "colleagues discussing", "medical team smiling", "stethoscope selfie",
    "doctor on phone", "nurse on phone", "white coat walking",
    "generic healthcare", "stock doctor", "lifestyle medical",
})

_PRECISION_MEDICAL_SOURCES = frozenset({
    "wikimedia", "openi",
})

# PATCH B: provider identity alone must never grant the precision multiplier.
# A precision-source asset (Wikimedia/Open-i) must also carry semantic
# evidence — either a matching ontology system against the scene's intent,
# or explicit precision terminology in its own text — before it is treated
# as a "precision image". This prevents a semantically wrong asset (e.g. a
# Wikimedia seahorse photo whose filename happens to contain "Hippocampus")
# from outscoring a correct, non-precision-source candidate purely because
# of where it came from.

# PATCH D (lite): known polysemy trap — "hippocampus" is both the brain
# structure (neurological organ) and the seahorse genus (Hippocampus spp.).
# If the ONLY neurological signal in an asset's text is the bare term
# "hippocampus" and the text also carries a marine/taxonomic qualifier,
# the neurological match is almost certainly a false positive and must not
# count as a system match.
_HIPPOCAMPUS_MARINE_CONTAMINANTS = frozenset({
    "seahorse", "ascophyllum", "nodosum", "genus", "species", "marine",
    "algae", "seaweed", "fish", "coral", "reef", "aquarium", "ocean floor",
})
_NEURO_HIPPOCAMPUS_SPECIFIC_TERMS = frozenset({
    "brain", "cerebral", "cortex", "temporal lobe", "amygdala", "neuron",
    "memory formation", "dentate gyrus", "limbic", "cerebrum", "mri",
    "alzheimer", "dementia", "neuroanatomy", "hippocampal formation",
})



# PATCH 4: Extend precision image term list with disease-specific visual terms
_PRECISION_MEDICAL_IMAGE_TERMS = frozenset({
    "anatomy", "diagram", "illustration", "histology", "pathology",
    "mri", "ct", "xray", "x-ray", "ultrasound", "microscope",
    "cross-section", "schematic", "clinical", "scan", "infographic",
    "ecg", "eeg", "waveform", "medical illustration",
    # PATCH 4 additions — disease-specific high-relevance visuals
    "insulin injection", "glucose monitor", "blood glucose", "diabetic",
    "blood sugar", "glucometer", "insulin pen", "diabetic foot",
    "hospital testing", "blood test", "laboratory", "specimen",
    "endocrine", "pancreas diagram", "thyroid", "adrenal",
    "patient examination", "clinical test", "medical device",
})
MAX_USAGE_PER_ASSET       = 2     # Max reuse before penalty is fully applied
REPETITION_PENALTY        = 0.4

# ---------------------------------------------------------------------------
# Educational authority boost constants (Req 6)
# ---------------------------------------------------------------------------
_EDUCATIONAL_AUTHORITY_TERMS = frozenset({
    "diagram", "labeled", "label", "illustration", "medical illustration",
    "anatomy diagram", "symptom", "annotated", "cross section", "cross-section",
    "infographic", "schematic", "educational", "clinical chart", "flowchart",
    "histology", "pathology slide", "specimen", "microscopy", "stained section",
    "object-specific", "instrument", "surgical tool", "medical device",
    "glucometer", "stethoscope", "speculum", "otoscope", "syringe",
    "pill", "tablet", "capsule", "medicine", "drug compound",
})
EDUCATIONAL_AUTHORITY_BOOST = 5.0   # Applied when asset is a labeled/diagram educational visual
# These terms indicate the asset lacks cinematic qualities but IS semantically valid
_ANTI_CINEMATIC_OK_TERMS = frozenset({
    "diagram", "illustration", "schematic", "labeled", "annotated",
    "microscopy", "histology", "pathology", "specimen", "chart",
})

# ---------------------------------------------------------------------------
# Ontology attention decay — prevents over-diffusion (Req 5)
# Secondary / tertiary systems get progressively less attention weight.
# ---------------------------------------------------------------------------
_ONTOLOGY_DECAY_CURVE = [1.0, 0.55, 0.25]   # primary, secondary, tertiary multipliers


def _asset_text(asset: Dict) -> str:
    return " ".join([
        str(asset.get("title", "")),
        str(asset.get("tags", "")),
        str(asset.get("description", "")),
    ]).lower()


def _apply_ontology_decay(attention: Dict[str, float]) -> Dict[str, float]:
    """
    Apply decay weighting to a system-attention dict so that secondary and
    tertiary systems contribute progressively less (Req 5 — ontology attention correction).
    The primary system (highest raw score) keeps its full weight; subsequent
    systems are multiplied by _ONTOLOGY_DECAY_CURVE[1] and [2] respectively.
    Systems beyond the third receive a minimal floor weight of 0.05.
    """
    if not attention:
        return attention
    ranked = sorted(attention.items(), key=lambda kv: kv[1], reverse=True)
    decayed: Dict[str, float] = {}
    for i, (sys_name, raw_weight) in enumerate(ranked):
        mult = _ONTOLOGY_DECAY_CURVE[i] if i < len(_ONTOLOGY_DECAY_CURVE) else 0.05
        decayed[sys_name] = round(raw_weight * mult, 4)
    return decayed


def _educational_authority_score(text: str, asset: Dict) -> float:
    """
    Return an additive boost when the asset is a labeled/diagram educational visual.
    These assets should NOT be penalised for lacking faces or cinematic lighting (Req 6).
    """
    hits = sum(1 for t in _EDUCATIONAL_AUTHORITY_TERMS if t in text)
    if hits >= 2:
        return EDUCATIONAL_AUTHORITY_BOOST
    if hits == 1:
        return EDUCATIONAL_AUTHORITY_BOOST * 0.5
    return 0.0


# PATCH G3: domain-aware medical specificity scorer
# Implements the weighted ranking: topic(0.30) + specificity(0.30) + clarity(0.20)
#                                  + quality(0.10) + motion(0.05) + novelty(0.05)
_MEDICAL_SPECIFICITY_TERMS = frozenset({
    # High-value disease-specific visuals
    "insulin", "glucose", "blood sugar", "glucometer", "cgm", "diabetic foot",
    "mri", "ct scan", "pet scan", "ultrasound", "echocardiogram", "x-ray",
    "pathophysiology", "mechanism", "anatomy diagram", "cross section",
    "histology", "pathology", "biopsy", "specimen",
    "blood test", "laboratory", "hba1c", "biomarker",
    "pancreas", "thyroid", "adrenal", "pituitary",
    "tumor", "lesion", "inflammation", "necrosis",
    "surgical procedure", "laparoscopy", "endoscopy",
    "ecg", "eeg", "waveform", "vital signs", "monitor",
    "patient explanation", "doctor explaining", "medical illustration",
    "infographic", "medical chart", "clinical diagram",
})

_MEDICAL_CLARITY_TERMS = frozenset({
    "labeled", "annotated", "diagram", "illustration", "schematic",
    "educational", "clear", "clinical", "reference", "textbook",
})


def _medical_specificity_score(text: str, asset: Dict, topic_category: str = "general") -> float:
    """
    PATCH G3: additive domain-aware medical score.
    Only applied when topic_category == 'medical'.
    Returns additive score contribution (0–10 range).
    """
    if topic_category != "medical":
        return 0.0

    specificity_hits = sum(1 for t in _MEDICAL_SPECIFICITY_TERMS if t in text)
    clarity_hits     = sum(1 for t in _MEDICAL_CLARITY_TERMS if t in text)
    is_generic       = any(t in text for t in _GENERIC_MEDICAL_VIDEO_TERMS)
    is_video         = asset.get("type") == "video" if asset else False

    # Weighted sub-scores (out of 1.0 each)
    specificity = min(specificity_hits / 3.0, 1.0)
    clarity = min(clarity_hits / 2.0, 1.0)
    # PATCH 2: removed video motion bias — video preference is already handled
    # by MEDICAL_VIDEO_MULTIPLIER in _compute_strict. Double-counting here was
    # suppressing high-quality educational images.
    motion = 0.5  # neutral for both image and video
    generic_pen = -0.5 if is_generic else 0.0

    raw = (specificity * 0.30 + clarity * 0.20 + motion * 0.05 + generic_pen) * 10.0
    final = max(raw, 0.0)

    if specificity_hits > 0 or clarity_hits > 0:
        logger.debug(
            "[MEDICAL VISUAL SCORE] clip=%s topic=n/a medical_specificity=%.2f clarity=%.2f motion=%.2f final=%.2f",
            asset.get("url", "?")[-40:] if asset else "?",
            specificity, clarity, motion, final
        )

    return final

_STATIC_PREFERRED_MODALITIES = frozenset({
    "diagram", "medical_illustration", "infographic",
    "technical_illustration", "map",
})
# ===========================================================================
# 1. Scoring Engine
# ===========================================================================

class ScoringEngine:
    """
    Assigns a numerical score to each validated asset.
    Scoring does NOT override validation — rejected assets must not be passed here.

    Usage
    -----
        scored = ScoringEngine().score(validated_assets, intent)
    """
    _MEDICAL_QUALIFIERS = frozenset({
        "medical", "clinical", "anatomy", "diagram",
        "illustration", "healthcare", "doctor", "nurse",
        "patient", "hospital", "clinic", "lab", "scan",
        "ultrasound", "mri", "xray", "ct", "pathology",
        "surgical", "therapeutic",
    })

    def __init__(self):
        self._used_visual_families: list = []
        self._used_clip_hashes: set = set()
        self._near_duplicate_rejected: int = 0
        self._reuse_count: int = 0

    def reset_session_memory(self):
        """Call once at the start of each new video."""
        self._used_visual_families = []
        self._used_clip_hashes = set()
        self._near_duplicate_rejected = 0
        self._reuse_count = 0
        logger.info("[VISUAL DIVERSITY] Session memory reset for new video")

    def _extract_visual_family(self, asset: Dict) -> str:
        _STOP = frozenset({'a','an','the','in','on','at','of','to','and','or','with','for','is','are','was','were','be','by'})
        _SYNONYM_MAP = {
            'laptop': 'computer', 'pc': 'computer', 'notebook': 'computer',
            'office': 'clinic', 'room': 'clinic', 'hospital': 'clinic',
            'typing': 'working', 'writing': 'working', 'using': 'working',
        }
        text = _asset_text(asset)
        words = [w for w in re.findall(r'[a-z]+', text) if len(w) > 3 and w not in _STOP]
        words = [_SYNONYM_MAP.get(w, w) for w in words]
        from collections import Counter
        top = [w for w, _ in Counter(words).most_common(3)]
        return '|'.join(sorted(top))

    def _novelty_penalty(self, asset: Dict, video_duration_minutes: float = 5.0) -> float:
        family = self._extract_visual_family(asset)
        if video_duration_minutes < 8:
            max_family_reuse = 1
        elif video_duration_minutes <= 15:
            max_family_reuse = 2
        else:
            max_family_reuse = 99
        family_count = self._used_visual_families.count(family)
        if family_count >= max_family_reuse:
            self._near_duplicate_rejected += 1
            logger.debug("[VISUAL DIVERSITY] Near-duplicate rejected: family=%s count=%d", family, family_count)
            return 0.05
        return 1.0

    def _mark_asset_used(self, asset: Dict):
        url = asset.get('url') or asset.get('asset_id', '')
        self._used_clip_hashes.add(hash(url))
        self._used_visual_families.append(self._extract_visual_family(asset))

    def _log_explainability(self, asset: Dict, intent: Dict, topic_category: str) -> None:
        """Log why the winning asset won, using only real computed values."""
        try:
            entity = intent.get("subject") or intent.get("condition") or "unknown"
            breakdown = asset.get("_score_breakdown", {})
            logger.info(
                "ASSET_WIN | ENTITY=%s | CATEGORY=%s | SYSTEM=%s | SOURCE=%s | "
                "SEMANTIC_OVERLAP=%s | ENTITY_COVERAGE=%s | DOMAIN_BONUS=%s | "
                "LIFESTYLE_PENALTY=%s | FINAL_SCORE=%s | TITLE='%s'",
                entity, topic_category, intent.get("system", "unknown"),
                asset.get("source", "unknown"),
                breakdown.get("semantic_overlap"), breakdown.get("entity_coverage"),
                breakdown.get("domain_bonus"), breakdown.get("lifestyle_penalty"),
                asset.get("_score"), asset.get("title", "")[:60],
            )
        except Exception as exc:
            logger.debug("_log_explainability failed (non-fatal): %s", exc)

    def log_diversity_telemetry(self):
        unique_families = len(set(self._used_visual_families))
        total = max(len(self._used_visual_families), 1)
        logger.info(
            "[VISUAL DIVERSITY] unique_visual_families=%d near_duplicate_rejected=%d reuse_count=%d semantic_spread_score=%.2f",
            unique_families, self._near_duplicate_rejected, self._reuse_count,
            min(1.0, unique_families / total),
        )

    def score(self, assets: List[Dict], intent: Dict,
            usage_counts: Optional[Dict[str, int]] = None,
            history_modifiers: Optional[Dict[str, float]] = None,
            topic_category: str = "general",
            video_duration_minutes: float = 5.0,
            topic_context: str = "",
            section_context: str = "",
            primary_concept: str = "",
            supporting_concepts: Optional[List[str]] = None,
            preferred_subjects: Optional[List[str]] = None,
            preferred_actions: Optional[List[str]] = None,
            preferred_environment: str = "",
            avoid_terms: Optional[List[str]] = None,
            scene_plan: Optional[Any] = None,
            continuity_tags: Optional[List[str]] = None,
            previous_concept: str = "") -> List[Dict]:
        if not assets:
            return []

        MIN_STRICT_RESULTS = 3

        intent_system = intent.get("system", "unknown")
        required_terms = intent.get("required_terms", [])
        attention = intent.get("system_attention", {})
        modality = intent.get("modality", "general")
        attention = _apply_ontology_decay(attention)
        attention_weight = attention.get(intent_system, 0.0)

        _CTX_STOP = frozenset({'the', 'a', 'an', 'in', 'on', 'at', 'of', 'to', 'and', 'or', 'is', 'are'})
        _topic_tokens = frozenset(
            re.findall(r'[a-z]+', topic_context.lower())) - _CTX_STOP if topic_context else frozenset()
        _section_tokens = frozenset(
            re.findall(r'[a-z]+', section_context.lower())) - _CTX_STOP if section_context else frozenset()

        def _context_boost(text: str) -> float:
            if not _topic_tokens and not _section_tokens:
                return 0.0
            _text_tokens = frozenset(re.findall(r'[a-z]+', text)) - _CTX_STOP
            topic_hit = len(_topic_tokens & _text_tokens) / max(len(_topic_tokens), 1)
            section_hit = len(_section_tokens & _text_tokens) / max(len(_section_tokens), 1)
            if _topic_tokens and topic_hit < 0.10:
                return -3.0
            return topic_hit * 4.5 + section_hit * 2.5

        # Educational-alignment scoring: rewards overlap between the scene's
        # semantic direction and asset text/metadata, and asset quality signals
        # (resolution, duration fit, metadata completeness).
        _supporting_concepts = supporting_concepts or []
        _preferred_subjects = preferred_subjects or []
        _preferred_actions = preferred_actions or []
        _avoid_terms = avoid_terms or []
        _continuity_tags = continuity_tags or []

        def _term_overlap(terms: List[str], text_tokens: frozenset) -> float:
            term_tokens = [t for term in terms for t in re.findall(r'[a-z0-9]+', (term or "").lower())]
            if not term_tokens:
                return 0.0

            _PARTIAL_PHRASE_DAMPING = 0.3  # scattered single-word hits — 30% credit, never full
            _SUBPHRASE_DAMPING = 0.6  # contiguous sub-phrase hits — preserves word relationships,
            # stronger than scattered tokens, still below a full match

            credit = 0.0
            for term in terms:
                term_clean = (term or "").strip().lower()
                words = re.findall(r'[a-z0-9]+', term_clean)
                if not words:
                    continue

                if len(words) == 1:
                    # Single-word concept — behavior unchanged.
                    credit += 1.0 if words[0] in text_tokens else 0.0
                    continue

                # Stage 1 — exact phrase.
                if re.search(rf"\b{re.escape(term_clean)}\b", text):
                    credit += len(words)
                    continue

                # Stage 2 — longest contiguous sub-phrase (e.g. "renal artery" inside
                # "renal artery stenosis"). Checked longest-window-first so a
                # compound concept that partially survives is never scored as
                # cheaply as fully scattered keywords.
                best_subphrase_len = 0
                for span in range(len(words) - 1, 1, -1):
                    if any(
                            re.search(rf"\b{re.escape(' '.join(words[start:start + span]))}\b", text)
                            for start in range(0, len(words) - span + 1)
                    ):
                        best_subphrase_len = span
                        break

                if best_subphrase_len:
                    credit += best_subphrase_len * _SUBPHRASE_DAMPING
                else:
                    # Stage 3 — damped token-overlap fallback (last resort, scattered words only).
                    hits = sum(1 for w in words if w in text_tokens)
                    credit += hits * _PARTIAL_PHRASE_DAMPING

            return credit / len(term_tokens)

        def _educational_boost(text: str, asset: Dict) -> float:
            text_tokens = frozenset(re.findall(r'[a-z0-9]+', text))
            boost = 0.0
            if primary_concept:
                boost += _term_overlap([primary_concept], text_tokens) * 3.0
            if _supporting_concepts:
                boost += _term_overlap(_supporting_concepts, text_tokens) * 1.5
            if _preferred_subjects:
                boost += _term_overlap(_preferred_subjects, text_tokens) * 1.5
            if _preferred_actions:
                boost += _term_overlap(_preferred_actions, text_tokens) * 1.0
            if preferred_environment:
                boost += _term_overlap([preferred_environment], text_tokens) * 1.0
            # Continuity patch: additive, secondary signal only — weighted at
            # 0.5, below every existing scene-specific term above (smallest of
            # which is preferred_environment's 1.0). Reuses _term_overlap()
            # exactly as-is; no new scoring mechanism. Helps break ties among
            # candidates that already pass current-scene relevance (primary_concept
            # remains dominant at 3.0) by preferring ones that continue the prior
            # scene's subject and/or match this scene's own continuity_tags.
            if _continuity_tags:
                boost += _term_overlap(_continuity_tags, text_tokens) * 0.5
            if previous_concept:
                boost += _term_overlap([previous_concept], text_tokens) * 0.5
            if _avoid_terms:
                _hits = sum(1 for t in _avoid_terms if t and t.lower() in text)
                boost -= min(_hits * 0.5, 2.0)
            return boost

        def _asset_quality_bonus(asset: Dict) -> float:
            """Asset-quality-only signals (resolution / duration fit / metadata
            completeness). Kept OUT of _educational_boost's return value and
            added to `s` only AFTER `_semantic_overlap` is captured below, so a
            well-formed but topically IRRELEVANT asset can no longer inflate
            `_semantic_overlap` past the `_no_semantic_support` floor gate on
            quality alone. These three rules used to live inside
            _educational_boost and WERE part of `_semantic_overlap` - which is
            why a crisp, well-tagged, complete-metadata clip with zero actual
            connection to the scene could still clear the 0.5 threshold and
            dodge the -10.0 penalty. Non-medical scenes felt this hardest
            because they have no ontology-backed entity/domain signal as a
            second line of defense the way medical scenes do.
            """
            boost = 0.0
            _w, _h = asset.get("width") or 0, asset.get("height") or 0
            if asset.get("type") == "image" and _w > 0 and _h > 0:
                boost += min(1.0, math.log10(max(_w * _h, 1)) / math.log10(1920 * 1080)) * 1.0
            _dur = asset.get("duration") or 0
            if asset.get("type") == "video" and _dur > 0:
                if 3.0 <= _dur <= 20.0:
                    boost += 1.0
                else:
                    boost += max(0.0, 1.0 - min(abs(_dur - 3.0), abs(_dur - 20.0)) / 20.0)
            _fields = [asset.get("title"), asset.get("description"), asset.get("license"),
                       asset.get("tags"), asset.get("thumb_url")]
            boost += (sum(1 for f in _fields if f) / len(_fields)) * 1.0
            return boost

        _ZERO_COV_STOP = _CTX_STOP | frozenset({"what", "why", "how", "when", "where", "does",
                                                 "with", "from", "that", "this", "about", "into"})

        def _nonmedical_zero_coverage_penalty(asset: Dict) -> float:
            """Non-medical only: large penalty when the asset matches NEITHER any
            intent entity NOR any topic token. No signal to judge -> 0.0."""
            if topic_category in ("medical", "health"):
                return 0.0
            _txt = _asset_text(asset)
            _c, _entity_hits, _n_e = _entity_coverage(_txt, intent)
            _toks = frozenset(t for t in _topic_tokens if len(t) > 3) - _ZERO_COV_STOP
            if not _n_e and not _toks:
                return 0.0
            if _entity_hits > 0 or (_toks & frozenset(re.findall(r'[a-z]+', _txt))):
                return 0.0
            return _PENALTY_ZERO_COVERAGE_NONMEDICAL

        strict_assets = []

        # ---- STRICT PHASE ----
        for asset in assets:
            text = _asset_text(asset)
            s = self._compute_strict(text, intent_system, required_terms, attention, asset, modality)
            s += _context_boost(text)
            s += _educational_boost(text, asset)

            _semantic_overlap = round(s, 4)

            s += _asset_quality_bonus(asset)
            s -= _nonmedical_zero_coverage_penalty(asset)
            _coverage, _hits, _n_entities = _entity_coverage(text, intent)
            _entity_coverage_score = _coverage if _n_entities else 0.0

            _domain_bonus = _domain_topic_bonus(text, topic_category)
            s += _domain_bonus

            if _n_entities:
                s += _coverage * _SCORE_ENTITY_COVERAGE
                if _hits == 0:
                    s -= _PENALTY_ZERO_ENTITY_COVERAGE

            _no_semantic_support = (
                    _semantic_overlap <= 0.5 and _entity_coverage_score == 0.0 and _domain_bonus <= 0.0
            )
            _lifestyle_penalty = 0.0
            if _no_semantic_support and word_match(text, _LIFESTYLE_TERMS):
                _lifestyle_penalty = _PENALTY_LIFESTYLE_NO_ENTITY
                s -= _lifestyle_penalty
            if _no_semantic_support:
                s -= _SEMANTIC_FLOOR_PENALTY

            s += _provider_priority_bonus(asset.get("source", ""), topic_category,
                                          getattr(scene_plan, "visual_modality", ""))

            asset["_score_breakdown"] = {
                "semantic_overlap": _semantic_overlap,
                "entity_coverage": round(_entity_coverage_score, 4),
                "domain_bonus": round(_domain_bonus, 4),
                "lifestyle_penalty": round(_lifestyle_penalty, 4),
            }

            _MEDICAL_BOOST_TERMS = {
                "hospital", "clinic", "doctor", "nurse", "patient", "laboratory",
                "medical", "healthcare", "diagnostic", "consultation", "examination",
            }
            _LIFESTYLE_PENALTY_TERMS = {
                "sunset", "motivational", "office smiling", "generic lifestyle",
                "happy family", "random woman", "outdoors unrelated",
            }
            _SPIRITUAL_BOOST_TERMS = {
                "ancient", "historical", "temple", "prayer", "sacred", "spiritual",
                "meditation", "pilgrimage", "candlelight", "worship atmosphere",
            }
            _MODERN_STUDIO_PENALTY = {
                "podcast studio", "conference microphone", "modern office seminar",
                "influencer", "webinar",
            }

            _tags_raw = asset.get('tags', '')
            _tags_str = ' '.join(_tags_raw) if isinstance(_tags_raw, list) else str(_tags_raw)
            asset_text = f"{asset.get('title', '')} {_tags_str}".lower()

            if topic_category == "medical":
                if word_match(asset_text, _MEDICAL_BOOST_TERMS):
                    s += 1.5
                if word_match(asset_text, _LIFESTYLE_PENALTY_TERMS):
                    s -= 1.0
            elif topic_category == "spiritual":
                if word_match(asset_text, _SPIRITUAL_BOOST_TERMS):
                    s += 1.5
                if word_match(asset_text, _MODERN_STUDIO_PENALTY):
                    s -= 1.0

            # PATCH: penalize generic cinematic filler for non-travel/nature topics
            if not _is_cinematic_ok(topic_context):
                if word_match(asset_text, _GENERIC_CINEMATIC_FILLER_TERMS):
                    s -= 2.0

            # PATCH: penalize medical assets when topic is not medical
            if topic_category not in ("medical", "health"):
                _NON_MEDICAL_PENALTY_TERMS = {
                    "hospital", "doctor", "nurse", "patient", "clinic", "surgery",
                    "healthcare", "ward", "stethoscope", "medical", "clinical",
                }
                _MEDICAL_NARRATION_SIGNALS = {
                    "illness", "medicine", "hospital", "diagnosis", "disease",
                    "mental health", "therapy", "treatment", "disorder",
                }
                _narration_has_medical = any(sig in topic_context.lower() for sig in _MEDICAL_NARRATION_SIGNALS)
                if not _narration_has_medical:
                    if word_match(asset_text, _NON_MEDICAL_PENALTY_TERMS):
                        s -= 2.5

            if s > 0:
                asset_copy = dict(asset)
                asset_copy["_score"] = round(
                    s * (1.0 + 0.1 * attention_weight),
                    4
                )
                strict_assets.append(asset_copy)

        strict_assets.sort(key=lambda a: a["_score"], reverse=True)

        if len(strict_assets) >= MIN_STRICT_RESULTS:
            logger.info("ScoringEngine: STRICT mode used (%d assets)", len(strict_assets))
            for a in strict_assets:
                _np = self._novelty_penalty(a, video_duration_minutes)
                if _np < 1.0:
                    a["_score"] = round(a["_score"] * _np, 4)
                    a["_novelty_penalized"] = True
            # PATCH FORENSIC-2: this branch returned before the usage_counts repetition
            # penalty (below) ever ran, so the common ≥3-match case never down-weighted
            # previously-used clips relative to fresh ones.
            if usage_counts:
                for a in strict_assets:
                    url = a.get("url") or a.get("asset_id", "")
                    uses = usage_counts.get(url, 0)
                    if uses > 0:
                        penalty_factor = 1.0 - REPETITION_PENALTY * min(uses, MAX_USAGE_PER_ASSET)
                        a["_score"] = round(a["_score"] * max(penalty_factor, 0.1), 4)
            if history_modifiers:
                for a in strict_assets:
                    _raw_url = a.get("url", "")
                    _canon_aid = _raw_url.split('?')[0] if _raw_url else ""
                    _aid = a.get("asset_id") or _canon_aid or _raw_url
                    _mod = history_modifiers.get(_aid, 0.0)
                    if _mod:
                        a["_score"] = round(a["_score"] + _mod, 4)
            strict_assets.sort(key=lambda a: a["_score"], reverse=True)

            # PATCH FORENSIC-3 (Migration 1): era/forbidden-visual signals relocated
            # here from the orchestrator so ScoringEngine is sole scoring authority.
            # Formula/order unchanged: applied last, immediately followed by a
            # defensive re-sort, exactly as the orchestrator used to do post-hoc.
            if scene_plan:
                for a in strict_assets:
                    _era_mult = apply_era_filter(a, scene_plan)
                    _forbidden_mult = apply_forbidden_filter(a, scene_plan)
                    if _era_mult < 1.0 or _forbidden_mult < 1.0:
                        a["_score"] = round(a.get("_score", 0.0) * _era_mult * _forbidden_mult, 4)
                strict_assets.sort(key=lambda a: a["_score"], reverse=True)

            for a in strict_assets[:10]:
                self._mark_asset_used(a)
            return strict_assets

        # ---- RELAXED PHASE ----
        logger.info("ScoringEngine: RELAXED fallback activated")

        relaxed_assets = []

        for asset in assets:
            text = _asset_text(asset)
            s = self._compute_relaxed(text, intent_system, required_terms, asset, modality)
            s += _context_boost(text)
            s += _educational_boost(text, asset)

            _semantic_overlap = round(s, 4)
            s += _asset_quality_bonus(asset)
            s -= _nonmedical_zero_coverage_penalty(asset)

            _coverage, _hits, _n_entities = _entity_coverage(text, intent)
            _entity_coverage_score = _coverage if _n_entities else 0.0

            _domain_bonus = _domain_topic_bonus(text, topic_category)
            s += _domain_bonus

            if _n_entities:
                s += _coverage * _SCORE_ENTITY_COVERAGE
                if _hits == 0:
                    s -= _PENALTY_ZERO_ENTITY_COVERAGE

            _no_semantic_support = (
                    _semantic_overlap <= 0.5 and _entity_coverage_score == 0.0 and _domain_bonus <= 0.0
            )
            _lifestyle_penalty = 0.0
            if _no_semantic_support and word_match(text, _LIFESTYLE_TERMS):
                _lifestyle_penalty = _PENALTY_LIFESTYLE_NO_ENTITY
                s -= _lifestyle_penalty
            if _no_semantic_support:
                s -= _SEMANTIC_FLOOR_PENALTY

            s += _provider_priority_bonus(asset.get("source", ""), topic_category,
                                          getattr(scene_plan, "visual_modality", ""))

            asset["_score_breakdown"] = {
                "semantic_overlap": _semantic_overlap,
                "entity_coverage": round(_entity_coverage_score, 4),
                "domain_bonus": round(_domain_bonus, 4),
                "lifestyle_penalty": round(_lifestyle_penalty, 4),
            }

            _tags_raw = asset.get('tags', '')
            _tags_str = ' '.join(_tags_raw) if isinstance(_tags_raw, list) else str(_tags_raw)
            asset_text = f"{asset.get('title', '')} {_tags_str}".lower()

            if topic_category == "medical":
                if word_match(asset_text, _MEDICAL_BOOST_TERMS):
                    s += 1.5
                if word_match(asset_text, _LIFESTYLE_PENALTY_TERMS):
                    s -= 1.0
            elif topic_category == "spiritual":
                if word_match(asset_text, _SPIRITUAL_BOOST_TERMS):
                    s += 1.5
                if word_match(asset_text, _MODERN_STUDIO_PENALTY):
                    s -= 1.0

            # PATCH: penalize generic cinematic filler for non-travel/nature topics
            if not _is_cinematic_ok(topic_context):
                if word_match(asset_text, _GENERIC_CINEMATIC_FILLER_TERMS):
                    s -= 2.0

            # PATCH: penalize medical assets when topic is not medical
            if topic_category not in ("medical", "health"):
                _NON_MEDICAL_PENALTY_TERMS = {
                    "hospital", "doctor", "nurse", "patient", "clinic", "surgery",
                    "healthcare", "ward", "stethoscope", "medical", "clinical",
                }
                _MEDICAL_NARRATION_SIGNALS = {
                    "illness", "medicine", "hospital", "diagnosis", "disease",
                    "mental health", "therapy", "treatment", "disorder",
                }
                _narration_has_medical = any(sig in topic_context.lower() for sig in _MEDICAL_NARRATION_SIGNALS)
                if not _narration_has_medical:
                    if word_match(asset_text, _NON_MEDICAL_PENALTY_TERMS):
                        s -= 2.5

            if s > 0:
                asset_copy = dict(asset)
                asset_copy["_score"] = round(
                    s * (1.0 + 0.05 * attention_weight),
                    4
                )
                relaxed_assets.append(asset_copy)

        # ---- MERGE ----
        # PHASE 2A: a candidate that qualifies for strict phase used to keep
        # its strict-phase score even when the same candidate also went
        # through the relaxed pass (which runs over the full list whenever
        # strict results < MIN_STRICT_RESULTS) and scored higher there.
        # _compute_strict hard-rejects to 0.0 on any required_terms miss,
        # which can discard an already-earned _SCORE_SYSTEM_MATCH credit, so
        # a system-relevant candidate stayed pinned to a deflated strict
        # score while a weaker/generic candidate that skipped strict
        # entirely got the more lenient relaxed score. Keep whichever score
        # is higher for the same candidate — no scoring formula changed.
        combined = strict_assets + relaxed_assets

        best_by_key: Dict[str, Dict] = {}
        key_order: List[str] = []

        for a in combined:
            key = a.get("url") or a.get("title")
            if not key:
                continue
            existing = best_by_key.get(key)
            if existing is None:
                best_by_key[key] = a
                key_order.append(key)
            elif a.get("_score", 0.0) > existing.get("_score", 0.0):
                best_by_key[key] = a

        unique_assets = [best_by_key[k] for k in key_order]

        for a in unique_assets:
            _np = self._novelty_penalty(a, video_duration_minutes)
            if _np < 1.0:
                a["_score"] = round(a["_score"] * _np, 4)
                a["_novelty_penalized"] = True

        unique_assets.sort(key=lambda a: a["_score"], reverse=True)

        for a in unique_assets[:10]:
            self._mark_asset_used(a)

        logger.info(
            "ScoringEngine final: %d assets (strict=%d, relaxed=%d)",
            len(unique_assets), len(strict_assets), len(relaxed_assets)
        )

        if usage_counts:
            for a in unique_assets:
                url = a.get("url") or a.get("asset_id", "")
                uses = usage_counts.get(url, 0)
                if uses > 0:
                    penalty_factor = 1.0 - REPETITION_PENALTY * min(uses, MAX_USAGE_PER_ASSET)
                    a["_score"] = round(a["_score"] * max(penalty_factor, 0.1), 4)
                    logger.debug(
                        "RepetitionPenalty: uses=%d factor=%.2f url=%s",
                        uses, penalty_factor, url[:60],
                    )
        if history_modifiers:
            for a in unique_assets:
                _raw_url = a.get("url", "")
                _canon_aid = _raw_url.split('?')[0] if _raw_url else ""
                _aid = a.get("asset_id") or _canon_aid or _raw_url
                _mod = history_modifiers.get(_aid, 0.0)
                if _mod:
                    a["_score"] = round(a["_score"] + _mod, 4)
        unique_assets.sort(key=lambda a: a["_score"], reverse=True)

        # PATCH FORENSIC-3 (Migration 1): era/forbidden-visual signals relocated
        # here from the orchestrator (relaxed-phase exit point). Formula/order
        # unchanged: applied last, immediately followed by a defensive re-sort.
        if scene_plan:
            for a in unique_assets:
                _era_mult = apply_era_filter(a, scene_plan)
                _forbidden_mult = apply_forbidden_filter(a, scene_plan)
                if _era_mult < 1.0 or _forbidden_mult < 1.0:
                    a["_score"] = round(a.get("_score", 0.0) * _era_mult * _forbidden_mult, 4)
            unique_assets.sort(key=lambda a: a["_score"], reverse=True)

        video_count = sum(1 for a in unique_assets if a.get("type") == "video")
        logger.info(
            "ScoringEngine final: %d assets | %d videos | %d images",
            len(unique_assets), video_count, len(unique_assets) - video_count,
        )
        return unique_assets
    def _compute_strict(
            self,
            text: str,
            intent_system: str,
            required_terms: List[str],
            attention: Dict[str, float],
            asset: Dict = None,
            modality: str = "general"
    ) -> float:

        score = 0.0
        _is_video = asset is not None and asset.get("type") == "video"

        # -----------------------------------
        # VIDEO BOOST (ENHANCED)
        # -----------------------------------
        if asset and asset.get("type") == "video":
            if modality == "diagram":
                score -= 1.0  # Diagrams prefer static images — demote video
            # No flat boost here — VIDEO_PRIORITY_MULTIPLIER applied at end

        asset_systems = self._detect_asset_systems(text)

        # ------------------------------
        # SYSTEM MATCH (ATTENTION-AWARE)
        # ------------------------------
        if intent_system != "unknown":

            matched = False

            for asset_sys in asset_systems:
                if asset_sys == intent_system:
                    score += _SCORE_SYSTEM_MATCH
                    matched = True
                    break

                # 🟢 ONTOLOGY COMPATIBILITY (parity with _compute_relaxed)
                if are_systems_compatible(intent_system, asset_sys):
                    score += _SCORE_CONNECTED_MATCH
                    matched = True
                    break

                # 🔴 ATTENTION OVERRIDE
                attn_score = attention.get(asset_sys, 0.0)

                if attn_score >= 0.5:
                    score += _SCORE_CONNECTED_MATCH
                    matched = True
                    break

            if not matched:
                # 🔥 allow weak pass if no system detected
                if not asset_systems:
                    score += 2.0
                else:
                    if asset and (asset.get("source", "") in _PRECISION_MEDICAL_SOURCES):
                        logger.info(
                            "🚫 STRICT_SYSTEM_REJECT precision_source=%s intent_system=%s "
                            "asset_systems=%s url=%s",
                            asset.get("source"), intent_system, asset_systems,
                            (asset.get("url", "") or "")[-60:],
                        )
                    return 0.0

        # ------------------------------
        # REQUIRED TERMS
        # ------------------------------
        if required_terms:
            hits = sum(
                1 for term in required_terms
                if re.search(rf"\b{re.escape(term.lower())}\b", text)
            )

            if hits == 0:
                # Only hard-reject on required_terms miss for medical topics
                if intent_system != "unknown":
                    return 0.0
                # For unknown system (non-medical): allow through with lower score

            score += _SCORE_SEMANTIC_SIM * (hits / len(required_terms))

        # PATCH: concept-evidence signal for the educational-fallback multiplier
        # below. Domain-general — derived from intent.required_terms (whatever
        # specific concept terms the scene intent supplied), not from any
        # hardcoded anatomy vocabulary. Recomputed independently of `hits`
        # above so it's always defined even when required_terms is empty
        # (empty required_terms => no concept evidence available).
        _has_concept_evidence = bool(required_terms) and any(
            re.search(rf"\b{re.escape(term.lower())}\b", text) for term in required_terms
        )

        # ------------------------------
        # DIAGRAM REQUIREMENT
        # ------------------------------
        if word_match(text, _DIAGRAM_TERMS):
            score += _SCORE_DIAGRAM_CLARITY
        else:
            score += 2.0  # allow non-diagram but weaker

        # ─────────────────────────────────────────────────────────────────
        # PATCH 1C: Hard domain bias — boost medically-relevant terms, penalize contaminants
        # Inserted here (before lifestyle penalty)
        # ─────────────────────────────────────────────────────────────────
        _domain_bias = getattr(self, '_current_domain', 'general')
        _asset_text_lower = text.lower()

        if _domain_bias == "medical":
            _MEDICAL_RELEVANT = {"anatomy", "diagram", "hospital", "clinical", "patient", "doctor", "nurse",
                                 "diagnosis", "treatment", "procedure", "surgery", "pathology"}
            _MEDICAL_CONTAMINANTS = {"gym", "fitness", "coffee", "wellness", "lifestyle", "influencer", "travel",
                                     "sunset", "beach", "office party", "smiling", "happy family"}

            if any(t in _asset_text_lower for t in _MEDICAL_RELEVANT):
                score += 5.0
            if any(t in _asset_text_lower for t in _MEDICAL_CONTAMINANTS):
                score -= 8.0  # Hard penalty
                logger.debug(f"🏥 PATCH 1C: Medical contaminant penalty applied")

        elif _domain_bias in ("spiritual", "religious"):
            _SPIRITUAL_RELEVANT = {"prayer", "worship", "church", "bible", "scripture", "kneel", "faith", "cross",
                                   "holy", "sacred", "ancient", "temple", "praying"}
            _SPIRITUAL_CONTAMINANTS = {"wellness", "yoga", "meditation generic", "nature", "sunset", "beach", "travel",
                                       "gym", "fitness", "lifestyle", "influencer", "motivational"}

            if any(t in _asset_text_lower for t in _SPIRITUAL_RELEVANT):
                score += 5.0
            if any(t in _asset_text_lower for t in _SPIRITUAL_CONTAMINANTS):
                score -= 8.0
                logger.debug("Spiritual contaminant penalty applied")
        # ─────────────────────────────────────────────────────────────────

        # ------------------------------
        # LIFESTYLE PENALTY
        # ------------------------------
        if word_match(text, _LIFESTYLE_TERMS):
            score -= 6.0  # softer penalty

        # ── VIDEO_PRIORITY_MULTIPLIER — medical-domain-aware ────────────────────
        # For medical topics (intent_system known): apply precision rebalancing.
        # For all other topics: apply the flat video multiplier unchanged.
        _is_medical_domain = (intent_system != "unknown")

        # PATCH (cross-media symmetry): this evidence block used to be computed
        # only inside the "not _is_video" branch, so a video could never
        # qualify as a "precision" asset no matter how scene-specific it was.
        # It is now computed once, from the same existing signals (ontology
        # system match / precision-term vocabulary / provider identity), and
        # consumed by BOTH the video and image branches below, so semantic
        # scene-specificity — not media type — decides who earns the
        # precision advantage. The formula itself is unchanged from before.
        asset_source = asset.get("source", "") if asset else ""
        _has_precision_terms = any(t in text for t in _PRECISION_MEDICAL_IMAGE_TERMS)
        _semantic_system_match = bool(
            intent_system != "unknown" and asset_systems and intent_system in asset_systems
        )
        _is_precision_source = asset_source in _PRECISION_MEDICAL_SOURCES
        _is_precision_asset = (
                (_is_precision_source and (_semantic_system_match or _has_precision_terms))
                or (not _is_precision_source and _has_precision_terms)
        )

        if _is_video and modality != "diagram":
            if _is_medical_domain:
                # Check if this video is a generic medical clip (low precision)
                _is_generic_video = any(t in text for t in _GENERIC_MEDICAL_VIDEO_TERMS)
                if _is_generic_video:
                    # Generic medical video: suppress multiplier, apply penalty
                    score *= MEDICAL_GENERIC_VIDEO_PENALTY
                    logger.debug(
                        "🏥 MEDICAL generic-video penalty=%.1f | score=%.2f",
                        MEDICAL_GENERIC_VIDEO_PENALTY, score
                    )
                elif _is_precision_asset:
                    # PATCH: a non-generic video carrying the same
                    # scene-specificity evidence an image would need (ontology
                    # system match or precision terminology) earns the same
                    # precision multiplier an image gets. Motion is no longer
                    # an automatic relevance advantage or disadvantage.
                    score *= MEDICAL_PRECISION_MULTIPLIER
                    logger.debug(
                        "🔬 MEDICAL_PRECISION_MULTIPLIER=%.1f (precision video) | score=%.2f",
                        MEDICAL_PRECISION_MULTIPLIER, score
                    )
                else:
                    # PATCH G2: medical-specific video gets a moderate boost — not the
                    # full non-medical multiplier — so images can compete fairly.
                    score *= MEDICAL_VIDEO_MULTIPLIER
                    logger.debug(
                        "🎬 MEDICAL_VIDEO_MULTIPLIER=%.1f (medical-specific) | score=%.2f",
                        MEDICAL_VIDEO_MULTIPLIER, score
                    )
            else:
                # Non-medical: apply flat video multiplier
                score *= VIDEO_PRIORITY_MULTIPLIER
                logger.debug(
                    "🎬 VIDEO_PRIORITY_MULTIPLIER=%.1f applied | score=%.2f",
                    VIDEO_PRIORITY_MULTIPLIER, score
                )
        elif not _is_video:
            # ─── Phase 1A / Invariant 4 & Step 6: media-eligibility gate ────
            # scoring performs no media detection of its own -- it only consumes
            # the already-classified asset["media_type"]. The precision multiplier
            # rewards image *suitability*, not merely provider identity, so it is
            # only eligible for actual images/SVGs. PDFs and UNKNOWN media never
            # receive it, regardless of provider or keyword match.
            _media_type = (asset.get("media_type") if asset else None) or MediaType.UNKNOWN
            _media_eligible_for_precision = _media_type in (MediaType.IMAGE, MediaType.SVG)
            if _is_precision_asset and _media_eligible_for_precision:
                score *= MEDICAL_PRECISION_MULTIPLIER
                logger.debug(
                    "🔬 MEDICAL_PRECISION_MULTIPLIER=%.1f (system=%s) | score=%.2f",
                    MEDICAL_PRECISION_MULTIPLIER, asset_source, score,
                )
            elif any(t in text for t in _ANTI_CINEMATIC_OK_TERMS) and _is_medical_domain and _has_concept_evidence:
                # PATCH 3: educational diagram images (labeled, schematic, cross-section,
                # infographic etc.) are not precision sources but should not be
                # penalised for lacking faces or motion. Apply a lighter neutral boost
                # so they compete fairly without over-inflating non-precision assets.
                score *= 1.8
                logger.debug("📚 EDU_DIAGRAM neutral boost ×1.8 | score=%.2f", score)

        _edu_boost = _educational_authority_score(text, asset)
        if _edu_boost > 0.0:
            score += _edu_boost
            logger.debug("📚 EDUCATIONAL_AUTHORITY_BOOST=%.1f | score=%.2f", _edu_boost, score)

        # PATCH G3: domain-aware medical specificity boost
        # Pass topic_category from outer scope — default "general" if not available
        _med_spec = _medical_specificity_score(text, asset, "medical" if intent_system != "unknown" else "general")
        score += _med_spec

        return max(score, 0.0)

    def _compute_relaxed(
            self,
            text: str,
            intent_system: str,
            required_terms: List[str],
            asset: Dict = None,
            modality: str = "general"
    ) -> float:
        score = 0.0
        _is_video = asset is not None and asset.get("type") == "video"

        # -----------------------------------
        # VIDEO BOOST (ENHANCED)
        # -----------------------------------
        if asset and asset.get("type") == "video":
            if modality == "diagram":
                score -= 1.0  # Diagrams prefer static images

        asset_systems = self._detect_asset_systems(text)

        # SYSTEM
        if intent_system != "unknown":

            if intent_system in asset_systems:
                score += _SCORE_SYSTEM_MATCH

            elif any(are_systems_compatible(intent_system, s) for s in asset_systems):
                score += _SCORE_CONNECTED_MATCH

            elif not asset_systems:
                medical_hits = sum(
                    1 for q in _MEDICAL_QUALIFIERS if q in text
                )
                if medical_hits >= 2:
                    score += 2.0
                else:
                    return 0.0
            else:
                return 0.0

        else:
            # intent_system == "unknown" — non-medical or general topic
            # Do NOT require medical qualifiers — that's wrong for non-medical topics
            # Apply a base score so assets can proceed to ranking
            medical_hits = sum(1 for q in _MEDICAL_QUALIFIERS if q in text)
            if medical_hits >= 2:
                score += 2.0  # Medical-adjacent — score higher
            else:
                score += 1.0  # Non-medical unknown — still allow through

        # REQUIRED TERMS
        if required_terms:
            hits = sum(
                1 for term in required_terms
                if re.search(rf"\b{re.escape(term.lower())}\b", text)
            )
            if hits > 0:
                score += _SCORE_SEMANTIC_SIM * (hits / len(required_terms))

        # DIAGRAM
        if word_match(text, _DIAGRAM_TERMS):
            score += _SCORE_DIAGRAM_CLARITY
        else:
            score += 2.0

        # LIFESTYLE
        if word_match(text, _LIFESTYLE_TERMS):
            score += _PENALTY_LIFESTYLE

        # ── VIDEO_PRIORITY_MULTIPLIER — medical-domain-aware (relaxed phase) ────
        _is_medical_domain = (intent_system != "unknown")

        # PATCH (cross-media symmetry, relaxed phase): same unified evidence
        # block as _compute_strict — computed once, from existing signals,
        # and usable by both the video and image branches below.
        asset_source = asset.get("source", "") if asset else ""
        _has_precision_terms = any(t in text for t in _PRECISION_MEDICAL_IMAGE_TERMS)
        _semantic_system_match = bool(
            intent_system != "unknown" and asset_systems and intent_system in asset_systems
        )
        _is_precision_source = asset_source in _PRECISION_MEDICAL_SOURCES
        _is_precision_asset = (
                (_is_precision_source and (_semantic_system_match or _has_precision_terms))
                or (not _is_precision_source and _has_precision_terms)
        )

        if _is_video and modality != "diagram":
            if _is_medical_domain:
                _is_generic_video = any(t in text for t in _GENERIC_MEDICAL_VIDEO_TERMS)
                if _is_generic_video:
                    score *= MEDICAL_GENERIC_VIDEO_PENALTY
                    logger.debug(
                        "🏥 RELAXED generic-video penalty=%.1f | score=%.2f",
                        MEDICAL_GENERIC_VIDEO_PENALTY, score
                    )
                elif _is_precision_asset:
                    # PATCH: same precision advantage as images (relaxed phase)
                    # when the video itself carries scene-specific evidence.
                    score *= MEDICAL_PRECISION_MULTIPLIER
                    logger.debug(
                        "🔬 RELAXED MEDICAL_PRECISION_MULTIPLIER=%.1f (precision video) | score=%.2f",
                        MEDICAL_PRECISION_MULTIPLIER, score
                    )
                else:
                    # PATCH G2: same moderate boost in relaxed phase
                    score *= MEDICAL_VIDEO_MULTIPLIER
                    logger.debug(
                        "🎬 MEDICAL_VIDEO_MULTIPLIER=%.1f (relaxed, medical-specific) | score=%.2f",
                        MEDICAL_VIDEO_MULTIPLIER, score
                    )
            else:
                score *= VIDEO_PRIORITY_MULTIPLIER
                logger.debug(
                    "🎬 VIDEO_PRIORITY_MULTIPLIER=%.1f applied | score=%.2f",
                    VIDEO_PRIORITY_MULTIPLIER, score
                )
        elif not _is_video and _is_medical_domain:
            # ─── Phase 1A / Invariant 4 & Step 6: media-eligibility gate ────
            # Same media-eligibility gate as the strict-mode path above.
            _media_type = (asset.get("media_type") if asset else None) or MediaType.UNKNOWN
            _media_eligible_for_precision = _media_type in (MediaType.IMAGE, MediaType.SVG)
            if _is_precision_asset and _media_eligible_for_precision:
                score *= MEDICAL_PRECISION_MULTIPLIER
                logger.debug(
                    "🔬 RELAXED MEDICAL_PRECISION_MULTIPLIER=%.1f | source=%s | score=%.2f",
                    MEDICAL_PRECISION_MULTIPLIER, asset_source, score,
                )

        # Req 6: educational authority boost in relaxed phase
        _edu_boost = _educational_authority_score(text, asset)
        if _edu_boost > 0.0:
            score += _edu_boost
            logger.debug("📚 RELAXED EDUCATIONAL_AUTHORITY_BOOST=%.1f | score=%.2f", _edu_boost, score)

        # PATCH G3: domain-aware medical specificity boost (relaxed phase)
        _med_spec = _medical_specificity_score(text, asset, "medical" if intent_system != "unknown" else "general")
        score += _med_spec

        return max(score, 0.0)

    def _compute(self, asset: Dict, intent_system: str, required_terms: List[str]) -> float:
        text = _asset_text(asset)
        score = 0.0

        # ------------------------------
        # SYSTEM MATCH (multi-system aware)
        # ------------------------------
        if intent_system != "unknown":
            systems = self._detect_asset_systems(text)

            if intent_system in systems:
                score += _SCORE_SYSTEM_MATCH
            elif any(are_systems_compatible(intent_system, s) for s in systems):
                score += _SCORE_CONNECTED_MATCH

        # ------------------------------
        # DIAGRAM / EDUCATIONAL QUALITY
        # ------------------------------
        if word_match(text, _DIAGRAM_TERMS):
            score += _SCORE_DIAGRAM_CLARITY
        else:
            score += 2.0  # allow non-diagram but weaker

        # ------------------------------
        # SEMANTIC MATCH (required terms)
        # ------------------------------
        if required_terms:
            hits = sum(
                1 for term in required_terms
                if re.search(rf"\b{re.escape(term.lower())}\b", text)
            )
            score += _SCORE_SEMANTIC_SIM * (hits / len(required_terms))

        # ------------------------------
        # LIFESTYLE PENALTY
        # ------------------------------
        lifestyle_hits = word_match_count(text, _LIFESTYLE_TERMS)
        if lifestyle_hits:
            if word_match(text, _LIFESTYLE_TERMS):
                score -= 6.0  # softer penalty

        return max(score, 0.0)

    def _detect_asset_systems(self, text: str) -> List[str]:
        """Return all ontology systems associated with the asset text."""
        if not isinstance(text, str):
            return []
        found = []
        for system, data in MEDICAL_ONTOLOGY.items():
            terms = data.get("organs", []) + data.get("conditions", [])
            for term in terms:
                term_clean = term.replace("_", " ")
                if not re.search(rf"\b{re.escape(term_clean)}\b", text, re.IGNORECASE):
                    continue
                # PATCH D (lite): guard the hippocampus organ/seahorse-genus
                # polysemy trap. A bare "hippocampus" match is only trusted
                # as a neurological signal if the text doesn't also carry a
                # marine/taxonomic qualifier, OR another neuro-specific term
                # is also present to confirm the brain-anatomy reading.
                if system == "neurological" and term_clean.lower() == "hippocampus":
                    _text_lower = text.lower()
                    _has_marine_contaminant = any(
                        c in _text_lower for c in _HIPPOCAMPUS_MARINE_CONTAMINANTS
                    )
                    _has_confirming_term = any(
                        t in _text_lower for t in _NEURO_HIPPOCAMPUS_SPECIFIC_TERMS
                    )
                    if _has_marine_contaminant and not _has_confirming_term:
                        logger.debug(
                            "🐴 HIPPOCAMPUS_POLYSEMY_GUARD: rejected neurological match "
                            "(marine/taxonomic contaminant present, no confirming brain term)"
                        )
                        continue
                if system not in found:
                    found.append(system)
                break
        return found

# ===========================================================================
# 2. Failure Simulator
# ===========================================================================

class FailureSimulator:
    """
    Post-scoring safety filter.
    """

    def evaluate(self, assets: List[Dict], intent: Dict, topic_category: str = "medical") -> List[Dict]:
        approved = []
        rejected = []
        intent_system = intent.get("system", "unknown")

        for asset in assets:
            result = self._simulate(asset, intent_system, topic_category=topic_category)
            asset["_failure_report"] = result

            if result["approved"]:
                approved.append(asset)
            else:
                rejected.append(asset)

        logger.info(
            "FailureSimulator: %d/%d approved",
            len(approved), len(assets)
        )

        _approved_modality_counts: dict = {}
        for _a in approved:
            _t = _a.get("type", "unknown")
            _approved_modality_counts[_t] = _approved_modality_counts.get(_t, 0) + 1
        _rejected_modality_counts: dict = {}
        for _a in rejected:
            _t = _a.get("type", "unknown")
            _rejected_modality_counts[_t] = _rejected_modality_counts.get(_t, 0) + 1
        logger.info(
            "[FAILURE_SIM] approved_counts=%s rejected_counts=%s",
            _approved_modality_counts, _rejected_modality_counts,
        )

        return approved

    def _simulate(self, asset: Dict, intent_system: str, topic_category: str = "medical") -> Dict:
        text = _asset_text(asset)
        risk = 0.0
        modes = []

        if intent_system != "unknown":
            if self._test_cross_system_leak(text, intent_system):
                risk += 1.0
                modes.append("cross_system_leak")

        if topic_category == "medical":
            if self._test_lifestyle_contamination(text):
                risk += 0.4
                modes.append("lifestyle")
        # For non-medical topics: lifestyle signals ARE the content — don't penalise

        approved = risk <= _RISK_THRESHOLD

        return {
            "risk_score": round(risk, 4),
            "failure_modes": modes,
            "approved": approved
        }

    def _test_cross_system_leak(self, text: str, intent_system: str) -> bool:
        for system, data in MEDICAL_ONTOLOGY.items():
            terms = data.get("organs", []) + data.get("conditions", [])

            if any(
                re.search(rf"\b{re.escape(t.replace('_', ' '))}\b", text, re.IGNORECASE)
                for t in terms
            ):
                if is_system_forbidden(intent_system, system):
                    return True

        return False

    def _test_lifestyle_contamination(self, text: str) -> bool:
        lifestyle = word_match_count(text, _LIFESTYLE_TERMS)
        medical = word_match_count(text, _DIAGRAM_TERMS)
        return lifestyle > medical
# ===========================================================================
# 3. Stochastic Ranker
# ===========================================================================

class StochasticRanker:
    """
    Introduces controlled variability into the top-30% of approved assets
    to prevent repetition and improve learning variety.

    final_score = score + random(0, 0.15)   for top-30% only

    Deterministic safety is maintained for all assets below the top-30% cutoff.

    Usage
    -----
        ranked = StochasticRanker().rank(approved_assets)
    """

    def rank(self, assets: List[Dict], seed: Optional[int] = None,
             topic_category: Optional[str] = None) -> List[Dict]:
        if not assets:
            return assets

        rng = random.Random(seed)

        cutoff_idx = max(1, int(len(assets) * 0.30))
        top = assets[:cutoff_idx]
        bottom = assets[cutoff_idx:]

        for asset in top:
            base = asset.get("_score", 0.0)

            # ONLY perturb strong assets
            if base < 8.0:
                asset["_final_score"] = base
                continue

            jitter = rng.uniform(0.0, 0.15)
            asset["_final_score"] = round(base + jitter, 4)

        for asset in bottom:
            asset["_final_score"] = asset.get("_score", 0.0)

        all_assets = top + bottom
        all_assets.sort(key=lambda a: a.get("_final_score", 0.0), reverse=True)

        # MEDICAL-ONLY PATCH (Pexels-dominance fix): if the leader is a Pexels
        # asset, look for the first non-Pexels candidate within the same top
        # band (cutoff_idx) whose _final_score is within _MEDICAL_DIVERSITY_MARGIN
        # of the leader's. If found, swap it into the #1 slot. No _score or
        # _final_score value is modified — this only changes final order, and
        # only when a genuinely comparable competing candidate exists. Scoped
        # strictly to topic_category == "medical"; every other category
        # (including "spiritual" and "general") is completely unaffected.
        if topic_category == "medical" and len(all_assets) > 1:
            leader = all_assets[0]
            if (leader.get("source", "") or "").lower() == "pexels":
                leader_score = leader.get("_final_score", 0.0)
                swap_band = min(cutoff_idx, len(all_assets))
                for i in range(1, swap_band):
                    candidate = all_assets[i]
                    if (candidate.get("source", "") or "").lower() == "pexels":
                        continue
                    if leader_score - candidate.get("_final_score", 0.0) <= _MEDICAL_DIVERSITY_MARGIN:
                        all_assets[0], all_assets[i] = all_assets[i], all_assets[0]
                        logger.info(
                            "StochasticRanker: MEDICAL diversity swap — promoted source=%s "
                            "(final_score=%.4f) over Pexels leader (final_score=%.4f)",
                            candidate.get("source", ""), candidate.get("_final_score", 0.0), leader_score,
                        )
                        break

        logger.info(
            "StochasticRanker: top=%d perturbed | final leader score=%.4f",
            cutoff_idx,
            all_assets[0]["_final_score"] if all_assets else 0.0,
        )
        return all_assets


# ===========================================================================
# 4. Fallback Controller
# ===========================================================================

class FallbackController:
    """
    Three-step fallback when no valid assets survive validation/simulation.

    STEP 1: Expand within same ontology system (add sibling organs to query)
    STEP 2: Simplify query (use only the primary organ/condition term)
    STEP 3: Return closest valid semantic match (broadest safe query)

    RULE: NEVER crosses system boundaries during fallback.

    Usage
    -----
        recovered = await FallbackController().recover(fetch_fn, intent)

    Where fetch_fn is:
        async def fetch_fn(query: str) -> List[Dict]
    """

    async def recover(
        self,
        fetch_fn: Callable,
        intent: Dict,
        validate_fn: Optional[Callable] = None,
        score_fn: Optional[Callable] = None,
    ) -> List[Dict]:
        """
        Attempt three progressively simpler queries within the safe system boundary.

        Parameters
        ----------
        fetch_fn    : async callable(query: str) → List[Dict]
        intent      : structured ontology intent dict (subject/system/condition/required_terms)
        validate_fn : optional callable(assets, intent) → List[Dict]
        score_fn    : optional callable(assets, intent) → List[Dict]
        """
        system  = intent.get("system", "unknown")
        subject = intent.get("subject") or ""
        cond    = intent.get("condition") or ""

        steps = [
            ("expand",   self._expand_query(system, subject, cond)),
            ("simplify", self._simplify_query(subject, cond)),
            ("closest",  self._closest_query(system)),
        ]

        for step_name, query in steps:
            if not query:
                continue
            logger.info("FallbackController [%s] query='%s'", step_name, query)

            try:
                candidates = await fetch_fn(query)
            except Exception as exc:
                logger.warning("FallbackController fetch failed: %s", exc)
                continue

            if not candidates:
                continue

            # Apply validation if provided
            if validate_fn is not None:
                candidates = validate_fn(candidates, intent)

            # Apply scoring if provided
            if score_fn is not None and candidates:
                candidates = score_fn(candidates, intent)

            if candidates:
                logger.info(
                    "FallbackController recovered %d assets at step '%s'",
                    len(candidates), step_name,
                )
                return candidates

        logger.error("FallbackController: ALL fallback steps exhausted — returning []")
        return []

    # ------------------------------------------------------------------ #

    def _expand_query(self, system: str, subject: str, condition: str) -> str:
        """
        STEP 1: Expand within the same system by adding sibling organs.
        NEVER crosses into another system.
        """
        if system == "unknown":
            return ""
        organs = MEDICAL_ONTOLOGY.get(system, {}).get("organs", [])
        # Use subject + up to 2 sibling organs
        parts = [p for p in [subject, condition.replace("_", " ")] if p]
        for o in organs[:3]:
            if o not in parts:
                parts.append(o)
        parts.append("medical")
        return " ".join(parts[:5])

    def _simplify_query(self, subject: str, condition: str) -> str:
        """STEP 2: Simplify to just the core term + 'medical'."""
        core = subject or condition.replace("_", " ")
        if not core:
            return ""
        return f"{core} medical anatomy"

    def _closest_query(self, system: str) -> str:
        """
        STEP 3: Broadest safe query — just the system name + 'medical diagram'.
        Always within boundary.
        """
        if system == "unknown":
            return "medical anatomy educational diagram"
        return f"{system} anatomy medical educational diagram"