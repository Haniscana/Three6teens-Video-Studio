"""
category_classifier.py
======================
Keyword-based topic category detector for the visual intelligence layer.

Activates ONLY when the medical ontology is empty (non-medical topics).
Medical topics continue using the existing intent + ontology pipeline.
"""

import re
from typing import Dict, Set, List

try:
    from .medical_ontology import all_known_organs, all_known_conditions
except ImportError:  # pragma: no cover - fallback if package-relative
    from .medical_ontology import all_known_organs, all_known_conditions

# ---------------------------------------------------------------------------
# Keyword maps — order matters: first match wins, so be specific first
# ---------------------------------------------------------------------------

_EXPLICIT_MEDICAL_KEYWORDS: List[str] = [
    "hiv", "aids", "cancer", "diabetes", "disease", "symptom", "treatment",
    "diagnosis", "surgery", "therapy", "medication", "vaccine", "infection",
    "virus", "bacteria", "immune", "clinical", "patient", "doctor", "hospital",
    "health", "medical", "anatomy", "organ", "blood", "heart", "brain", "lung",
    "liver", "kidney", "nerve", "bone", "muscle", "skin", "cell", "chronic",
    "pregnancy", "prenatal", "antenatal", "obstetric",
]

# Ontology-derived medical vocabulary — automatically absorbs any organ or
# condition present in MEDICAL_ONTOLOGY (e.g. ophthalmic, psychiatric,
# metabolic systems) so new ontology entries need no parallel classifier
# update. Underscores in condition names (e.g. "heart_attack") are
# normalized to spaces so they still match multi-word topic text.
_ONTOLOGY_MEDICAL_TERMS: Set[str] = {
    term.replace("_", " ")
    for term in (all_known_organs() | all_known_conditions())
}

# Combine explicit keywords with ontology-derived terms, sorted for determinism
_MEDICAL_KEYWORDS: List[str] = sorted(set(_EXPLICIT_MEDICAL_KEYWORDS) | _ONTOLOGY_MEDICAL_TERMS)

_CATEGORY_KEYWORDS: Dict[str, List[str]] = {
    "medical": _MEDICAL_KEYWORDS,
    "spiritual": [
        "god", "faith", "pray", "prayer", "church", "bible", "jesus", "spiritual",
        "worship", "sermon", "gospel", "scripture", "salvation", "grace", "holy",
        "divine", "sacred", "psalm", "lord", "sin", "redemption", "forgiveness",
        "eternal", "blessing", "soul", "heaven", "doubt", "belief", "christian",
        "presence", "spirit",
    ],
    "business": [
        "startup", "entrepreneurship", "board meeting", "stock market",
        "accounting", "investment", "venture capital", "shareholder",
    ],
    "finance": [
        "money", "income", "invest", "investment", "wealth", "finance", "financial",
        "budget", "savings", "stock", "market", "entrepreneur", "profit",
        "revenue", "economy", "cash", "debt", "loan", "bank", "trading", "crypto",
        "passive income", "retire", "rich",
    ],
    "relationship": [
        "love", "dating", "breakup", "relationship", "marriage", "divorce", "partner",
        "couple", "romantic", "heartbreak", "attraction", "toxic", "communication",
        "trust", "commitment", "loneliness", "alone", "friendship", "family",
    ],
    "motivational": [
        "success", "discipline", "mindset", "motivation", "habit", "goal", "achieve",
        "focus", "hustle", "grind", "perseverance", "resilience", "confidence",
        "growth", "potential", "productivity", "leadership", "winner", "champion",
        "fail", "failure", "overcome",
    ],
    "technology": [
        "software", "programming", "python", "linux", "database", "algorithm",
        "networking", "cpu", "gpu", "artificial intelligence", "machine learning",
    ],
    "fitness": [
        "fitness", "workout", "exercise", "gym", "yoga", "athlete",
        "weightlifting", "cardio", "endurance", "training",
    ],
    "cooking": [
        "cooking", "chef", "kitchen", "recipe", "ingredients", "baking",
        "cuisine", "culinary",
    ],
    "educational": [
        "classroom", "curriculum", "lecture", "student", "teacher",
        "university", "campus",
    ],
    "history": [
        "ancient", "historical", "history", "medieval", "renaissance",
        "civilization", "empire", "dynasty", "pharaoh", "archaeology",
        "artifact", "excavation", "ruins", "monument",
    ],
    "science": [
        "sky", "atmosphere", "sunlight", "scattering", "wavelength", "rayleigh",
        "space", "galaxy", "physics", "chemistry", "biology", "astronomy",
        "quantum", "molecule", "atom", "microscope", "telescope",
    ],
}

