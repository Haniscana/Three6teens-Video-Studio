#thumbnail query builder

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple


# ═══════════════════════════════════════════════════════════════════════════
# DOMAIN TAXONOMY
# ═══════════════════════════════════════════════════════════════════════════

# Each domain entry:
#   keywords      — used for detection (corpus scan)
#   human_anchors — default human subjects for this domain
#   objects       — symbolic objects for this domain
#   environments  — scene/setting words
#   emotions      — primary emotions triggered in this domain
#   lighting      — cinematic lighting style keywords

_DOMAIN_PROFILES: Dict[str, Dict] = {
    "health": {
        "keywords": [
            "health", "medical", "doctor", "disease", "body", "diet", "pain",
            "symptom", "sugar", "blood", "cancer", "insulin", "weight", "brain",
            "heart", "gut", "hormone", "diabetes", "inflammation", "pill",
            "hospital", "patient", "therapy", "immune", "virus", "bacteria",
        ],
        "human_anchors": [
            "worried patient man", "exhausted sick woman", "concerned doctor",
            "overweight man closeup", "man holding chest pain",
        ],
        "objects": [
            "blood sugar monitor", "insulin syringe", "prescription pill bottle",
            "medical chart", "stethoscope dark", "hospital bed",
        ],
        "environments": [
            "hospital corridor dramatic", "doctor office dramatic lighting",
            "pharmacy shelves", "medical lab closeup",
        ],
        "emotions": ["fear", "urgency", "pain", "shock"],
        "lighting": "dramatic medical lighting",
    },
    "finance": {
        "keywords": [
            "money", "invest", "stock", "debt", "bank", "rich", "poor",
            "financial", "wealth", "loan", "income", "profit", "loss",
            "crypto", "tax", "budget", "market", "crash", "savings",
            "recession", "inflation", "bankrupt", "trading",
        ],
        "human_anchors": [
            "stressed trader man closeup", "man head in hands financial",
            "shocked investor face", "worried businessman dramatic",
            "desperate man holding empty wallet",
        ],
        "objects": [
            "red stock market crash chart", "burning money closeup",
            "empty wallet dramatic", "falling coins dramatic", "foreclosure sign",
        ],
        "environments": [
            "trading floor chaos", "dark office financial stress",
            "bank vault dramatic", "stock exchange red numbers",
        ],
        "emotions": ["fear", "urgency", "shock", "danger"],
        "lighting": "dark dramatic financial lighting",
    },
    "relationships": {
        "keywords": [
            "relationship", "love", "partner", "marriage", "divorce", "toxic",
            "attachment", "dating", "breakup", "trust", "communication", "family",
            "betrayal", "cheating", "loneliness", "narcissist", "manipulation",
        ],
        "human_anchors": [
            "couple arguing dramatic", "woman crying closeup",
            "man looking away lonely", "betrayed face closeup",
            "couple back to back tension",
        ],
        "objects": [
            "broken wedding ring closeup", "two coffee cups one empty",
            "torn photograph dramatic", "locked door symbolic",
        ],
        "environments": [
            "dark bedroom tension", "empty dinner table dramatic",
            "rainy window loneliness", "silhouette couple argument",
        ],
        "emotions": ["pain", "conflict", "fear", "shock"],
        "lighting": "moody relationship lighting",
    },
    "spirituality": {
        "keywords": [
            "spiritual", "soul", "god", "faith", "prayer", "meditation",
            "awakening", "consciousness", "energy", "universe", "karma",
            "enlightenment", "chakra", "manifest", "angel", "divine",
        ],
        "human_anchors": [
            "woman meditating dramatic light", "person praying silhouette",
            "man awakening dramatic sunrise", "glowing person spiritual",
        ],
        "objects": [
            "glowing light ray dramatic", "ancient book dramatic light",
            "candle flame dark background", "cosmic galaxy closeup",
        ],
        "environments": [
            "ancient temple dramatic light", "dark spiritual ceremony",
            "person in nature sunrise silhouette", "glowing doorway mysterious",
        ],
        "emotions": ["mystery", "hope", "curiosity", "authority"],
        "lighting": "divine dramatic lighting rays",
    },
    "agriculture": {
        "keywords": [
            "farm", "crop", "harvest", "soil", "plant", "food", "agriculture",
            "drought", "pesticide", "organic", "GMO", "farmer", "seed",
            "irrigation", "livestock", "fertilizer",
        ],
        "human_anchors": [
            "worried farmer closeup dramatic", "exhausted farmer field",
            "farmer looking at dying crops",
        ],
        "objects": [
            "withered crops dramatic", "dry cracked soil closeup",
            "pesticide sprayer dramatic", "tractor dusty field",
        ],
        "environments": [
            "drought field dramatic sky", "farm at storm dramatic",
            "dying crops sunset dramatic",
        ],
        "emotions": ["fear", "urgency", "pain", "danger"],
        "lighting": "harsh sunlight farm dramatic",
    },
    "motivation": {
        "keywords": [
            "motivat", "success", "fail", "habit", "discipline", "mindset",
            "winner", "loser", "grind", "hustle", "goal", "achieve",
            "transform", "before after", "struggle", "breakthrough",
        ],
        "human_anchors": [
            "determined man closeup dramatic", "athlete extreme closeup",
            "person screaming victory", "man punching air dramatic",
            "person waking up dark motivation",
        ],
        "objects": [
            "boxing gloves dramatic", "alarm clock 5am dramatic",
            "trophy extreme closeup", "empty gym dramatic lighting",
        ],
        "environments": [
            "gym at dawn dramatic", "dark room single light motivation",
            "sunrise run silhouette", "empty stadium dramatic",
        ],
        "emotions": ["urgency", "authority", "hope", "conflict"],
        "lighting": "high contrast motivation lighting",
    },
    "conspiracy": {
        "keywords": [
            "conspiracy", "hidden", "secret", "cover up", "government", "elites",
            "shadow", "controlled", "surveillance", "deep state", "propaganda",
            "censored", "banned", "suppressed", "truth", "agenda",
        ],
        "human_anchors": [
            "shadowy figure dramatic", "man in darkness dramatic closeup",
            "person looking over shoulder", "hooded figure mysterious",
        ],
        "objects": [
            "redacted document dramatic", "security camera closeup",
            "watching eye symbol dark", "files stamped secret",
        ],
        "environments": [
            "dark government building", "surveillance room dramatic",
            "dark alley mysterious", "empty street surveillance camera",
        ],
        "emotions": ["mystery", "fear", "curiosity", "danger"],
        "lighting": "shadow conspiracy low-key lighting",
    },
    "technology": {
        "keywords": [
            "AI", "artificial intelligence", "robot", "tech", "algorithm",
            "data", "software", "hack", "cyber", "digital", "machine learning",
            "automation", "chatbot", "neural", "future", "singularity",
        ],
        "human_anchors": [
            "shocked programmer closeup", "man vs robot dramatic",
            "worried engineer face", "futuristic person AI interface",
        ],
        "objects": [
            "robot face extreme closeup", "glowing AI brain circuit",
            "computer screen dark hacking", "data center dramatic light",
        ],
        "environments": [
            "dark server room dramatic", "futuristic lab dramatic",
            "hacker dark room screens", "circuit board macro dramatic",
        ],
        "emotions": ["fear", "curiosity", "shock", "urgency"],
        "lighting": "blue tech neon dramatic lighting",
    },
    "history": {
        "keywords": [
            "history", "ancient", "war", "empire", "civilization", "dynasty",
            "battle", "revolution", "king", "queen", "discovery", "lost",
            "mystery", "artifact", "ruin", "forgotten",
        ],
        "human_anchors": [
            "dramatic warrior ancient", "intense historical figure closeup",
            "soldier dramatic battlefield lighting",
        ],
        "objects": [
            "ancient artifact dramatic light", "old map dramatic closeup",
            "rusty sword dramatic", "broken historical monument",
        ],
        "environments": [
            "ancient ruins dramatic sky", "dark war battlefield",
            "destroyed city dramatic", "ancient temple mysterious",
        ],
        "emotions": ["mystery", "authority", "curiosity", "shock"],
        "lighting": "dramatic historical cinematic lighting",
    },
    "crime": {
        "keywords": [
            "crime", "murder", "killer", "suspect", "investigation", "detective",
            "prison", "evidence", "weapon", "arrest", "gang", "heist",
            "caught", "escaped", "fugitive", "dark secret",
        ],
        "human_anchors": [
            "intense detective closeup", "suspect in shadows dramatic",
            "scared witness closeup", "handcuffed man dramatic",
        ],
        "objects": [
            "crime scene tape dramatic", "police lights dark night",
            "evidence bag closeup", "security footage dramatic",
        ],
        "environments": [
            "dark alley crime dramatic", "police interrogation room",
            "crime scene dramatic lighting", "prison corridor dark",
        ],
        "emotions": ["fear", "urgency", "danger", "shock"],
        "lighting": "dark crime noir lighting",
    },
    "fitness": {
        "keywords": [
            "fitness", "workout", "muscle", "fat", "weight loss", "gym",
            "exercise", "cardio", "diet", "transformation", "abs", "bulk",
            "shred", "protein", "training", "athlete",
        ],
        "human_anchors": [
            "exhausted athlete dramatic sweat", "muscular man dramatic closeup",
            "woman lifting weights intense", "before after transformation dramatic",
        ],
        "objects": [
            "dumbbell extreme closeup", "protein powder dramatic",
            "measuring tape dramatic", "gym equipment dark dramatic",
        ],
        "environments": [
            "empty dark gym dramatic", "outdoor training dramatic dawn",
            "crossfit box cinematic", "training ring dramatic light",
        ],
        "emotions": ["urgency", "pain", "hope", "authority"],
        "lighting": "gym sweat dramatic high contrast lighting",
    },
    "general": {
        "keywords": [],
        "human_anchors": [
            "shocked person face closeup", "worried person dramatic",
            "determined person intense closeup",
        ],
        "objects": [
            "dramatic object closeup dark", "warning sign dramatic",
        ],
        "environments": [
            "dramatic sky dramatic", "dark room single light",
        ],
        "emotions": ["curiosity", "shock", "urgency"],
        "lighting": "dramatic cinematic lighting",
    },
    "psychology": {
        "keywords": [
            "psychology", "mental", "emotion", "behavior", "therapy", "trauma", "narciss",
            "gaslight", "manipulat", "mind", "cognitive", "subconscious",
            "narcissist", "manipulation", "gaslighting", "attachment", "ptsd",
            "anxiety", "depression", "cognitive bias", "dark triad",
        ],
        "human_anchors": [
            "worried person dramatic closeup", "intense psychologist portrait",
            "person deep in thought dramatic", "therapist patient dramatic lighting",
            "woman reflecting dark room",
        ],
        "objects": [
            "mirror reflection dark dramatic", "puppet strings manipulation dramatic",
            "shattered mirror psychology", "brain with shadows dramatic",
            "thought bubble abstract dark",
        ],
        "environments": [
            "therapy room dramatic lighting", "dark room person thinking",
            "psychology office cinematic", "mind palace abstract",
        ],
        "emotions": ["fear", "curiosity", "mystery", "shock"],
        "lighting": "dramatic psychological lighting low key",
    },
}


