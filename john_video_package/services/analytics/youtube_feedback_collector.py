import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, Any


class YouTubeFeedbackCollector:
    def __init__(self, storage_path: str = None):
        self.storage_path = storage_path or "data/video_performance.json"
        Path(os.path.dirname(self.storage_path)).mkdir(parents=True, exist_ok=True)

    def _load(self) -> Dict[str, Any]:
        if not os.path.exists(self.storage_path):
            return {"videos": []}
        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"videos": []}

    def _save(self, data: Dict[str, Any]):
        with open(self.storage_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def store_video_metadata(self, topic: str, title: str, video_id: str):
        data = self._load()

        entry = {
            "topic": topic,
            "title": title,
            "video_id": video_id,
            "created_at": datetime.utcnow().isoformat(),
            "metrics": {
                "ctr": None,
                "watch_time": None,
                "retention": None
            }
        }

        data["videos"].append(entry)
        self._save(data)

    def update_metrics(self, video_id: str, metrics: Dict[str, Any]):
        data = self._load()

        for v in data["videos"]:
            if v["video_id"] == video_id:
                v["metrics"].update(metrics)
                v["last_updated"] = datetime.utcnow().isoformat()
                break

        self._save(data)