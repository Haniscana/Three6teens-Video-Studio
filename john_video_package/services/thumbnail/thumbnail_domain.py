# thumbnail_domain.py
"""
Canonical domain vocabulary + target-expression mapping for Phase-1 scoring.

Why this exists
---------------
The repo uses several domain vocabularies (topic_classifier: technology /
spirituality / psychology / conspiracy; image_pipeline thresholds: tech / ai /
theology / medical; semantic profiles: religion / science / politics /
philosophy ...). A lookup with a missing key silently fell back to "general"
or even "motivation". canonical_domain() collapses every known spelling to one
small set, and logs once when it meets a name it does not recognise.

Scope: used by the new v2 scoring path only. Wiring the same helper into the
older tables is Phase 0, step 0.2.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Iterable, List, Optional

logger = logging.getLogger(__name__)

CANONICAL_DOMAINS = (
    "health", "finance", "tech", "history", "spirituality", "psychology",
    "motivation", "education", "crime", "conspiracy", "documentary",
    "entertainment", "politics", "general",
)

_ALIASES: Dict[str, str] = {
    "medical": "health", "medicine": "health", "fitness": "health",
    "technology": "tech", "ai": "tech", "science": "tech",
    "programming": "tech", "cybersecurity": "tech",
    "religion": "spirituality", "theology": "spirituality",
    "islam": "spirituality", "christian": "spirituality",
    "productivity": "motivation", "habits": "motivation",
    "philosophy": "psychology", "mental_health": "psychology",
    "storytelling": "entertainment",
    "economics": "finance", "business": "finance",
}

_warned = set()


def canonical_domain(name: Optional[str]) -> str:
    key = (name or "general").strip().lower()
    if key in CANONICAL_DOMAINS:
        return key
    if key in _ALIASES:
        return _ALIASES[key]
    if key not in _warned:
        _warned.add(key)
        logger.warning("thumbnail_domain: unknown domain %r -> 'general'", name)
    return "general"


# ---- Hook intent / emotion -> expressions a matching face should show -------
# Expression labels are the ones expression_analyzer produces:
#   surprise, fear, concern, joy, serious, intrigue
_INTENT_TO_EXPR = (
    ("warning", ["fear", "surprise"]),
    ("threat", ["fear", "surprise"]),
    ("reveal", ["surprise", "intrigue"]),
    ("expose", ["surprise", "intrigue"]),
    ("struggle", ["concern", "fear"]),
    ("conflict", ["concern", "serious"]),
    ("urgent", ["serious", "surprise"]),
    ("action", ["serious", "joy"]),
    ("before", ["joy", "surprise"]),
    ("after", ["joy", "surprise"]),
)
_EMOTION_TO_EXPR = (
    ("fear", "fear"), ("shock", "surprise"), ("surpris", "surprise"),
    ("curios", "intrigue"), ("mystery", "intrigue"), ("intrigu", "intrigue"),
    ("anger", "serious"), ("urgen", "serious"), ("determin", "serious"),
    ("concern", "concern"), ("worr", "concern"), ("sad", "concern"),
    ("anxi", "concern"), ("hope", "joy"), ("joy", "joy"), ("happ", "joy"),
    ("excit", "joy"),
)
DEFAULT_TARGET_EXPRESSIONS = ["surprise", "fear", "intrigue"]


def target_expressions(builder_result: Optional[Dict[str, Any]]) -> List[str]:
    """Expressions that would suit this video's hook emotion, best first."""
    br = builder_result or {}
    if br.get("subject_kind") == "object":
        return []  # object/mechanism topics: no expression to match
    out: List[str] = []

    def _add(items: Iterable[str]) -> None:
        for e in items:
            if e not in out:
                out.append(e)

    emo = br.get("emotion_keywords") or []
    emo_text = " ".join(str(e).lower() for e in emo) if isinstance(emo, (list, tuple)) else str(emo).lower()
    for needle, expr in _EMOTION_TO_EXPR:
        if needle in emo_text:
            _add([expr])

    intent = str(br.get("search_intent") or br.get("intent") or "").lower()
    for needle, exprs in _INTENT_TO_EXPR:
        if needle in intent:
            _add(exprs)

    return out or list(DEFAULT_TARGET_EXPRESSIONS)
