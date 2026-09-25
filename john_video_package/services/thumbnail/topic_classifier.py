# NEW FILE: topic_classifier.py
# This replaces ALL _detect_domain() functions everywhere.
import re

# Taxonomy entries that are word STEMS, not whole words ("narciss" for narcissist, ...).
# With a trailing \b they never matched real text, so e.g. "Signs of a narcissist" was
# classified "general" instead of psychology. Stems match as word prefixes.
_STEM_KEYWORDS = frozenset({
    "narciss", "manipulat", "procrastinat", "archaeolog", "psycholog", "motivat", "gaslight",
})


def _kw_hit(kw: str, corpus: str) -> bool:
    tail = "" if kw in _STEM_KEYWORDS else r"\b"
    return re.search(rf"\b{re.escape(kw)}{tail}", corpus) is not None


_TOPIC_TAXONOMY = {
    # Format: "domain": { "subdomains": {...}, "keywords": [...], "must_have": [...] }
    # "must_have" = any ONE of these words forces this domain (overrides score)

    "health": {
        "subdomains": {
            "diabetes": ["diabetes", "diabetic", "glucose", "insulin", "blood sugar", "a1c"],
            "stroke": ["stroke", "paralysis", "drooping", "brain clot", "tpa", "aneurysm"],
            "hypertension": ["blood pressure", "hypertension", "sphygmomanometer", "systolic", "diastolic"],
            "heart": ["heart attack", "cardiac", "coronary", "artery", "chest pain", "myocardial"],
            "kidney": ["kidney", "renal", "dialysis", "nephrology", "creatinine"],
            "cancer": ["cancer", "tumor", "biopsy", "chemotherapy", "oncology", "malignant"],
            "mental_health": ["depression", "anxiety disorder", "bipolar", "schizophrenia", "ocd", "ptsd"],
        },
        "keywords": ["health", "disease", "symptoms", "medical", "doctor", "body", "pain",
                     "warning", "syndrome", "condition", "patient", "treatment", "chronic"],
        "must_have": [],
    },
    "spirituality": {
        "subdomains": {
            "islam": ["quran", "islam", "muslim", "allah", "hadith", "surah", "sura", "mosque",
                      "ramadan", "prophet", "muhammad", "fiqh", "ummah"],
            "christian": ["bible", "jesus", "gospel", "psalm", "christian", "church", "scripture",
                          "sermon", "prayer", "commandment", "disciples", "holy spirit"],
            "general": ["spiritual", "meditation", "prayer", "faith", "divine", "sacred", "soul",
                        "mindfulness", "enlightenment", "dharma", "karma"],
        },
        "keywords": ["god", "faith", "belief", "worship", "scripture", "verse", "religious",
                     "spiritual", "holy", "prayer", "divine", "sacred"],
        "must_have": ["quran", "bible", "surah", "gospel", "psalm", "hadith", "scripture", "verse"],
    },
    "motivation": {
        "subdomains": {
            "habits": ["habit", "routine", "discipline", "consistency", "willpower", "streak"],
            "productivity": ["procrastination", "focus", "deep work", "distraction", "time management",
                             "dopamine", "procrastinat", "overcome"],
            "mindset": ["mindset", "stoic", "stoicism", "resilience", "grit", "growth mindset"],
        },
        "keywords": ["motivat", "success", "discipline", "habit", "overcome", "hustle", "grind",
                     "productivity", "focus", "procrastinat", "willpower", "mindset", "stoic"],
        "must_have": ["procrastinat", "discipline", "stoic", "stoicism", "dopamine", "overcome"],
    },
    "technology": {
        "subdomains": {
            "AI": ["artificial intelligence", "machine learning", "chatgpt", "llm", "automation",
                   "replacing jobs", "ai model", "neural network", "deep learning"],
            "cybersecurity": ["hack", "breach", "phishing", "ransomware", "malware", "cybersecurity"],
            "programming": ["code", "programming", "developer", "software", "algorithm"],
        },
        "keywords": ["technology", "tech", "digital", "computer", "software", "hardware", "robot",
                     "automation", "algorithm", "artificial", "intelligence", "data"],
        "must_have": [],
    },
    "history": {
        "subdomains": {
            "ancient_rome": ["roman", "rome", "emperor", "colosseum", "legions", "caesar", "senate",
                             "gladiator", "byzantine"],
            "ancient": ["ancient", "archaeolog", "pharaoh", "pyramid", "medieval", "civilization",
                        "artifact", "ruin", "empire", "dynasty"],
            "war": ["war", "battle", "military", "soldier", "general", "conflict"],
        },
        "keywords": ["history", "historical", "ancient", "civilization", "empire", "king", "war",
                     "discovery", "archaeolog", "century", "dynasty", "medieval"],
        "must_have": ["archaeolog", "roman", "ancient", "pharaoh", "medieval", "colosseum"],
    },
    "psychology": {
        "subdomains": {
            "relationships": ["narciss", "gaslight", "manipulat", "toxic", "abuse", "codependent",
                              "attachment", "betrayal", "trauma bond"],
            "cognition": ["cognitive", "bias", "memory", "perception", "consciousness"],
            "behavior": ["habit", "addiction", "compulsion", "impulse", "reward"],
        },
        "keywords": ["psychology", "mental", "emotion", "behavior", "therapy", "trauma", "narciss",
                     "gaslight", "manipulat", "mind", "cognitive", "subconscious"],
        "must_have": ["narciss", "gaslight", "manipulat", "psycholog"],
    },
    "conspiracy": {
        "subdomains": {
            "cover_up": ["cover up", "suppressed", "banned", "hidden truth", "they don't want",
                         "censored", "classified", "redacted"],
            "government": ["government", "deep state", "illuminati", "nwo", "shadow government"],
        },
        "keywords": ["conspiracy", "banned", "suppressed", "hidden", "secret", "exposed",
                     "truth they hide", "cover up", "censored"],
        "must_have": [],
    },
    "finance": {
        "subdomains": {
            "investing": ["stock", "crypto", "bitcoin", "invest", "portfolio", "dividend", "etf"],
            "personal": ["debt", "budget", "savings", "passive income", "financial freedom"],
        },
        "keywords": ["money", "finance", "wealth", "invest", "income", "profit", "market",
                     "budget", "debt", "savings", "economic", "financial"],
        "must_have": [],
    },
}

