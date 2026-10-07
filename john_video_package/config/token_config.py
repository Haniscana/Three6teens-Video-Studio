# john_video_package/config/token_config.py
"""
token_config
============

Single source of truth for locating YouTube OAuth token pickle files.

No other module in this project should read a
YOUTUBE_TOKEN_* environment variable directly, and no module should
hardcode a token filename or directory. Everything routes through the
helpers below.

Token locations are supplied entirely via environment variables (loaded
from a `.env` file if present), so the same code runs unmodified on
Linux, macOS, and Windows. This module never guesses a path and never
falls back to a path inside the repository — if a variable or file is
missing, it raises a descriptive exception instead of failing silently.

.env example
------------
    YOUTUBE_TOKEN_THEOLOGY=/home/youruser/.config/john_video/tokens/youtube_token_theology.pickle
    YOUTUBE_TOKEN_THREE6TEENS=/home/youruser/.config/john_video/tokens/youtube_token_three6teens_ministries.pickle
    YOUTUBE_TOKEN_EASYMEDICS=/home/youruser/.config/john_video/tokens/youtube_token_easy_medics_daily.pickle
    YOUTUBE_TOKEN_WAKEUPLAB=/home/youruser/.config/john_video/tokens/youtube_token_wake_up_lab.pickle

Usage
-----
    from john_video_package.config.token_config import get_three6teens_token
    token_path = get_three6teens_token()

or, generically, by whatever account string an uploader was constructed with:

    from john_video_package.config.token_config import get_token_path
    token_path = get_token_path(self.account)
"""

import os
import re
import logging
from pathlib import Path

from john_video_package.config.app_paths import data_root, use_data_root
from john_video_package.config.env_loader import get_loaded_env_path, load_environment

logger = logging.getLogger(__name__)


def _ensure_env_loaded() -> None:
    """Load environment variables via the centralized loader."""
    load_environment()


# Known channels
_ENV_VAR_BY_CANONICAL_ACCOUNT = {
    "theology": "YOUTUBE_TOKEN_THEOLOGY",
    "three6teens": "YOUTUBE_TOKEN_THREE6TEENS",
    "easymedics": "YOUTUBE_TOKEN_EASYMEDICS",
    "wakeuplab": "YOUTUBE_TOKEN_WAKEUPLAB",
}

# Public registry alias — the canonical list of known accounts and the
# env vars that hold their token paths. This is the single source of
# truth for account discovery (replaces filesystem/pickle scanning).
TOKEN_REGISTRY = _ENV_VAR_BY_CANONICAL_ACCOUNT

_ACCOUNT_ALIASES = {
    "theology": "theology",
    "three6teens": "three6teens",
    "three6teens_ministries": "three6teens",
    "three6teensministries": "three6teens",
    "easymedics": "easymedics",
    "easy_medics_daily": "easymedics",
    "easy_medics": "easymedics",
    "easymedicsdaily": "easymedics",
    "wakeuplab": "wakeuplab",
    "wake_up_lab": "wakeuplab",
    "wakeup_lab": "wakeuplab",
    "wake_up_lab_daily": "wakeuplab",
}


def _normalize(account: str) -> str:
    """Lowercase and strip everything but letters/digits/underscores."""
    return re.sub(r"[^a-z0-9_]", "", account.strip().lower())


def _resolve_env_var_name(account: str) -> str:
    """Resolve account string to environment variable name."""
    normalized = _normalize(account)
    canonical = _ACCOUNT_ALIASES.get(normalized, normalized)

    if canonical in _ENV_VAR_BY_CANONICAL_ACCOUNT:
        return _ENV_VAR_BY_CANONICAL_ACCOUNT[canonical]

    generic = f"YOUTUBE_TOKEN_{normalized.upper()}"
    logger.warning(
        f"'{account}' is not a known channel alias — falling back to "
        f"generic env var '{generic}'"
    )
    return generic


def _resolve_token_path(env_var_name: str, must_exist: bool = True) -> str:
    """Read and validate a token path from environment variable."""
    _ensure_env_loaded()

    raw_path = os.getenv(env_var_name)
    if not raw_path or not raw_path.strip():
        raise RuntimeError(
            f"Missing environment variable: {env_var_name}\n"
            f"Please define it in your .env file"
        )

    token_path = os.path.expanduser(os.path.expandvars(raw_path.strip()))

    if must_exist:
        if not os.path.isfile(token_path):
            raise RuntimeError(
                f"Token file does not exist: {token_path}\n"
                f"(from environment variable {env_var_name})"
            )
    else:
        parent_dir = os.path.dirname(token_path)
        if parent_dir and not os.path.isdir(parent_dir):
            os.makedirs(parent_dir, exist_ok=True)
            logger.info(f"Created token directory: {parent_dir}")

    return token_path