CATEGORY_KEYWORDS = _CATEGORY_KEYWORDS  # public alias — single shared registry
_FALLBACK_CATEGORY = "general"

# ---------------------------------------------------------------------------
# Word-boundary, plural-tolerant term matching — single shared implementation
# for every `any(t in text for t in TERMS)` / `sum(1 for t in TERMS if t in
# text)` substring check across category_classifier / scoring_engine /
# validation_layer. Substring matching let "city" hit "electricity", "sea"
# hit "disease", "nursery" hit inside hard-reject "nurse", etc. This keeps
# each term's own match behavior (a multi-word term like "night skyline"
# still matches as a phrase) while requiring word boundaries, and tolerates
# a trailing "s" either way so "wave"/"waves" match each other.
# ---------------------------------------------------------------------------
import functools as _functools


@_functools.lru_cache(maxsize=1024)
def _word_pattern(term: str) -> "re.Pattern":
    base = term[:-1] if term.endswith("s") and len(term) > 3 else term
    return re.compile(rf"\b{re.escape(base)}s?\b")


def word_match(text: str, terms) -> bool:
    """Word-boundary replacement for `any(t in text for t in terms)`."""
    if not text or not terms:
        return False
    return any(_word_pattern(t).search(text) for t in terms)


def word_match_count(text: str, terms) -> int:
    """Word-boundary replacement for `sum(1 for t in terms if t in text)`."""
    if not text or not terms:
        return 0
    return sum(1 for t in terms if _word_pattern(t).search(text))


def detect_category(topic: str) -> str:
    """
    Classify a topic string into one of six categories.

    Categories: medical | spiritual | finance | relationship | motivational | general

    Returns
    -------
    str
        The matched category, or "general" if nothing matches.
    """
    topic_lower = topic.lower()

    for category, keywords in _CATEGORY_KEYWORDS.items():
        if any(re.search(rf"\b{re.escape(kw)}\b", topic_lower) for kw in keywords):
            return category

    return _FALLBACK_CATEGORY

# ---------------------------------------------------------------------------
# Shared registries — single source of truth, consumed by ValidationLayer,
# ScoringEngine, and intelligent_orchestrator._classify_scene_category.
# ---------------------------------------------------------------------------