# ── Caption template library — domain × intent × style ──────────────────────
# Each entry: list of templates with {TOPIC_WORD} and {ACTION} placeholders
# TOPIC_WORD = the most specific meaningful word from the topic
# ACTION = verb appropriate for the domain


def classify_topic(topic: str, script: str = "", hooks: list = None) -> dict:
    """
    Single authoritative classifier. Returns:
    {
        "domain": str,
        "subdomain": str | None,
        "intent": str,
        "topic_word": str,   # best single word for templates
        "holy_book": str,    # if spirituality domain
        "confidence": float,
    }
    """
    corpus = " ".join([
        topic.lower(),
        (script or "").lower()[:500],
        " ".join((hooks or [])).lower(),
    ])

    scores = {}
    detected_subdomain = None
    detected_subdomain_domain = None

    for domain, config in _TOPIC_TAXONOMY.items():
        score = 0

        # Check must_have (instant domain lock)
        for mh in config.get("must_have", []):
            if _kw_hit(mh, corpus):
                score += 10  # dominant boost

        # Check keywords
        for kw in config.get("keywords", []):
            if _kw_hit(kw, corpus):
                score += 1

        # Check subdomain keywords (worth more)
        for sub_name, sub_kws in config.get("subdomains", {}).items():
            sub_hits = sum(1 for kw in sub_kws if _kw_hit(kw, corpus))
            if sub_hits > 0:
                score += sub_hits * 2
                if detected_subdomain is None or sub_hits > scores.get(domain, 0):
                    detected_subdomain = sub_name
                    detected_subdomain_domain = domain

        scores[domain] = score

    best_domain = max(scores, key=lambda d: scores[d])
    confidence = scores[best_domain] / max(sum(scores.values()), 1)

    # Resolve subdomain — only if it belongs to the winning domain
    final_subdomain = None
    if detected_subdomain_domain == best_domain:
        final_subdomain = detected_subdomain

    # Extract best topic_word (most specific noun from topic)
    topic_word = _extract_topic_word(topic, best_domain, final_subdomain)

    # Resolve holy book name
    _HOLY_BOOK_NAMES = {
        "islam": "QURAN",
        "christian": "BIBLE",
        "general": "SCRIPTURE",
    }
    holy_book = "SCRIPTURE"
    if best_domain == "spirituality" and final_subdomain:
        holy_book = _HOLY_BOOK_NAMES.get(final_subdomain, "SCRIPTURE")

    # Detect intent from topic + must-have signals
    intent = _detect_intent(corpus, best_domain)

    return {
        "domain": best_domain if scores[best_domain] > 0 else "general",
        "subdomain": final_subdomain,
        "intent": intent,
        "topic_word": topic_word,
        "holy_book": holy_book,
        "confidence": round(confidence, 2),
    }



