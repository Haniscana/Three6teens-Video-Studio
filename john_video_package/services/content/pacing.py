"""
pacing.py  (redesigned — AdaptivePacingEngine)
───────────────────────────────────────────────
Replaces the original PacingEngine which did `.replace(". ", ".\n\n")` —
a global operation that fragmented every sentence into its own paragraph,
breaking readability and destroying the ScriptScorer's first-line detection.

The new engine applies breathing room contextually:

  • Dense paragraphs (5+ sentences) get split at a natural break
  • Transition sentences (contrast, revelation) get a preceding blank line
  • Short punchy sentences (<8 words) after a long sentence keep their spacing
  • The hook line (lines[0]) is NEVER touched

This module operates on the FULL script (hook included) because it only reads
lines[0], never modifies it.
"""

import re
import logging
from typing import List

logger = logging.getLogger(__name__)


# Sentence-count threshold above which a paragraph gets split
_SPLIT_THRESHOLD = 4




class AdaptivePacingEngine:
    """
    Section-aware pacing for YouTube narration scripts.

    The goal is to create natural breathing room that mirrors how a skilled
    human narrator would pause — not to mechanically explode every sentence.

    Rules
    ─────
    1. Never modify the hook (first non-empty line).
    2. Dense paragraphs (>_SPLIT_THRESHOLD sentences) are split into
       sub-paragraphs of 2–3 sentences.
    3. Transition/revelation sentences get a leading blank line so they
       land with emphasis.
    4. Triple or more consecutive newlines are collapsed to double.
    5. Lines with visual cues [VISUAL:…] or [SECTION:…] are left alone.
    """

    def apply(self, script: str) -> str:
        if not script.strip():
            return script

        lines = script.split("\n")

        # Identify hook line index — never touch it
        hook_idx = next((i for i, l in enumerate(lines) if l.strip()), 0)
        hook_line = lines[hook_idx]

        # Work on everything below the hook
        body_lines = lines[hook_idx + 1:]
        body = "\n".join(body_lines)

        # Step 1: split dense paragraphs
        body = self._split_dense_paragraphs(body)

        # Step 2: add emphasis spacing before transition sentences
        body = self._space_transitions(body)

        # Step 3: collapse excess blank lines
        body = re.sub(r'\n{3,}', '\n\n', body)

        return hook_line + "\n\n" + body.strip()

    # ── Dense paragraph splitting ──────────────────────────────────────────────

    def _split_dense_paragraphs(self, body: str) -> str:
        paragraphs = body.split("\n\n")
        result = []
        for para in paragraphs:
            if self._is_cue(para):
                result.append(para)
                continue
            sentences = self._split_sentences(para.strip())
            if len(sentences) > _SPLIT_THRESHOLD:
                chunks = self._chunk_sentences(sentences)
                result.extend(chunks)
            else:
                result.append(para)
        return "\n\n".join(result)

    def _split_sentences(self, text: str) -> List[str]:
        """Split text into sentences on sentence-ending punctuation."""
        # Split on ". ", "! ", "? " followed by a capital letter
        parts = re.split(r'(?<=[.!?])\s+(?=[A-Z\"])', text)
        return [p.strip() for p in parts if p.strip()]

    def _chunk_sentences(self, sentences: List[str], size: int = 3) -> List[str]:
        return [
            " ".join(sentences[i:i + size])
            for i in range(0, len(sentences), size)
        ]

    # ── Transition spacing ────────────────────────────────────────────────────

    def _space_transitions(self, body: str) -> str:
        """
        Add blank lines purely based on structural density.
        No content-based pattern matching.
        """
        paragraphs = body.split("\n\n")
        result = []
        for para in paragraphs:
            if self._is_cue(para):
                result.append(para)
                continue

            sentences = self._split_sentences(para)
            # Add spacing between dense paragraph clusters (every 3-4 sentences)
            if len(sentences) >= 4:
                chunks = [sentences[i:i+3] for i in range(0, len(sentences), 3)]
                result.extend([" ".join(chunk) for chunk in chunks])
            else:
                result.append(para)

        return "\n\n".join(result)

    # ── Helpers ────────────────────────────────────────────────────────────────

    @staticmethod
    def _is_cue(text: str) -> bool:
        """True if paragraph is a visual/section cue — skip processing."""
        return bool(re.match(r'^\s*\[(VISUAL|SECTION):', text, re.IGNORECASE))