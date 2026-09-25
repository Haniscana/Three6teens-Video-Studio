import os
from typing import Dict, Any

try:
    from googleapiclient.discovery import build
except ImportError:
    build = None


class YouTubeAnalyticsFetcher:
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.getenv("YOUTUBE_API_KEY")

        if build and self.api_key:
            self.youtube = build("youtube", "v3", developerKey=self.api_key)
        else:
            self.youtube = None

    def fetch_basic_metrics(self, video_id: str) -> Dict[str, Any]:
        """
        NOTE:
        - True CTR requires YouTube Analytics API (OAuth)
        - This is a fallback using public stats
        """

        if not self.youtube:
            return {"error": "YouTube API not configured"}

        try:
            response = self.youtube.videos().list(
                part="statistics",
                id=video_id
            ).execute()

            items = response.get("items", [])
            if not items:
                return {"error": "Video not found"}

            stats = items[0]["statistics"]

            views = int(stats.get("viewCount", 0))
            likes = int(stats.get("likeCount", 0))

            # Proxy metric (NOT real CTR)
            engagement_rate = (likes / views) * 100 if views > 0 else 0

            return {
                "views": views,
                "likes": likes,
                "engagement_rate": round(engagement_rate, 2)
            }

        except Exception as e:
            return {"error": str(e)}