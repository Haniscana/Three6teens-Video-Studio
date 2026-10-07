"""Centralized writable paths for john_video."""

from __future__ import annotations

import os
import sys
from pathlib import Path

CLI_FLAG = "--run-cli"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def use_data_root() -> bool:
    """Use the writable application-data root when frozen or explicitly configured."""
    return is_frozen() or bool(os.getenv("JOHN_VIDEO_HOME", "").strip())


def data_root() -> Path:
    """Return the writable application-data root."""
    explicit = os.getenv("JOHN_VIDEO_HOME", "").strip()
    if explicit:
        return Path(os.path.expanduser(os.path.expandvars(explicit)))

    if os.name == "nt":
        base = os.getenv("LOCALAPPDATA") or os.getenv("APPDATA")
        root = Path(base) if base else Path.home() / "AppData" / "Local"
        return root / "JohnVideo"

    return Path.home() / ".config" / "john_video"


def projects_root(source_default: Path) -> Path:
    """Return the project root appropriate for the current execution mode."""
    return data_root() / "projects" if use_data_root() else source_default
