import json
import os
import random
import re
from typing import List


class HookGenerator:
    def __init__(self, repo_path: str = None):
        if repo_path is None:
            repo_path = os.path.join(
                os.path.dirname(__file__),
                "hook_repository.json"
            )

        with open(repo_path, "r", encoding="utf-8") as f:
            self.repo = json.load(f)

    # ---------------------------
    # 🔍 Detect topic type
    # ---------------------------
    def detect_topic_type(self, topic: str) -> str:
        t = topic.lower()

        if any(w in t for w in ["diabetes", "disease", "symptom", "health", "blood", "medical"]):
            return "medical"

        if any(w in t for w in ["money", "income", "bank", "finance", "rich"]):
            return "finance"

        if any(w in t for w in ["story", "betrayal", "love", "truth"]):
            return "story"

        return "general"

    # ---------------------------
    # 🧠 Clean topic
    # ---------------------------
    def _normalize_topic(self, topic: str) -> str:
        topic = topic.lower().strip()

        noise = [
            "how to",
            "the truth about",
            "hidden truth about",
            "guide to",
            "everything about",
        ]

        for n in noise:
            if topic.startswith(n):
                topic = topic.replace(n, "").strip()

        return topic.upper()

    # ---------------------------
    # 🎯 Smart templates
    # ---------------------------
    def _get_templates(self, topic_type: str) -> List[str]:

        if topic_type == "medical":
            return [
                "{topic} CAN KILL YOU",
                "WARNING: {topic} SIGNS",
                "YOU MISSED THIS {topic}",
                "THIS {topic} IS DANGEROUS",
                "DOCTORS WON’T TELL YOU THIS",
            ]

        if topic_type == "finance":
            return [
                "YOU'RE LOSING MONEY",
                "STOP DOING THIS",
                "THIS IS WHY YOU’RE BROKE",
                "THE TRUTH ABOUT {topic}",
                "THIS MAKES YOU POOR",
            ]

        if topic_type == "story":
            return [
                "THIS STORY WILL SHOCK YOU",
                "YOU WON’T BELIEVE THIS",
                "THIS CHANGES EVERYTHING",
                "THE TRUTH WILL SHOCK YOU",
            ]

        return [
            "THIS CHANGES EVERYTHING",
            "YOU NEED TO SEE THIS",
            "STOP DOING THIS",
        ]

    # ---------------------------
    # ⚡ Power prefix (controlled)
    # ---------------------------
    def _inject_power(self, hook: str) -> str:
        power_words = self.repo.get("power_words", [])
        if random.random() < 0.4:
            word = random.choice(power_words)
            return f"{word}: {hook}"
        return hook

    # ---------------------------
    # 🧼 Clean grammar
    # ---------------------------
    def _clean_hook(self, hook: str) -> str:
        hook = re.sub(r"\s+", " ", hook)
        hook = hook.replace("  ", " ")
        return hook.strip().upper()

    # ---------------------------
    # 🚫 Remove bad patterns
    # ---------------------------
    def _is_bad_hook(self, hook: str) -> bool:
        bad_patterns = [
            "ABOUT MAKE",
            "WITH HIDDEN TRUTH",
            "MISTAKE IS FATAL",
        ]

        return any(p in hook for p in bad_patterns)

    # ---------------------------
    # 🚀 MAIN GENERATOR
    # ---------------------------
    def generate_hooks(self, topic: str, max_hooks: int = 8) -> List[str]:
        topic_clean = self._normalize_topic(topic)
        topic_type = self.detect_topic_type(topic)

        templates = self._get_templates(topic_type)

        hooks = set()

        for template in templates:
            if "{topic}" in template:
                hook = template.replace("{topic}", topic_clean)
            else:
                hook = template

            hook = self._inject_power(hook)
            hook = self._clean_hook(hook)

            if not self._is_bad_hook(hook):
                hooks.add(hook)

        # limit
        hooks = list(hooks)
        random.shuffle(hooks)

        return hooks[:max_hooks]