# ═══════════════════════════════════════════════════════════════════════════
# EMOTION DETECTION LEXICON
# ═══════════════════════════════════════════════════════════════════════════

_EMOTION_TRIGGERS: Dict[str, List[str]] = {
    "fear": [
        "danger", "risk", "kill", "deadly", "fatal", "harm", "threat", "attack",
        "warning", "toxic", "disease", "die", "death", "cancer", "silent killer",
        "serious", "emergency", "crisis", "irreversible",
    ],
    "urgency": [
        "now", "immediately", "today", "urgent", "asap", "deadline", "stop",
        "before it's too late", "right now", "this moment", "last chance", "time",
        "hurry", "quick", "fast", "don't wait",
    ],
    "danger": [
        "dangerous", "hazardous", "lethal", "poison", "toxic", "explosive",
        "crash", "collapse", "destroy", "ruin", "devastate", "catastrophe",
        "disaster", "extreme", "severe", "critical",
    ],
    "curiosity": [
        "secret", "hidden", "unknown", "discover", "reveal", "expose", "truth",
        "nobody", "nobody knows", "untold", "mystery", "suppressed", "buried",
        "they don't", "forbidden", "classified",
    ],
    "authority": [
        "doctor", "expert", "scientist", "research", "study", "proven",
        "evidence", "fact", "clinical", "professional", "official", "confirmed",
        "harvard", "university", "government",
    ],
    "shock": [
        "shocking", "unbelievable", "incredible", "stunning", "jaw dropping",
        "never knew", "turns out", "actually", "surprisingly", "exposed",
        "lied", "fraud", "scandal",
    ],
    "transformation": [
        "before after", "change", "transform", "new life", "completely different",
        "lost", "gained", "reverse", "cure", "heal", "fixed", "recovered",
    ],
    "conflict": [
        "fight", "battle", "war", "vs", "versus", "against", "dispute",
        "argument", "clash", "debate", "struggle", "opposition",
    ],
    "mystery": [
        "mystery", "mysterious", "unknown", "strange", "weird", "unexplained",
        "bizarre", "eerie", "shadow", "hidden realm", "forbidden", "lost secret",
    ],
    "pain": [
        "pain", "suffering", "hurt", "ache", "agony", "misery", "trauma",
        "wound", "scar", "broken", "shattered", "defeated", "devastated",
    ],
    "hope": [
        "hope", "solution", "fix", "cure", "recover", "save", "rescue",
        "breakthrough", "miracle", "finally", "works", "relief", "answer",
    ],
}