import json
import sys


def _tokens_dir() -> Path:
    explicit = os.getenv("YOUTUBE_TOKEN_DIR", "").strip()
    if explicit:
        return Path(os.path.expanduser(os.path.expandvars(explicit)))
    if use_data_root():
        return data_root() / "tokens"
    for var in _ENV_VAR_BY_CANONICAL_ACCOUNT.values():  # reuse existing tokens folder
        raw = os.getenv(var, "").strip()
        if raw:
            return Path(os.path.expanduser(os.path.expandvars(raw))).parent
    if getattr(sys, "frozen", False):  # packaged .exe
        return Path(sys.executable).resolve().parent / "tokens"
    return Path.home() / ".config" / "john_video" / "tokens"


def _registry_file() -> Path:
    return _tokens_dir() / "accounts.json"


def _read_registry() -> dict:
    try:
        return json.loads(_registry_file().read_text(encoding="utf-8"))
    except Exception:
        return {}


def _mirror_to_env_file(env_var: str, path: str) -> None:
    """Best-effort: append VAR=path to an existing .env. Never raises."""
    try:
        cands = [get_loaded_env_path() or "", os.getenv("JOHN_VIDEO_ENV_FILE", "")]
        if getattr(sys, "frozen", False):
            cands.append(str(Path(sys.executable).resolve().parent / ".env"))
        cands.append(str(Path.home() / ".config" / "john_video" / ".env"))
        for c in cands:
            if c and os.path.isfile(c):
                txt = Path(c).read_text(encoding="utf-8")
                if not re.search(rf"^{re.escape(env_var)}=", txt, re.M):
                    with open(c, "a", encoding="utf-8") as f:
                        f.write(("" if not txt or txt.endswith("\n") else "\n") + f"{env_var}={path}\n")
                    logger.info(f"Registered {env_var} in {c}")
                return
    except Exception as e:
        logger.warning(f"Could not mirror {env_var} to .env: {e}")


def _ensure_account_registered(account: str, env_var: str) -> None:
    """Env var missing: reuse the registry entry or create one. Works without .env."""
    norm = _normalize(account)
    slug = _ACCOUNT_ALIASES.get(norm, norm)
    if not slug:
        raise ValueError(f"Invalid account name: {account!r}")
    reg = _read_registry()
    path = reg.get(slug)
    if not path:
        path = str(_tokens_dir() / f"youtube_token_{slug}.pickle")
        reg[slug] = path
        try:
            _tokens_dir().mkdir(parents=True, exist_ok=True)
            _registry_file().write_text(json.dumps(reg, indent=2), encoding="utf-8")
        except Exception as e:
            logger.warning(f"Could not write account registry: {e}")
        logger.info(f"New account '{slug}' registered -> {path}")
    os.environ[env_var] = path
    _mirror_to_env_file(env_var, path)


# Public API
def get_token_path(account: str, must_exist: bool = True) -> str:
    """Generic entry point to resolve token path for any account."""
    if not account or not str(account).strip():
        raise ValueError("get_token_path() requires a non-empty account name")
    env_var_name = _resolve_env_var_name(str(account))
    _ensure_env_loaded()
    if not os.getenv(env_var_name, "").strip():
        _ensure_account_registered(str(account), env_var_name)
    return _resolve_token_path(env_var_name, must_exist=must_exist)


def get_theology_token() -> str:
    return _resolve_token_path(_ENV_VAR_BY_CANONICAL_ACCOUNT["theology"])


def get_three6teens_token() -> str:
    return _resolve_token_path(_ENV_VAR_BY_CANONICAL_ACCOUNT["three6teens"])


def get_easymedics_token() -> str:
    return _resolve_token_path(_ENV_VAR_BY_CANONICAL_ACCOUNT["easymedics"])


def get_wakeuplab_token() -> str:
    return _resolve_token_path(_ENV_VAR_BY_CANONICAL_ACCOUNT["wakeuplab"])


def _resolved(raw: str) -> str:
    return os.path.realpath(os.path.expanduser(os.path.expandvars(str(raw).strip())))


