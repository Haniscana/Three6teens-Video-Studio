"""
retention_mode_enforcer.py
──────────────────────────
Retention-focused transformer for the script BODY only.
Assumes the hook has already been stripped before transform() is called.

Modes
─────
  educational  — lecture-style prose; definitions and structured explanations
  factual      — data-heavy or list-based; minimal narrative tension
  narrative    — already story-driven; light-touch enhancement only

Pipeline integration
────────────────────
  body = vault.strip_hook(raw_script)
  body = retention.transform(body, topic)        # ← this module
  enhanced_body = engine.rewrite(body, topic, strategy=strategy)
  final_script = vault.reattach(enhanced_body)
"""

import re
import logging
from typing import List, Tuple

logger = logging.getLogger(__name__)

# ── Detection keyword sets ────────────────────────────────────────────────────

_EDUCATIONAL_PATTERNS = [
    r'\b(is defined as|is a condition|refers to|is known as|by definition)\b',
    r'\b(in medicine|in science|the term|medically speaking|clinically)\b',
    r'\b(there are \d+ (types|stages|phases|categories|forms))\b',
    r'\b(first[\s,]+second[\s,]+third|step one|step two|step three)\b',
]

_FACTUAL_PATTERNS = [
    r'\b(studies show|research (shows|suggests|indicates|found)|according to|data shows)\b',
    r'\b(percent|per cent|percentage|statistics|statistically)\b',
    r'\b(\d+[\s]?(million|billion|thousand)|in \d{4}|since \d{4})\b',
    r'\b(the (main|primary|key|major) (cause|reason|factor|effect)s? (is|are))\b',
]

_NARRATIVE_PATTERNS = [
    r'\b(imagine|picture this|here\'s the thing|what if|think about)\b',
    r'\b(most people (never|don\'t|won\'t|can\'t)|nobody talks about)\b',
    r'\b(the truth is|the reality is|here\'s what really|turns out)\b',
]

# ── Curiosity trigger templates ───────────────────────────────────────────────

_CURIOSITY_TRIGGERS = [
    "But here's what most people never stop to consider —",
    "And this is where it gets interesting.",
    "What most people don't realise is —",
    "Here's the part that changes everything.",
    "But there's a layer to this most people miss —",
]

# ── Sentence splitter ─────────────────────────────────────────────────────────

_SENTENCE_SPLIT_RE = re.compile(r'(?<=[.!?])\s+(?=[A-Z])')

MAX_CURIOSITY_INJECTIONS = 3
MAX_LAYER_REVEALS        = 3