# Negative query patterns — queries that produce BAD thumbnail results
_ANTI_PATTERNS = {
    "infographic", "chart", "diagram", "illustration", "cartoon",
    "clip art", "icon", "flat design", "vector", "graphic", "template",
    "education", "presentation", "slide", "business meeting",
    "corporate", "office workers smiling", "handshake",
}


# ═══════════════════════════════════════════════════════════════════════════
# VISUAL CONCEPT MAPPER
# Maps abstract concepts → concrete visual scenes
# ═══════════════════════════════════════════════════════════════════════════

_VISUAL_METAPHOR_MAP: Dict[str, List[str]] = {
    # Health abstracts
    "inflammation":     ["red swollen tissue closeup", "internal fire body dramatic"],
    "insulin":          ["insulin syringe dramatic closeup", "blood glucose monitor closeup"],
    "blood sugar":      ["blood drop dramatic closeup", "glucose test finger prick"],
    "diabetes":         ["diabetic man exhausted closeup", "insulin injection dramatic"],
    "cancer":           ["cancer cell microscope dramatic", "bald patient hospital dramatic"],
    "heart disease":    ["man clutching chest dramatic", "heart monitor flatline"],
    "obesity":          ["overweight man walking sad", "unhealthy food vs body dramatic"],
    "gut health":       ["stomach pain man doubled over", "gut bacteria microscope"],

    # Finance abstracts
    "financial collapse": [
        "stressed trader head in hands", "stock market red crash dramatic",
        "man holding empty wallet", "foreclosure sign suburban",
    ],
    "debt":             ["drowning in bills dramatic", "credit card cut dramatic"],
    "recession":        ["empty store dramatic", "job loss man desperate"],
    "inflation":        ["empty grocery shelves dramatic", "price tag shock face"],
    "crypto crash":     ["bitcoin chart falling dramatic", "shocked investor face screen"],

    # Relationship abstracts
    "betrayal":         ["couple facing away dark room", "woman crying alone dramatic"],
    "loneliness":       ["man alone dark room window", "empty chair at table"],
    "toxic relationship": ["silhouette couple tension", "woman held back dramatic"],
    "narcissism":       ["mirror reflection dark dramatic", "controlling hand drama"],

    # Spiritual abstracts
    "awakening":        ["person eyes opening light dramatic", "sunrise silhouette dramatic"],
    "manifestation":    ["person light rays dramatic", "cosmic energy hands"],
    "karma":            ["scales balance dramatic dark", "mirror reflection consequence"],

    # Motivation abstracts
    "success":          ["fist pump victory dramatic", "gold trophy extreme closeup"],
    "failure":          ["man sitting defeated dark room", "crumpled paper floor"],
    "discipline":       ["alarm clock 4am dark dramatic", "empty gym before sunrise"],

    # Tech abstracts
    "AI takeover":      ["robot replacing human dramatic", "humanoid AI face extreme closeup"],
    "surveillance":     ["security camera dark closeup", "eye watching screen dramatic"],
    "hacking":          ["dark hacker hoodie screen glow", "code scrolling dramatic"],

    # Generic
    "hidden truth":     ["locked safe dramatic", "covered eyes dramatic reveal"],
    "warning":          ["red warning light dramatic", "caution tape close up"],
    "danger":           ["dramatic red smoke environment", "silhouette danger dramatic"],
    "secret":           ["sealed envelope dramatic dark", "person whispering dramatic"],


}
# ── PATCH: Extended ontology merge ──────────────────────────────────────
try:
    from .semantic_intelligence_patch import merge_visual_metaphor_map as _merge_vmm
except ImportError:
    try:
        from semantic_intelligence_patch import merge_visual_metaphor_map as _merge_vmm
    except ImportError:
        _merge_vmm = None

if _merge_vmm is not None:
    _VISUAL_METAPHOR_MAP = _merge_vmm(_VISUAL_METAPHOR_MAP)
# ── END PATCH ────────────────────────────────────────────────────────────


# ═══════════════════════════════════════════════════════════════════════════
# NLP HELPERS  (zero external deps)
# ═══════════════════════════════════════════════════════════════════════════

def _clean(text: str) -> str:
    return re.sub(r"[^\w\s]", " ", text.lower())


def _words(text: str) -> List[str]:
    return _clean(text).split()


def _detect_emotions(corpus: str) -> Dict[str, float]:
    """
    Return a weight dict of detected emotions (0.0–1.0) sorted by strength.
    Uses presence + frequency of trigger words.
    """
    corpus_lower = corpus.lower()
    weights: Dict[str, float] = {}
    for emotion, triggers in _EMOTION_TRIGGERS.items():
        hits = sum(1 for t in triggers if re.search(rf"\b{re.escape(t)}\b", corpus_lower))
        if hits > 0:
            weights[emotion] = min(hits / max(len(triggers) * 0.25, 1), 1.0)
    return dict(sorted(weights.items(), key=lambda x: x[1], reverse=True))



