"""
hook_vault.py
─────────────
Immutable hook store. Once a hook is locked for a generation run, no downstream
module can replace it. This enforces the single most important architectural
rule: the LLM-generated hook is the best hook in the system and must survive
every subsequent enhancement pass intact.

Usage
─────
    vault = HookVault()
    vault.lock(hooks=result["hooks"], topic=result["topic"], tone=result["tone_used"])

    # Later — any module that needs the hook:
    hook = vault.get_primary()          # str — best hook
    all_hooks = vault.get_all()         # list[str]
    body = vault.strip_hook(script)     # str — script with hook line removed
    full = vault.reattach(body)         # str — hook + "\n\n" + body

    # Protect against accidental rewrites in any transformation:
    clean = vault.guard(enhanced_script)  # replaces lines[0] with locked hook
"""

import logging
from typing import List, Optional

logger = logging.getLogger(__name__)


class HookVault:
    """
    Immutable hook store for a single generation run.

    The vault is populated once (from Three6TeensScriptAgent output) and then
    acts as a read-only source of truth for every downstream module.

    Principles
    ──────────
    • Lock is permanent for the lifetime of this vault instance.
    • strip_hook() and reattach() let enhancement modules work on the body
      without ever touching the hook line.
    • guard() is a safety net — call it at the end of any transformation
      to guarantee the hook was not accidentally overwritten.
    """

    def __init__(self):
        self._hooks: List[str] = []
        self._primary: Optional[str] = None
        self._locked = False
        self._topic: str = ""
        self._tone: str = ""

    # ── Locking ────────────────────────────────────────────────────────────────

    def lock(self, hooks: List[str], topic: str = "", tone: str = "") -> str:
        """
        Lock hooks for this generation run.

        Selects the best hook using a simple quality heuristic:
          • Prefer hooks that address the viewer directly ("you"/"your")
          • Prefer hooks with a question or tension marker ("?", "…", "but")
          • Prefer hooks between 8 and 18 words (punchy but complete)
          • Falls back to hooks[0] if no heuristic winner

        Returns the primary hook string.
        """
        if not hooks:
            raise ValueError("Cannot lock an empty hooks list.")

        self._hooks = list(hooks)
        self._topic = topic
        self._tone = tone
        self._primary = self._select_best(hooks)
        self._locked = True

        logger.info(f"🔒 HookVault locked | topic='{topic}' | hook='{self._primary[:60]}…'")
        return self._primary

    def _select_best(self, hooks: List[str]) -> str:
        """Score each hook and return the highest-scoring one."""
        def _score(h: str) -> int:
            s = 0
            hl = h.lower()
            words = h.split()
            if "you" in hl or "your" in hl:
                s += 30
            if "?" in h or "…" in h or "..." in h:
                s += 20
            if any(w in hl for w in ["but", "wait", "wrong", "never", "hidden", "truth"]):
                s += 15
            if 8 <= len(words) <= 18:
                s += 20
            # Penalise generic openers the LLM sometimes produces
            if h.lower().startswith(("did you know", "welcome", "today we", "in this video")):
                s -= 40
            return s

        scored = sorted(hooks, key=_score, reverse=True)
        return scored[0]

    # ── Accessors ──────────────────────────────────────────────────────────────

    def get_primary(self) -> str:
        self._assert_locked()
        return self._primary

    def get_all(self) -> List[str]:
        self._assert_locked()
        return list(self._hooks)

    @property
    def is_locked(self) -> bool:
        return self._locked

    # ── Script manipulation ────────────────────────────────────────────────────

    def strip_hook(self, script: str) -> str:
        """
        Remove the hook from the script so enhancement modules can work on the
        body without risking accidental overwrite.

        Strips up to two leading lines if the first paragraph matches the primary
        hook closely (handles minor whitespace or punctuation differences).
        Otherwise strips the first non-empty line as a best-effort fallback.
        """
        self._assert_locked()
        lines = script.split("\n")

        # Find the first non-empty line
        first_content_idx = next((i for i, l in enumerate(lines) if l.strip()), 0)
        first_line = lines[first_content_idx].strip()

        # Check if it looks like our hook (fuzzy: first 30 chars match)
        hook_prefix = self._primary[:30].lower()
        if first_line.lower().startswith(hook_prefix[:20]):
            # Remove the hook line and any immediately following blank line
            remaining = lines[first_content_idx + 1:]
            # Skip one trailing blank line
            if remaining and not remaining[0].strip():
                remaining = remaining[1:]
            return "\n".join(remaining).strip()

        # Hook not found at top — return script unchanged (guard() will fix later)
        logger.warning("⚠️ HookVault.strip_hook: hook not found at script start — returning unchanged")
        return script

    def reattach(self, body: str) -> str:
        """Prepend the locked hook onto a body string."""
        self._assert_locked()
        return f"{self._primary}\n\n{body.strip()}"

    def guard(self, script: str) -> str:
        """
        Safety net: ensure lines[0] of the script IS the locked hook.
        If a downstream module has replaced it, this restores it silently
        and logs a warning so the bug can be tracked.
        """
        self._assert_locked()
        lines = script.split("\n")
        first_content_idx = next((i for i, l in enumerate(lines) if l.strip()), 0)

        if lines[first_content_idx].strip() != self._primary.strip():
            logger.warning(
                "⚠️ HookVault.guard: hook was modified downstream — restoring.\n"
                f"  Found   : '{lines[first_content_idx].strip()[:80]}'\n"
                f"  Expected: '{self._primary[:80]}'"
            )
            lines[first_content_idx] = self._primary

        return "\n".join(lines)

    # ── Internal ───────────────────────────────────────────────────────────────

    def _assert_locked(self):
        if not self._locked:
            raise RuntimeError(
                "HookVault has not been locked yet. "
                "Call vault.lock(hooks, topic, tone) before using the vault."
            )
