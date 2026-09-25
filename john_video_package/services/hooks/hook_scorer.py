import json
import os
from typing import List, Tuple


class HookScorer:
    OVERUSED_PATTERNS = [
        "mistake is fatal",
        "can kill you",
    ]

    def __init__(self, repo_path: str = None):
        if repo_path is None:
            repo_path = os.path.join(
                os.path.dirname(__file__),
                "hook_repository.json"
            )

        with open(repo_path, "r", encoding="utf-8") as f:
            self.repo = json.load(f)

    # ✅ FIXED
    def penalty_for_repetition(self, hook: str) -> float:
        hook_lower = hook.lower()
        penalty = 0

        for pattern in self.OVERUSED_PATTERNS:
            if pattern in hook_lower:
                penalty += 1.5

        return penalty

    def score_hook(self, hook: str) -> float:
        score = 0.0

        # ✅ FIXED CALL
        score -= self.penalty_for_repetition(hook)

        hook_upper = hook.upper()

        # 1. Emotion scoring
        emotion_map = self.repo.get("emotion_map", {})
        for emotion, keywords in emotion_map.items():
            for keyword in keywords:
                if keyword in hook_upper:
                    score += 1.5

        # 2. Length optimization
        word_count = len(hook.split())
        if 3 <= word_count <= 8:
            score += 2
        elif word_count > 10:
            score -= 1

        # 3. Pattern triggers
        if ":" in hook:
            score += 1

        if "YOU" in hook_upper:
            score += 1.5

        if "THIS" in hook_upper:
            score += 1

        if hook.isupper():
            score += 1

        return score

    def rank_hooks(self, hooks: List[str]) -> List[Tuple[str, float]]:
        scored = [(hook, self.score_hook(hook)) for hook in hooks]
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored

    # ✅ FIXED (add self)
    def diversify_hooks(self, ranked_hooks: List[Tuple[str, float]]) -> List[Tuple[str, float]]:
        used_patterns = set()
        diversified = []

        for hook, score in ranked_hooks:
            pattern_key = hook.lower()

            # normalize patterns
            pattern_key = pattern_key.replace("mistake is fatal", "fatal")
            pattern_key = pattern_key.replace("can kill you", "kill")
            pattern_key = pattern_key.replace("stop doing this", "stop")

            if pattern_key in used_patterns:
                continue

            diversified.append((hook, score))
            used_patterns.add(pattern_key)

            if len(diversified) == 5:
                break

        return diversified