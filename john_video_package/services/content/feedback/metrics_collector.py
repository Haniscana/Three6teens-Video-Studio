class MetricsCollector:
    def collect(self, video_data: dict) -> dict:
        """
        video_data can come from:
        - YouTube API (later)
        - Manual input (for now)
        """

        return {
            "ctr": video_data.get("ctr", 0),
            "avg_watch_time": video_data.get("avg_watch_time", 0),
            "retention": video_data.get("retention", 0),
            "views": video_data.get("views", 0),
            "likes": video_data.get("likes", 0),
        }