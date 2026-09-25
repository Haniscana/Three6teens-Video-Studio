"""
Asset Usage Tracker Module
Tracks asset usage to ensure fair rotation and prevent repetition
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


class AssetUsageTracker:
    """Track asset usage to ensure fair rotation and prevent repetition"""

    def __init__(self, tracking_file: str = "asset_usage.json"):
        self.tracking_file = Path.cwd() / "assets" / tracking_file
        self.usage_data = self._load_usage_data()
        self.available_assets: Dict[str, List[str]] = {}  # Cache for available assets
        self.max_reuse_per_video = 3  # Maximum times an asset can be reused per video
        self.asset_reuse_count: Dict[str, Dict[str, int]] = {}  # Track reuse per video
        logger.info(f"📊 Asset usage tracking initialized: {self.tracking_file}")

    def _load_usage_data(self) -> Dict:
        """Load asset usage data from JSON file"""
        try:
            if self.tracking_file.exists():
                with open(self.tracking_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    logger.info(f"📊 Loaded existing asset usage data")
                    return data
        except Exception as e:
            logger.warning(f"⚠️ Failed to load asset usage data: {e}")

        base_data = {
            "background_videos": {"used": [], "last_reset": datetime.now().isoformat()},
            "background_images": {"used": [], "last_reset": datetime.now().isoformat()},
            "background_music": {"used": [], "last_reset": datetime.now().isoformat()},
            "intro_videos": {"used": [], "last_reset": datetime.now().isoformat()},
            "thumbnail_backgrounds": {"used": [], "last_reset": datetime.now().isoformat()}
        }
        logger.info("📊 Initialized new asset usage tracking")
        return base_data

    def _save_usage_data(self):
        """Save asset usage data to JSON file"""
        try:
            self.tracking_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.tracking_file, 'w', encoding='utf-8') as f:
                json.dump(self.usage_data, f, indent=2)
            logger.debug("📊 Saved asset usage data")
        except Exception as e:
            logger.warning(f"⚠️ Failed to save asset usage data: {e}")

    def add_asset(self, asset_type: str, asset_path: str):
        """Add an asset to the tracking system"""
        try:
            if asset_type not in self.usage_data:
                self.usage_data[asset_type] = {"used": [], "last_reset": datetime.now().isoformat()}

            # Clear cache when adding new assets
            if asset_type in self.available_assets:
                del self.available_assets[asset_type]

            logger.debug(f"📝 Added asset to tracking: {Path(asset_path).name} in {asset_type}")

        except Exception as e:
            logger.warning(f"⚠️ Failed to add asset {asset_path} to {asset_type}: {e}")

    def get_available_assets(self, asset_type: str) -> List[str]:
        """Get list of available assets that haven't been used recently"""
        try:
            # Check cache first
            if asset_type in self.available_assets:
                return self.available_assets[asset_type]

            # Get asset directory based on type
            asset_dirs = {
                "background_videos": "background_videos",
                "background_images": "background_images",
                "background_music": "background_music",
                "intro_videos": "intro_videos",
                "thumbnail_backgrounds": "backgrounds"
            }

            if asset_type not in asset_dirs:
                logger.warning(f"❌ Unknown asset type: {asset_type}")
                return []

            asset_path = Path.cwd() / "assets" / asset_dirs[asset_type]
            if not asset_path.exists():
                logger.warning(f"📁 Asset path does not exist: {asset_path}")
                return []

            # Get all files based on asset type
            files = []
            if asset_type == "background_videos":
                for ext in ['*.mp4', '*.avi', '*.mov', '*.mkv', '*.webm']:
                    files.extend(asset_path.glob(ext))
            elif asset_type == "background_images":
                for ext in ['*.jpg', '*.jpeg', '*.png', '*.webp']:
                    files.extend(asset_path.glob(ext))
            elif asset_type == "background_music":
                for ext in ['*.mp3', '*.wav', '*.m4a', '*.aac', '*.ogg']:
                    files.extend(asset_path.glob(ext))
                    files.extend(asset_path.glob(ext.upper()))
            elif asset_type == "intro_videos":
                for ext in ['*.mp4', '*.avi', '*.mov', '*.mkv']:
                    files.extend(asset_path.glob(ext))
            elif asset_type == "thumbnail_backgrounds":
                for ext in ['*.jpg', '*.jpeg', '*.png', '*.webp']:
                    files.extend(asset_path.glob(ext))
                    files.extend(asset_path.glob(ext.upper()))

            if not files:
                logger.warning(f"📁 No files found in: {asset_path}")
                return []

            # Filter out recently used assets
            used_assets = set(self.usage_data.get(asset_type, {}).get("used", []))
            available = [str(f) for f in files if str(f) not in used_assets]

            # If all assets have been used, reset and use all
            if not available and files:
                logger.info(f"🔄 All {asset_type} have been used, resetting usage tracking")
                self.usage_data[asset_type]["used"] = []
                available = [str(f) for f in files]
                self._save_usage_data()

            # Sort by filename for consistent ordering
            available.sort()

            # Cache the result
            self.available_assets[asset_type] = available

            return available

        except Exception as e:
            logger.warning(f"⚠️ Failed to get available assets for {asset_type}: {e}")
            return []

    def get_available_assets_with_reuse_limit(self, asset_type: str, video_id: str) -> List[str]:
        """
        Get assets respecting reuse limits per video
        """
        all_assets = self.get_available_assets(asset_type)

        # Track reuse counts for this video
        if video_id not in self.asset_reuse_count:
            self.asset_reuse_count[video_id] = {}

        reuse_counts = self.asset_reuse_count[video_id]

        # Filter assets that have been reused too many times
        available = []
        for asset in all_assets:
            count = reuse_counts.get(asset, 0)
            if count < self.max_reuse_per_video:
                available.append(asset)

        # If all assets have been used too many times, reset for this video
        if not available and all_assets:
            logger.info(f"🔄 All assets used {self.max_reuse_per_video} times, resetting for {video_id}")
            self.asset_reuse_count[video_id] = {}
            available = all_assets.copy()

        return available

    def select_asset(self, asset_type: str, sequence: int) -> Optional[str]:
        """Select asset based on sequence number"""
        available = self.get_available_assets(asset_type)
        if not available:
            return None

        # Use sequence number to select asset (round-robin)
        selected_index = (sequence - 1) % len(available)
        selected_asset = available[selected_index]
        logger.debug(f"🎯 Selected asset: {Path(selected_asset).name} from {asset_type}")
        return selected_asset

    def mark_asset_used(self, asset_type: str, asset_path: str):
        """Mark an asset as used"""
        if asset_type not in self.usage_data:
            self.usage_data[asset_type] = {"used": [], "last_reset": datetime.now().isoformat()}

        # Convert to string for JSON serialization
        asset_str = str(asset_path)

        if asset_str not in self.usage_data[asset_type]["used"]:
            self.usage_data[asset_type]["used"].append(asset_str)
            # Clear cache when marking assets used
            if asset_type in self.available_assets:
                del self.available_assets[asset_type]
            self._save_usage_data()
            logger.debug(f"📝 Marked {Path(asset_str).name} as used in {asset_type}")

    def mark_asset_used_with_count(self, asset_type: str, asset_path: str, video_id: str):
        """Mark asset as used with reuse counting"""
        # Existing usage tracking
        self.mark_asset_used(asset_type, asset_path)

        # Reuse counting for this video
        if video_id not in self.asset_reuse_count:
            self.asset_reuse_count[video_id] = {}

        reuse_counts = self.asset_reuse_count[video_id]
        asset_str = str(asset_path)
        reuse_counts[asset_str] = reuse_counts.get(asset_str, 0) + 1

        logger.debug(f"📊 Asset {Path(asset_str).name} used {reuse_counts[asset_str]} times")

    def reset_usage(self, asset_type: str = None):
        """Reset usage tracking for specific asset type or all"""
        if asset_type:
            if asset_type in self.usage_data:
                self.usage_data[asset_type]["used"] = []
                self.usage_data[asset_type]["last_reset"] = datetime.now().isoformat()
                # Clear cache
                if asset_type in self.available_assets:
                    del self.available_assets[asset_type]
                logger.info(f"🔄 Reset usage tracking for {asset_type}")
        else:
            for atype in self.usage_data:
                self.usage_data[atype]["used"] = []
                self.usage_data[atype]["last_reset"] = datetime.now().isoformat()
            # Clear all cache
            self.available_assets.clear()
            logger.info("🔄 Reset usage tracking for all asset types")

        self._save_usage_data()

    def reset_reuse_count(self, video_id: str):
        """Reset reuse count for a specific video"""
        if video_id in self.asset_reuse_count:
            del self.asset_reuse_count[video_id]
            logger.info(f"🔄 Reset reuse count for video {video_id}")

    def get_asset_stats(self) -> Dict[str, Dict[str, int]]:
        """Get statistics about available vs used assets"""
        stats = {}
        for asset_type in self.usage_data:
            available = self.get_available_assets(asset_type)
            used_count = len(self.usage_data[asset_type]["used"])
            stats[asset_type] = {
                "available": len(available),
                "used": used_count,
                "total": len(available) + used_count
            }
        return stats