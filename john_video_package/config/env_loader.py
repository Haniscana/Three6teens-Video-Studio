# john_video_package/config/env_loader.py
"""
env_loader
==========

Single source of truth for locating and loading the project's `.env` file.

No other module in this project should call `load_dotenv(...)` directly.
Everything routes through `load_environment()` below, which searches a
fixed, documented set of locations, loads the first `.env` it finds, and
caches the result so repeated calls are cheap no-ops.

Search order
------------
    1. current working directory        ./.env
    2. parent of the working directory  ../.env
    3. grandparent of the working dir   ../../.env
    4. Linux user config directory      ~/.config/john_video/.env
    5. Windows user config directory    %LOCALAPPDATA%/JohnVideo/.env
    6. Windows roaming config directory %APPDATA%/JohnVideo/.env
       (plus JOHN_VIDEO_ENV_FILE first, and <exe>/.env, <exe>/data/.env
       for frozen builds — see _candidate_paths for the exact order)

Usage
-----
    from john_video_package.config.env_loader import load_environment
    load_environment()
"""

import os
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# Cache — ensures the search + load only ever happens once per process.
# _ENV_LOADED_PATH holds the path that was loaded (or None if no .env was
# found), and _ENV_SEARCH_DONE distinguishes "not run yet" from "ran, and
# nothing was found".

_ENV_SEARCH_DONE = False
_ENV_LOADED_PATH: Optional[str] = None


def _candidate_paths() -> list[Path]:
    import sys
    cwd = Path.cwd()
    candidates = []
    _explicit = os.getenv("JOHN_VIDEO_ENV_FILE", "").strip()
    if _explicit:
        candidates.append(Path(os.path.expanduser(_explicit)))

    from john_video_package.config.app_paths import data_root, use_data_root
    if use_data_root():
        candidates.append(data_root() / ".env")
    if getattr(sys, "frozen", False):  # packaged .exe: .env next to the exe
        candidates.append(Path(sys.executable).resolve().parent / ".env")
        # GUI credential store location for frozen builds
        candidates.append(Path(sys.executable).resolve().parent / "data" / ".env")
    candidates += [
        cwd / ".env",
        cwd.parent / ".env",
        cwd.parent.parent / ".env",
        Path.home() / ".config" / "john_video" / ".env",
    ]

    localappdata = os.getenv("LOCALAPPDATA")
    if localappdata:
        candidates.append(Path(localappdata) / "JohnVideo" / ".env")

    # GUI credential store location on Windows (roaming profile)
    appdata = os.getenv("APPDATA")
    if appdata:
        candidates.append(Path(appdata) / "JohnVideo" / ".env")

    return candidates

def _pointer_file() -> Path:
    base = os.getenv("LOCALAPPDATA")
    root = Path(base) / "JohnVideo" if base else Path.home() / ".config" / "john_video"
    return root / "env_path.txt"


def _ask_user_for_env() -> Optional[Path]:
    """One-time prompt, only when a human is present."""
    import sys
    if os.getenv("JOHN_VIDEO_NO_PROMPT"):  # set this for scheduled/headless runs
        return None
    try:
        import tkinter as tk
        from tkinter import filedialog
        r = tk.Tk()
        r.withdraw()
        r.attributes("-topmost", True)
        p = filedialog.askopenfilename(title="Locate your .env file")
        r.destroy()
    except Exception:
        p = input("Path to your .env file (blank to skip): ").strip() if sys.stdin and sys.stdin.isatty() else ""
    return Path(os.path.expanduser(p)) if p else None


def get_loaded_env_path() -> Optional[str]:
    """
    Return the path of the `.env` file already loaded by `load_environment()`,
    or None if nothing has been loaded (yet). Never searches, never prompts.
    """
    return _ENV_LOADED_PATH


def load_environment() -> Optional[str]:
    """
    Locate and load the first existing `.env` file, in this exact order:

        1. cwd/.env
        2. cwd/../.env
        3. cwd/../../.env
        4. ~/.config/john_video/.env           (Linux)
        5. %LOCALAPPDATA%/JohnVideo/.env       (Windows)

    Only the first `.env` found is loaded. The result is cached — every
    call after the first is a no-op that just returns the cached path.

    Returns
    -------
    str or None
        The path of the `.env` file that was loaded, or None if no `.env`
        file was found anywhere in the search path (a warning is logged
        in that case, but no exception is raised).
    """
    global _ENV_SEARCH_DONE, _ENV_LOADED_PATH

    if _ENV_SEARCH_DONE:
        return _ENV_LOADED_PATH

    _ENV_SEARCH_DONE = True

    try:
        from dotenv import load_dotenv
    except ImportError:
        logger.warning(
            "python-dotenv is not installed. Install it with:\n"
            "pip install python-dotenv"
        )
        return None

    for env_file in _candidate_paths():
        if env_file.exists():
            load_dotenv(env_file, override=True)
            _ENV_LOADED_PATH = str(env_file)
            logger.info(f"Loaded .env from {env_file}")
            return _ENV_LOADED_PATH

    _ptr = _pointer_file()
    env_file = None
    try:
        if _ptr.is_file():
            _p = Path(_ptr.read_text(encoding="utf-8").strip())
            if _p.is_file():
                env_file = _p
    except Exception:
        pass
    if env_file is None:
        env_file = _ask_user_for_env()
        if env_file and env_file.is_file():
            try:
                _ptr.parent.mkdir(parents=True, exist_ok=True)
                _ptr.write_text(str(env_file), encoding="utf-8")
            except Exception as e:
                logger.warning(f"Could not save .env pointer: {e}")
        else:
            env_file = None
    if env_file:
        load_dotenv(env_file, override=True)
        _ENV_LOADED_PATH = str(env_file)
        logger.info(f"Loaded .env from {env_file}")
        return _ENV_LOADED_PATH

    logger.warning("No .env file found in any of the standard locations.")
    return None