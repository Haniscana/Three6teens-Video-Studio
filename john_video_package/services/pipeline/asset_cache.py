"""
Asset Cache Manager for downloaded online assets
Handles:
- Download to assets/downloaded/
- Reuse existing downloads
- Cleanup if needed
"""

import os
import hashlib
import shutil
import json
from pathlib import Path
from typing import Optional, Dict, Any
import logging
import aiohttp
import asyncio
from datetime import datetime

logger = logging.getLogger(__name__)

class AssetCache:
    """
    Manages downloaded assets with intelligent caching
    - Stores in assets/downloaded/
    - Organizes by source (pexels/pixabay/unsplash)
    - Tracks usage metadata
    """

    def __init__(self, base_dir: Optional[Path] = None):
        if base_dir is None:
            base_dir = Path.cwd() / "assets" / "downloaded"

        self.cache_dir = base_dir
        self.metadata_file = self.cache_dir / "cache_metadata.json"
        self.metadata = self._load_metadata()

        # Create cache structure
        self._ensure_directories()

    def _ensure_directories(self):
        """Create cache directory structure"""
        for source in ['pexels', 'pixabay', 'unsplash']:
            (self.cache_dir / source / 'images').mkdir(parents=True, exist_ok=True)
            (self.cache_dir / source / 'videos').mkdir(parents=True, exist_ok=True)

    def _load_metadata(self) -> Dict:
        """Load cache metadata"""
        if self.metadata_file.exists():
            try:
                with open(self.metadata_file, 'r') as f:
                    return json.load(f)
            except:
                return {}
        return {}

    def _save_metadata(self):
        """Save cache metadata"""
        try:
            with open(self.metadata_file, 'w') as f:
                json.dump(self.metadata, f, indent=2)
        except Exception as e:
            logger.warning(f"Failed to save cache metadata: {e}")

    def _get_cache_key(self, url: str, source: str, media_type: str) -> str:
        """Generate unique cache key from URL"""
        url_hash = hashlib.md5(url.encode()).hexdigest()[:12]
        return f"{source}_{media_type}_{url_hash}"

    def _get_cache_path(self, source: str, media_type: str, filename: str) -> Path:
        """Get full cache path for an asset"""
        return self.cache_dir / source / media_type / filename

    def get_cached_asset(self, url: str, source: str, media_type: str) -> Optional[Path]:
        """
        Check if asset is already cached
        Returns path if exists, None otherwise
        """
        cache_key = self._get_cache_key(url, source, media_type)

        if cache_key in self.metadata:
            cached_path = Path(self.metadata[cache_key]['local_path'])
            if cached_path.exists():
                logger.debug(f"Cache hit: {cached_path.name}")
                return cached_path
            else:
                # Remove stale metadata
                del self.metadata[cache_key]
                self._save_metadata()

        return None

    async def download_asset(self, url: str, source: str, media_type: str,
                             headers: Optional[Dict] = None) -> Optional[Path]:
        """
        Download asset to cache
        Returns local path if successful, None otherwise
        """
        # Check cache first
        cached = self.get_cached_asset(url, source, media_type)
        if cached:
            return cached

        # Determine file extension from URL or default
        ext = self._get_extension(url, media_type)
        cache_key = self._get_cache_key(url, source, media_type)
        filename = f"{cache_key}{ext}"
        local_path = self._get_cache_path(source, media_type, filename)

        # Download
        try:
            async with aiohttp.ClientSession() as session:
                timeout_obj = aiohttp.ClientTimeout(total=5, connect=3)  # PATCH: was 45/10
                async with session.get(url, headers=headers, timeout=timeout_obj) as response:
                    if response.status == 200:
                        # Ensure directory exists
                        local_path.parent.mkdir(parents=True, exist_ok=True)

                        # Stream download
                        with open(local_path, 'wb') as f:
                            async for chunk in response.content.iter_chunked(8192):
                                f.write(chunk)

                        # Update metadata
                        self.metadata[cache_key] = {
                            'url': url,
                            'source': source,
                            'media_type': media_type,
                            'local_path': str(local_path),
                            'downloaded_at': datetime.now().isoformat(),
                            'file_size': local_path.stat().st_size
                        }
                        self._save_metadata()

                        # 🔥 ADD VALIDATION HERE
                        if local_path.exists():
                            file_size = local_path.stat().st_size
                            if file_size < 10240:  # Less than 10KB is corrupted
                                logger.warning(f"Downloaded file too small ({file_size} bytes): {url}")
                                local_path.unlink()
                                return None

                            # For videos, verify duration is reasonable
                            if media_type == 'video' and file_size < 51200:  # Less than 50KB
                                logger.warning(f"Video file suspiciously small ({file_size} bytes): {url}")
                                local_path.unlink()
                                return None

                        logger.info(f"✅ Downloaded: {local_path.name}")
                        return local_path
                    else:
                        logger.error(f"Download failed {url}: {response.status}")
        except asyncio.TimeoutError:
            logger.error(f"Download timeout: {url}")
        except Exception as e:
            logger.error(f"Download error: {e}")

        return None

    def _get_extension(self, url: str, media_type: str) -> str:
        """Extract file extension from URL or use default"""
        # Try to get from URL
        ext = Path(url.split('?')[0]).suffix.lower()
        if ext in ['.jpg', '.jpeg', '.png', '.webp', '.mp4', '.mov', '.avi']:
            return ext

        # Default based on type
        return '.jpg' if media_type == 'image' else '.mp4'

    def get_asset_info(self, local_path: Path) -> Optional[Dict]:
        """Get metadata for cached asset"""
        for cache_key, info in self.metadata.items():
            if info['local_path'] == str(local_path):
                return info
        return None

    def cleanup_old_assets(self, days: int = 30):
        """Remove assets older than specified days"""
        cutoff = datetime.now().timestamp() - (days * 86400)

        for cache_key, info in list(self.metadata.items()):
            try:
                downloaded_at = datetime.fromisoformat(info['downloaded_at'])
                if downloaded_at.timestamp() < cutoff:
                    path = Path(info['local_path'])
                    if path.exists():
                        path.unlink()
                    del self.metadata[cache_key]
            except:
                continue

        self._save_metadata()