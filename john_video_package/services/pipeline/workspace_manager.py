"""
workspace_manager.py
Render-scoped workspace isolation for multi-user safety.
Each render gets a unique, isolated directory tree under workspace/.
"""

import os
import uuid
import shutil
import logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


class RenderWorkspace:
    """
    Manages a single render's isolated temp directory tree.

    Directory structure:
        workspace/
            render_<render_id>/
                temp/
                concat/
                normalized/
                xfade/
                downloads/
                logs/
    """

    def __init__(self, base_dir: Path = None):
        if base_dir is None:
            base_dir = Path.cwd() / "workspace"

        self.render_id = self._make_render_id()
        self.root = base_dir / f"render_{self.render_id}"
        self._subdirs = {
            "temp":       self.root / "temp",
            "concat":     self.root / "concat",
            "normalized": self.root / "normalized",
            "xfade":      self.root / "xfade",
            "downloads":  self.root / "downloads",
            "logs":       self.root / "logs",
        }
        self._create_dirs()
        logger.info("🗂️  RenderWorkspace created: %s", self.root)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_temp_dir(self) -> Path:
        return self._subdirs["temp"]

    def get_concat_dir(self) -> Path:
        return self._subdirs["concat"]

    def get_xfade_dir(self) -> Path:
        return self._subdirs["xfade"]

    def get_normalized_dir(self) -> Path:
        return self._subdirs["normalized"]

    def get_downloads_dir(self) -> Path:
        return self._subdirs["downloads"]

    def get_logs_dir(self) -> Path:
        return self._subdirs["logs"]

    def cleanup(self):
        """Delete ONLY this render's workspace directory — never global temp."""
        try:
            if self.root.exists():
                shutil.rmtree(self.root, ignore_errors=True)
                logger.info("🗑️  RenderWorkspace cleaned up: %s", self.root)
        except Exception as e:
            logger.warning("RenderWorkspace cleanup failed: %s", e)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _make_render_id() -> str:
        """
        Returns a globally unique render ID that includes:
        - human-readable timestamp with microseconds
        - 8-char UUID suffix

        Example: 20260609_194522_883421_a4f91c8d
        """
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        uid = uuid.uuid4().hex[:8]
        return f"{ts}_{uid}"

    def _create_dirs(self):
        for path in self._subdirs.values():
            path.mkdir(parents=True, exist_ok=True)
