"""
thumbnail_caption_generator — content-signal extraction utility.

NOTE: this module previously also contained a full, independent
caption-generation pipeline (generate_thumbnail_text and its helpers).
That pipeline had no runtime caller anywhere in the codebase and has been
removed as dead code (see repository refactor: thumbnail-text ownership
migration). The single live runtime authority for on-thumbnail text is
professional_thumbnail_engine.HookEngine.

This module's only remaining responsibility is boolean content-signal
extraction (is_warning / is_urgency / is_hidden_truth / ...), consumed by
typography_intelligence_engine.TypographyIntelligenceEngine to choose
headline/badge *strategy* — it does not produce any text itself.
"""

from typing import Dict, List, Optional, Union
import re

# Signal extraction (unchanged — live dependency of TypographyIntelligenceEngine)

_NEGATION_PATTERNS = [
    r"\bnot\b", r"\bnever\b", r"\bwrong\b", r"\bmyth\b", r"\blie\b",
    r"\bfalse\b", r"\bactually\b", r"\bcontrary\b", r"\bopposite\b",
]
_WARNING_PATTERNS = [
    r"\bdanger\b", r"\brisk\b", r"\bwarning\b", r"\bharm\b", r"\btoxic\b",
    r"\bkill\b", r"\bdead\b", r"\bfatal\b", r"\bserious\b", r"\bcrisis\b",
    r"\bsymptom\b", r"\bsign\b", r"\bdisease\b",
]
_MISTAKE_PATTERNS = [
    r"\bmistake\b", r"\berror\b", r"\bwrong\b", r"\bavoid\b", r"\bstop\b",
    r"\bquit\b", r"\bstop doing\b", r"\bstop eating\b",
]
_HIDDEN_PATTERNS = [
    r"\bsecret\b", r"\bhidden\b", r"\bthey don.t\b", r"\bnobody tells\b",
    r"\bunknown\b", r"\bundiscovered\b", r"\bcover.?up\b",
]
_URGENCY_PATTERNS = [
    r"\bimmediately\b", r"\bright now\b", r"\btoday\b", r"\bbefore it.s too late\b",
    r"\basap\b", r"\burgent\b", r"\bnow\b", r"\bdeadline\b", r"\btime is\b",
]
_SURPRISE_PATTERNS = [
    r"\bsurpris\b", r"\bshock\b", r"\bunbeliev\b", r"\bstunning\b",
    r"\bwho knew\b", r"\bturns out\b", r"\bno one expected\b",
]


def _flag(corpus: str, patterns: List[str]) -> bool:
    return any(re.search(p, corpus) for p in patterns)


def _extract_signals(topic: str, script: str, corpus: str) -> Dict[str, bool]:
    return {
        "is_warning":       _flag(corpus, _WARNING_PATTERNS),
        "is_misconception": _flag(corpus, _NEGATION_PATTERNS),
        "is_hidden_truth":  _flag(corpus, _HIDDEN_PATTERNS),
        "is_mistake_based": _flag(corpus, _MISTAKE_PATTERNS),
        "is_urgency":       _flag(corpus, _URGENCY_PATTERNS),
        "is_surprise":      _flag(corpus, _SURPRISE_PATTERNS),
    }


# Specific-caption selection - single authority for "is this text generic?"
import importlib
from collections import Counter

