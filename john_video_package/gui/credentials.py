from __future__ import annotations

import os
import re
import stat
import sys
import tempfile
from pathlib import Path
from typing import Optional

from john_video_package.config.app_paths import data_root, use_data_root
from john_video_package.config.env_loader import get_loaded_env_path

_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# Characters that make an unquoted .env value ambiguous for python-dotenv.
_NEEDS_QUOTES_RE = re.compile(r"""[\s#'"\\$]""")


def default_credential_file() -> Path:
    """Platform default location, used when no .env has been loaded yet."""
    if use_data_root():
        return data_root() / ".env"

    if os.name == "nt":
        base = os.getenv("APPDATA") or Path.home()
        return Path(base) / "JohnVideo" / ".env"

    return Path.home() / ".config" / "john_video" / ".env"


def credential_file() -> Path:
    """
    The file credentials are written to.

    env_loader loads only the FIRST .env it finds, so credentials must be
    saved to that same file or they would be ignored on the next start.
    Order:
        1. the .env that env_loader actually loaded
        2. JOHN_VIDEO_ENV_FILE (explicit override, even if not created yet)
        3. the platform default
    """
    loaded = get_loaded_env_path()
    if loaded:
        return Path(loaded)

    explicit = os.getenv("JOHN_VIDEO_ENV_FILE", "").strip()
    if explicit:
        return Path(os.path.expanduser(explicit))

    return default_credential_file()


def _read_lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    # utf-8-sig: tolerate a BOM written by Windows editors.
    return path.read_text(encoding="utf-8-sig").splitlines()


def _line_key(line: str) -> tuple[Optional[str], str]:
    """Return (key, export_prefix) for an assignment line, else (None, '')."""
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or "=" not in stripped:
        return None, ""

    key = stripped.split("=", 1)[0].strip()
    prefix = ""
    if key.startswith("export ") or key.startswith("export\t"):
        prefix = "export "
        key = key[len("export"):].strip()
    return key, prefix


def _format_value(key: str, value: str) -> str:
    """Serialise a value so python-dotenv reads back exactly what was entered."""
    if "\n" in value or "\r" in value or "\x00" in value:
        # Never echo the value itself.
        raise ValueError(f"{key}: value must be a single line of text.")

    if "${" in value:
        # python-dotenv expands ${...} even inside quotes and offers no escape,
        # so such a value would be silently corrupted on the next load.
        raise ValueError(
            f"{key}: value contains '${{', which the .env loader would expand "
            "and corrupt. It cannot be stored safely in a .env file."
        )

    if _NEEDS_QUOTES_RE.search(value):
        escaped = value.replace("\\", "\\\\").replace("'", "\\'")
        return f"'{escaped}'"

    return value


def _write_private(path: Path, text: str) -> None:
    """
    Atomically replace `path` with `text`.

    The temp file is created with 0600 (mkstemp) so secrets are never
    briefly world-readable, then moved over the target.
    """
    target = Path(os.path.realpath(path))  # keep a symlinked .env a symlink
    fd, tmp_name = tempfile.mkstemp(
        dir=str(target.parent), prefix=".env.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        if os.name != "nt":
            os.chmod(tmp_name, stat.S_IRUSR | stat.S_IWUSR)
        os.replace(tmp_name, target)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def save_credentials(values: dict[str, str]) -> Path:
    path = credential_file()

    cleaned: dict[str, str] = {}
    for key, raw in values.items():
        if not _KEY_RE.match(key):
            raise ValueError(f"Invalid variable name: {key!r}")
        value = raw.strip()
        if value:
            cleaned[key] = _format_value(key, value)

    if not cleaned:
        return path

    if os.name != "nt":
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)

    lines = _read_lines(path)
    updated: set[str] = set()
    output: list[str] = []

    for line in lines:
        key, prefix = _line_key(line)
        if key in cleaned:
            output.append(f"{prefix}{key}={cleaned[key]}")
            updated.add(key)
        else:
            output.append(line)

    for key, formatted in cleaned.items():
        if key not in updated:
            output.append(f"{key}={formatted}")

    _write_private(path, "\n".join(output) + "\n")

    # Only touch the live environment once the file is safely on disk.
    for key in cleaned:
        os.environ[key] = values[key].strip()

    return path


def credential_is_set(env_name: str) -> bool:
    return bool(os.getenv(env_name, "").strip())