def _extract_key_nouns(text: str, exclude: Optional[List[str]] = None) -> List[str]:
    """
    Lightweight NLP: extract meaningful nouns / noun phrases.
    Strips stopwords, numerals, very short tokens.
    Returns top candidates by length (longer = more specific).
    """
    _STOP = {
        "the", "a", "an", "and", "or", "but", "is", "are", "was", "were",
        "of", "in", "on", "at", "for", "to", "by", "with", "that", "this",
        "these", "those", "it", "its", "they", "them", "we", "you", "i",
        "be", "been", "being", "have", "has", "had", "do", "does", "did",
        "will", "would", "could", "should", "may", "might", "can", "not",
        "most", "more", "many", "some", "type", "kind",
    }
    words = _clean(text).split()
    exclude_set = set(w.lower() for w in (exclude or []))
    candidates = [
        w for w in words
        if len(w) > 3
        and w not in _STOP
        and w not in exclude_set
        and not w.isdigit()
    ]
    # Deduplicate while preserving order
    seen: set = set()
    unique = []
    for w in candidates:
        if w not in seen:
            seen.add(w)
            unique.append(w)
    # Prioritise longer words (more specific), cap at 8
    return sorted(unique, key=len, reverse=True)[:8]


def _extract_contrasts(script: str) -> List[Tuple[str, str]]:
    """
    Detect explicit contradiction / contrast patterns in the script.
    Returns list of (false_belief, real_truth) tuples.
    Examples:
        "not sugar" → ("sugar", "hidden cause")
        "actually inflammation" → ("unknown", "inflammation")
    """
    contrasts: List[Tuple[str, str]] = []
    patterns = [
        (r"not\s+(\w+)", r"actually\s+(\w+)"),
        (r"it.s\s+not\s+(\w+).*?it.s\s+(\w+)", None),
        (r"people think\s+([\w\s]+?)but.*?actually\s+([\w\s]+?)[\.\,]", None),
        (r"myth.*?truth", None),
        (r"actually\s+(\w+)", None),
        (r"real cause.*?(\w+)", None),
    ]
    for primary, _ in patterns:
        for m in re.finditer(primary, script, re.IGNORECASE):
            groups = m.groups()
            if len(groups) >= 2:
                contrasts.append((groups[0].strip(), groups[1].strip()))
            elif len(groups) == 1:
                contrasts.append(("myth", groups[0].strip()))
    return contrasts[:3]  # top 3 contrasts


def _find_visual_metaphors(corpus: str) -> List[str]:
    """Match abstract concepts to concrete visual scenes from the metaphor map."""
    found: List[str] = []
    corpus_lower = corpus.lower()
    for concept, visuals in _VISUAL_METAPHOR_MAP.items():
        if concept in corpus_lower:
            found.extend(visuals[:2])  # take top 2 per concept
    return found


# ═══════════════════════════════════════════════════════════════════════════
# QUERY GENERATORS  (one per query type)
# ═══════════════════════════════════════════════════════════════════════════

def _gen_emotional_human_queries(
    domain: str,
    emotions: Dict[str, float],
    nouns: List[str],
) -> List[str]:
    """
    Emotional human queries: person + emotion + cinematic modifier.
    Goal: strong faces, visible emotion, clean composition.
    """
    _DOMAIN_ALIAS = {
        "psychology": "relationships",
        "productivity": "motivation",
        "theology": "spirituality",
        "medical": "health",
        "science": "general",
        "philosophy": "general",
        "phhilosophy": "general",  # typo in profile list
    }
    domain = _DOMAIN_ALIAS.get(domain, domain)
    if domain not in _DOMAIN_PROFILES:
        domain = "general"
    profile = _DOMAIN_PROFILES.get(domain, _DOMAIN_PROFILES["general"])
    queries: List[str] = []

    # Use domain anchors directly (already visually specific)
    queries.extend(profile["human_anchors"][:3])

    # Build dynamic combos: emotion state + noun context + "closeup"
    emotion_adj = {
        "fear":           "terrified",
        "urgency":        "desperate",
        "pain":           "in pain",
        "shock":          "shocked",
        "conflict":       "angry",
        "danger":         "scared",
        "transformation": "transformed",
        "hope":           "relieved",
        "mystery":        "suspicious",
        "authority":      "serious doctor",
        "curiosity":      "surprised",
    }
    for emotion in list(emotions.keys())[:3]:
        adj = emotion_adj.get(emotion, "worried")
        if nouns:
            noun = nouns[0]
            queries.append(f"{adj} person {noun} closeup dramatic")
        queries.append(f"{adj} face extreme closeup dramatic lighting")

    return queries


def _gen_symbolic_object_queries(
    domain: str,
    nouns: List[str],
    emotions: Dict[str, float],
) -> List[str]:
    """
    Symbolic object queries: the THING that represents the concept visually.
    Goal: iconic, minimal, strong contrast.
    """
    profile = _DOMAIN_PROFILES.get(domain, _DOMAIN_PROFILES["general"])
    queries: List[str] = []

    # Domain-specific objects
    queries.extend(profile["objects"][:3])

    # Noun → object
    for noun in nouns[:3]:
        queries.append(f"{noun} extreme closeup dramatic dark background")

    # Emotion-driven symbolic objects
    emotion_objects = {
        "fear":     "warning sign red dramatic",
        "danger":   "danger symbol dramatic red",
        "urgency":  "alarm clock dramatic urgency",
        "shock":    "broken object dramatic closeup",
        "pain":     "sharp object pain symbolic",
        "hope":     "light at end tunnel dramatic",
        "mystery":  "locked box mysterious dark",
    }
    for emotion in list(emotions.keys())[:2]:
        obj = emotion_objects.get(emotion)
        if obj:
            queries.append(obj)

    return queries


def _gen_cinematic_scene_queries(
    domain: str,
    nouns: List[str],
    contrasts: List[Tuple[str, str]],
) -> List[str]:
    """
    Cinematic scene queries: full environments and scenes.
    Goal: strong composition, dramatic mood, NOT editorial.
    """
    profile = _DOMAIN_PROFILES.get(domain, _DOMAIN_PROFILES["general"])
    lighting = profile["lighting"]
    queries: List[str] = []

    # Domain environments
    queries.extend(profile["environments"][:2])

    # Noun-driven scenes
    for noun in nouns[:2]:
        queries.append(f"{noun} {lighting}")

    # Contrast-driven scenes (from script analysis)
    for false_belief, real_truth in contrasts[:2]:
        queries.append(f"{real_truth} dramatic cinematic scene dark")

    return queries