class RetentionModeEnforcer:
    """
    Transforms a script body for maximum retention.

    Public API
    ──────────
        enforcer = RetentionModeEnforcer()
        body = enforcer.transform(body, topic)
    """

    # ── Public API ─────────────────────────────────────────────────────────────

    def transform(self, script: str, topic: str) -> str:
        """
        Detect mode and apply the appropriate retention transformation.

        Parameters
        ──────────
        script : script body with hook already stripped
        topic  : used for logging and future profile extensions

        Returns
        ───────
        Transformed body string.
        """
        if not script or not script.strip():
            return script

        mode = self._detect_mode(script)
        logger.info(f"🎯 RetentionModeEnforcer | mode={mode} | topic='{topic}'")

        if mode == "educational":
            script = self._convert_educational_to_narrative(script)
        elif mode == "factual":
            script = self._inject_curiosity_layers(script)
        # narrative mode: apply light-touch curiosity injection only
        else:
            script = self._inject_curiosity_triggers(script, max_injections=1)

        return script

    # ── Mode detection ─────────────────────────────────────────────────────────

    def _detect_mode(self, script: str) -> str:
        """
        Score the script against three mode profiles using multi-pattern heuristics.
        Returns the mode with the highest match count.
        """
        scores = {
            "educational": self._count_matches(script, _EDUCATIONAL_PATTERNS),
            "factual":     self._count_matches(script, _FACTUAL_PATTERNS),
            "narrative":   self._count_matches(script, _NARRATIVE_PATTERNS),
        }
        dominant = max(scores, key=scores.get)

        # Require at least one match; fall back to factual as the safer default
        if scores[dominant] == 0:
            return "factual"

        logger.debug(f"   Mode scores: {scores} → {dominant}")
        return dominant

    @staticmethod
    def _count_matches(text: str, patterns: List[str]) -> int:
        total = 0
        for pat in patterns:
            total += len(re.findall(pat, text, flags=re.IGNORECASE))
        return total

    # ── Educational → narrative conversion ────────────────────────────────────

    def _convert_educational_to_narrative(self, script: str) -> str:
        """
        Convert lecture-style paragraphs into layered reveals:
          hint → delay → reveal.

        Strategy
        ────────
        1. Replace definitional sentence openers with curiosity-gap framing.
        2. Split dense explanatory paragraphs into 2-3 sentence reveals.
        3. Inject up to MAX_LAYER_REVEALS narrative bridges between reveals.
        """
        script = self._reframe_definitions(script)
        script = self._layer_paragraphs(script)
        return script

    def _reframe_definitions(self, script: str) -> str:
        """Replace flat definitional openers with curiosity-gap equivalents."""
        replacements: List[Tuple[str, str]] = [
            (r'\b(is defined as)\b',           "works in a way most people find surprising —"),
            (r'\b(is a condition (where|that))\b', "starts in a way most people never notice —"),
            (r'\b(refers to)\b',               "is something worth understanding properly —"),
            (r'\b(is known as)\b',              "goes by a name, but the name hides what's really happening —"),
            (r'\b(by definition,?)\b',          "at its core —"),
            (r'\b(in medicine,?)\b',            "in the real world,"),
            (r'\b(clinically (speaking,?|,))\b', "in practice,"),
        ]
        for pattern, replacement in replacements:
            script = re.sub(pattern, replacement, script, count=1, flags=re.IGNORECASE)
        return script

    def _layer_paragraphs(self, script: str) -> str:
        """
        Break dense paragraphs (>4 sentences) into hint → delay → reveal structure.
        Injects a narrative bridge phrase between the first sentence (hint)
        and the remainder (reveal). Limited to MAX_LAYER_REVEALS applications.
        """
        paragraphs = script.split("\n\n")
        result = []
        reveals_applied = 0

        for para in paragraphs:
            para = para.strip()
            if not para:
                continue

            sentences = _SENTENCE_SPLIT_RE.split(para)

            if len(sentences) > 3 and reveals_applied < MAX_LAYER_REVEALS:
                hint    = sentences[0]
                bridge  = "Here's what that actually means —"
                reveal  = " ".join(sentences[1:])
                result.append(f"{hint}\n\n{bridge}\n\n{reveal}")
                reveals_applied += 1
            else:
                result.append(para)

        logger.debug(f"   Layer reveals applied: {reveals_applied}")
        return "\n\n".join(result)

    # ── Factual → curiosity-layered conversion ─────────────────────────────────

    def _inject_curiosity_layers(self, script: str) -> str:
        """
        For data-heavy / factual scripts:
        1. Insert a curiosity trigger before sentences that present key findings.
        2. Cap insertions at MAX_CURIOSITY_INJECTIONS.
        """
        return self._inject_curiosity_triggers(script, max_injections=MAX_CURIOSITY_INJECTIONS)

    # ── Shared: curiosity trigger insertion ────────────────────────────────────

    def _inject_curiosity_triggers(self, script: str, max_injections: int = MAX_CURIOSITY_INJECTIONS) -> str:
        """
        Insert curiosity triggers before sentences that match high-value transition
        patterns (findings, contrasts, implications). Paragraph-aware: triggers are
        injected as new paragraphs, not mid-sentence.

        Limited to max_injections total insertions.
        """
        # Patterns that signal a sentence worth amplifying
        trigger_re = re.compile(
            r'(?:^|\n)((?:(?:studies show|research (?:shows|suggests|found)|'
            r'according to|data shows|the result|the impact|'
            r'however[,\s]|but in practice|on the other hand)[^.!?]*[.!?]))',
            re.IGNORECASE | re.MULTILINE,
        )

        injections = 0
        trigger_cycle = iter(_CURIOSITY_TRIGGERS)

        def _replacer(m: re.Match) -> str:
            nonlocal injections
            if injections >= max_injections:
                return m.group(0)
            try:
                trigger = next(trigger_cycle)
            except StopIteration:
                return m.group(0)
            injections += 1
            return f"\n\n{trigger}\n\n{m.group(1)}"

        result = trigger_re.sub(_replacer, script)
        logger.debug(f"   Curiosity triggers injected: {injections}")
        return result