def _extract_topic_word(topic: str, domain: str, subdomain: str) -> str:
    """Pick the single most meaningful word from the topic for caption use."""
    # If subdomain exists, use its name (most specific)
    _SUBDOMAIN_DISPLAY = {
        "diabetes": "DIABETES",
        "stroke": "STROKE",
        "hypertension": "BLOOD PRESSURE",
        "heart": "HEART ATTACK",
        "kidney": "KIDNEY DISEASE",
        "cancer": "CANCER",
        "habits": "DISCIPLINE",
        "productivity": "PROCRASTINATION",
        "mindset": "STOICISM",
        "AI": "AI",
        "ancient_rome": "ROMAN EMPIRE",
        "ancient": "ANCIENT WORLD",
        "islam": "QURAN",
        "christian": "BIBLE",
    }
    if subdomain and subdomain in _SUBDOMAIN_DISPLAY:
        return _SUBDOMAIN_DISPLAY[subdomain]

    # Otherwise extract best word from topic
    _EXTRACT_SKIP = {
        "the", "a", "an", "of", "in", "on", "at", "and", "or", "for",
        "to", "by", "you", "your", "this", "that", "with", "about",
        "what", "says", "these", "never", "signs", "sign", "early",
        "first", "stop", "build", "powerful", "hidden", "real", "true",
        "warning", "warnings", "should", "ignore", "over", "into",
        "from", "will", "does", "modern", "silent", "being", "were",
        "have", "been", "most", "some", "many", "damage", "attack",
        "forever", "focus", "wisdom", "verse", "verses", "overcome",
        "replace", "replacing", "banned", "exposed", "reveals",
    }
    words = [w for w in re.sub(r"[^\w\s]", "", topic).split()
             if len(w) > 3 and w.lower() not in _EXTRACT_SKIP and not w.isdigit()]
    # Prefer later words (more specific)
    return words[-1] if words else topic.split()[-1]


def _detect_intent(corpus: str, domain: str) -> str:
    """Detect content intent from corpus."""
    _INTENT_SIGNALS = {
        "warning_threat": ["warning", "danger", "risk", "threat", "kill", "damage",
                           "destroy", "deadly", "fatal", "toxic", "dying"],
        "revelation_expose": ["truth", "real reason", "actually", "exposed", "hidden",
                              "secret", "what they", "revealed", "discover", "banned"],
        "struggle_conflict": ["struggle", "signs", "symptoms", "suffering", "pain",
                              "early", "silent", "unnoticed", "missing"],
        "urgent_action": ["stop now", "start today", "must", "immediately", "action",
                          "change now", "right now", "transform"],
        "before_after": ["before", "after", "transform", "change", "from", "to",
                         "journey", "progress", "results"],
    }
    intent_scores = {intent: sum(1 for sig in sigs if re.search(rf"\b{re.escape(sig)}\b", corpus))
                     for intent, sigs in _INTENT_SIGNALS.items()}
    best = max(intent_scores, key=intent_scores.get)
    return best if intent_scores[best] > 0 else "warning_threat"