def _gen_closeup_queries(
    nouns: List[str],
    domain: str,
    emotions: Dict[str, float],
) -> List[str]:
    """
    Extreme closeup queries for visceral, high-CTR impact.
    Goal: texture, detail, intimacy — makes viewer feel close.
    """
    queries: List[str] = []
    profile = _DOMAIN_PROFILES.get(domain, _DOMAIN_PROFILES["general"])
    lighting = profile["lighting"]

    for noun in nouns[:3]:
        queries.append(f"{noun} macro extreme closeup isolated black background")

    # Emotion-specific closeup body parts / details
    emotion_closeups = {
        "fear":     "wide eyes fear extreme closeup",
        "pain":     "clenched fist pain extreme closeup",
        "shock":    "open mouth shock extreme closeup",
        "urgency":  "hand reaching desperate closeup",
        "authority": "serious eyes direct camera closeup",
        "conflict": "angry eyes extreme closeup dramatic",
    }
    for emotion in list(emotions.keys())[:2]:
        cq = emotion_closeups.get(emotion)
        if cq:
            queries.append(cq)

    return queries


def _gen_reaction_face_queries(
    emotions: Dict[str, float],
    domain: str,
    topic_noun: str,
) -> List[str]:
    """
    Reaction face queries: the MOMENT of realisation, shock, fear.
    Goal: strong faces that tell a story in 0.2 seconds.
    """
    queries: List[str] = []

    reaction_templates = {
        "shock":    [
            "shocked man face dramatic", "woman shocked expression closeup",
            f"person shocked {topic_noun} face",
        ],
        "fear":     [
            "terrified face extreme closeup dark", "scared woman looking up",
            "man afraid dark dramatic",
        ],
        "pain":     [
            "man grimacing pain closeup", "woman suffering painful expression",
        ],
        "urgency":  [
            "desperate person face dramatic", "man panicking closeup",
        ],
        "hope":     [
            "woman relieved crying happy dramatic", "man breakthrough moment face",
        ],
        "conflict": [
            "furious man face extreme closeup", "woman arguing dramatic",
        ],
        "mystery":  [
            "suspicious man looking dramatic", "woman skeptical face closeup",
        ],
    }
    for emotion in list(emotions.keys())[:4]:
        templates = reaction_templates.get(emotion, [])
        queries.extend(templates[:2])

    return queries


def _gen_environmental_context_queries(
    domain: str,
    nouns: List[str],
) -> List[str]:
    """
    Environmental context queries: settings that signal the world of the video.
    Goal: instant genre recognition through environment cues.
    """
    profile = _DOMAIN_PROFILES.get(domain, _DOMAIN_PROFILES["general"])
    queries: List[str] = []

    queries.extend(profile["environments"][:2])
    for noun in nouns[:2]:
        queries.append(f"{noun} environment dramatic cinematic")

    # Universal cinematic environments that work cross-domain
    queries.append("dramatic dark room single spotlight person")
    queries.append("cinematic outdoor dramatic sky person silhouette")

    return queries


def _gen_dramatic_lighting_queries(
    domain: str,
    nouns: List[str],
    emotions: Dict[str, float],
) -> List[str]:
    """
    Dramatic lighting queries: lighting-first search terms.
    Goal: cinematic thumbnails with strong visual contrast.
    """
    profile = _DOMAIN_PROFILES.get(domain, _DOMAIN_PROFILES["general"])
    lighting = profile["lighting"]
    queries: List[str] = []

    lighting_styles = [
        "single spotlight dark background dramatic",
        "chiaroscuro dramatic portrait",
        "backlit silhouette dramatic",
        "red and black dramatic lighting",
        "neon light dark dramatic portrait",
        "golden hour dramatic portrait person",
    ]

    # Combine domain lighting with nouns
    for noun in nouns[:2]:
        queries.append(f"{noun} {lighting}")

    # Add lighting style variants
    queries.extend(lighting_styles[:3])

    return queries


def _gen_minimal_composition_queries(
    nouns: List[str],
    emotions: Dict[str, float],
) -> List[str]:
    """
    Minimal composition queries: clean, isolated subjects.
    Goal: high visual clarity — works at small thumbnail sizes.
    """
    queries: List[str] = []

    for noun in nouns[:3]:
        queries.append(f"{noun} isolated black background minimal")
        queries.append(f"{noun} white background dramatic single subject")

    # Emotion → minimal object
    emotion_minimal = {
        "fear":     "single red warning light dark",
        "pain":     "bandage wrap minimal dark",
        "urgency":  "timer countdown dramatic minimal",
        "hope":     "single candle dark background",
        "mystery":  "locked door minimal dark",
        "authority": "gavel minimal dark dramatic",
    }
    for emotion in list(emotions.keys())[:2]:
        mq = emotion_minimal.get(emotion)
        if mq:
            queries.append(mq)

    return queries


# ═══════════════════════════════════════════════════════════════════════════
# SEARCH INTENT CLASSIFIER
# ═══════════════════════════════════════════════════════════════════════════

def _classify_search_intent(emotions: Dict[str, float], domain: str) -> str:
    """
    Classify the primary search intent for this thumbnail.
    This helps the fetcher prioritise query ordering.
    """
    top_emotions = list(emotions.keys())[:2]

    if "fear" in top_emotions or "danger" in top_emotions:
        return "warning_threat"
    if "shock" in top_emotions or "curiosity" in top_emotions:
        return "revelation_expose"
    if "urgency" in top_emotions:
        return "urgent_action"
    if "pain" in top_emotions or "conflict" in top_emotions:
        return "struggle_conflict"
    if "transformation" in top_emotions or "hope" in top_emotions:
        return "before_after_transformation"
    if "authority" in top_emotions:
        return "expert_authority"
    if "mystery" in top_emotions:
        return "mystery_unknown"

    return "general_high_ctr"