_CAPTION_STOP = frozenset(
    "a an the of in on at and or for to by you your this that with about what "
    "is are was were be been it its as from into than then them they their how "
    "why who when where which will would can could should do does did not no but if so".split()
)
_CAPTION_FILLER = frozenset(
    "explained explain guide complete ultimate introduction intro overview basics "
    "simple simply everything full tutorial lesson".split()
)
_CAPTION_BLAND = frozenset(
    ("important different between through because without around another really actually "
     "something everything function functions process understanding information "
     "structures structure system systems called during within inside outside imagine "
     "consider example human sometimes already together specific critical crucial "
     "essential various multiple several directly responsible including involved known "
     "often becomes things thoughts thinking working "
     "actually understand explore journey").split()
)
_GENERIC_CAPTION_RE = re.compile(
    r"myth\s*(?:vs\.?|versus|or)\s*truth|they\s+lied\s+about|stop\s+ignoring|"
    r"shocking\s+(?:truth|reality)|the\s+truth\s+about|what\s+they\s+don.?t\s+(?:want|tell)|"
    r"what\s+nobody\s+(?:tells|explains|talks)|you\s+won.?t\s+believe|must\s+(?:see|watch)|"
    r"watch\s+this|secret\s+revealed|silent\s+\w+\s+damage|everything\s+you\s+need\s+to\s+know|"
    r"changes\s+everything|explained\s+simply|(?:you|we)\s+need\s+to\s+(?:know|see)|"
    r"(?:complete|ultimate|full|definitive)[\s\-]+guide",
    re.IGNORECASE,
)


