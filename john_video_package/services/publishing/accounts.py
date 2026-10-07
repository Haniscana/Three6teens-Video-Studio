# john_video_package/services/publishing/accounts.py
"""
YouTube account service (first stage).

Service layer only. Token storage, account registration and OAuth stay in
config/token_config.py and services/YouTube/uploader.py; this module never
reads, copies or displays token or client-secret contents. The account slug
is the only identifier it works with.
"""

import asyncio
import logging
import threading
from dataclasses import dataclass
from typing import Callable

from john_video_package.config import token_config
from john_video_package.config.token_config import (
    TOKEN_REGISTRY,
    list_available_accounts,
)

logger = logging.getLogger(__name__)

_MAX_SLUG_LENGTH = 40
_RESERVED_SLUGS = {"default"}  # --account default always opens the CLI picker

_connect_lock = threading.Lock()


@dataclass(frozen=True)
class AccountResult:
    ok: bool
    slug: str
    message: str


def normalize_account_name(name: str) -> str:
    """
    Turn a typed account name into the canonical slug used by token_config.

    Mirrors the CLI picker (spaces become underscores) and token_config's own
    normalization and alias resolution, so the same name gives the same slug
    from the GUI, the CLI and the uploader. Raises ValueError if unusable.
    """
    raw = (name or "").strip().replace(" ", "_")
    base = token_config._normalize(raw)
    slug = token_config._ACCOUNT_ALIASES.get(base, base)

    if not slug.strip("_"):
        raise ValueError("Enter a name that contains letters or numbers.")
    if slug in _RESERVED_SLUGS:
        raise ValueError("'default' is reserved. Choose another name.")
    if len(slug) > _MAX_SLUG_LENGTH:
        raise ValueError(f"Use {_MAX_SLUG_LENGTH} characters or fewer.")
    return slug


def connected_accounts() -> list[str]:
    """Slugs that currently have a token file, straight from token_config."""
    return list(list_available_accounts())


def list_status() -> list[tuple[str, bool]]:
    """(slug, connected) for every connected account and every known channel."""
    connected = set(connected_accounts())
    return [(slug, slug in connected) for slug in sorted(connected | set(TOKEN_REGISTRY))]


def has_token(slug: str) -> bool:
    return slug in connected_accounts()


def is_connecting() -> bool:
    return _connect_lock.locked()


def _connect_locked(name: str) -> AccountResult:
    """Validate, preflight and run the existing OAuth flow. Never raises."""
    try:
        slug = normalize_account_name(name)
    except ValueError as exc:
        return AccountResult(False, "", str(exc))

    try:
        if has_token(slug):
            return AccountResult(True, slug, f"'{slug}' is already connected.")

        try:
            from john_video_package.services.youtube.uploader import YouTubeUploader
        except ImportError:
            return AccountResult(
                False, slug, "The Google API libraries are not installed in this environment."
            )

        uploader = YouTubeUploader(None, slug)

        try:
            uploader._find_secrets()
        except FileNotFoundError:
            return AccountResult(
                False,
                slug,
                "No Google client-secrets file was found. Add client_secrets_"
                f"{slug}.json or the shared client_secrets.json where the uploader expects it.",
            )

        # Existing flow: resolves the token path, registers the slug if new,
        # opens the browser consent, and saves the token. The returned
        # credentials are discarded unread.
        asyncio.run(uploader._authenticate())

        if has_token(slug):
            return AccountResult(True, slug, f"'{slug}' connected.")
        return AccountResult(False, slug, "Authorisation finished but no token was saved.")

    except Exception as exc:
        logger.warning("YouTube connect failed for '%s': %s", slug, type(exc).__name__)
        return AccountResult(
            False, slug, f"Authorisation did not complete ({type(exc).__name__})."
        )


def connect_account(name: str) -> AccountResult:
    """Blocking connect. Returns a busy result if another connect is running."""
    if not _connect_lock.acquire(blocking=False):
        return AccountResult(False, "", "Another YouTube authorisation is already running.")
    try:
        return _connect_locked(name)
    finally:
        _connect_lock.release()


def remove_account(slug: str) -> AccountResult:
    """
    Remove one account from john_video (local registration and token file).
    Does not touch the YouTube channel and does not revoke access at Google.
    Returns a busy result while an authorisation is running. Never raises.
    """
    if not _connect_lock.acquire(blocking=False):
        return AccountResult(
            False, slug, "Wait for the YouTube authorisation to finish before removing an account."
        )
    try:
        if not has_token(slug):
            return AccountResult(False, slug, f"'{slug}' is not connected. Nothing was removed.")
        try:
            removed = token_config.remove_account(slug)
        except RuntimeError as exc:
            return AccountResult(False, slug, str(exc))
        except Exception as exc:
            logger.warning("YouTube remove failed for '%s': %s", slug, type(exc).__name__)
            return AccountResult(
                False, slug, f"Could not remove '{slug}' ({type(exc).__name__}). Nothing else was changed."
            )
        if not removed or has_token(slug):
            return AccountResult(False, slug, f"'{slug}' could not be removed.")
        return AccountResult(
            True, slug, f"'{slug}' was removed from john_video. Your YouTube channel was not changed."
        )
    finally:
        _connect_lock.release()


def connect_account_async(name: str, on_done: Callable[[AccountResult], None]) -> bool:
    """
    Run connect_account in a worker thread. Returns False if one is already
    running. on_done runs in the worker thread: a GUI must hand the result to
    its own thread (for example queue.Queue.put) and never touch widgets in it.
    """
    if not _connect_lock.acquire(blocking=False):
        return False

    def worker() -> None:
        try:
            result = _connect_locked(name)
        finally:
            _connect_lock.release()
        on_done(result)

    threading.Thread(target=worker, name="youtube-connect", daemon=True).start()
    return True