# ═══════════════════════════════════════════════════════════════════════════
# POST-PROCESSING
# ═══════════════════════════════════════════════════════════════════════════

def _deduplicate_queries(queries: List[str]) -> List[str]:
    """
    Remove exact duplicates and near-duplicates.
    Near-duplicate = same 3+ word sequence in different order.
    """
    seen_exact: set = set()
    seen_signatures: set = set()
    result: List[str] = []

    for q in queries:
        q_lower = q.lower().strip()
        if q_lower in seen_exact:
            continue
        # Signature = sorted 3-char trigrams of words
        words = sorted(q_lower.split())
        sig = " ".join(words)
        if sig in seen_signatures:
            continue
        seen_exact.add(q_lower)
        seen_signatures.add(sig)
        result.append(q)

    return result


def _filter_anti_patterns(queries: List[str]) -> List[str]:
    """Remove queries that match known bad result patterns."""
    return [
        q for q in queries
        if not any(anti in q.lower() for anti in _ANTI_PATTERNS)
    ]


def _boost_face_queries(queries: List[str]) -> List[str]:
    """
    Prioritise queries likely to return face-heavy results.
    Moves face/person queries to the front per §8 of requirements.
    """
    face_keywords = {"man", "woman", "person", "face", "eyes", "portrait", "closeup"}
    face_first = [q for q in queries if any(re.search(rf"\b{re.escape(kw)}\b", q.lower()) for kw in face_keywords)]
    no_face = [q for q in queries if q not in face_first]
    return face_first + no_face

# ── PATCH: Domain-adaptive query weighting (Issue 5) ─────────────────────────

_DOMAIN_QUERY_MODIFIERS = {
    "health":        {"prefix": "medical clinical",     "suffix": "patient symptom scene",  "boost_semantic": True},
    "medical":       {"prefix": "medical clinical",     "suffix": "anatomy diagnosis",       "boost_semantic": True},
    "finance":       {"prefix": "professional finance", "suffix": "authority clarity",       "boost_semantic": False},
    "tech":          {"prefix": "technology modern",    "suffix": "innovation clean",        "boost_semantic": False},
    "ai":            {"prefix": "artificial intelligence futuristic", "suffix": "neural data","boost_semantic": False},
    "theology":      {"prefix": "spiritual symbolic",   "suffix": "serious meaningful",      "boost_semantic": False},
    "history":       {"prefix": "historical documentary","suffix": "archival serious",       "boost_semantic": False},
    "documentary":   {"prefix": "cinematic real",       "suffix": "authentic scene",         "boost_semantic": False},
    "crime":         {"prefix": "dramatic tension",     "suffix": "noir serious",            "boost_semantic": False},
    "education":     {"prefix": "educational clear",    "suffix": "learning visual",         "boost_semantic": False},
    "motivation":    {"prefix": "inspiring uplifting",  "suffix": "success energy",          "boost_semantic": False},
    "entertainment": {"prefix": "",                     "suffix": "vibrant engaging",        "boost_semantic": False},
    "general":       {"prefix": "",                     "suffix": "",                        "boost_semantic": False},
}

def build_domain_aware_query(base_query: str, domain: str,
                              subdomain: str = None) -> str:
    """
    Augment a base image search query with domain-appropriate context terms.
    Keeps queries concise (<= 8 terms total) to avoid dilution.
    """
    mod = _DOMAIN_QUERY_MODIFIERS.get(domain, _DOMAIN_QUERY_MODIFIERS["general"])
    parts = []
    if mod["prefix"]:
        parts.append(mod["prefix"])
    parts.append(base_query)
    if subdomain:
        parts.append(subdomain)
    if mod["suffix"]:
        parts.append(mod["suffix"])

    combined = " ".join(parts)
    # Hard cap: keep to 8 tokens to avoid over-stuffed search queries
    tokens = combined.split()
    if len(tokens) > 8:
        # Keep prefix (1-2 tokens) + base query + suffix (1 token)
        combined = " ".join(tokens[:8])
    return combined

# ── END PATCH ────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════
# MAIN CLASS
# ═══════════════════════════════════════════════════════════════════════════