TOPIC_PASS_KEYWORDS: Dict[str, Set[str]] = {
    "spiritual": {
        "worship", "church", "prayer", "faith", "congregation", "gospel",
        "spiritual", "meditation", "blessing", "sanctuary", "community",
        "gathering", "bible", "devotion", "holiness", "grace", "soul",
        "divine", "ministry", "baptism", "sermon",
    },
    "business": {
        "office", "business", "corporate", "professional", "entrepreneur",
        "meeting", "conference", "presentation", "team", "collaboration",
        "leadership", "manager", "employee", "workplace", "desk",
        "strategy", "success", "handshake", "boardroom", "startup",
    },
    "fitness": {
        "fitness", "workout", "exercise", "gym", "training", "running",
        "yoga", "sport", "athlete", "weightlifting", "cardio", "stretching",
        "active", "healthy", "muscle", "strength", "endurance", "performance",
        "court", "field", "track",
    },
    "cooking": {
        "cooking", "chef", "kitchen", "food", "recipe", "ingredients",
        "meal", "dish", "baking", "restaurant", "cuisine", "culinary",
        "preparation", "dining", "plate", "utensil", "oven", "stove",
    },
    "technology": {
        "computer", "technology", "software", "coding", "programming",
        "digital", "developer", "app", "data", "network",
        "innovation", "interface", "keyboard", "monitor", "cloud",
    },
    "motivational": {
        "success", "motivation", "achievement", "confidence", "goal",
        "positive", "inspiration", "growth", "mindset", "potential",
        "sunrise", "journey", "opportunity", "determination", "perseverance",
    },
    "educational": {
        "learning", "student", "teacher", "classroom", "education",
        "study", "school", "knowledge", "teaching", "lecture",
        "whiteboard", "book", "curriculum", "university", "campus",
    },
    "history": {
        "ancient", "historical", "history", "medieval", "renaissance",
        "civilization", "empire", "dynasty", "pharaoh", "archaeology",
        "artifact", "excavation", "ruins", "monument", "manuscript",
        "war", "battle", "kingdom", "colonial", "mythology", "relic",
        "castle", "roman",
    },
    "medical": {
        "organ", "artery", "cell", "brain", "kidney", "microscope",
        "virus", "mri", "anatomy", "surgery", "patient", "diagnosis",
    },
    "general": {
        "community", "group", "daily", "work", "home", "city", "nature",
        "children", "family", "friends", "gathering",
    },
    "science": {
        "sky", "atmosphere", "sunlight", "sunset", "sunrise", "cloud",
        "space", "galaxy", "planet", "earth", "universe", "star",
        "light", "scattering", "wavelength", "molecule", "particle",
        "physics", "chemistry", "biology", "laboratory", "experiment",
        "microscope", "telescope", "nebula", "orbit", "atom", "energy",
        "science", "scientific", "horizon", "prism", "spectrum",
    },
}

TOPIC_PASS_KEYWORDS["spiritual"] |= {"cross", "temple", "jerusalem", "desert", "scroll", "disciples"}

TOPIC_LIFESTYLE_WHITELIST: Dict[str, Set[str]] = {
    "spiritual":    {"smiling", "smile", "happy", "nature",
                     "landscape", "scenery", "celebration"},
    "business":     {"office", "business", "corporate", "meeting",
                     "conference", "smiling", "smile", "happy"},
    "fitness":      {"sports", "gym", "workout", "smiling", "smile",
                     "happy", "nature", "landscape"},
    "cooking":      {"restaurant", "food", "cooking", "recipe",
                     "smiling", "smile", "happy", "celebration"},
    "motivational": {"smiling", "smile", "happy", "happiness", "nature",
                     "landscape", "scenery", "celebration"},
    "educational":  {"smiling", "smile", "happy"},
    "technology":   {"office", "business", "corporate", "meeting",
                     "smiling", "smile"},
    "history":      {"nature", "landscape", "scenery"},
    "general":      {"smiling", "smile", "happy", "happiness",
                     "office", "nature", "landscape"},
    "science":      {"nature", "landscape", "scenery"},
}

CATEGORY_HARD_REJECT: Dict[str, Set[str]] = {
    "general": {
        "hospital", "doctor", "nurse", "patient", "clinic", "surgery",
        "operating room", "emergency room", "medical", "physician",
        "pregnancy", "pregnant", "pregnancy test", "maternity", "prenatal",
        "church", "prayer", "worship", "sermon", "gospel", "congregation",
        "cathedral", "mosque", "temple interior", "religious ceremony",
    },
    "science": {
        "pregnancy", "pregnant", "pregnancy test", "maternity", "prenatal",
        "hospital", "doctor", "nurse", "patient", "clinic", "surgery",
        "operating room", "emergency room",
        "wedding", "birthday party", "fashion model", "influencer",
        "church", "prayer", "worship", "sermon",
    },
    "motivational": {
        "hospital", "clinic", "surgery", "church", "sermon", "worship",
    },
    "finance": {
        "hospital", "clinic", "surgery", "church", "sermon", "worship",
    },
    "business": {
        "hospital", "clinic", "surgery", "church", "sermon", "worship",
    },
    "relationship": {
        "hospital", "clinic", "surgery",
        "church", "sermon", "worship",
    },
    "spiritual": {
        "hospital", "clinic", "surgery", "operating room", "emergency room",
    },
    "history": {
        "hospital", "doctor", "nurse", "patient", "clinic", "surgery",
        "operating room", "emergency room", "pregnancy", "pregnant",
        "smartphone", "laptop", "office building", "modern car",
    },
}

