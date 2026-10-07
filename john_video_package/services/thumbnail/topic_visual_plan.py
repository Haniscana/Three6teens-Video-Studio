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
Two routes produce "object" plans; everything else stays "people", i.e. the
existing behaviour is unchanged for health, finance, psychology, spirituality,
... and for people-centred topics ("Why do people dream?").

1. Mechanism explainers: domain == "general" topics matching a pattern
   ("how does X work", "how is X made", "inside a X") with no people/mind
   vocabulary.
2. Science/space concepts: domain in {"general", "history"} topics containing
   one term from the small _CONCEPT_CORES lexicon (wormhole, black hole, ...)
   and no people/mind vocabulary. Deliberately a lexicon, not a classifier.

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

# Science/space lexicon (canonical core). domain general/history.
# NOTE: no "illustration" query: thumbnail_query_builder._ANTI_PATTERNS filters it out.
_CONCEPT_CORES = (
    (re.compile(r"\bworm\s?holes?\b"), "wormhole"),
    (re.compile(r"\bblack holes?\b"), "black hole"),
    (re.compile(r"\bquantum\b"), "quantum"),
    (re.compile(r"\bgalax(?:y|ies)\b"), "galaxy"),
    (re.compile(r"\bnebul(?:a|ae|as)\b"), "nebula"),
    (re.compile(r"\bsupernovae?s?\b"), "supernova"),
    (re.compile(r"\bneutron stars?\b"), "neutron star"),
    (re.compile(r"\bbig bang\b"), "big bang"),
    (re.compile(r"\bdark matter\b"), "dark matter"),
    (re.compile(r"\bevent horizons?\b"), "event horizon"),
    (re.compile(r"\bsolar systems?\b"), "solar system"),
    (re.compile(r"\bexoplanets?\b"), "exoplanet"),
)
_CONCEPT_PRIMARY = ("3d render", "cosmic dark background", "space visualization")
_CONCEPT_SECONDARY = ("science", "abstract", "glowing")

# Anatomy route: "anatomy" + a body part from this small lexicon. domain general only.
# (brain/heart/body/cell stay people-treated via _PEOPLE_WORDS.)
_ANATOMY_RE = re.compile(r"\banatomy\b")
_BODY_PARTS = re.compile(
    r"\b(nose|ear|eye|tongue|teeth|tooth|skin|lungs?|kidneys?|liver|stomach|spine|skull|"
    r"throat|knee|shoulder|hand|foot|jaw|sinus(?:es)?)\b")
_ANATOMY_PRIMARY = ("anatomy", "anatomy 3d render", "anatomical model", "cross section")
_ANATOMY_SECONDARY = ("medical 3d", "anatomy dark background", "anatomy model close up")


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
    if domain in ("general", "history"):
        _low = (topic or "").lower()
        if not (set(re.findall(r"\w+", _low)) & _PEOPLE_WORDS):
            for _pat, _core in _CONCEPT_CORES:
                if _pat.search(_low):
                    return {
                        "kind": "object",
                        "subtype": "concept",
                        "core": _core,
                        "primary": [_core] + [f"{_core} {s}" for s in _CONCEPT_PRIMARY],
                        "secondary": [f"{_core} {s}" for s in _CONCEPT_SECONDARY],
                    }
    if domain in ("general", "health"):
        _low = (topic or "").lower()
        if _ANATOMY_RE.search(_low):
            _m = _BODY_PARTS.search(_low)
            if _m:
                _core = f"{_m.group(1)} anatomy"
                return {
                    "kind": "object",
                    "subtype": "concept",
                    "core": _core,
                    "primary": [f"{_m.group(1)} {q}" for q in _ANATOMY_PRIMARY],
                    "secondary": [f"{_m.group(1)} {q}" for q in _ANATOMY_SECONDARY],
                }
    return {"kind": "people", "subtype": "", "core": "", "primary": [], "secondary": []}