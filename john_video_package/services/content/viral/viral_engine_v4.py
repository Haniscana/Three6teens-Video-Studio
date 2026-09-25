"""
viral_engine_v4.py  (redesigned)
─────────────────────────────────
Enhancement engine for the script BODY only.
This module NEVER modifies the hook (lines[0]).

Changes from original
─────────────────────
• All methods accept a `body` string (hook already stripped by HookVault).
• Pattern interrupts are regex-based, not literal string replacements —
  they fire on varied phrasings, not just "The truth is".
• Language adjustments now use a word-boundary regex to avoid partial matches.
• apply_strategy() is merged into rewrite() via optional strategy dict.
• ViralEngineV3 is superseded and retired — do not use it.
"""

import re
import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)


# ── Interrupt trigger patterns ────────────────────────────────────────────────
# Each tuple: (compiled regex, replacement template)
# $0 = the matched phrase is kept, interrupt is injected before it.
_INTERRUPT_PATTERNS = [
    # Revelation phrases
    (re.compile(
        r'\b(the truth is|the reality is|in reality|what really happens|'
        r'here\'s the thing|but here\'s the|the fact is)\b',
        re.IGNORECASE
    ), "{interrupt}\n{matched}"),

    # Transition phrases that often mark a new insight
    (re.compile(
        r'\b(this means that|which means|what this tells us|'
        r'the implication is|and this is why)\b',
        re.IGNORECASE
    ), "{interrupt}\n{matched}"),

    # Contrast markers
    (re.compile(
        r'\b(however,|on the other hand,|but in practice,|yet most people)\b',
        re.IGNORECASE
    ), "{interrupt}\n{matched}"),
]

# ── Topic profiles ─────────────────────────────────────────────────────────────
_PROFILES = {
    "medical": {
        "type": "medical",
        "intent": "risk_awareness",
        "emotion": "concern",
        "interrupt": "⚠️ Here's what most people don't know —",
        "language_subs": {
            r'\bantibodies\b': "antibodies (your body's defense signals)",
            r'\bseroconversion\b': "seroconversion (when antibodies first appear in the blood)",
            r'\basymptomatic\b': "asymptomatic (no visible symptoms at all)",
            r'\bpathogen\b': "pathogen (a disease-causing organism)",
        },
    },
    "finance": {
        "type": "finance",
        "intent": "gain",
        "emotion": "greed",
        "interrupt": "Wait — this changes the math entirely.",
        "language_subs": {
            r'\bincrease\b': "grow faster than most people realise",
            r'\bcompound interest\b': "compound interest (money earning money on itself)",
        },
    },
    "social": {
        "type": "social",
        "intent": "curiosity",
        "emotion": "intrigue",
        "interrupt": "But here's the part no one talks about.",
        "language_subs": {},
    },
    "positive": {
        "type": "positive",
        "intent": "inspiration",
        "emotion": "hope",
        "interrupt": "And here's why this matters more than you might think.",
        "language_subs": {},
    },
    "general": {
        "type": "general",
        "intent": "curiosity",
        "emotion": "curiosity",
        "interrupt": "Now here's the part that surprises most people.",
        "language_subs": {},
    },
}

_MEDICAL_KW = {
    "hiv", "disease", "cancer", "infection", "symptoms", "diagnosis",
    "treatment", "virus", "bacteria", "diabetes", "heart", "blood",
    "pregnancy", "anemia", "malaria", "tuberculosis", "stroke", "kidney",
    "liver", "immune", "vaccine", "herpes", "placenta", "clinical",
}
_FINANCE_KW = {"money", "income", "business", "rich", "invest", "profit", "revenue"}
_SOCIAL_KW  = {"love", "relationship", "dating", "marriage", "friendship", "family"}
_POSITIVE_KW = {"happy", "success", "motivation", "inspire", "overcome", "achieve"}