class ThumbnailQueryBuilder:
    """
    Visual psychology query engine for high-CTR YouTube thumbnail generation.

    Converts topic + script + hooks + caption into cinematically-specific
    search queries for Pixabay, Pexels, and Unsplash.

    Key design principles
    ----------------------
    1.  VISUAL PSYCHOLOGY — queries are visual scene descriptions, not labels.
    2.  CTR-DRIVEN — every query is designed to produce faces, emotion, drama.
    3.  ANTI-STOCK — avoids corporate, infographic, flat, educational results.
    4.  DOMAIN-AWARE — 11 domains with curated visual profiles.
    5.  EMOTION-DRIVEN — 11 psychological states mapped to visual signatures.
    6.  ZERO DEPS — no LLMs, no transformers, no heavy models.

    Usage
    -----
    >>> builder = ThumbnailQueryBuilder()
    >>> result = builder.build_queries(
    ...     topic="Type 2 Diabetes",
    ...     script="Most people think sugar is the problem...",
    ...     hooks=["The Sugar Lie Exposed"],
    ...     caption="YOUR BODY IS WARNING YOU",
    ...     max_queries=12,
    ... )
    >>> # Feed directly into UnifiedStockImageFetcher:
    >>> queries = result["primary_queries"] + result["secondary_queries"]
    """

    def __init__(self):
        # Stateless — all logic is in build_queries()
        pass

    # ── Public API ───────────────────────────────────────────────────────────

    def build_queries(
        self,
        topic: str,
        script: str,
        hooks: List[str],
        caption: str,
        max_queries: int = 12,
        domain_hint: Optional[Dict] = None,
    ) -> Dict:
        """
        Build high-CTR visual search queries from content signals.

        Parameters
        ----------
        topic       : Video topic (e.g. "Type 2 Diabetes")
        script      : Full or partial video script
        hooks       : Pre-generated hook phrases from pipeline
        caption     : Thumbnail caption from ThumbnailCaptionGenerator
        max_queries : Max total queries to return (split ~60/40 primary/secondary)

        Returns
        -------
        {
            "primary_queries":   List[str],   # high-priority face/emotion queries
            "secondary_queries": List[str],   # supporting scene/object queries
            "emotion_keywords":  List[str],   # detected psychological states
            "visual_concepts":   List[str],   # abstract → concrete mappings
            "search_intent":     str,         # dominant CTR intent
            "domain":            str,         # detected content domain
        }

        Integration with UnifiedStockImageFetcher
        ------------------------------------------
        >>> fetcher.fetch_images(
        ...     queries=result["primary_queries"] + result["secondary_queries"],
        ...     max_per_query=8,
        ... )
        """
        # ── 1. Build analysis corpus ─────────────────────────────────────────
        corpus = f"{topic} {script} {' '.join(hooks)} {caption}"

        # ── 2. Domain detection ──────────────────────────────────────────────
        # ── 2. Domain detection ──────────────────────────────────────────────
        # ── 2. Domain detection (short-circuits if domain_hint provided) ─────
        if domain_hint and domain_hint.get("domain"):
            domain = domain_hint["domain"]
            subdomain = domain_hint.get("subdomain")
        else:
            try:
                from .topic_classifier import classify_topic as _classify_topic
            except ImportError:
                from topic_classifier import classify_topic as _classify_topic
            # Phase 1 fix: do NOT feed generic clickbait hook templates ("DON'T IGNORE
            # THIS PAIN", "ACT BEFORE TOO LATE"...) into domain classification. They are
            # hash-picked filler text unrelated to the topic and their stock words
            # ("pain", "warning") can spuriously match another domain's keywords -- this
            # is how a video on black holes was classified "health" and lost its entire
            # query set to blood-pressure/insulin imagery.
            _tc = _classify_topic(topic, script or "", [])
            domain = _tc["domain"]
            subdomain = _tc.get("subdomain")
        # ── END PATCH ────────────────────────────────────────────────────────
        # ── END FIX ──────────────────────────────────────────────────────────
        # ── 3. Emotion extraction ────────────────────────────────────────────
        emotions = _detect_emotions(corpus)
        # Fallback if no emotions detected
        if not emotions:
            emotions = {"curiosity": 0.5, "urgency": 0.3}

        # ── 4. Key noun extraction ───────────────────────────────────────────
        # Extract from topic first (high signal), then supplement from script
        topic_nouns = _extract_key_nouns(topic)
        script_nouns = _extract_key_nouns(script, exclude=topic_nouns)
        hook_nouns   = _extract_key_nouns(" ".join(hooks), exclude=topic_nouns)
        nouns = (topic_nouns + hook_nouns + script_nouns)[:8]
        topic_noun   = topic_nouns[0] if topic_nouns else topic.split()[0].lower()

        # ── 5. Contrast / contradiction extraction ───────────────────────────
        contrasts = _extract_contrasts(script + " " + " ".join(hooks))

        # ── 6. Visual metaphor matching ──────────────────────────────────────
        visual_concepts = _find_visual_metaphors(corpus)

        # ── 7. Generate all query types ──────────────────────────────────────
        # Phase 1.7: decide what KIND of picture this topic needs (people story vs.
        # literal object/mechanism scenes) before writing any query.
        try:
            try:
                from .topic_visual_plan import plan_visuals as _plan_visuals
            except ImportError:
                from topic_visual_plan import plan_visuals as _plan_visuals
            _vp = _plan_visuals(topic, script or "", domain)
        except Exception:
            _vp = {"kind": "people", "core": "", "primary": [], "secondary": []}
        emotional_human   = _gen_emotional_human_queries(domain, emotions, nouns)
        symbolic_object   = _gen_symbolic_object_queries(domain, nouns, emotions)
        cinematic_scene   = _gen_cinematic_scene_queries(domain, nouns, contrasts)
        closeup_queries   = _gen_closeup_queries(nouns, domain, emotions)
        reaction_face     = _gen_reaction_face_queries(emotions, domain, topic_noun)
        environmental     = _gen_environmental_context_queries(domain, nouns)
        dramatic_lighting = _gen_dramatic_lighting_queries(domain, nouns, emotions)
        minimal_compos    = _gen_minimal_composition_queries(nouns, emotions)

        # ── 8. Merge and clean ───────────────────────────────────────────────
        # PRIMARY: face-heavy, emotion-heavy (§8: prioritise faces + reactions)
        primary_pool = (
            emotional_human
            + reaction_face
            + closeup_queries
        )

        # SECONDARY: scene, objects, lighting, environment
        secondary_pool = (
            cinematic_scene
            + symbolic_object
            + dramatic_lighting
            + environmental
            + minimal_compos
            + visual_concepts
        )

        # ── PATCH: Semantic query injection ─────────────────────────────────
        try:
            from .semantic_intelligence_patch import patch_build_queries_additions as _patch_bqa
        except ImportError:
            try:
                from semantic_intelligence_patch import patch_build_queries_additions as _patch_bqa
            except ImportError:
                _patch_bqa = None

        _sem_meta = {}
        if _vp["kind"] == "object":
            # literal scenes of the subject itself; skip people/emotion templates and the
            # semantic layer's people-oriented anchors
            primary_pool = list(_vp["primary"])
            secondary_pool = list(_vp["secondary"])
            visual_concepts = []
            _patch_bqa = None
            _sem_meta = {"semantic_profile": "general", "semantic_weight": 0.45, "face_weight": 0.10}
        if _patch_bqa is not None:
            primary_pool, secondary_pool, _sem_meta = _patch_bqa(
                domain=domain,
                topic=topic,
                nouns=nouns,
                primary_pool=primary_pool,
                secondary_pool=secondary_pool,
                corpus=corpus,
                known_subdomain=subdomain,
            )
        # ── END PATCH ────────────────────────────────────────────────────────

        # Add visual concepts to primary if they contain human subjects
        for vc in visual_concepts:
            if any(re.search(rf"\b{re.escape(kw)}\b", vc.lower()) for kw in
                   ["man", "woman", "person", "face", "patient"]):
                primary_pool.insert(0, vc)

        # ── 9. Filter anti-patterns ──────────────────────────────────────────
        primary_pool   = _filter_anti_patterns(primary_pool)
        secondary_pool = _filter_anti_patterns(secondary_pool)

        # ── 10. Deduplicate ──────────────────────────────────────────────────
        primary_pool   = _deduplicate_queries(primary_pool)
        secondary_pool = _deduplicate_queries(secondary_pool)

        # Ensure no overlap between primary and secondary
        primary_set = set(q.lower() for q in primary_pool)
        secondary_pool = [q for q in secondary_pool if q.lower() not in primary_set]

        # ── 11. Boost face-first ordering ────────────────────────────────────
        if _vp["kind"] != "object":
            primary_pool = _boost_face_queries(primary_pool)

        # ── 12. Trim to max_queries (60% primary, 40% secondary) ─────────────
        n_primary   = max(1, int(max_queries * 0.60))
        n_secondary = max(1, max_queries - n_primary)
        primary_queries   = primary_pool[:n_primary]
        secondary_queries = secondary_pool[:n_secondary]

        # ── 13. Classify search intent ───────────────────────────────────────
        search_intent = _classify_search_intent(emotions, domain)

        return {
            "primary_queries":   primary_queries,
            "secondary_queries": secondary_queries,
            "emotion_keywords":  list(emotions.keys()),
            "visual_concepts":   visual_concepts[:6],
            "search_intent":     search_intent,
            "domain":            domain,
            # ── PATCH: semantic metadata ─────────────────────────────────────────
            "subdomain":         _sem_meta.get("subdomain"),
            "semantic_profile":  _sem_meta.get("semantic_profile", domain),
            "semantic_weight":   _sem_meta.get("semantic_weight", 0.35),
            "face_weight":       _sem_meta.get("face_weight", 0.30),
            "subject_kind":      _vp["kind"],
            "allow_faces":       _vp["kind"] != "object",
            # ── END PATCH ────────────────────────────────────────────────────────
        }


