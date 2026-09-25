# topic_visual_plan.py
"""
Decides WHAT KIND of picture a topic needs before any query is written.

Problem this fixes
------------------
Every query template in ThumbnailQueryBuilder assumes a people/emotion story
(shocked faces, victory fist pumps, gym scenes). For a mechanism explainer such
as "How does a washing machine work?" that produced athletes and alarm clocks,
and the semantic layer's "general -> motivation" fallback made it worse.

Scope (deliberately narrow)
---------------------------
Only domain == "general" topics that match a *mechanism explainer* pattern
("how does X work", "how is X made", "inside a X") and contain no people/mind
vocabulary are classified as "object". Everything else stays "people", i.e. the
existing behaviour is unchanged for health, finance, psychology, spirituality,
history, ... and for people-centred general topics ("Why do people dream?").

For "object" topics the plan is literal, photographable scenes of the subject
itself: "washing machine", "washing machine close up", "washing machine inside".
"""
from __future__ import annotations

import re
from typing import Dict, List

_MECHANISM_PATTERNS = (
    re.compile(r"^\s*how\s+(?:does|do|did|is|are|can)\s+(?P<x>.+?)\s+"
               r"(?:work|works|working|function|functions|made|built|produced|manufactured|"
               r"form|forms|formed|happen|happens|occur|occurs|grow|grows|develop|develops)"
               r"\s*\??\s*$", re.I),
    re.compile(r"^\s*how\s+(?P<x>.+?)\s+(?:works|functions|forms|form)\s*\??\s*$", re.I),
    re.compile(r"^\s*inside\s+(?P<x>.+?)\s*\??\s*$", re.I),
)

# Topics about people / minds / feelings keep the emotion-and-face treatment.
_PEOPLE_WORDS = frozenset(
    "people person human humans man men woman women kid kids child children baby babies "
    "brain mind sleep dream dreams dreaming feel feeling feelings emotion emotions love fear "
    "anxiety memory habit habits relationship relationships body bodies cell cells "
    "heart disease doctor patient".split()
)

_ARTICLES = frozenset("a an the your my our their this that".split())

# Literal, photographable scene templates. {x} = the subject itself.
# "device" = how something works; "process" = how something is made.
_TEMPLATES = {
    "device": (
        ("{x}", "{x} close up", "{x} inside", "{x} detail", "{x} in action", "{x} dramatic lighting"),
        ("{x} macro", "modern {x}", "person using {x}", "{x} in use", "{x} interior"),
    ),
    "process": (
        ("{x}", "{x} production", "{x} factory", "{x} manufacturing process", "{x} close up",
         "{x} dramatic lighting"),
        ("worker {x} factory", "{x} raw material", "{x} industrial", "{x} macro", "{x} production line"),
    ),
}
_PROCESS_VERBS = re.compile(r"\b(?:made|built|produced|manufactured)\b", re.I)


def core_subject(topic: str) -> str:
    """'How does a washing machine work?' -> 'washing machine'."""
    t = (topic or "").strip()
    for pat in _MECHANISM_PATTERNS:
        m = pat.match(t)
        if m:
            t = m.group("x")
            break
    words = re.sub(r"[^\w\s'-]", " ", t.lower()).split()
    while words and words[0] in _ARTICLES:
        words.pop(0)
    return " ".join(words[:4]).strip()


def is_mechanism_explainer(topic: str) -> bool:
    t = (topic or "").strip()
    if not any(p.match(t) for p in _MECHANISM_PATTERNS):
        return False
    words = set(re.sub(r"[^\w\s]", " ", t.lower()).split())
    return not (words & _PEOPLE_WORDS)


def plan_visuals(topic: str, script: str = "", domain: str = "general") -> Dict:
    """
    Returns {"kind": "object"|"people", "core": str, "primary": [...], "secondary": [...]}.
    "people" plans carry empty query lists: the caller keeps its own generators.
    """
    if domain == "general" and is_mechanism_explainer(topic):
        core = core_subject(topic)
        if core:
            subtype = "process" if _PROCESS_VERBS.search(topic or "") else "device"
            prim, sec = _TEMPLATES[subtype]
            return {
                "kind": "object",
                "subtype": subtype,
                "core": core,
                "primary": [q.format(x=core) for q in prim],
                "secondary": [q.format(x=core) for q in sec],
            }
    return {"kind": "people", "subtype": "", "core": "", "primary": [], "secondary": []}