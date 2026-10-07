"""
Bridge between a generated project folder and the existing YouTube uploader.

Account discovery and OAuth stay in accounts.py, token_config.py and
services/youtube/uploader.py. This module only locates project assets and
hands a video, its metadata and an account slug to the uploader.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

MANIFEST_NAME = "project_manifest.json"
VIDEO_NAME = "final_video.mp4"
METADATA_NAME = "publish_metadata.json"
_THUMBNAIL_SUFFIXES = {".jpg", ".jpeg", ".png"}


@dataclass
class ProjectAssets:
    project_dir: Path
    video: Path
    thumbnail: Path | None
    topic: str
    created_at: str
    metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class PublishResult:
    ok: bool
    message: str
    video_id: str = ""


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _output_dir(project_dir: Path, manifest: dict) -> Path:
    candidates = []
    declared = (manifest.get("directories") or {}).get("output")
    if declared:
        declared_path = Path(str(declared))
        candidates.append(declared_path if declared_path.is_absolute() else project_dir / declared_path)
    candidates.append(project_dir / "output")
    for candidate in candidates:
        if (candidate / VIDEO_NAME).is_file():
            return candidate
    return project_dir / "output"


def _find_thumbnail(output_dir: Path) -> Path | None:
    try:
        images = [
            p for p in output_dir.iterdir()
            if p.is_file() and p.suffix.lower() in _THUMBNAIL_SUFFIXES
        ]
    except OSError:
        return None
    if not images:
        return None
    return max(images, key=lambda p: p.stat().st_mtime)


def load_project(project_dir: str | Path) -> ProjectAssets | None:
    """Return the assets of a generated project, or None if it has no final video."""
    project_dir = Path(project_dir)
    manifest = _read_json(project_dir / MANIFEST_NAME)
    output_dir = _output_dir(project_dir, manifest)
    video = output_dir / VIDEO_NAME
    if not video.is_file():
        return None

    topic = str(manifest.get("topic") or project_dir.name)
    metadata = _read_json(project_dir / METADATA_NAME)
    metadata.setdefault("topic", topic)
    return ProjectAssets(
        project_dir=project_dir,
        video=video,
        thumbnail=_find_thumbnail(output_dir),
        topic=topic,
        created_at=str(manifest.get("created_at") or ""),
        metadata=metadata,
    )


def list_projects(projects_root: str | Path) -> list[ProjectAssets]:
    """All projects under projects_root that have a final video, newest first."""
    root = Path(projects_root)
    found: list[ProjectAssets] = []
    try:
        entries = [p for p in root.iterdir() if p.is_dir()]
    except OSError:
        return found
    for entry in entries:
        assets = load_project(entry)
        if assets is not None:
            found.append(assets)
    found.sort(key=lambda a: a.video.stat().st_mtime, reverse=True)
    return found


def find_new_project(projects_root: str | Path, since: float) -> ProjectAssets | None:
    """Newest project whose final video was written at or after `since` (epoch seconds)."""
    for assets in list_projects(projects_root):
        try:
            if assets.video.stat().st_mtime >= since:
                return assets
        except OSError:
            continue
    return None


def publish(assets: ProjectAssets, slug: str) -> PublishResult:
    """Upload the project's video (and thumbnail, if any) to the given account. Never raises."""
    try:
        from john_video_package.services.publishing import accounts

        if slug not in accounts.connected_accounts():
            return PublishResult(False, f"'{slug}' is not connected.")

        from john_video_package.services.youtube.uploader import YouTubeUploader

        meta = assets.metadata

        async def run() -> tuple[str, bool | None]:
            uploader = YouTubeUploader(None, slug)
            video_id = await uploader.upload_video(
                video_path=str(assets.video),
                topic=str(meta.get("topic") or assets.topic),
                description=str(meta.get("description") or ""),
                title=str(meta.get("title") or ""),
                tags=list(meta.get("tags") or []) or None,
            )
            thumb_ok = None
            if assets.thumbnail is not None:
                thumb_ok = await uploader.upload_thumbnail(video_id, str(assets.thumbnail))
            return video_id, thumb_ok

        video_id, thumb_ok = asyncio.run(run())
    except Exception as exc:
        logger.warning("Publish to '%s' failed: %s", slug, type(exc).__name__)
        return PublishResult(False, f"Upload failed ({type(exc).__name__}): {str(exc)[:300]}")

    message = f"Published to '{slug}': https://youtube.com/watch?v={video_id}"
    if thumb_ok is False:
        message += "\nThe thumbnail could not be set."
    return PublishResult(True, message, video_id)