# ═══════════════════════════════════════════════════════════════════════════
# EXAMPLE OUTPUTS  (§12 of requirements)
# ═══════════════════════════════════════════════════════════════════════════

_EXAMPLES = {
    "health": {
        "topic":   "Type 2 Diabetes",
        "script":  (
            "Most people think type 2 diabetes is caused by eating too much sugar. "
            "That's actually a dangerous misconception. The real cause is chronic "
            "inflammation and insulin resistance, triggered by processed seed oils. "
            "By the time symptoms appear, serious damage has already started. "
            "Doctors rarely warn patients about this hidden risk early enough."
        ),
        "hooks":   ["The Sugar Lie Exposed", "Your Doctor Won't Say This"],
        "caption": "YOUR BODY IS WARNING YOU",
    },
    "finance": {
        "topic":   "Stock Market Crash",
        "script":  (
            "The market feels stable right now but the warning signs are there. "
            "Most investors are completely unprepared. The next financial collapse "
            "could wipe out everything you've saved. Expert analysts say this is "
            "unlike anything we've seen. Your retirement funds are at serious risk. "
            "Stop ignoring the signs before it's too late."
        ),
        "hooks":   ["The Crash Nobody Saw Coming", "Your Money Is at Risk Right Now"],
        "caption": "YOUR MONEY IS FAILING NOW",
    },
    "spirituality": {
        "topic":   "Spiritual Awakening Signs",
        "script":  (
            "Most people experience a spiritual awakening without even knowing it. "
            "There are hidden signs your soul is trying to tell you something. "
            "The universe sends warnings that most people ignore. "
            "Once you know these signs, you can never unsee them."
        ),
        "hooks":   ["The Soul Signal Nobody Talks About", "Signs You're Awakening"],
        "caption": "YOUR SOUL IS WARNING YOU",
    },
    "relationships": {
        "topic":   "Toxic Relationship Signs",
        "script":  (
            "Most people in toxic relationships don't realise it until it's too late. "
            "There are hidden manipulation patterns that destroy your confidence slowly. "
            "By the time you see the signs the damage has already been done. "
            "You need to recognise these patterns before they ruin you."
        ),
        "hooks":   ["They're Destroying You Silently", "The Toxic Pattern Exposed"],
        "caption": "THEY'RE HURTING YOU NOW",
    },
}


# ═══════════════════════════════════════════════════════════════════════════
# SMOKE TEST / DEMO  (python thumbnail_query_builder.py)
# ═══════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import json

    builder = ThumbnailQueryBuilder()

    for domain_name, ex in _EXAMPLES.items():
        print(f"\n{'='*70}")
        print(f"  DOMAIN: {domain_name.upper()}")
        print(f"  Topic:  {ex['topic']}")
        print(f"  Hook:   {ex['hooks'][0]}")
        print("="*70)

        result = builder.build_queries(
            topic=ex["topic"],
            script=ex["script"],
            hooks=ex["hooks"],
            caption=ex["caption"],
            max_queries=12,
        )

        print(f"\n  Domain detected    : {result['domain']}")
        print(f"  Search intent      : {result['search_intent']}")
        print(f"  Emotions detected  : {', '.join(result['emotion_keywords'])}")

        print("\n  ── PRIMARY QUERIES (face/emotion priority) ────────────────")
        for i, q in enumerate(result["primary_queries"], 1):
            print(f"    {i:02d}. {q}")

        print("\n  ── SECONDARY QUERIES (scene/object/lighting) ──────────────")
        for i, q in enumerate(result["secondary_queries"], 1):
            print(f"    {i:02d}. {q}")

        print("\n  ── VISUAL CONCEPTS (abstract → concrete) ──────────────────")
        for vc in result["visual_concepts"]:
            print(f"    • {vc}")

    print(f"\n{'='*70}")
    print("  INTEGRATION EXAMPLE")
    print(f"{'='*70}")
    print("""
  from thumbnail_query_builder import ThumbnailQueryBuilder
  from stock_image_fetcher import UnifiedStockImageFetcher
  from image_pipeline import ImagePipeline

  builder = ThumbnailQueryBuilder()
  result  = builder.build_queries(topic, script, hooks, caption, max_queries=12)

  # Plug directly into UnifiedStockImageFetcher
  fetcher = UnifiedStockImageFetcher()
  images  = fetcher.fetch_images(
      queries=result["primary_queries"] + result["secondary_queries"],
      max_per_query=8,
  )

  # Then into ImagePipeline
  pipeline = ImagePipeline()
  best = pipeline.select(images, topic=topic, script=script, hooks=hooks)
    """)