import os
from pathlib import Path
from typing import List, Dict, Optional


class AssetMatcher:
    def __init__(self, asset_dir="assets/background_images"):
        self.asset_dir = Path(asset_dir)
        self.assets = self._scan_assets()

    # ---------------------------
    # Scan all images/videos
    # ---------------------------
    def _scan_assets(self) -> List[Dict]:
        assets = []

        if not self.asset_dir.exists():
            return assets

        for file in self.asset_dir.glob("*"):
            if file.suffix.lower() in [".jpg", ".png", ".jpeg", ".mp4"]:
                assets.append({
                    "path": str(file),
                    "name": file.stem.lower(),
                    "type": "video" if file.suffix == ".mp4" else "image",
                    "source": self._detect_source(file.name)
                })

        return assets

    # ---------------------------
    # Detect source type
    # ---------------------------
    def _detect_source(self, filename: str) -> str:
        name = filename.lower()

        if "pexels" in name or "pixabay" in name:
            return "stock"

        if "ai" in name or "generated" in name:
            return "ai"

        return "unknown"

    # ---------------------------
    # Match asset to scene
    # ---------------------------
    def find_best_match(self, scene: Dict) -> Optional[str]:
        best_score = 0
        best_asset = None

        keywords = [
            scene["scene_type"],
            scene["body_part"],
            scene["tone"]
        ]

        for asset in self.assets:
            score = 0

            for word in keywords:
                if word and word in asset["name"]:
                    score += 2

            # Prefer AI images for high importance scenes
            if scene["importance"] == "high" and asset["source"] == "ai":
                score += 2

            # Prefer video for dynamic scenes
            if scene["role"] == "hook" and asset["type"] == "video":
                score += 2

            if score > best_score:
                best_score = score
                best_asset = asset["path"]

        return best_asset