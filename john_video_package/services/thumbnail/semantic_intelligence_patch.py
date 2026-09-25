"""
semantic_intelligence_patch.py
================================
ADAPTIVE DOMAIN-AWARE SEMANTIC INTELLIGENCE PATCH
Apply on top of existing pipeline. Do NOT replace any files.

Usage
-----
Import and call apply_patch() once at startup, or manually wire each
helper into the relevant file as shown in the INTEGRATION NOTES below.

Targets
-------
  thumbnail_query_builder.py   — domain profiles, query generation, scoring
  thumbnail_scorer.py          — semantic scoring layer
  image_pipeline.py            — semantic-weighted selection
  thumbnail_caption_generator.py — domain-aware caption templates
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple


# ═══════════════════════════════════════════════════════════════════════════════
# PATCH 1 — EXTENDED DOMAIN SEMANTIC PROFILES
# Inject into thumbnail_query_builder.py alongside _DOMAIN_PROFILES.
# ═══════════════════════════════════════════════════════════════════════════════

_DOMAIN_SEMANTIC_PROFILES: Dict[str, Dict] = {
    # ── HEALTH / MEDICAL ──────────────────────────────────────────────────────
    "health": {
        "semantic_keywords": [
            "diabetes", "stroke", "hypertension", "cancer", "obesity",
            "insulin", "glucose", "cholesterol", "inflammation", "artery",
            "symptom", "diagnosis", "prevention", "treatment", "chronic",
            "fatigue", "neuropathy", "autoimmune", "metabolic", "thyroid",
        ],
        "subdomain_map": {
            "diabetes": ["glucose meter", "insulin syringe", "diabetic foot", "blood sugar test",
                         "fatigue blurred vision"],
            "stroke": ["brain blood vessel blockage", "stroke face drooping closeup", "neurological emergency brain",
                       "brain damage anatomy", "paralyzed face dramatic"],
            "hypertension": ["blood pressure cuff closeup dramatic", "hypertension stress face",
                             "artery pressure concept", "stressed heart dramatic"],
            "cancer": ["biopsy dramatic", "chemotherapy patient", "oncology scan", "tumor metaphor"],
            "heart": ["heart attack man clutching chest", "ECG flatline dramatic", "clogged artery cross section",
                      "cardiac arrest emergency"],
            "kidney": ["kidney anatomy diagram", "renal failure concept", "dialysis machine dramatic",
                       "damaged kidney closeup", "kidney filtering blood"],
            "kidney disease": ["kidney anatomy diagram", "dialysis treatment dramatic", "renal failure concept",
                               "kidney damage closeup"],
            "brain": ["brain anatomy dramatic", "neuron synapse closeup", "brain scan MRI dramatic",
                      "cognitive function concept"],
            "liver": ["liver anatomy diagram", "fatty liver concept", "liver damage dramatic closeup"],
            "thyroid": ["thyroid gland anatomy", "hormone imbalance concept", "thyroid nodule dramatic"],
            "inflammation": ["inflamed tissue macro closeup", "chronic inflammation concept",
                             "immune response dramatic"],
            "obesity": ["overweight person dramatic portrait", "belly fat closeup dramatic",
                        "metabolic syndrome concept"],
        },
        "visual_anchors": [
            "glucose meter closeup dramatic",
            "insulin injection dramatic light",
            "fatigue sick person closeup",
            "blurred vision eye closeup dramatic",
            "diabetic foot wound closeup",
            "blood pressure cuff dramatic",
        ],
        "forbidden_generic": [
            "happy doctor smiling", "generic hospital hallway", "stock smile nurse",
            "handshake medical", "generic wellness", "stock doctor pointing",
        ],
        "emotional_weights": {"fear": 1.3, "urgency": 1.2, "authority": 1.1, "shock": 1.0, "hope": 0.9},
        "text_templates": [
            "Early {symptom} Sign",
            "{symptom}?",
            "Numb {bodypart} Warning",
            "Blurred Vision? Read This",
            "Your {organ} Is Failing",
            "Silent Killer: {condition}",
            "Before Your Next Checkup",
        ],
        "semantic_weight": 0.45,  # how much semantic score competes with CTR score
        "face_weight": 0.30,
        "relevance_boost": 1.4,
    },

    # ── RELIGION ─────────────────────────────────────────────────────────────
    "religion": {
        "semantic_keywords": [
            "quran", "bible", "prayer", "verse", "god", "allah", "jesus",
            "prophet", "faith", "scripture", "mosque", "church", "temple",
            "hadith", "torah", "gospel", "psalm", "sura", "worship", "miracle",
            "angel", "sin", "paradise", "hell", "judgment", "salvation",
        ],
        "subdomain_map": {
            "islam":       ["mosque prayer hall dramatic", "quran open dramatic light", "islamic calligraphy gold", "muslim prayer rows dramatic"],
            "christianity":["church stained glass dramatic", "bible open light rays", "cross dramatic light", "prayer hands closeup"],
            "buddhism":    ["buddha statue dramatic", "monk meditation dramatic", "lotus flower light", "temple incense"],
            "hinduism":    ["temple architecture dramatic", "deity statue dramatic light", "sacred fire ceremony", "mantra text"],
            "judaism":     ["torah scroll dramatic", "menorah candlelight", "star of david dramatic", "synagogue interior"],
        },
        "visual_anchors": [
            "quran open dramatic lighting",
            "mosque interior golden light",
            "prayer hands silhouette",
            "islamic calligraphy close",
            "church rays of light dramatic",
            "scripture text closeup dramatic",
        ],
        "forbidden_generic": [
            "random emotional face", "generic stock drama", "worried person hospital",
            "shocked expression unrelated", "generic dark dramatic person",
        ],
        "emotional_weights": {"mystery": 1.3, "hope": 1.2, "authority": 1.1, "curiosity": 1.0, "fear": 0.6},
        "text_templates": [
            "What The Quran Says",
            "Powerful {scripture} Verse",
            "Biblical Warning",
            "{prophet} Said This",
            "God's Answer To {topic}",
            "This Verse Changed Everything",
            "What The Bible Actually Says",
        ],
        "semantic_weight": 0.55,
        "face_weight": 0.20,
        "relevance_boost": 1.5,
    },

    # ── TECHNOLOGY ────────────────────────────────────────────────────────────
    "technology": {
        "semantic_keywords": [
            "artificial intelligence", "machine learning", "neural network",
            "automation", "robot", "algorithm", "cybersecurity", "hack",
            "data", "programming", "software", "GPU", "LLM", "chatbot",
            "singularity", "quantum", "blockchain", "cloud computing",
        ],
        "subdomain_map": {
            "AI":            ["neural network visualization", "robot face extreme closeup", "AI brain glowing", "humanoid robot dramatic"],
            "cybersecurity": ["hacker dark screen glow", "code red error screen", "firewall breach dramatic", "skull code screen"],
            "automation":    ["robot arm factory dramatic", "automated assembly line", "human vs robot dramatic"],
            "programming":   ["code screen dark dramatic", "programmer night dark screen", "error terminal red"],
            "quantum":       ["quantum chip closeup", "particle visualization dramatic", "quantum computer glowing"],
        },
        "visual_anchors": [
            "robot replacing human dramatic",
            "glowing AI brain circuit closeup",
            "dark hacker room screen glow",
            "neural network visualization dramatic",
            "human hand robot hand dramatic",
            "code screen error red dramatic",
        ],
        "forbidden_generic": [
            "business meeting laptop", "smiling office worker", "generic computer user",
            "stock photo team meeting", "handshake boardroom",
        ],
        "emotional_weights": {"curiosity": 1.3, "fear": 1.2, "shock": 1.1, "urgency": 1.0, "authority": 0.9},
        "text_templates": [
            "AI Is Replacing {job}",
            "The Future of {field}",
            "This Algorithm Changed Everything",
            "Before AI Takes Your Job",
            "{tech} Just Changed Everything",
            "No One Warned You About {tech}",
        ],
        "semantic_weight": 0.50,
        "face_weight": 0.25,
        "relevance_boost": 1.3,
    },

    # ── FINANCE ───────────────────────────────────────────────────────────────
    "finance": {
        "semantic_keywords": [
            "investing", "stock market", "recession", "inflation", "crypto",
            "bitcoin", "debt", "savings", "retirement", "portfolio",
            "dividend", "crash", "bull market", "bear market", "hedge fund",
            "compound interest", "side hustle", "passive income", "bankruptcy",
        ],
        "subdomain_map": {
            "investing":    ["stock chart red candles dramatic", "investor screen dark dramatic", "bull bear market symbol"],
            "crypto":       ["bitcoin gold coin dramatic", "crypto chart crashing", "digital wallet dramatic"],
            "recession":    ["empty store shelves dramatic", "unemployment line dramatic", "crashed market red screen"],
            "side_hustle":  ["person laptop night grinding", "money stacking dramatic", "laptop coffee hustle"],
            "debt":         ["drowning in debt metaphor", "debt letter red dramatic", "empty wallet closeup dramatic"],
        },
        "visual_anchors": [
            "red stock chart candlestick dramatic",
            "investor stressed screen dark",
            "burning money closeup dramatic",
            "bitcoin coin dramatic light",
            "empty wallet dramatic closeup",
            "foreclosure sign dramatic",
        ],
        "forbidden_generic": [
            "generic smiling businessman", "handshake office", "corporate team photo",
            "stock photo money fan", "generic piggy bank",
        ],
        "emotional_weights": {"fear": 1.3, "urgency": 1.3, "danger": 1.2, "shock": 1.0, "hope": 0.8},
        "text_templates": [
            "Market Crash Warning",
            "Before You Invest In {asset}",
            "Biggest Money Mistake",
            "Your Savings Are At Risk",
            "The {asset} Crash Nobody Saw",
            "Stop Losing Money Now",
        ],
        "semantic_weight": 0.45,
        "face_weight": 0.30,
        "relevance_boost": 1.3,
    },

    # ── HISTORY ───────────────────────────────────────────────────────────────
    "history": {
        "semantic_keywords": [
            "ancient rome", "world war", "empire", "civilization", "dynasty",
            "revolution", "dictator", "conquest", "plague", "medieval",
            "renaissance", "colonial", "genocide", "artifact", "pharaoh",
            "viking", "crusade", "ottoman", "mongol", "cold war",
        ],
        "subdomain_map": {
            "ancient_rome":    ["roman colosseum dramatic sky", "roman soldiers battle dramatic", "empire ruins dramatic"],
            "world_war":       ["battlefield dramatic smoke", "war memorial dramatic", "vintage soldier closeup"],
            "ancient_egypt":   ["pyramid dramatic sky", "pharaoh statue closeup", "hieroglyphics dramatic light"],
            "medieval":        ["castle dramatic clouds", "knight armor closeup", "medieval battle dramatic"],
            "revolution":      ["crowd revolution dramatic", "revolution fire dramatic", "protest historical dramatic"],
        },
        "visual_anchors": [
            "ancient ruins dramatic sky",
            "historical warrior closeup dramatic",
            "empire collapse dramatic scene",
            "old map weathered closeup",
            "ancient artifact dramatic light",
            "battlefield smoke dramatic",
        ],
        "forbidden_generic": [
            "generic office people", "stock photo businessmen", "modern city random",
            "smiling person unrelated", "generic dramatic face no context",
        ],
        "emotional_weights": {"mystery": 1.3, "curiosity": 1.2, "shock": 1.1, "authority": 1.0, "fear": 0.9},
        "text_templates": [
            "The Fall of {empire}",
            "Why {civilization} Collapsed",
            "What History Hid From You",
            "The {event} Nobody Talks About",
            "Lost Secret of {civilization}",
            "Before {empire} Was Destroyed",
        ],
        "semantic_weight": 0.55,
        "face_weight": 0.20,
        "relevance_boost": 1.4,
    },

    # ── PSYCHOLOGY ────────────────────────────────────────────────────────────
    "psychology": {
        "semantic_keywords": [
            "narcissist", "manipulation", "gaslighting", "trauma", "anxiety",
            "depression", "attachment", "cognitive bias", "dark triad",
            "emotional abuse", "psychopath", "sociopath", "therapy", "subconscious",
            "dopamine", "serotonin", "cortisol", "fight or flight", "PTSD",
        ],
        "subdomain_map": {
            "narcissism":    ["mirror reflection dark dramatic", "controlling shadow dramatic", "manipulation puppet strings"],
            "anxiety":       ["anxious person closeup dramatic", "racing mind abstract", "panic attack person dramatic"],
            "trauma":        ["person in corner shadows dramatic", "broken mirror reflection", "trauma metaphor shattered"],
            "manipulation":  ["puppet strings hand dramatic", "shadowy figure whispering", "gaslighting candle dramatic"],
            "depression":    ["person alone dark room", "empty chair dramatic", "silhouette window rain"],
        },
        "visual_anchors": [
            "anxious person closeup dark dramatic",
            "mirror reflection narcissism dark",
            "manipulation shadow puppet dramatic",
            "trauma person shadows closeup",
            "mind storm abstract dramatic",
            "emotional pain person window rain",
        ],
        "forbidden_generic": [
            "generic stock smile therapy", "happy couple stock", "group therapy stock smiling",
        ],
        "emotional_weights": {"fear": 1.2, "shock": 1.2, "curiosity": 1.1, "pain": 1.3, "mystery": 1.0},
        "text_templates": [
            "Signs Of A Narcissist",
            "They're Manipulating You",
            "Your {emotion} Is Not Normal",
            "Dark Psychology Warning",
            "Why You Feel {emotion}",
            "Stop This Thought Pattern Now",
        ],
        "semantic_weight": 0.45,
        "face_weight": 0.40,
        "relevance_boost": 1.3,
    },

    # ── MOTIVATION ────────────────────────────────────────────────────────────
    "motivation": {
        "semantic_keywords": [
            "discipline", "mindset", "success", "failure", "grind", "hustle",
            "habit", "morning routine", "focus", "productivity", "winner",
            "loser", "sacrifice", "ambition", "resilience", "willpower",
        ],
        "subdomain_map": {
            "discipline":   ["alarm clock 4am dark dramatic", "empty gym before sunrise", "athlete extreme training"],
            "success":      ["fist pump victory dramatic", "trophy closeup dramatic", "sunrise silhouette winner"],
            "failure":      ["man head in hands dark room", "defeated athlete dramatic", "crumpled failure paper"],
            "habits":       ["daily routine dramatic montage", "calendar streak dramatic", "habit loop brain"],
        },
        "visual_anchors": [
            "determined athlete extreme closeup dramatic",
            "victory fist pump dramatic light",
            "man training dark gym dramatic",
            "alarm clock 4am dramatic",
            "sweat closeup athlete extreme effort",
            "sunrise silhouette runner dramatic",
        ],
        "forbidden_generic": [
            "corporate motivation poster", "stock smiling team", "generic handshake success",
        ],
        "emotional_weights": {"urgency": 1.3, "hope": 1.2, "authority": 1.1, "conflict": 1.0, "pain": 0.9},
        "text_templates": [
            "Stop Being Lazy",
            "Do This Every Morning",
            "Why Winners Do This",
            "Your Mindset Is The Problem",
            "No Excuses. Start Now",
            "The Habit That Changes Everything",
        ],
        "semantic_weight": 0.30,
        "face_weight": 0.50,  # faces matter MORE in motivation
        "relevance_boost": 1.1,
    },

    # ── CONSPIRACY ────────────────────────────────────────────────────────────
    "conspiracy": {
        "semantic_keywords": [
            "cover up", "deep state", "illuminati", "new world order", "agenda",
            "false flag", "elite control", "surveillance state", "censored",
            "shadow government", "psychological operation", "banned truth",
            "suppressed science", "media manipulation", "controlled narrative",
        ],
        "subdomain_map": {
            "surveillance": ["security camera dark dramatic", "eye watching dramatic", "surveillance state metaphor"],
            "cover_up":     ["redacted document dramatic", "sealed vault dramatic", "men in black silhouette"],
            "media":        ["media manipulation strings", "TV propaganda dramatic", "news anchor puppet dramatic"],
            "elite":        ["shadowy meeting dramatic", "pyramid eye symbol dark", "secret society dramatic"],
        },
        "visual_anchors": [
            "shadowy figure dramatic dark",
            "eye surveillance extreme closeup",
            "redacted document secret dramatic",
            "hooded figure mysterious dark",
            "pyramid symbol eye dark dramatic",
            "sealed file stamped secret dramatic",
        ],
        "forbidden_generic": [
            "happy people unrelated", "stock office scene", "generic person smiling",
        ],
        "emotional_weights": {"mystery": 1.4, "fear": 1.2, "curiosity": 1.3, "danger": 1.0, "shock": 1.1},
        "text_templates": [
            "They Don't Want You To Know",
            "The {topic} They're Hiding",
            "Banned: What They Found",
            "The Real Agenda Behind {topic}",
            "This Was Suppressed For Years",
            "What The Government Won't Say",
        ],
        "semantic_weight": 0.50,
        "face_weight": 0.25,
        "relevance_boost": 1.4,
    },

    # ── SCIENCE ───────────────────────────────────────────────────────────────
    "science": {
        "semantic_keywords": [
            "discovery", "experiment", "universe", "quantum", "evolution",
            "climate", "space", "black hole", "DNA", "genome", "particle",
            "photon", "gravity", "dark matter", "Mars", "exoplanet", "fusion",
        ],
        "subdomain_map": {
            "space":      ["black hole dramatic visualization", "galaxy extreme closeup", "astronaut dramatic space"],
            "physics":    ["particle collision dramatic", "quantum visualization dramatic", "atom extreme closeup"],
            "biology":    ["DNA strand dramatic light", "cell mitosis dramatic", "microscope view dramatic"],
            "climate":    ["melting glacier dramatic", "wildfire dramatic sky", "flooded city dramatic"],
        },
        "visual_anchors": [
            "galaxy dramatic space closeup",
            "DNA helix dramatic light",
            "black hole visualization dramatic",
            "scientist lab dramatic closeup",
            "particle beam dramatic",
            "earth climate dramatic satellite",
        ],
        "forbidden_generic": [
            "generic whiteboard", "stock photo lab coat smiling", "happy science team",
        ],
        "emotional_weights": {"curiosity": 1.4, "shock": 1.2, "mystery": 1.2, "authority": 1.0, "hope": 0.9},
        "text_templates": [
            "Scientists Just Discovered {topic}",
            "What {field} Revealed",
            "The {topic} Nobody Talks About",
            "This Changes Everything We Know",
            "New Discovery: {topic}",
            "Science Finally Admits {topic}",
        ],
        "semantic_weight": 0.55,
        "face_weight": 0.20,
        "relevance_boost": 1.4,
    },

    # ── POLITICS ──────────────────────────────────────────────────────────────
    "politics": {
        "semantic_keywords": [
            "election", "government", "democrat", "republican", "president",
            "congress", "senate", "policy", "corruption", "lobbying",
            "impeachment", "propaganda", "oligarchy", "sanctions", "geopolitics",
            "NATO", "UN", "legislation", "veto", "scandal",
        ],
        "subdomain_map": {
            "election":    ["ballot dramatic closeup", "voting booth dramatic", "election night screen dramatic"],
            "corruption":  ["money bribe dramatic", "politician shadowy dramatic", "corruption envelope closeup"],
            "geopolitics": ["world map dramatic light", "military dramatic", "UN flag dramatic"],
            "scandal":     ["press conference chaos dramatic", "politician caught dramatic", "scandal headline dramatic"],
        },
        "visual_anchors": [
            "politician dramatic podium lighting",
            "corruption money envelope dramatic",
            "election map dramatic night",
            "government building dramatic sky",
            "protest crowd dramatic",
            "political scandal headline dramatic",
        ],
        "forbidden_generic": [
            "generic office handshake", "stock smile politician", "happy crowd unrelated",
        ],
        "emotional_weights": {"shock": 1.3, "fear": 1.1, "curiosity": 1.2, "danger": 1.0, "urgency": 1.1},
        "text_templates": [
            "What They're Not Telling You",
            "The {topic} Scandal Exposed",
            "Why {politician} Did This",
            "Before The Next Election",
            "Corruption: The Full Story",
            "The Vote They Don't Want",
        ],
        "semantic_weight": 0.50,
        "face_weight": 0.35,
        "relevance_boost": 1.3,
    },

    # ── PRODUCTIVITY / SELF-HELP ───────────────────────────────────────────────
    "productivity": {
        "semantic_keywords": [
            "time management", "focus", "procrastination", "deep work", "flow state",
            "pomodoro", "to do list", "prioritize", "distraction", "dopamine detox",
            "morning routine", "second brain", "journaling", "note taking", "system",
        ],
        "subdomain_map": {
            "focus":         ["focused person extreme closeup dramatic", "single candle dark focus", "monk focus dramatic"],
            "procrastination": ["person paralyzed overwhelmed dramatic", "clock melting dramatic", "blank screen anxiety"],
            "morning_routine": ["person waking dark dramatic", "alarm 5am dark dramatic", "morning discipline dramatic"],
        },
        "visual_anchors": [
            "focused person single desk light dramatic",
            "to do list closeup dramatic",
            "procrastination overwhelmed person dramatic",
            "morning routine 5am dark dramatic",
            "notebook pen dramatic closeup",
        ],
        "forbidden_generic": [
            "stock photo team brainstorm", "generic whiteboard office", "happy laptop user",
        ],
        "emotional_weights": {"urgency": 1.2, "hope": 1.1, "curiosity": 1.0, "authority": 1.0, "fear": 0.8},
        "text_templates": [
            "Stop Wasting Your Time",
            "The Focus Method That Works",
            "Why You Can't Stop Procrastinating",
            "Your {system} Is Broken",
            "Do This Instead Of {bad_habit}",
        ],
        "semantic_weight": 0.40,
        "face_weight": 0.40,
        "relevance_boost": 1.2,
    },

    # ── PHILOSOPHY ────────────────────────────────────────────────────────────
    "philosophy": {
        "semantic_keywords": [
            "stoicism", "existentialism", "meaning", "consciousness", "free will",
            "nietzsche", "plato", "aristotle", "socrates", "virtue", "ethics",
            "nihilism", "absurdism", "suffering", "death", "purpose", "truth",
        ],
        "subdomain_map": {
            "stoicism":    ["marcus aurelius statue dramatic", "stoic face dramatic light", "ancient scroll dramatic"],
            "existentialism": ["person alone void dramatic", "existential abyss dramatic", "silhouette meaning dramatic"],
            "consciousness": ["mind eye dramatic light", "brain consciousness abstract dramatic", "awakening eye closeup"],
        },
        "visual_anchors": [
            "philosopher statue dramatic light",
            "person contemplating void dramatic",
            "ancient wisdom scroll dramatic",
            "mind eye abstract dramatic",
            "silhouette abyss dramatic",
        ],
        "forbidden_generic": [
            "stock photo thinking man generic", "corporate brainstorm photo",
        ],
        "emotional_weights": {"mystery": 1.3, "curiosity": 1.4, "authority": 1.0, "pain": 0.9, "hope": 0.8},
        "text_templates": [
            "The Truth About {concept}",
            "Why {philosopher} Was Right",
            "What Stoics Know That You Don't",
            "The Real Meaning Of {topic}",
            "Philosophy's Answer To {topic}",
        ],
        "semantic_weight": 0.55,
        "face_weight": 0.25,
        "relevance_boost": 1.3,
    },

    # ── SPIRITUALITY (augmented from existing _DOMAIN_PROFILES) ──────────────
    "spirituality": {
        "semantic_keywords": [
            "soul", "spirit", "chakra", "manifest", "law of attraction",
            "astral projection", "third eye", "kundalini", "meditation", "karma",
            "enlightenment", "angel number", "synchronicity", "past life",
            "universe message", "higher self", "vibration", "frequency",
        ],
        "subdomain_map": {
            "manifestation": ["vision board dramatic", "law of attraction light", "manifest hands light rays"],
            "meditation":    ["monk meditation dramatic light", "peaceful meditation sunset dramatic", "lotus meditation dramatic"],
            "third_eye":     ["third eye glow dramatic", "pineal gland dramatic", "awakened eye closeup dramatic"],
            "angel_numbers": ["number sequence glowing dramatic", "divine number light dramatic"],
        },
        "visual_anchors": [
            "divine light rays person dramatic",
            "meditation lotus dramatic sunset",
            "third eye awakening dramatic glow",
            "cosmic universe dramatic closeup",
            "angel light dramatic silhouette",
        ],
        "forbidden_generic": [
            "stock yoga class smiling", "generic wellness photo", "happy people meditation stock",
        ],
        "emotional_weights": {"mystery": 1.4, "hope": 1.3, "curiosity": 1.2, "authority": 0.9, "fear": 0.5},
        "text_templates": [
            "Your Soul Is Warning You",
            "The Universe Sent You This",
            "Angel Number {number} Meaning",
            "What Your {sign} Means",
            "God Is Showing You This",
            "The Spiritual Sign You Missed",
        ],
        "semantic_weight": 0.50,
        "face_weight": 0.25,
        "relevance_boost": 1.3,
    },
}

# Domain alias map — map query_builder domain names → semantic profile keys
# Neutral profile for topics that match no specific domain: no invented anchors, no
# forbidden lists, neutral weights. Query text comes from the topic itself.
_DOMAIN_SEMANTIC_PROFILES.setdefault("general", {
    "semantic_keywords": [],
    "subdomain_map": {},
    "visual_anchors": [],
    "forbidden_generic": [],
    "emotional_weights": {},
    "text_templates": [],
    "semantic_weight": 0.40,
    "face_weight": 0.30,
    "relevance_boost": 1.0,
})

_DOMAIN_ALIAS: Dict[str, str] = {
    "health":        "health",
    "finance":       "finance",
    "relationships": "psychology",  # close enough for semantic layer
    "spirituality":  "spirituality",
    "agriculture":   "health",
    "motivation":    "motivation",
    "conspiracy":    "conspiracy",
    "technology":    "technology",
    "history":       "history",
    "crime":         "conspiracy",
    "fitness":       "motivation",
    "general":       "general",  # neutral profile (was "motivation": injected athletes/alarm clocks into every general topic)
    "psychology":    "psychology",
    "productivity":  "productivity",
    "philosophy":    "philosophy",
    "politics":      "politics",
    "science":       "science",
    "religion":      "religion",
    "education":     "science",
    "news":          "politics",
    "business":      "finance",
    "self-help":     "productivity",
    "documentaries": "history",
}


# ═══════════════════════════════════════════════════════════════════════════════
# PATCH 2 — SUBDOMAIN DETECTION
# Add this function to thumbnail_query_builder.py
# ═══════════════════════════════════════════════════════════════════════════════

def detect_subdomain(corpus: str, domain: str, known_subdomain: Optional[str] = None) -> Optional[str]:
    """
    Detect a more specific subdomain within the detected domain.
    Returns subdomain key or None if no confident match.

    `known_subdomain`: the subdomain topic_classifier.classify_topic() already found
    (keyword match on the topic itself, e.g. "cancer" in the title). Trusted over the
    word-overlap heuristic below, which scores subdomain_map query TEXT (e.g. "kidney
    damage closeup") against the corpus and can outscore the true subdomain on generic
    overlapping words ("damage", "dramatic", "closeup") when the topic itself never
    says those words. Bug: a cancer-explainer script picked subdomain "kidney" this way.

    INTEGRATION: Call after _detect_domain() in build_queries().
    """
    if known_subdomain:
        profile = _DOMAIN_SEMANTIC_PROFILES.get(domain)
        if profile and known_subdomain in profile.get("subdomain_map", {}):
            return known_subdomain
    profile = _DOMAIN_SEMANTIC_PROFILES.get(domain)
    if not profile:
        return None

    subdomain_map = profile.get("subdomain_map", {})
    corpus_lower = corpus.lower()

    best_sub = None
    best_hits = 0
    for sub_key, visual_queries in subdomain_map.items():
        # Use the subdomain key tokens as detection signal
        sub_tokens = re.sub(r"[_]", " ", sub_key).lower().split()
        hits = sum(1 for t in sub_tokens if t in corpus_lower)
        # Also check semantic keywords for sub-specific terms
        for vq in visual_queries:
            hits += sum(0.5 for word in vq.lower().split() if word in corpus_lower and len(word) > 4)
        if hits > best_hits:
            best_hits = hits
            best_sub = sub_key

    return best_sub if best_hits >= 1.0 else None


# ═══════════════════════════════════════════════════════════════════════════════
# PATCH 3 — DOMAIN-SPECIFIC VISUAL QUERY GENERATION
# Replaces generic query generation with topic-aware semantic queries.
# Add this function to thumbnail_query_builder.py
# ═══════════════════════════════════════════════════════════════════════════════

def gen_semantic_visual_queries(
    domain: str,
    subdomain: Optional[str],
    topic: str,
    nouns: List[str],
) -> List[str]:
    """
    Generate domain-accurate visual queries based on semantic profile.
    These are semantically relevant FIRST, cinematic second.

    INTEGRATION: Call in build_queries() and prepend results to secondary_pool.
    For domains with semantic_weight >= 0.45, also inject into primary_pool[:2].
    """
    profile = _DOMAIN_SEMANTIC_PROFILES.get(domain) or _DOMAIN_SEMANTIC_PROFILES.get(
        _DOMAIN_ALIAS.get(domain, "general")
    )
    if not profile:
        return []

    queries: List[str] = []
    _has_subdomain_queries = bool(subdomain) and subdomain in profile.get("subdomain_map", {})

    # 1. Domain visual anchors. These are written per-domain but are really examples
    #    from ONE subdomain (health's are diabetes imagery), not neutral filler, so they
    #    only belong here when no specific subdomain was resolved -- otherwise a cancer
    #    video was getting "glucose meter"/"insulin injection" queries alongside its
    #    correct cancer ones. Kept (reduced to 2) as light domain-flavour filler only
    #    when a subdomain WAS resolved, dropped entirely when domain has no subdomains.
    if not _has_subdomain_queries:
        queries.extend(profile["visual_anchors"][:4])
    # else: subdomain_map already supplies specific queries; domain-level
    # visual_anchors are themselves one subdomain's imagery (health's are
    # diabetes-flavoured), not neutral filler, so they are skipped here.

    # 2. Subdomain-specific queries (highest semantic relevance)
    if _has_subdomain_queries:
        queries = profile["subdomain_map"][subdomain][:4] + queries

    # 2b. If no subdomain matched, derive topic-specific queries directly from
    #     topic tokens against a cross-domain visual lookup table.
    #     Prevents topic collapse into domain-level generic anchors.
    if not subdomain:
        _TOPIC_VISUAL_ANCHORS = {
            "kidney":        ["kidney anatomy diagram", "renal failure concept dramatic", "dialysis machine closeup"],
            "stroke":        ["brain blood vessel blockage", "stroke face drooping", "neurological emergency"],
            "diabetes":      ["glucose meter extreme closeup", "insulin injection dramatic", "blood sugar testing"],
            "liver":         ["liver anatomy dramatic", "fatty liver concept", "liver damage closeup"],
            "brain":         ["brain scan MRI dramatic", "neuron synapse closeup", "cognitive function"],
            "heart":         ["heart attack chest pain dramatic", "ECG monitor flatline", "artery blockage"],
            "cancer":        ["tumor biopsy dramatic", "chemotherapy patient", "oncology scan"],
            "depression":    ["person alone dark room", "isolation dramatic portrait", "empty room despair"],
            "anxiety":       ["panic attack dramatic portrait", "overwhelmed person closeup", "anxious face"],
            "trauma":        ["shattered glass dramatic", "person breaking down", "emotional devastation portrait"],
            "inflation":     ["empty wallet dramatic", "price tag rising", "grocery prices dramatic"],
            "investing":     ["stock chart dramatic closeup", "trading screen numbers", "wealth growth concept"],
            "memory":        ["brain memory concept", "neurons firing dramatic", "forgetting metaphor"],
            "god":           ["dramatic sky light rays", "person praying alone", "existential light darkness"],
            "faith":         ["person praying silhouette", "light through darkness dramatic", "spiritual awakening"],
            "prayer":        ["hands folded prayer closeup", "kneeling person dramatic light", "solitary prayer"],
            "quran":         ["open book dramatic light", "arabic script dramatic", "spiritual text dramatic"],
            "bible":         ["open bible dramatic light", "scripture dramatic", "cross silhouette dramatic"],
        }
        topic_lower = topic.lower()
        for key, anchors in _TOPIC_VISUAL_ANCHORS.items():
            if key in topic_lower:
                queries = anchors[:3] + queries
                break  # one match is enough — don't stack multiple

    # 3. Topic-noun + domain anchor combos
    _q_stop = {"does", "this", "that", "what", "with", "from", "your", "have", "about", "work",
               "works", "working", "would", "could", "should", "their", "there", "which", "when",
               "where", "while", "these", "those", "into", "than", "then"}
    topic_tokens = [t.strip("?.,!:;") for t in topic.lower().split() if len(t) > 3]
    topic_tokens = [t for t in topic_tokens if t and t not in _q_stop]
    for noun in (topic_tokens + nouns)[:3]:
        # Combine noun with domain's visual style
        queries.append(f"{noun} dramatic closeup dark background")

    # 4. Suppress forbidden generic patterns
    forbidden = set(profile.get("forbidden_generic", []))
    queries = [q for q in queries if not any(f in q.lower() for f in forbidden)]

    return _deduplicate_queries_patch(queries)


def _deduplicate_queries_patch(queries: List[str]) -> List[str]:
    seen: set = set()
    out: List[str] = []
    for q in queries:
        key = q.lower().strip()
        if key not in seen:
            seen.add(key)
            out.append(q)
    return out


# ═══════════════════════════════════════════════════════════════════════════════
# PATCH 4 — SEMANTIC SCORING ENGINE
# Inject into ThumbnailScorer and ImagePipeline._compute_score()
# ═══════════════════════════════════════════════════════════════════════════════

class SemanticScorer:
    """
    Domain-aware semantic relevance scorer.
    Outputs a 0–10 semantic_score to complement CTR heuristics.

    INTEGRATION:
        scorer = SemanticScorer()
        sem_score = scorer.score(image_metadata, topic, domain, subdomain)
    Then blend: final_score = ctr_score * (1 - sem_weight) + sem_score * sem_weight
    where sem_weight = _DOMAIN_SEMANTIC_PROFILES[domain]["semantic_weight"]
    """

    def score(
        self,
        image: Dict,
        topic: str,
        domain: str,
        subdomain: Optional[str] = None,
    ) -> float:
        """
        Returns 0.0–10.0 semantic relevance score for an image candidate.
        """
        profile = _DOMAIN_SEMANTIC_PROFILES.get(domain) or _DOMAIN_SEMANTIC_PROFILES.get(
            _DOMAIN_ALIAS.get(domain, "general"), {}
        )

        def _to_str(val) -> str:
            if isinstance(val, str):   return val
            if isinstance(val, list):  return " ".join(str(v) for v in val)
            if val is None:            return ""
            return str(val)

        text = " ".join([
            _to_str(image.get("description", "")),
            _to_str(image.get("title", "")),
            _to_str(image.get("tags", [])),
            _to_str(image.get("query_tags", [])),
        ]).lower()

        score = 3.0  # baseline

        # ── Semantic keyword match ────────────────────────────────────────────
        sem_kws = profile.get("semantic_keywords", [])
        sem_hits = sum(1 for kw in sem_kws if re.search(rf"\b{re.escape(kw)}\b", text))
        score += min(sem_hits * 0.6, 2.5)

        # ── Topic match ───────────────────────────────────────────────────────
        topic_tokens = [t for t in topic.lower().split() if len(t) > 3]
        topic_hits = sum(1 for t in topic_tokens if t in text)
        score += min(topic_hits * 0.8, 2.0)

        # ── Subdomain match ───────────────────────────────────────────────────
        if subdomain:
            sub_tokens = re.sub(r"[_]", " ", subdomain).lower().split()
            sub_hits = sum(1 for t in sub_tokens if t in text)
            score += min(sub_hits * 0.7, 1.5)

        # ── Visual anchor match ───────────────────────────────────────────────
        anchors = profile.get("visual_anchors", [])
        for anchor in anchors:
            anchor_tokens = [t for t in anchor.lower().split() if len(t) > 3]
            if any(t in text for t in anchor_tokens):
                score += 0.4
                break

        # ── Generic suppression penalty ───────────────────────────────────────
        forbidden = profile.get("forbidden_generic", [])
        for f in forbidden:
            f_tokens = f.lower().split()
            if sum(1 for t in f_tokens if t in text) >= len(f_tokens) - 1:
                score -= 1.5
                break

        # ── Relevance boost (domain importance factor) ────────────────────────
        boost = profile.get("relevance_boost", 1.0)
        score = score * boost

        return round(max(0.0, min(score, 10.0)), 2)

    def get_semantic_weight(self, domain: str) -> float:
        """Return the semantic_weight for blending with CTR score."""
        profile = _DOMAIN_SEMANTIC_PROFILES.get(domain) or _DOMAIN_SEMANTIC_PROFILES.get(
            _DOMAIN_ALIAS.get(domain, "general"), {}
        )
        return profile.get("semantic_weight", 0.35)

    def get_face_weight(self, domain: str) -> float:
        """Return domain-adjusted face composition weight."""
        profile = _DOMAIN_SEMANTIC_PROFILES.get(domain) or _DOMAIN_SEMANTIC_PROFILES.get(
            _DOMAIN_ALIAS.get(domain, "general"), {}
        )
        return profile.get("face_weight", 0.30)


# ═══════════════════════════════════════════════════════════════════════════════
# PATCH 5 — ADAPTIVE WEIGHT BLENDING
# Drop-in replacement for ImagePipeline._compute_score()
# ═══════════════════════════════════════════════════════════════════════════════

_semantic_scorer_instance = SemanticScorer()


def compute_score_semantic(
    image: Dict,
    topic: str,
    domain: str = "general",
    subdomain: Optional[str] = None,
    face_scorer=None,  # pass ThumbnailScorer instance
) -> float:
    """
    Semantically-weighted composite score.

    Replaces ImagePipeline._compute_score() logic.
    Call this from ImagePipeline._compute_score() by adding domain/subdomain params,
    or wrap the existing method.

    Score = (ctr_score * ctr_weight) + (semantic_score * sem_weight)
    where weights are domain-adaptive.
    """
    sem_weight  = _semantic_scorer_instance.get_semantic_weight(domain)
    face_weight = _semantic_scorer_instance.get_face_weight(domain)
    ctr_weight  = 1.0 - sem_weight

    # ── Base CTR score (preserve existing logic) ──────────────────────────────

    # FIX: Raise baseline from 5.0 → 6.5 so good medical images cross threshold
    ctr_score = 6.5  # was 5.0
    def _to_str(val) -> str:
        if isinstance(val, str):   return val
        if isinstance(val, list):  return " ".join(str(v) for v in val)
        if val is None:            return ""
        return str(val)
    text = (_to_str(image.get("description", "")) + " " + _to_str(image.get("title", ""))).lower()
    if topic.lower() in text:
        ctr_score += 2.0
        # Bonus for medical keywords in description — only when they match the topic
    medical_terms = ["diabetes", "stroke", "blood", "sugar", "glucose", "insulin", "cancer", "heart", "kidney", "brain"]
    # ── PATCH: only award medical hit bonus when the term is in the topic too ──
    # Prevents glucose meter scoring high for "Dopamine Detox" or "Stoic Wisdom"
    topic_lower = topic.lower()
    medical_hits = sum(
        1 for term in medical_terms
        if term in text and term in topic_lower
    )
    ctr_score += min(medical_hits * 0.75, 2.0)
    # ── END PATCH ──

    # Face composition (domain-weighted)
    face_data = {
        "face_detected":     image.get("face_detected",     False),
        "face_count":        image.get("face_count",        0),
        "dominant_position": image.get("dominant_position", "center"),
        "eye_visible":       image.get("eye_visible",       False),
        "face_area_ratio":   image.get("face_area_ratio",   0.0),
        "face_dominant":     image.get("face_dominant",     False),
        "faces":             image.get("faces",             []),
    }
    if face_scorer is not None:
        fc_raw = face_scorer.score_face_composition(face_data)
        # Apply domain-specific face weight (replaces hardcoded _FACE_COMP_WEIGHT=1.8)
        _DOMAIN_FACE_COMP_WEIGHT = face_weight * 6.0  # scale to ~1.2–3.0 range
        ctr_score += fc_raw * _DOMAIN_FACE_COMP_WEIGHT / 10.0

    if face_data["face_detected"]:
        faces = face_data.get("faces", [])
        if faces:
            largest = max(faces, key=lambda f: f.get("area_ratio", 0))
            if largest.get("area_ratio", 0) < 0.02:
                ctr_score -= 2.0
            if largest.get("clipped", False):
                ctr_score -= 1.0
            if not face_data["eye_visible"]:
                ctr_score -= 0.5

    ctr_score = max(0.0, ctr_score)

    # ── Semantic score ────────────────────────────────────────────────────────
    sem_score = _semantic_scorer_instance.score(image, topic, domain, subdomain)

    # ── PATCH: Subdomain mismatch penalty ─────────────────────────────────────
    # If a subdomain is detected, penalise images that match a DIFFERENT
    # health subdomain's exclusive visual anchors (prevents glucose meter
    # appearing for stroke/kidney/hypertension topics).
    _SUBDOMAIN_EXCLUSIVE = {
        "diabetes": ["glucose", "insulin", "diabetic", "blood sugar"],
        "stroke": ["paralyzed", "drooping", "clot", "brain scan"],
        "hypertension": ["sphygmomanometer", "blood pressure cuff", "tensoval"],
        "heart": ["ecg", "cardiac", "chest pain", "artery"],
        "cancer": ["biopsy", "chemotherapy", "tumor", "oncology"],
        "kidney": ["kidney", "renal", "dialysis", "urine"],
    }
    subdomain_mismatch_penalty = 0.0
    _topic_lower_sem = topic.lower()
    _topic_is_not_diabetes = not any(
        w in _topic_lower_sem for w in ["diabetes", "diabetic", "blood sugar", "glucose", "insulin"]
    )
    if domain == "health" and _topic_is_not_diabetes:
        def _to_str_local(val) -> str:
            if isinstance(val, str): return val
            if isinstance(val, list): return " ".join(str(v) for v in val)
            return str(val) if val else ""

        img_text = " ".join([
            _to_str_local(image.get("description", "")),
            _to_str_local(image.get("title", "")),
            _to_str_local(image.get("tags", [])),
        ]).lower()
        for other_sub, exclusive_kws in _SUBDOMAIN_EXCLUSIVE.items():
            if other_sub == subdomain:
                continue
            if any(kw in img_text for kw in exclusive_kws):
                subdomain_mismatch_penalty = 2.5
                break
    # ── END PATCH ─────────────────────────────────────────────────────────────

    # ── Weighted blend ────────────────────────────────────────────────────────
    final = (ctr_score * ctr_weight) + (sem_score * sem_weight) - subdomain_mismatch_penalty
    return round(max(0.0, final), 2)


# ═══════════════════════════════════════════════════════════════════════════════
# PATCH 6 — DOMAIN-AWARE CAPTION TEMPLATES
# Inject into thumbnail_caption_generator.py _generate_candidates()
# ═══════════════════════════════════════════════════════════════════════════════

_DOMAIN_CAPTION_TEMPLATES: Dict[str, List[str]] = {
    "health": [
        "BLURRED VISION? READ THIS",
        "NUMB FEET WARNING",
        "EARLY {noun} SIGN",
        "YOUR {noun} IS FAILING",
        "SILENT {noun} DAMAGE",
        "BEFORE YOUR NEXT TEST",
        "DOCTORS MISS THIS {noun} SIGN",
        "STOP IGNORING THIS SYMPTOM",
    ],
    "religion": [
        "WHAT THE QURAN SAYS",
        "POWERFUL {noun} VERSE",
        "BIBLICAL WARNING ABOUT {noun}",
        "WHAT GOD SAYS ABOUT {noun}",
        "THIS VERSE CHANGED EVERYTHING",
        "THE PRAYER THEY FORGOT",
        "WHAT {scripture} REALLY MEANS",
        "{prophet} WARNED ABOUT THIS",
    ],
    "technology": [
        "AI IS REPLACING {noun}",
        "THE FUTURE OF {noun}",
        "THIS ALGORITHM CHANGED EVERYTHING",
        "BEFORE AI TAKES YOUR JOB",
        "THE {noun} NOBODY SAW COMING",
        "YOUR SKILLS ARE OBSOLETE",
        "HOW {noun} WILL END",
        "THE ROBOT TAKING OVER {noun}",
    ],
    "finance": [
        "MARKET CRASH WARNING",
        "BEFORE YOU INVEST IN {noun}",
        "BIGGEST MONEY MISTAKE",
        "YOUR SAVINGS ARE AT RISK",
        "THE {noun} CRASH NOBODY SAW",
        "STOP LOSING MONEY NOW",
        "BEFORE THE NEXT RECESSION",
        "YOUR {noun} IS BLEEDING MONEY",
    ],
    "history": [
        "THE FALL OF {noun}",
        "WHY {noun} COLLAPSED",
        "WHAT HISTORY HID FROM YOU",
        "THE {noun} NOBODY TALKS ABOUT",
        "LOST SECRET OF {noun}",
        "BEFORE {noun} WAS DESTROYED",
        "THE REAL REASON {noun} FELL",
        "FORGOTTEN TRUTH ABOUT {noun}",
    ],
    "psychology": [
        "SIGNS OF A NARCISSIST",
        "THEY'RE MANIPULATING YOU",
        "DARK PSYCHOLOGY WARNING",
        "STOP THIS THOUGHT PATTERN",
        "YOUR TRAUMA IS DOING THIS",
        "WHY YOU CAN'T TRUST THEM",
        "THE MANIPULATION YOU MISSED",
        "YOU'RE BEING GASLIGHTED",
    ],
    "motivation": [
        "STOP BEING LAZY",
        "DO THIS EVERY MORNING",
        "WHY WINNERS DO THIS",
        "YOUR MINDSET IS THE PROBLEM",
        "NO EXCUSES. START NOW",
        "THE HABIT THAT CHANGES EVERYTHING",
        "5AM CHANGED MY LIFE",
        "DISCIPLINE BEATS MOTIVATION",
    ],
    "conspiracy": [
        "THEY DON'T WANT YOU TO KNOW",
        "THE {noun} THEY'RE HIDING",
        "BANNED: WHAT THEY FOUND",
        "THE REAL AGENDA BEHIND {noun}",
        "THIS WAS SUPPRESSED FOR YEARS",
        "WHAT THE GOVERNMENT WON'T SAY",
        "THE TRUTH ABOUT {noun}",
        "CENSORED: {noun} EXPOSED",
    ],
    "science": [
        "SCIENTISTS JUST FOUND THIS",
        "THE {noun} NOBODY TALKS ABOUT",
        "THIS CHANGES EVERYTHING WE KNOW",
        "NEW DISCOVERY: {noun}",
        "SCIENCE FINALLY ADMITS {noun}",
        "THE {noun} EXPERIMENT THAT SHOCKED EVERYONE",
        "WHAT NASA DIDN'T TELL YOU",
    ],
    "politics": [
        "WHAT THEY'RE NOT TELLING YOU",
        "THE {noun} SCANDAL EXPOSED",
        "BEFORE THE NEXT ELECTION",
        "CORRUPTION: THE FULL STORY",
        "THE VOTE THEY DON'T WANT",
        "WHY {noun} IS LYING TO YOU",
        "THE LAW THEY'RE HIDING",
    ],
    "productivity": [
        "STOP WASTING YOUR TIME",
        "THE FOCUS METHOD THAT WORKS",
        "WHY YOU CAN'T STOP PROCRASTINATING",
        "YOUR {noun} SYSTEM IS BROKEN",
        "DO THIS INSTEAD OF SCROLLING",
        "THE MORNING HABIT THAT WORKS",
    ],
    "spirituality": [
        "YOUR SOUL IS WARNING YOU",
        "THE UNIVERSE SENT YOU THIS",
        "THE SPIRITUAL SIGN YOU MISSED",
        "GOD IS SHOWING YOU THIS",
        "THIS NUMBER MEANS SOMETHING",
        "YOUR HIGHER SELF IS CALLING",
    ],
    "philosophy": [
        "THE TRUTH ABOUT {noun}",
        "WHY STOICS KNEW THIS",
        "WHAT THEY NEVER TEACH YOU",
        "THE REAL MEANING OF {noun}",
        "PHILOSOPHY'S ANSWER TO {noun}",
        "THE IDEA THAT CHANGED HISTORY",
    ],
}


def get_domain_captions(
    domain: str,
    noun: str,
    subdomain: Optional[str] = None,
) -> List[str]:
    """
    Return domain-specific thumbnail caption candidates.

    INTEGRATION: Call from _generate_candidates() and append to raw list
    BEFORE generic templates. These domain-specific captions score higher
    on semantic relevance.

    Args:
        domain:    Detected domain key.
        noun:      Core noun extracted from topic (uppercased).
        subdomain: Optional subdomain for further specificity.
    """
    alias = _DOMAIN_ALIAS.get(domain, domain)
    templates = _DOMAIN_CAPTION_TEMPLATES.get(alias, _DOMAIN_CAPTION_TEMPLATES.get(domain, []))

    filled: List[str] = []
    for tmpl in templates:
        caption = tmpl.replace("{noun}", noun)
        if subdomain:
            sub_label = re.sub(r"[_]", " ", subdomain).upper()
            caption = caption.replace("{subdomain}", sub_label)
        # Replace any unfilled placeholders with noun as fallback
        caption = re.sub(r"\{[^}]+\}", noun, caption)
        filled.append(caption)

    return filled


# ═══════════════════════════════════════════════════════════════════════════════
# PATCH 7 — EXTENDED VISUAL METAPHOR ONTOLOGY
# Merge into _VISUAL_METAPHOR_MAP in thumbnail_query_builder.py
# ═══════════════════════════════════════════════════════════════════════════════

_EXTENDED_VISUAL_METAPHOR_MAP: Dict[str, List[str]] = {
    # ── Health / Medical ──────────────────────────────────────────────────────
    "diabetes":         ["glucose meter extreme closeup", "insulin pen dramatic", "diabetic neuropathy foot"],
    "hypertension":     ["blood pressure cuff dramatic closeup", "stressed heart artery", "tension headache dramatic"],
    "stroke":           ["brain MRI scan dramatic", "paralyzed face drooping dramatic", "clot blockage illustration"],
    "cancer":           ["cancer cell microscope dramatic", "chemotherapy drip dramatic", "oncology scan dark dramatic"],
    "fatigue":          ["exhausted person lying dramatic", "dark under eye closeup", "drained energy person"],
    "blurred vision":   ["blurred eye dramatic closeup", "vision distortion dramatic", "eye strain extreme closeup"],
    "neuropathy":       ["numb feet closeup dramatic", "nerve pain abstract dramatic", "tingling hands dramatic"],
    "inflammation":     ["red inflammation tissue dramatic", "swollen joint closeup", "body fire abstract dramatic"],
    "cholesterol":      ["clogged artery dramatic illustration", "heart attack risk dramatic", "artery plaque visual"],

    # ── Religion ─────────────────────────────────────────────────────────────
    "quran":            ["quran open gold dramatic light", "arabic calligraphy gold dramatic"],
    "prayer":           ["hands prayer dramatic light rays", "mosque prayer rows dramatic"],
    "scripture":        ["old scroll dramatic light", "holy text dramatic closeup"],
    "faith":            ["cross dramatic light rays", "candle faith dramatic dark"],
    "mosque":           ["mosque dome dramatic sky", "minaret dramatic sunset"],
    "church":           ["church stained glass dramatic", "cathedral interior light rays"],
    "jesus":            ["cross silhouette dramatic sky", "light cross dramatic"],
    "allah":            ["arabic calligraphy gold dramatic", "crescent moon dramatic night"],

    # ── Technology ────────────────────────────────────────────────────────────
    "robot":            ["humanoid robot extreme closeup dramatic", "robot arm closeup dramatic"],
    "neural network":   ["brain neural network visualization dramatic", "synapse glow dramatic"],
    "chatbot":          ["AI chat screen dramatic", "robot face talking dramatic"],
    "cybersecurity":    ["skull code screen dramatic", "hacker dark glow dramatic"],
    "automation":       ["robot replacing human factory dramatic", "automated machine dark dramatic"],
    "quantum":          ["quantum chip extreme closeup dramatic", "qubit visualization glowing"],
    "chip":             ["semiconductor chip extreme closeup", "GPU chip dramatic closeup"],

    # ── Finance ───────────────────────────────────────────────────────────────
    "recession":        ["empty store shelves dramatic", "unemployment office dramatic", "crashed graph red dramatic"],
    "crypto":           ["bitcoin coin dramatic dark", "crypto crash red screen dramatic"],
    "investing":        ["stock chart red candles dramatic", "investor watching screen dramatic"],
    "debt":             ["chains money dramatic", "debt letter red closeup dramatic", "drowning debt metaphor"],
    "bankruptcy":       ["gavel auction dramatic", "empty office dramatic", "foreclosure sign closeup"],
    "inflation":        ["empty wallet dramatic", "rising prices tag dramatic", "grocery bill shock dramatic"],
    "passive income":   ["money laptop dramatic", "income stream water metaphor", "money flow dramatic"],

    # ── History ───────────────────────────────────────────────────────────────
    "rome":             ["roman colosseum dramatic sky", "roman soldier armor closeup"],
    "world war":        ["battlefield dramatic smoke cinematic", "war memorial dramatic light"],
    "egypt":            ["pyramid dramatic sky", "pharaoh statue dramatic light"],
    "empire":           ["empire map dramatic", "throne room dramatic lighting"],
    "revolution":       ["revolution fire crowd dramatic", "barricade protest dramatic"],
    "dictator":         ["dictator podium dramatic shadow", "propaganda poster dark dramatic"],
    "viking":           ["viking warrior dramatic", "longship dramatic sea"],

    # ── Psychology ────────────────────────────────────────────────────────────
    "gaslighting":      ["candle blowing dramatic", "mirror distorted dramatic", "confused person dark"],
    "attachment":       ["person clinging shadow dramatic", "anxious attachment dramatic"],
    "dopamine":         ["brain reward glow dramatic", "addiction loop dramatic", "phone addiction dramatic"],
    "trauma bond":      ["chains invisible dramatic", "trapped person dramatic dark"],
    "dark triad":       ["shadow mask dark dramatic", "manipulator closeup dramatic"],

    # ── Science ───────────────────────────────────────────────────────────────
    "black hole":       ["black hole visualization dramatic", "event horizon dramatic"],
    "DNA":              ["DNA helix dramatic light", "genome sequence dramatic"],
    "evolution":        ["evolution timeline dramatic", "fossil dramatic closeup"],
    "climate change":   ["glacier melting dramatic", "wildfire sky dramatic", "flooded city dramatic"],
    "space":            ["galaxy extreme dramatic closeup", "astronaut dramatic space"],
    "particle":         ["particle collision beam dramatic", "quantum particle visualization"],

    # ── Conspiracy ────────────────────────────────────────────────────────────
    "deep state":       ["shadow government meeting dramatic", "puppet strings government dramatic"],
    "surveillance":     ["eye surveillance extreme closeup", "CCTV dark dramatic"],
    "censored":         ["mouth tape censored dramatic", "banned stamp dramatic red"],
    "propaganda":       ["TV screen propaganda dramatic", "media puppet strings"],
    "agenda":           ["hidden agenda document dramatic", "chess board control dramatic"],

    # ── Motivation ────────────────────────────────────────────────────────────
    "discipline":       ["alarm 5am dark dramatic", "empty gym before dawn dramatic"],
    "willpower":        ["person pushing through dramatic", "marathon runner extreme effort"],
    "procrastination":  ["clock melting dramatic", "overwhelmed desk dramatic"],
    "morning routine":  ["person waking dark dramatic cinematic", "morning light motivation dramatic"],

    # ── Philosophy ────────────────────────────────────────────────────────────
    "stoicism":         ["marcus aurelius statue dramatic", "stoic face dramatic light"],
    "meaning":          ["person void dramatic silhouette", "existential abyss dramatic"],
    "consciousness":    ["mind eye abstract dramatic glow", "awakening brain dramatic"],
    "free will":        ["chains dramatic breaking", "choice crossroads dramatic"],

    # ── Generic abstract expansions ───────────────────────────────────────────
    "collapse":         ["falling structure dramatic", "empire fall metaphor dramatic"],
    "corruption":       ["money bribe closeup dramatic", "corrupt handshake shadow dramatic"],
    "control":          ["puppet strings dramatic", "eye watching dramatic surveillance"],
    "truth":            ["light breaking darkness dramatic", "sealed vault open dramatic"],
    "power":            ["throne dramatic light", "power metaphor lightning dramatic"],
}


# ═══════════════════════════════════════════════════════════════════════════════
# PATCH 8 — GENERIC VISUAL SUPPRESSION FILTER
# Add to thumbnail_query_builder.py _filter_anti_patterns()
# ═══════════════════════════════════════════════════════════════════════════════

_GENERIC_SUPPRESSION_PATTERNS = {
    # Non-specific faces
    "smiling person", "happy person", "random face", "generic person",
    "stock photo person", "businessman smiling", "woman smiling stock",
    "diverse team", "group smiling", "office workers smiling",
    # Non-specific "drama" with no semantic content
    "dramatic person", "worried face generic", "shocked person generic",
    "dramatic expression", "emotional face generic",
    # Non-specific hospital (health domain)
    "generic hospital", "stock hospital hallway", "random nurse",
    "hospital corridor stock", "generic medical",
    # Non-specific stock
    "corporate handshake", "stock business meeting",
    "happy team meeting", "generic office",
}


def suppress_generic_visuals(
    queries: List[str],
    domain: str,
    semantic_score_threshold: float = 2.0,
) -> List[str]:
    """
    Filter out generic/unrelated visual queries.
    For non-motivation/relationships domains, suppress face-only queries
    that lack semantic anchoring.

    INTEGRATION: Call on primary_pool before _boost_face_queries()
    in build_queries(), EXCEPT for motivation domain.
    """
    # Motivation and relationships keep all face queries
    if domain in ("motivation", "relationships", "fitness"):
        return queries

    profile = _DOMAIN_SEMANTIC_PROFILES.get(domain) or {}
    face_weight = profile.get("face_weight", 0.30)

    # High semantic weight domains (religion, history, science) suppress generic faces
    high_semantic = face_weight < 0.30

    filtered: List[str] = []
    for q in queries:
        q_lower = q.lower()

        # Check against generic suppression list
        is_generic = any(pat in q_lower for pat in _GENERIC_SUPPRESSION_PATTERNS)

        # For high semantic domains, also suppress pure emotion queries without topic grounding
        is_pure_emotion_only = (
            high_semantic and
            any(kw in q_lower for kw in ["worried face", "shocked expression", "dramatic face", "emotional face"]) and
            not any(anchor_token in q_lower
                    for anchor in profile.get("visual_anchors", [])
                    for anchor_token in anchor.lower().split()
                    if len(anchor_token) > 4)
        )

        if not is_generic and not is_pure_emotion_only:
            filtered.append(q)

    return filtered


# ═══════════════════════════════════════════════════════════════════════════════
# PATCH 9 — ORCHESTRATED INTEGRATION WRAPPER
# Drop into build_queries() in ThumbnailQueryBuilder.
# Shows exactly WHERE to insert each patch call.
# ═══════════════════════════════════════════════════════════════════════════════

def patch_build_queries_additions(
    domain: str,
    topic: str,
    nouns: List[str],
    primary_pool: List[str],
    secondary_pool: List[str],
    corpus: str,
    known_subdomain: Optional[str] = None,
) -> Tuple[List[str], List[str], Dict]:
    """
    INTEGRATION POINT for build_queries() in ThumbnailQueryBuilder.

    Call this after step 8 (Merge and clean) and before step 9 (Filter anti-patterns).
    It returns updated primary_pool, secondary_pool, and semantic_metadata.

    --- INSERTION IN build_queries() ---
    After line:
        secondary_pool = (cinematic_scene + symbolic_object + ...)

    Add:
        primary_pool, secondary_pool, sem_meta = patch_build_queries_additions(
            domain=domain, topic=topic, nouns=nouns,
            primary_pool=primary_pool, secondary_pool=secondary_pool,
            corpus=corpus,
        )
        result["subdomain"]       = sem_meta["subdomain"]
        result["semantic_profile"] = sem_meta["semantic_profile"]
    """
    # Detect subdomain
    subdomain = detect_subdomain(corpus, domain, known_subdomain=known_subdomain)

    # Generate semantic visual queries
    sem_queries = gen_semantic_visual_queries(domain, subdomain, topic, nouns)

    # Determine profile
    sem_profile_key = _DOMAIN_ALIAS.get(domain, domain)
    profile = _DOMAIN_SEMANTIC_PROFILES.get(sem_profile_key, {})
    sem_weight = profile.get("semantic_weight", 0.35)

    # Inject semantic queries:
    # High semantic domains → inject into primary pool (front)
    # Low semantic domains → inject into secondary pool
    if sem_weight >= 0.45:
        primary_pool = sem_queries[:2] + primary_pool
        secondary_pool = sem_queries[2:] + secondary_pool
    else:
        secondary_pool = sem_queries + secondary_pool

    # Apply generic suppression on primary pool (skips motivation)
    primary_pool = suppress_generic_visuals(primary_pool, domain)

    # Extend visual metaphor map with extended ontology
    # (actual injection into _find_visual_metaphors happens via module-level merge below)

    sem_meta = {
        "subdomain":        subdomain,
        "semantic_profile": sem_profile_key,
        "semantic_weight":  sem_weight,
        "face_weight":      profile.get("face_weight", 0.30),
    }

    return primary_pool, secondary_pool, sem_meta


# ═══════════════════════════════════════════════════════════════════════════════
# PATCH 10 — IMAGE PIPELINE INTEGRATION
# Patch for ImagePipeline.select() and _compute_score()
# ═══════════════════════════════════════════════════════════════════════════════

def patch_image_pipeline_select(
    images: List[Dict],
    topic: str,
    domain: str,
    subdomain: Optional[str],
    face_scorer,
    min_acceptable_score: float = 7.5,
) -> Optional[Dict]:
    """
    Semantically-weighted image selection.

    INTEGRATION: Replace the scoring loop in ImagePipeline.select()
    Or call this as a pre-pass that re-scores images before sort.

    --- REPLACEMENT in ImagePipeline.select() ---
    Replace:
        for img in images:
            if "score" not in img:
                img["score"] = self._compute_score(img, topic)

    With:
        for img in images:
            img["score"] = compute_score_semantic(
                img, topic, domain=domain, subdomain=subdomain,
                face_scorer=self.scorer
            )
    """
    if not images:
        return None

    for img in images:
        img["semantic_score"] = _semantic_scorer_instance.score(img, topic, domain, subdomain)
        img["score"] = compute_score_semantic(
            img, topic, domain=domain, subdomain=subdomain, face_scorer=face_scorer
        )

    images.sort(key=lambda x: x["score"], reverse=True)
    best = images[0]

    print(
        f"🔍 Best semantic composite: {best['score']:.2f} "
        f"| sem={best.get('semantic_score', 0):.2f} "
        f"| domain={domain} subdomain={subdomain} "
        f"| face={best.get('face_detected', False)} "
        f"| eye={best.get('eye_visible', False)}"
    )

    if best["score"] >= min_acceptable_score:
        return best

    # Face-dominant fallback — only for face-weight domains
    profile = _DOMAIN_SEMANTIC_PROFILES.get(_DOMAIN_ALIAS.get(domain, domain), {})
    face_w = profile.get("face_weight", 0.30)
    if face_w >= 0.40:
        face_candidates = [
            img for img in images
            if img.get("face_dominant") and img.get("eye_visible")
        ]
        if face_candidates:
            best_face = max(face_candidates, key=lambda x: x["score"])
            if best_face["score"] >= min_acceptable_score * 0.80:
                print("🎯 Selecting face-dominant image (eye-visible override)")
                return best_face

    return None  # caller falls through to AI fallback


# ═══════════════════════════════════════════════════════════════════════════════
# PATCH 11 — CAPTION GENERATOR INTEGRATION
# Patch _generate_candidates() in thumbnail_caption_generator.py
# ═══════════════════════════════════════════════════════════════════════════════

def patch_generate_candidates_domain_captions(
    domain: str,
    noun: str,
    subdomain: Optional[str] = None,
) -> List[str]:
    """
    INTEGRATION: Call at the START of _generate_candidates() and
    prepend the returned list to `raw` before the existing 17 generic templates.

    --- INSERTION in _generate_candidates() ---
    At the top of _generate_candidates(), after defining noun/contra/threat/risk_anchor:

        from semantic_intelligence_patch import patch_generate_candidates_domain_captions
        domain_captions = patch_generate_candidates_domain_captions(domain, noun, subdomain)
        raw = domain_captions + raw   # domain captions score first

    The domain captions will naturally out-score generic ones for their domain
    due to higher clarity, lower worn-template penalty, and domain relevance.
    """
    return get_domain_captions(domain, noun, subdomain)


# ═══════════════════════════════════════════════════════════════════════════════
# PATCH 12 — SELF-REGENERATION DOMAIN EXPANSION
# Patch _regenerate_improved() in thumbnail_caption_generator.py
# ═══════════════════════════════════════════════════════════════════════════════

def patch_regenerate_improved_domain(
    domain: str,
    noun: str,
    risk_anchor: str,
    threat: Tuple[str, str],
    weakest_dimension: str,
) -> List[str]:
    """
    Domain-aware regeneration. Replaces generic fallback captions in
    _regenerate_improved() for non-health/finance/relationships domains.

    INTEGRATION: In _regenerate_improved(), replace the threat/risk_anchor dicts
    with extended ones, OR call this AFTER existing logic and merge.

    --- EXTENSION in _regenerate_improved() ---
    Replace the existing threat/risk_anchor dicts:

        threat = { "health": ..., "finance": ..., ... }[domain]
        risk_anchor = { ... }[domain]

    With an extended version (add missing domains):
    """
    _THREAT_EXTENDED = {
        "health":        ("KILLS", "DESTROYS"),
        "finance":       ("DRAINS", "TRAPS"),
        "relationships": ("RUINS", "BREAKS"),
        "psychology":    ("DESTROYS", "BREAKS"),
        "technology":    ("REPLACES", "ELIMINATES"),
        "history":       ("COLLAPSED", "DESTROYED"),
        "conspiracy":    ("SUPPRESSES", "HIDES"),
        "motivation":    ("WASTES", "RUINS"),
        "spirituality":  ("BLOCKS", "DISRUPTS"),
        "science":       ("DISPROVES", "OVERTURNS"),
        "politics":      ("CORRUPTS", "RUINS"),
        "productivity":  ("WASTES", "DESTROYS"),
        "philosophy":    ("CHALLENGES", "CONTRADICTS"),
        "religion":      ("VIOLATES", "CONTRADICTS"),
        "general":       ("RUINS", "ENDS"),
    }
    _RISK_ANCHOR_EXTENDED = {
        "health":        "YOUR BODY",
        "finance":       "YOUR MONEY",
        "relationships": "YOUR RELATIONSHIP",
        "psychology":    "YOUR MIND",
        "technology":    "YOUR JOB",
        "history":       "THIS TRUTH",
        "conspiracy":    "WHAT THEY HID",
        "motivation":    "YOUR FUTURE",
        "spirituality":  "YOUR SOUL",
        "science":       "EVERYTHING WE KNOW",
        "politics":      "YOUR FREEDOM",
        "productivity":  "YOUR TIME",
        "philosophy":    "YOUR BELIEFS",
        "religion":      "YOUR FAITH",
        "general":       "YOUR FUTURE",
    }

    t = _THREAT_EXTENDED.get(domain, _THREAT_EXTENDED["general"])
    ra = _RISK_ANCHOR_EXTENDED.get(domain, _RISK_ANCHOR_EXTENDED["general"])

    improved: List[str] = []

    if weakest_dimension in ("contradiction", "power"):
        improved.append(f"YOU WERE LIED TO")
        improved.append(f"IT'S NOT {noun}")
    elif weakest_dimension == "punch":
        improved.append(f"STOP. THIS {t[0]} YOU")
        improved.append(f"WARNING: {ra} FAILING")
    elif weakest_dimension == "curiosity":
        improved.append(f"THEY'RE HIDING {noun}")
        improved.append(f"THE LIE ABOUT {noun}")
    elif weakest_dimension in ("clarity", "novelty"):
        improved.append(f"{noun} IS THE REAL CAUSE")
        # Domain-specific instead of "DOCTORS WON'T SAY THIS"
        domain_authority = {
            "technology":  "THEY NEVER WARNED YOU",
            "history":     "HISTORIANS HID THIS",
            "religion":    "THEY MISREAD THIS VERSE",
            "conspiracy":  "CLASSIFIED: NOW EXPOSED",
            "science":     "SCIENCE JUST ADMITTED THIS",
            "politics":    "POLITICIANS HID THIS",
            "spirituality": "YOUR SPIRIT IS TELLING YOU",
        }.get(domain, "NOBODY TELLS YOU THIS")
        improved.append(domain_authority)
    elif weakest_dimension == "urgency":
        improved.append(f"{ra} IS FAILING NOW")
        improved.append(f"STOP THIS TODAY")

    return improved


# ═══════════════════════════════════════════════════════════════════════════════
# MODULE-LEVEL: MERGE EXTENDED ONTOLOGY INTO EXISTING MAP
# Run once at import time. Safe to call multiple times.
# ═══════════════════════════════════════════════════════════════════════════════

def merge_visual_metaphor_map(existing_map: Dict[str, List[str]]) -> Dict[str, List[str]]:
    """
    Merge _EXTENDED_VISUAL_METAPHOR_MAP into the existing _VISUAL_METAPHOR_MAP.

    INTEGRATION in thumbnail_query_builder.py — add at module level after
    _VISUAL_METAPHOR_MAP definition:

        from semantic_intelligence_patch import merge_visual_metaphor_map
        _VISUAL_METAPHOR_MAP = merge_visual_metaphor_map(_VISUAL_METAPHOR_MAP)
    """
    merged = dict(existing_map)
    for concept, visuals in _EXTENDED_VISUAL_METAPHOR_MAP.items():
        if concept in merged:
            # Prepend new entries, avoid duplicates
            existing = merged[concept]
            combined = visuals + [v for v in existing if v not in visuals]
            merged[concept] = combined
        else:
            merged[concept] = visuals
    return merged

# ═══════════════════════════════════════════════════════════════════════════════
# PATCH v2: REUSE CONTROL + ARCHETYPE DIVERSITY  (appended — no existing edits)
# ═══════════════════════════════════════════════════════════════════════════════
import json as _json
import hashlib as _hashlib
import time as _time
import os as _os
from typing import List as _L, Dict as _D, Optional as _O

_REUSE_CACHE_PATH = _os.path.join(
    _os.path.dirname(_os.path.abspath(__file__)), ".thumbnail_reuse_cache.json"
)
_REUSE_CACHE_MAX  = 20           # rolling window of last 20 thumbnail selections
_REUSE_WINDOW_SEC = 60 * 60 * 24 * 90  # 90-day expiry (count-based, not time-based)

# ── Archetype taxonomy ─────────────────────────────────────────────────────────
_ARCHETYPE_KEYWORDS: _D[str, _L[str]] = {
    # Medical / health
    "symptom_scene":       ["symptom","pain","swelling","edema","fatigue","sick","ill","discomfort"],
    "medical_device":      ["stethoscope","monitor","iv","drip","device","equipment","machine","instrument"],
    "body_part_focus":     ["kidney","liver","heart","brain","lung","stomach","spine","organ","tissue"],
    "anatomical_visual":   ["anatomy","x-ray","xray","scan","mri","ct","ultrasound","diagram","illustration"],
    "doctor_authority":    ["doctor","physician","surgeon","nurse","lab coat","medical professional","specialist"],
    "warning_expression":  ["worried","shock","fear","concern","anxious","scared","alarmed","panic"],
    "lifestyle_food":      ["food","diet","meal","nutrition","exercise","lifestyle","sleep","habit"],
    # General
    "dramatic_face":       ["close-up","portrait","expression","emotion","face","reaction"],
    "authority_figure":    ["expert","authority","presenter","host","professional","leader"],
    "comparison":          ["before","after","versus","vs","compare","difference","contrast"],
    "symbolism":           ["symbol","concept","abstract","metaphor","represent","idea"],
    "environmental_scene": ["outdoor","nature","city","landscape","environment","scene","location"],
    "infographic":         ["chart","graph","data","statistic","infographic","numbers","list"],
    "object_focus":        ["product","object","item","tool","device","equipment","gadget"],
}

def classify_visual_archetype(image: _D) -> str:
    """Classify an image dict into a visual archetype using metadata keywords."""
    tags = image.get("tags", [])
    tag_str = " ".join(tags) if isinstance(tags, list) else str(tags)
    text = " ".join([
        image.get("description", ""),
        image.get("title", ""),
        image.get("alt", ""),
        tag_str,
    ]).lower()

    best, best_count = "general", 0
    for archetype, keywords in _ARCHETYPE_KEYWORDS.items():
        count = sum(1 for kw in keywords if re.search(rf"\b{re.escape(kw)}\b", text))
        if count > best_count:
            best_count = count
            best = archetype

    return best


def _img_hash(image: _D) -> str:
    key = image.get("url") or image.get("local_path") or str(image.get("id", ""))
    return _hashlib.md5(key.encode()).hexdigest()[:16]


def _topic_sim(a: str, b: str) -> float:
    """Fast Jaccard keyword similarity, stopwords removed."""
    _stop = {"the","a","an","of","to","in","for","on","with","and","or","is","are",
             "was","were","be","been","this","that","your","my","you","it","its"}
    wa = set(a.lower().split()) - _stop
    wb = set(b.lower().split()) - _stop
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)

class ThumbnailReuseCache:
    """
    Lightweight JSON-backed rolling cache for thumbnail reuse control.
    Never raises — always degrades gracefully.
    """

    def __init__(self, cache_path: str = _REUSE_CACHE_PATH,
                max_entries: int = _REUSE_CACHE_MAX,
                workspace=None):
        self._path = (
            str(workspace.get_cache_dir() / ".thumbnail_reuse_cache.json")
            if workspace
            else cache_path
        )
        self._max = max_entries
        self._records: _L[_D] = []
        self._load()

    # ── Persistence ────────────────────────────────────────────────────────────
    def _load(self):
        try:
            if _os.path.exists(self._path):
                with open(self._path, "r") as f:
                    data = _json.load(f)
                now = _time.time()
                self._records = [
                    r for r in data
                    if now - r.get("used_timestamp", 0) < _REUSE_WINDOW_SEC
                ]
        except Exception:
            self._records = []

    def _save(self):
        try:
            with open(self._path, "w") as f:
                _json.dump(self._records[-self._max:], f)
        except Exception:
            pass

    # ── Public API ─────────────────────────────────────────────────────────────
    @staticmethod
    def _img_perceptual_hash(image: _D) -> str | None:
        """
        Compute dhash of the local image file.
        Returns hex string or None if imagehash/PIL unavailable or file missing.
        Never raises.
        """
        try:
            import imagehash as _ih
            from PIL import Image as _PILImg
            local = image.get("local_path") or ""
            if not local or not _os.path.exists(local):
                return None
            return str(_ih.dhash(_PILImg.open(local)))
        except Exception:
            return None

    def record(self, image: _D, topic: str, niche: str):
        """Call after a thumbnail is selected to log the choice."""
        import re as _re_rec
        _raw_url_rec = image.get("url") or image.get("local_path") or ""
        _pid_rec = _re_rec.search(r"_(\d{6,9})\.(?:jpg|jpeg|png|webp)", str(_raw_url_rec))
        _stable_sig = (
                          f"pid:{_pid_rec.group(1)}|" if _pid_rec else ""
                      ) + image.get("description", "")[:80]
        entry = {
            "image_hash": _img_hash(image),
            "phash": self._img_perceptual_hash(image),
            "topic": topic,
            "niche": niche,
            "visual_archetype": classify_visual_archetype(image),
            "semantic_signature": _stable_sig,
            "used_timestamp": _time.time(),
        }
        self._records.append(entry)
        self._records = self._records[-self._max:]
        self._save()

    def compute_reuse_penalty(self, image: _D, topic: str, niche: str) -> float:
        """
        Returns a weighted penalty (0.0 – 5.0) to subtract from the image score.

        Same hash + near-identical topic  (sim > 0.80) → heavy penalty 2.5
        Same hash + related topic         (sim 0.50–0.80) → moderate 1.5
        Same hash + different topic       (sim < 0.50)  → light 0.8
        Same archetype + related topic                   → mild accumulating 0.2/ea
        >= 3 recent uses of same hash                    → near-disqualifying +2.0
        """
        if not self._records:
            return 0.0

        import re as _re_local
        raw_url = image.get("url") or image.get("local_path") or ""
        _pid_match = _re_local.search(r"_(\d{6,9})\.(?:jpg|jpeg|png|webp)", str(raw_url))
        _stable_id = _pid_match.group(1) if _pid_match else None
        h = _img_hash(image)
        archetype = classify_visual_archetype(image)
        penalty = 0.0
        archetype_hits = 0

        for rec in self._records:
            sim = _topic_sim(topic, rec.get("topic", ""))
            _rec_url = rec.get("semantic_signature", "")
            _rec_pid_match = _re_local.search(r"_(\d{6,9})\.(?:jpg|jpeg|png|webp)", str(rec.get("image_hash", "")))
            _same_stable = (
                    _stable_id is not None
                    and _stable_id in rec.get("semantic_signature", "")
            )
            # Perceptual hash match — same visual under different URL
            _phash_self = self._img_perceptual_hash(image)
            _phash_rec = rec.get("phash")
            _phash_match = False
            if _phash_self and _phash_rec:
                try:
                    import imagehash as _ih
                    _phash_match = _ih.hex_to_hash(_phash_self) - _ih.hex_to_hash(_phash_rec) <= 8
                except Exception:
                    pass

            if rec["image_hash"] == h or _same_stable or _phash_match:
                if sim > 0.80:
                    penalty = max(penalty, 2.5)
                elif sim > 0.50:
                    penalty = max(penalty, 1.5)
                else:
                    penalty = max(penalty, 0.8)
            elif rec.get("visual_archetype") == archetype and sim > 0.50:
                archetype_hits += 1

        # Mild cumulative archetype-diversity penalty (capped at 0.8)
        if archetype_hits >= 2:
            penalty += min(archetype_hits * 0.2, 0.8)

        # Near-disqualifying boost if same image appears >= 3 times recently
        h = _img_hash(image)
        _repeat_count = sum(1 for rec in self._records if rec.get("image_hash") == h)
        if _repeat_count >= 3:
            penalty += 2.0

        return round(min(penalty, 5.0), 2)

    def is_hard_blocked(self, image: _D) -> bool:
        """
        Returns True if this exact image was used in the last 20 videos.
        Hard block — score penalty is irrelevant, image is excluded entirely.
        Falls through to False if cache is empty or image is unidentifiable.
        """
        if not self._records:
            return False
        import re as _re_hb
        raw_url = image.get("url") or image.get("local_path") or ""
        _pid = _re_hb.search(r"_(\d{6,9})\.(?:jpg|jpeg|png|webp)", str(raw_url))
        _stable_id = _pid.group(1) if _pid else None
        h = _img_hash(image)
        for rec in self._records:
            if rec["image_hash"] == h:
                return True
            if _stable_id and _stable_id in rec.get("semantic_signature", ""):
                return True
        return False




# ═══════════════════════════════════════════════════════════════════════════════
# QUICK INTEGRATION SUMMARY
# ═══════════════════════════════════════════════════════════════════════════════
"""
INTEGRATION CHECKLIST
─────────────────────

1. thumbnail_query_builder.py
   ─────────────────────────
   a. At module level, after _VISUAL_METAPHOR_MAP:
        from semantic_intelligence_patch import merge_visual_metaphor_map
        _VISUAL_METAPHOR_MAP = merge_visual_metaphor_map(_VISUAL_METAPHOR_MAP)

   b. In build_queries(), after step 8 (merge pools), before step 9 (filter):
        from semantic_intelligence_patch import patch_build_queries_additions
        primary_pool, secondary_pool, sem_meta = patch_build_queries_additions(
            domain=domain, topic=topic, nouns=nouns,
            primary_pool=primary_pool, secondary_pool=secondary_pool,
            corpus=corpus,
        )
        # Add to result dict:
        result["subdomain"]        = sem_meta["subdomain"]
        result["semantic_profile"] = sem_meta["semantic_profile"]

2. image_pipeline.py
   ──────────────────
   a. In __init__, add:
        from semantic_intelligence_patch import SemanticScorer, compute_score_semantic
        self.semantic_scorer = SemanticScorer()

   b. In select(), extract domain/subdomain from builder_result:
        domain    = (builder_result or {}).get("semantic_profile", "general")
        subdomain = (builder_result or {}).get("subdomain")

   c. Replace _compute_score loop:
        for img in images:
            img["score"] = compute_score_semantic(
                img, topic, domain=domain, subdomain=subdomain,
                face_scorer=self.scorer
            )

   d. In face-dominant fallback block, use patch_image_pipeline_select
      or replicate the face_weight check from get_face_weight().

3. thumbnail_caption_generator.py
   ────────────────────────────────
   a. In _generate_candidates(), at the top after noun/contra/threat/risk_anchor:
        from semantic_intelligence_patch import patch_generate_candidates_domain_captions
        domain_captions = patch_generate_candidates_domain_captions(domain, noun)
        raw = domain_captions  # start with domain captions, generic ones append below

   b. In _regenerate_improved(), extend threat/risk_anchor dicts with all domains
      (copy _THREAT_EXTENDED and _RISK_ANCHOR_EXTENDED from patch_regenerate_improved_domain).

   c. In _detect_domain() (thumbnail_caption_generator), extend _DOMAIN_KEYWORDS
      to include all domains from _DOMAIN_ALIAS keys.

4. No changes needed to:
   • face_detector.py       (preserved fully)
   • thumbnail_scorer.py    (preserved; semantic layer is additive)
   • ai_thumbnail_generator.py (preserved)
   • FFmpeg / subtitle / render systems
"""