def _unmirror_from_env_file(env_var: str, path: str) -> None:
    """Best-effort: drop the exact VAR=path line that _mirror_to_env_file added. Never raises."""
    try:
        cands = [get_loaded_env_path() or "", os.getenv("JOHN_VIDEO_ENV_FILE", "")]
        if getattr(sys, "frozen", False):
            cands.append(str(Path(sys.executable).resolve().parent / ".env"))
        cands.append(str(Path.home() / ".config" / "john_video" / ".env"))
        for c in cands:
            if not (c and os.path.isfile(c)):
                continue
            lines = Path(c).read_text(encoding="utf-8").splitlines(keepends=True)
            kept = [ln for ln in lines if ln.rstrip("\r\n") != f"{env_var}={path}"]
            if len(kept) != len(lines):
                Path(c).write_text("".join(kept), encoding="utf-8")
                logger.info(f"Unregistered {env_var} from {c}")
            return
    except Exception as e:
        logger.warning(f"Could not remove {env_var} from .env: {e}")


def remove_account(account: str) -> bool:
    """
    Remove one account from john_video: delete its token file and, for
    accounts created at runtime, its entry in accounts.json (plus the
    matching env var and the .env line mirrored for it).

    Known channels in TOKEN_REGISTRY keep their env var, which is user
    configuration; only their token file is deleted, so they fall back to
    "not connected". Token contents are never read or logged.

    Returns True if something was removed, False if the account was not
    found. Raises RuntimeError if the token file is shared with another
    account (nothing is removed) and OSError if it cannot be deleted
    (the registry entry is then left untouched).
    """
    _ensure_env_loaded()
    norm = _normalize(str(account or ""))
    slug = _ACCOUNT_ALIASES.get(norm, norm)
    if not slug:
        raise ValueError(f"Invalid account name: {account!r}")

    known = slug in _ENV_VAR_BY_CANONICAL_ACCOUNT
    env_var = _ENV_VAR_BY_CANONICAL_ACCOUNT.get(slug, f"YOUTUBE_TOKEN_{slug.upper()}")
    reg = _read_registry()
    reg_path = reg.get(slug)
    env_raw = os.getenv(env_var, "").strip()

    own_paths = {_resolved(r) for r in (env_raw, reg_path) if r}
    if not own_paths and not reg_path:
        return False

    other_paths = set()
    for other, var in TOKEN_REGISTRY.items():
        raw = os.getenv(var, "").strip()
        if other != slug and raw:
            other_paths.add(_resolved(raw))
    for other, p in reg.items():
        if other != slug and p:
            other_paths.add(_resolved(p))
    if own_paths & other_paths:
        raise RuntimeError(
            f"The credentials for '{slug}' are shared with another account, so nothing was removed."
        )

    removed = False
    for path in own_paths:
        if os.path.isfile(path):
            os.remove(path)
            removed = True

    if reg_path:
        reg.pop(slug, None)
        _registry_file().write_text(json.dumps(reg, indent=2), encoding="utf-8")
        removed = True
        if not known and env_raw and _resolved(env_raw) == _resolved(reg_path):
            os.environ.pop(env_var, None)
            _unmirror_from_env_file(env_var, env_raw)

    if removed:
        logger.info(f"Removed account '{slug}'")
    return removed


def list_available_accounts() -> list[str]:
    """
    Return the list of accounts that currently have a valid, existing
    token file — determined entirely via TOKEN_REGISTRY / environment
    variables, never by scanning the filesystem for pickle files.

    For each account in TOKEN_REGISTRY:
      - read its environment variable
      - resolve the token path (expanding ~ and env vars)
      - keep the account only if that path exists on disk

    Returns
    -------
    list[str]
        Sorted list of account names with a valid token file, e.g.
        ["easymedics", "theology", "three6teens"]
    """
    _ensure_env_loaded()

    available: list[str] = []

    for account, env_var_name in TOKEN_REGISTRY.items():
        raw_path = os.getenv(env_var_name)
        if not raw_path or not raw_path.strip():
            continue

        token_path = Path(os.path.expanduser(os.path.expandvars(raw_path.strip())))

        if token_path.is_file():
            available.append(account)

    for _slug, _p in _read_registry().items():  # accounts created at runtime
        if _slug not in available and os.path.isfile(os.path.expanduser(str(_p))):
            available.append(_slug)

    return sorted(available)