# Entity-coverage expansion — extends intent.subject/condition into the
# concrete visual vocabulary a correct asset should contain. Medical entries
# are supplemented at query time from medical_ontology; this map covers
# non-medical/common terms only.
ENTITY_EXPANSION_MAP: Dict[str, List[str]] = {
    "brain": ["brain", "cortex", "neuron", "cerebellum", "synapse"],
    "kidney": ["kidney", "nephron", "renal artery", "glomerulus"],
    "hiv": ["virus", "cd4", "immune cell", "hiv"],
    "sky": ["atmosphere", "sunlight", "scattering", "wavelength", "rayleigh"],
    "heart": ["heart", "myocardium", "ventricle", "atrium", "coronary artery"],
    "lung": ["lung", "alveoli", "bronchus", "trachea"],
    "dna": ["dna", "chromosome", "gene", "nucleotide", "double helix"],
}

# Provider preference order by topic category, highest priority first.
PROVIDER_PRIORITY: Dict[str, List[str]] = {
    "medical": ["openi", "wikimedia", "nih", "pexels", "pixabay", "unsplash"],
    "science": ["wikimedia", "pexels", "pixabay", "unsplash"],
    "history": ["wikimedia", "pexels", "pixabay", "unsplash"],
    "general": ["pexels", "pixabay", "wikimedia", "unsplash"],
}

def category_hit_counts(text: str) -> Dict[str, int]:
    """Word-boundary hit count per category for one piece of text, reusing
    _CATEGORY_KEYWORDS — no separate dictionary."""
    text_lower = (text or "").lower()
    return {cat: word_match_count(text_lower, kws) for cat, kws in _CATEGORY_KEYWORDS.items()}


# ---------------------------------------------------------------------------
# Patch 4b — provider priority from the Scene Director's own `visual_modality`
# instead of the static topic_category table. Closed 12-value enum; kept in
# sync with SceneDirector._SYSTEM_PROMPT and intelligent_orchestrator's
# _VIDEO_CAPABLE_MODALITIES (the same 4 values).
# ---------------------------------------------------------------------------
_DIRECTOR_MODALITIES: Set[str] = {
    "live_footage", "diagram", "medical_illustration", "medical_animation",
    "scientific_animation", "microscopy", "cgi", "infographic", "map",
    "historical_artwork", "symbolic_imagery", "technical_illustration",
}
VIDEO_CAPABLE_MODALITIES: Set[str] = {
    "live_footage", "medical_animation", "scientific_animation", "cgi",
}
STRUCTURAL_MODALITIES: Set[str] = _DIRECTOR_MODALITIES - VIDEO_CAPABLE_MODALITIES

_STRUCTURAL_PROVIDER_ORDER: List[str] = ["wikimedia", "openi", "nih", "pexels", "pixabay", "unsplash"]
_VIDEO_PROVIDER_ORDER: List[str] = ["pexels", "pixabay", "wikimedia", "unsplash"]


def provider_priority_for(topic_category: str, visual_modality: str = "") -> List[str]:
    """Provider order for a scene. Prefers the director's own per-scene
    `visual_modality` over the static topic_category table; falls back to
    PROVIDER_PRIORITY only when no modality is available (e.g. director
    call failed for that scene)."""
    modality = (visual_modality or "").strip().lower()
    if modality in STRUCTURAL_MODALITIES:
        if topic_category == "medical":
            return _STRUCTURAL_PROVIDER_ORDER
        return ["wikimedia", "pexels", "pixabay", "unsplash"]
    if modality in VIDEO_CAPABLE_MODALITIES:
        return _VIDEO_PROVIDER_ORDER
    return PROVIDER_PRIORITY.get(topic_category, PROVIDER_PRIORITY["general"])