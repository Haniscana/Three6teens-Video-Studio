import re
from typing import Dict


class EmotionEngine:
    """
    Determines emotional weighting based on topic analysis.
    Lightweight, deterministic, and extensible.
    """

    def __init__(self):
        # Base default weights (neutral state)
        self.base_weights = {
            "fear": 1.0,
            "curiosity": 1.0,
            "urgency": 1.0,
            "hope": 1.0
        }

        # Keyword signals per emotion
        self.emotion_keywords = {
            "fear": [
                "disease", "cancer", "death", "kill", "danger",
                "risk", "infection", "complications", "symptoms"
            ],
            "curiosity": [
                "truth", "secret", "hidden", "why", "how",
                "explained", "inside", "unknown"
            ],
            "urgency": [
                "now", "today", "fast", "quick", "immediately",
                "urgent", "warning", "stop"
            ],
            "hope": [
                "cure", "treatment", "fix", "improve",
                "heal", "solution", "recovery"
            ]
        }

    def analyze_topic(self, topic: str) -> Dict[str, float]:
        """
        Main entry point.
        Returns emotion weights based on topic.
        """

        topic_clean = topic.lower()

        weights = self.base_weights.copy()

        # Count keyword matches
        for emotion, keywords in self.emotion_keywords.items():
            for keyword in keywords:
                if re.search(rf"\b{keyword}\b", topic_clean):
                    weights[emotion] += 0.5

        # Normalize weights (prevent explosion)
        weights = self._normalize(weights)

        return weights

    def _normalize(self, weights: Dict[str, float]) -> Dict[str, float]:
        values = list(weights.values())

        # If all values are equal → return as-is (no signal)
        if len(set(values)) == 1:
            return weights

        max_weight = max(values)

        normalized = {
            k: round((v / max_weight) * 2.0, 2)
            for k, v in weights.items()
        }

        return normalized