from typing import Dict, List


class ImageScorer:
    """
    Scores images based on relevance, niche, and emotion alignment.
    """

    def __init__(self):
        self.irrelevant_keywords = [
            "animal", "dog", "cat", "nature", "landscape",
            "abstract", "pattern", "background"
        ]

    def score_image(
        self,
        image_data: Dict,
        topic: str,
        niche: str,
        emotion_weights: Dict[str, float]
    ) -> float:
        """
        image_data expected keys:
        {
            "title": str,
            "description": str,
            "tags": List[str]
        }
        """

        score = 0.0

        topic_words = topic.lower().split()
        niche_words = niche.lower().split()

        text_blob = " ".join([
            image_data.get("title", ""),
            image_data.get("description", ""),
            " ".join(image_data.get("tags", []))
        ]).lower()

        # 1. Keyword match (topic relevance)
        for word in topic_words:
            if word in text_blob:
                score += 1.5

        # 2. Niche match
        for word in niche_words:
            if word in text_blob:
                score += 1.0

        # 3. Irrelevant penalty
        for word in self.irrelevant_keywords:
            if word in text_blob:
                score -= 3.0

        # 4. Emotion alignment (simple heuristic)
        score += self._emotion_alignment_score(text_blob, emotion_weights)

        return round(score, 2)

    def _emotion_alignment_score(
        self,
        text: str,
        emotion_weights: Dict[str, float]
    ) -> float:
        """
        Boost score if image text matches dominant emotions
        """

        score = 0.0

        emotion_keywords = {
            "fear": ["sick", "hospital", "pain", "danger"],
            "curiosity": ["mystery", "unknown", "hidden"],
            "urgency": ["emergency", "fast", "critical"],
            "hope": ["happy", "smile", "success", "healthy"]
        }

        for emotion, keywords in emotion_keywords.items():
            weight = emotion_weights.get(emotion, 1.0)

            for word in keywords:
                if word in text:
                    score += 0.5 * weight

        return score