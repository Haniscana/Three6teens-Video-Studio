"""
variant_generator.py  (redesigned)
────────────────────────────────────
Generates body variants and selects the best one.
The hook is NEVER included in variants — it is reattached after selection
by the pipeline via HookVault.reattach().

Changes from original
─────────────────────
• VariantGenerator operates on the body, not the full script.
• Three genuinely different rewrite strategies replace the old
  "append ' urgency'" hack.
• ScriptScorer no longer depends on lines[0] being the hook — it scores
  body quality independently.
• BestScriptSelector is unchanged in interface but now correctly scores bodies.
"""

import re
import logging
from typing import List, Tuple, Dict

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────────────────────
# Variant strategies
# ──────────────────────────────────────────────────────────────────────────────

class _StrategyBase:
    """Minimal base for body rewrite strategies."""
    name = "base"

    def apply(self, body: str, topic: str) -> str:
        return body


class _StrategyNeutral(_StrategyBase):
    """Keep body as-is after viral engine pass (baseline variant)."""
    name = "neutral"

    def apply(self, body: str, topic: str) -> str:
        return body


class _StrategyUrgency(_StrategyBase):
    """
    Increase perceived urgency by strengthening consequence language.
    Avoids over-fragmentation — operates at the paragraph level.
    """
    name = "urgency"

    _CONSEQUENCE_PATTERNS = [
        (re.compile(r'\bcan lead to\b', re.IGNORECASE),       "can directly cause"),
        (re.compile(r'\bmay result in\b', re.IGNORECASE),     "often results in"),
        (re.compile(r'\bsomething to consider\b', re.IGNORECASE), "something that demands immediate attention"),
        (re.compile(r'\bit is important to\b', re.IGNORECASE), "it is critical to"),
        (re.compile(r'\byou might want to\b', re.IGNORECASE), "you need to"),
    ]

    def apply(self, body: str, topic: str) -> str:
        for pattern, replacement in self._CONSEQUENCE_PATTERNS:
            body = pattern.sub(replacement, body, count=2)
        return body


class _StrategyCuriosity(_StrategyBase):
    """
    Increase curiosity by converting declarative statements into
    open loops where the LLM's natural structure allows it.
    """
    name = "curiosity"

    _CURIOSITY_PATTERNS = [
        (re.compile(r'\bmost people don\'t know\b', re.IGNORECASE),
         "here's what most people have never been told about"),
        (re.compile(r'\bthe answer is\b', re.IGNORECASE),
         "the answer — which surprises most people — is"),
        (re.compile(r'\bsimply put,\b', re.IGNORECASE),
         "here's the version no one simplified for you —"),
        (re.compile(r'\bin summary\b', re.IGNORECASE),
         "so what does all of this actually mean"),
    ]

    def apply(self, body: str, topic: str) -> str:
        for pattern, replacement in self._CURIOSITY_PATTERNS:
            body = pattern.sub(replacement, body, count=2)
        return body


# ──────────────────────────────────────────────────────────────────────────────
# Variant generator
# ──────────────────────────────────────────────────────────────────────────────

class VariantGenerator:
    """
    Generates three body variants using distinct strategies.
    Each variant is a tuple of (strategy_name, body_text).

    Usage
    ─────
        gen = VariantGenerator(viral_engine)
        variants = gen.generate(body, topic)
        # variants: List[Tuple[str, str]] — (name, body)
    """

    _STRATEGIES = [
        _StrategyNeutral(),
        _StrategyUrgency(),
        _StrategyCuriosity(),
    ]

    def __init__(self, viral_engine):
        self.viral_engine = viral_engine

    def generate(
        self,
        body: str,
        topic: str,
        strategy: Dict = None,
    ) -> List[Tuple[str, str]]:
        """
        Returns a list of (strategy_name, enhanced_body) tuples.
        The viral engine enhancement is applied first, then each
        strategy applies its own additional pass.
        """
        base_body = self.viral_engine.rewrite(body, topic, strategy=strategy)

        variants = []
        for strat in self._STRATEGIES:
            variant_body = strat.apply(base_body, topic)
            variants.append((strat.name, variant_body))
            logger.debug(f"  Variant '{strat.name}': {len(variant_body.split())} words")

        return variants