class ViralEngineV4:
    """
    Body-only enhancement engine.

    All public methods operate on the script body (hook already removed).
    The pipeline restores the hook via HookVault.reattach() after this stage.

    Usage
    ─────
        engine = ViralEngineV4()
        body = vault.strip_hook(script)
        enhanced_body = engine.rewrite(body, topic, strategy=strategy_dict)
        final_script = vault.reattach(enhanced_body)
        final_script = vault.guard(final_script)   # safety net
    """

    def __init__(self):
        pass

    # ── Public API ─────────────────────────────────────────────────────────────

    def rewrite(
        self,
        body: str,
        topic: str,
        strategy: Optional[Dict] = None,
    ) -> str:
        """
        Enhance the script body. Does NOT touch the hook.

        Parameters
        ──────────
        body     : script with hook already stripped (use HookVault.strip_hook)
        topic    : used for topic profile detection
        strategy : optional dict from StrategyUpdater (boost_curiosity,
                   increase_interrupts, preserve_style)
        """
        if not body:
            return body

        profile = self._detect_profile(topic)

        # Skip all enhancement if strategy says preserve
        if strategy and strategy.get("preserve_style"):
            logger.info("✅ ViralEngineV4: preserve_style active — skipping enhancement")
            return body

        body = self._inject_pattern_interrupts(body, profile, strategy)
        body = self._adjust_language(body, profile)

        if strategy and strategy.get("increase_interrupts"):
            body = self._increase_breathing_room(body)

        return body

    # ── Topic detection ────────────────────────────────────────────────────────

    def _detect_profile(self, topic: str) -> Dict:
        tl = topic.lower()
        scores = {
            "medical":  sum(1 for k in _MEDICAL_KW  if k in tl),
            "finance":  sum(1 for k in _FINANCE_KW  if k in tl),
            "social":   sum(1 for k in _SOCIAL_KW   if k in tl),
            "positive": sum(1 for k in _POSITIVE_KW if k in tl),
        }
        best = max(scores, key=scores.get)
        if scores[best] == 0:
            best = "general"
        return _PROFILES[best]

    # ── Pattern interrupts ─────────────────────────────────────────────────────

    def _inject_pattern_interrupts(
        self,
        body: str,
        profile: Dict,
        strategy: Optional[Dict],
    ) -> str:
        """
        Insert pattern interrupts before revelation/transition phrases.
        Uses regex so it fires on varied phrasings, not one hardcoded string.

        Limits to MAX 3 injections to avoid over-fragmentation.
        """
        interrupt = profile["interrupt"]
        if strategy and strategy.get("boost_curiosity"):
            interrupt = "But here's what most people never stop to ask —"

        injections = 0
        max_injections = 3

        for pattern, template in _INTERRUPT_PATTERNS:
            if injections >= max_injections:
                break

            def _replacer(m, _tmpl=template, _intr=interrupt):
                return _tmpl.format(interrupt=_intr, matched=m.group(0))

            new_body, n = pattern.subn(_replacer, body, count=(max_injections - injections))
            injections += n
            body = new_body

        return body

    # ── Language adjustment ────────────────────────────────────────────────────

    def _adjust_language(self, body: str, profile: Dict) -> str:
        """Apply word-boundary safe substitutions from the profile's subs dict."""
        for pattern_str, replacement in profile.get("language_subs", {}).items():
            body = re.sub(pattern_str, replacement, body, flags=re.IGNORECASE, count=1)
        return body

    # ── Breathing room (strategy: increase_interrupts) ─────────────────────────

    def _increase_breathing_room(self, body: str) -> str:
        """
        Add breathing space after strong punctuation that ends a thought,
        without exploding every sentence into its own paragraph.
        Targets: sentence-ending punctuation followed by a capital letter
        (indicating a new sentence, not an abbreviation).
        """
        # Insert double newline only between adjacent sentences (not within existing paragraphs)
        # Strategy: collapse existing double newlines, then selectively re-add
        # Approach: add break after every 3rd sentence if paragraphs are dense
        paragraphs = body.split("\n\n")
        result = []
        for para in paragraphs:
            sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z])', para.strip())
            if len(sentences) > 4:
                # Break into chunks of 2-3 sentences
                chunks = [sentences[i:i+3] for i in range(0, len(sentences), 3)]
                result.append("\n\n".join(" ".join(c) for c in chunks))
            else:
                result.append(para)
        return "\n\n".join(result)