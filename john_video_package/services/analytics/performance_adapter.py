import json
import os
from typing import List


class PerformanceAdapter:
    def __init__(self, storage_path: str = "data/video_performance.json"):
        self.storage_path = storage_path

    def _load(self):
        if not os.path.exists(self.storage_path):
            return {"videos": []}

        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"videos": []}

    def _extract_patterns(self, videos):
        if not videos:
            return ""

        insights = []

        high_engagement = [
            v for v in videos
            if (v.get("metrics", {}).get("engagement_rate") or 0) > 5
        ]

        low_engagement = [
            v for v in videos
            if (v.get("metrics", {}).get("engagement_rate") or 0) < 2
        ]

        if high_engagement:
            insights.append("High engagement videos use strong curiosity or urgency hooks.")

        if low_engagement:
            insights.append("Avoid weak openings and slow intros.")

        insights.append("Match tone to topic; do not force fear in non-serious content.")

        return "\n".join(insights)

    def get_adaptive_context(self, topic: str, audience: str) -> str:
        data = self._load()
        videos = data.get("videos", [])

        insights = self._extract_patterns(videos)

        return f"""
[PERFORMANCE INTELLIGENCE]

Use these learned patterns from past videos:

{insights}

Apply them naturally without forcing patterns.
"""