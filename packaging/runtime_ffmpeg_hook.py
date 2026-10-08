from __future__ import annotations

import os
import sys
from pathlib import Path


def _runtime_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "_internal" / "runtime"
    return Path(__file__).resolve().parent / "runtime"


runtime_dir = _runtime_dir()

if runtime_dir.is_dir():
    os.environ["PATH"] = str(runtime_dir) + os.pathsep + os.environ.get("PATH", "")