def _stem(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


def _content_words(text: str) -> set:
    return {
        _stem(w) for w in re.findall(r"[a-z0-9']+", str(text or "").lower())
        if len(w) > 3 and w not in _CAPTION_STOP
    }


def _distinct_script_words(script: str, limit: int = 60) -> set:
    counts = Counter(
        _stem(w) for w in re.findall(r"[a-z0-9']+", str(script or "").lower())
        if len(w) > 3 and w not in _CAPTION_STOP
    )
    return {w for w, n in counts.most_common(limit) if n >= 2}


def _clean_caption(raw) -> str:
    s = str(raw or "").strip().strip("\"'`*")
    s = re.sub(r"^(?:option\s*\d+|\d+)\s*[:.)\-]\s*", "", s, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", s).strip().upper()


def _headline_from(text, max_words: int = 6) -> str:
    """Title/hook -> headline. Keeps only a clean clause; never truncates mid-sentence."""
    s = re.split(r"\s[|\u2013\u2014-]\s|[:?!.]", str(text or ""), maxsplit=1)[0]
    s = re.sub(r"\s+", " ", s).strip(" \"'`*-")
    return s if 2 <= len(s.split()) <= max_words else ""


def is_generic_caption(caption, topic: str = "", script: str = "") -> bool:
    """True for template text ('THEY LIED ABOUT X'), dangling text ('... ABOUT THE'),
    or text that names nothing from this video's topic/script."""
    t = _clean_caption(caption)
    words = t.split()
    if len(words) < 2 or len(words) > 8:
        return True
    if _GENERIC_CAPTION_RE.search(t):
        return True
    _last = words[-1].lower().strip(".,;:!?")
    if _last in _CAPTION_STOP or re.search(r"(?:'s|'re|'ll|'ve|'d|n't)$", _last):
        return True                      # dangling fragment ("... ABOUT THE", "... WHAT'S")
    ref = _content_words(topic) | _distinct_script_words(script)
    if ref and not (_content_words(t) & ref):
        return True
    return False


def _overlaps_title(caption, title) -> bool:
    """True if the caption is the title, a leading fragment of it, or mostly the same words."""
    _n = lambda s: " ".join(re.findall(r"[a-z0-9]+", str(s or "").lower()))
    nc, nt = _n(caption), _n(title)
    if not nc or not nt:
        return False
    if nt.startswith(nc) or nc.startswith(nt):
        return True
    c, t = _content_words(caption), _content_words(title)
    return bool(c and t) and len(c & t) / len(c | t) >= 0.7

def pick_specific_caption(candidates, topic: str, script: str = "", titles=None, hooks=None,
                          final_title: str = ""):
    """Best non-generic on-thumbnail caption from script-agent candidates, then
    agent titles/hooks that are already headline-short. Returns None if none qualify.
    A caption that is, starts like, or mostly repeats `final_title` is skipped."""
    pool = []
    for c in candidates or []:
        t = _clean_caption(c)
        if t:
            pool.append((t, 1.5))          # the script agent's own picks get priority
    for src in (titles or []), (hooks or []):
        for item in src:
            item = item.get("text") if isinstance(item, dict) else item
            h = _headline_from(item)
            if h:
                pool.append((h.upper(), 0.0))

    anchor = _content_words(topic)
    distinct = _distinct_script_words(script)
    best, best_score = None, 0.0
    for text, bonus in pool:
        if is_generic_caption(text, topic, script):
            continue
        if final_title and _overlaps_title(text, final_title):
            continue
        cw = _content_words(text)
        n = len(text.split())
        score = (2.0 * len(cw & anchor) + 1.0 * len(cw & distinct)
                 + (1.0 if re.search(r"\d", text) else 0.0)
                 + (1.0 if 3 <= n <= 6 else 0.0) + bonus)
        if score > best_score:
            best, best_score = text, score
    return best
def build_topic_caption(topic: str, script: str = ""):
    """Deterministic last resort: '<TOPIC KEY PHRASE>: <2 distinctive script terms>'."""
    words = [w for w in re.sub(r"[^\w\s'-]", " ", str(topic or "")).split()
             if w.lower() not in _CAPTION_FILLER]
    while words and words[0].lower() in _CAPTION_STOP:
        words.pop(0)
    while words and words[-1].lower() in _CAPTION_STOP:
        words.pop()
    key = words[:6]
    if not key:
        return None
    key_stems = {_stem(w.lower()) for w in key}
    counts = Counter(
        w for w in re.findall(r"[a-z]+", str(script or "").lower())
        if len(w) >= 8 and w not in _CAPTION_STOP and w not in _CAPTION_BLAND
        and not re.search(r"(?:ed|ing|ly)$", w) and _stem(w) not in key_stems
    )
    extras = [w.upper() for w, n in counts.most_common(6) if n >= 3][:2]
    while extras and len(key) + 2 * len(extras) > 8:      # keep the whole line <= 8 words
        extras.pop()
    head = " ".join(key).upper()
    return f"{head}: {' & '.join(extras)}" if extras else head


def _load_hook_engine():
    for path in ("john_video_package.services.video.professional_thumbnail_engine",
                 "professional_thumbnail_engine",
                 "services.video.professional_thumbnail_engine"):
        try:
            return importlib.import_module(path).HookEngine
        except Exception:
            continue
    raise ImportError("HookEngine not importable from any known module path")



# thumbnail_caption_generator.py ── 2/2 ── REPLACE the whole function generate_thumbnail_text
def generate_thumbnail_text(
    topic: str,
    script: str,
    hooks: Optional[List] = None,
    debug: bool = False,
    llm_candidates: Optional[List[str]] = None,
    title: str = "",
    user_caption: Optional[str] = None,
    script_thumbnail_candidates: Optional[List[str]] = None,
) -> Union[str, Dict]:
    """
    On-thumbnail text. Never raises.
    Order: explicit user caption -> script-agent / LLM candidates (specific ones only)
    -> HookEngine (if importable AND non-generic) -> topic/script-derived caption.
    """
    if user_caption and str(user_caption).strip():
        return str(user_caption).strip().upper()

    hook_texts = [h.get("text") if isinstance(h, dict) else h for h in (hooks or [])]

    if not debug:
        picked = pick_specific_caption(
            list(script_thumbnail_candidates or []) + list(llm_candidates or []),
            topic, script,
            titles=[title] if title else None,
            hooks=hook_texts,
        )
        if picked:
            return picked

    try:
        HookEngine = _load_hook_engine()
        # Plain-string hooks are agent SENTENCES; HookEngine would cut them to 5 words
        # (a fragment). Only HookEngine-shaped dict hooks are passed through.
        normalized_hooks = [h for h in (hooks or []) if isinstance(h, dict)] or None
        out = HookEngine.generate_thumbnail_text(
            topic, script, hooks=normalized_hooks, debug=debug,
        )
        if debug or (isinstance(out, str) and not is_generic_caption(out, topic, script)):
            return out
    except Exception:
        pass

    return build_topic_caption(topic, script) or str(topic or "").upper()[:40]