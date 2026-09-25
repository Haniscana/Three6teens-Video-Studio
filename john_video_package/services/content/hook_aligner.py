import logging

logger = logging.getLogger(__name__)


class HookAligner:
    def validate(self, script: str, vault) -> bool:
        """Return True if script[0] matches the locked hook. Never modifies."""
        first = script.split("\n")[0].strip()
        locked = vault.get_primary().strip()
        if first != locked:
            logger.warning(f"HookAligner: mismatch — found '{first[:60]}', expected '{locked[:60]}'")
            return False
        return True