# ──────────────────────────────────────────────────────────────────────────────
# Script scorer (body-aware)
# ──────────────────────────────────────────────────────────────────────────────

class ScriptScorer:
    """
    Scores a script BODY (hook already stripped) for retention quality.

    Scoring dimensions
    ──────────────────
    Emotional language    : 0–20 pts
    Question density      : 0–20 pts
    Pattern interrupts    : 0–20 pts
    Word count range      : 0–20 pts
    Paragraph variety     : 0–10 pts
    Avoid overuse signals : 0–10 pts  (negative signals)

    Max: 100 pts
    """

    _EMOTIONAL_WORDS = [
        "risk", "hidden", "truth", "mistake", "danger", "warning",
        "secret", "critical", "urgent", "fail", "wrong", "surprising",
        "shocking", "most people", "nobody tells", "never told",
    ]
    _INTERRUPT_SIGNALS = [
        "but here", "wait —", "⚠️", "here's what", "now think",
        "the part no one", "what most people",
    ]
    _OVERUSE_SIGNALS = [
        "did you know",  # generic opener
        "as i mentioned earlier",  # self-referential
        "in this video",  # meta-narration
        "today we will be",  # weak opener pattern
    ]

    def score(self, body: str) -> Dict:
        if not body.strip():
            return {"score": 0, "breakdown": {}}

        bl = body.lower()
        word_count = len(body.split())
        paragraphs = [p for p in body.split("\n\n") if p.strip()]

        # Emotional language (up to 20 pts, 2 pts per word, capped)
        emotional_hits = sum(1 for w in self._EMOTIONAL_WORDS if w in bl)
        emotional_score = min(20, emotional_hits * 2)

        # Question density (up to 20 pts)
        questions = body.count("?")
        question_score = min(20, questions * 5)

        # Pattern interrupt signals (up to 20 pts)
        interrupt_hits = sum(1 for s in self._INTERRUPT_SIGNALS if s in bl)
        interrupt_score = min(20, interrupt_hits * 5)

        # Word count range (up to 20 pts)
        if 200 < word_count < 1200:
            wc_score = 20
        elif 100 < word_count <= 200 or 1200 <= word_count < 1800:
            wc_score = 10
        else:
            wc_score = 0

        # Paragraph variety (up to 10 pts) — reward varied lengths
        if len(paragraphs) >= 3:
            lengths = [len(p.split()) for p in paragraphs]
            variance = max(lengths) - min(lengths)
            pv_score = min(10, variance // 5)
        else:
            pv_score = 0

        # Overuse penalty (up to -10 pts)
        overuse_hits = sum(1 for s in self._OVERUSE_SIGNALS if s in bl)
        overuse_penalty = min(10, overuse_hits * 5)

        total = (
            emotional_score + question_score + interrupt_score
            + wc_score + pv_score - overuse_penalty
        )

        breakdown = {
            "emotional": emotional_score,
            "questions": question_score,
            "interrupts": interrupt_score,
            "word_count": wc_score,
            "paragraph_variety": pv_score,
            "overuse_penalty": -overuse_penalty,
        }

        return {"score": max(0, total), "breakdown": breakdown}


# ──────────────────────────────────────────────────────────────────────────────
# Best script selector
# ──────────────────────────────────────────────────────────────────────────────

class BestScriptSelector:
    """
    Selects the best body variant by score.

    Usage
    ─────
        selector = BestScriptSelector(ScriptScorer())
        best_name, best_body, best_score = selector.select(variants)
    """

    def __init__(self, scorer: ScriptScorer):
        self.scorer = scorer

    def select(
        self,
        variants: List[Tuple[str, str]],
    ) -> Tuple[str, str, int]:
        """
        Parameters
        ──────────
        variants : list of (strategy_name, body_text) from VariantGenerator

        Returns
        ───────
        (strategy_name, best_body, score)
        """
        best_name  = None
        best_body  = None
        best_score = -1

        for name, body in variants:
            result = self.scorer.score(body)
            s = result["score"]
            logger.debug(f"  Variant '{name}': score={s} | {result.get('breakdown', {})}")
            if s > best_score:
                best_score = s
                best_body  = body
                best_name  = name

        logger.info(f"✅ BestScriptSelector: chose '{best_name}' (score={best_score})")
        return best_name, best_body, best_score