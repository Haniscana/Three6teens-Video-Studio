# services/scene_analyzer/scene_analyzer.py

import re
from typing import List, Dict


class SceneAnalyzer:
    def __init__(self):
        # Core medical + narrative patterns
        self.patterns = {
            "infection": ["infection", "bacteria", "virus", "spread", "transmitted"],
            "anatomy": ["heart", "lungs", "uterus", "blood", "organ", "body"],
            "warning": ["danger", "risk", "untreated", "complication", "fatal"],
            "treatment": ["treatment", "drug", "antibiotic", "therapy", "dose"],
            "symptom": ["pain", "fever", "discharge", "burning", "swelling"]
        }
        self.body_parts = [
            "uterus", "penis", "vagina", "heart", "lungs",
            "blood", "kidney", "liver", "skin", "brain"
        ]

        self.hook_words = ["did you know", "what happens", "this is why"]
        self.transition_words = ["then", "next", "after", "later"]
        self.emphasis_words = ["very", "extremely", "serious", "critical"]

    # ---------------------------
    # STEP 1: Split script
    # ---------------------------
    def split_into_scenes(self, script: str) -> List[str]:
        sentences = re.split(r'[.!?]', script)
        return [s.strip() for s in sentences if s.strip()]

    # ---------------------------
    # STEP 2: Detect scene type
    # ---------------------------
    def detect_scene_type(self, text: str) -> str:
        for category, words in self.patterns.items():
            if any(word in text.lower() for word in words):
                return category
        return "general"

    # ---------------------------
    # STEP 3: Detect narrative role
    # ---------------------------
    def detect_role(self, text: str, index: int) -> str:
        text_lower = text.lower()

        if index == 0 or any(hook in text_lower for hook in self.hook_words):
            return "hook"

        if any(word in text_lower for word in self.transition_words):
            return "transition"

        if "why" in text_lower or "how" in text_lower:
            return "explanation"

        return "statement"

    # ---------------------------
    # STEP 4: Detect emotion/tone
    # ---------------------------
    def detect_tone(self, text: str) -> str:
        text_lower = text.lower()

        if any(word in text_lower for word in ["danger", "fatal", "risk"]):
            return "serious"

        if any(word in text_lower for word in ["pain", "suffering"]):
            return "emotional"

        if any(word in text_lower for word in ["treatment", "cure"]):
            return "hopeful"

        return "neutral"

    # ---------------------------
    # STEP 5: Assign importance
    # ---------------------------
    def assign_importance(self, scene_type: str, role: str) -> str:
        if role == "hook":
            return "high"

        if scene_type in ["infection", "warning"]:
            return "high"

        if scene_type in ["anatomy", "symptom"]:
            return "medium"

        return "low"

    def detect_body_part(self, text: str) -> str:
        text_lower = text.lower()
        for part in self.body_parts:
            if part in text_lower:
                return part
        return "general"

    # ---------------------------
    # MAIN ANALYSIS
    # ---------------------------
    def analyze_scene(self, text: str, index: int) -> Dict:
        scene_type = self.detect_scene_type(text)
        role = self.detect_role(text, index)
        tone = self.detect_tone(text)
        importance = self.assign_importance(scene_type, role)
        body_part = self.detect_body_part(text)

        return {
            "id": index,
            "text": text,
            "scene_type": scene_type,
            "role": role,
            "tone": tone,
            "importance": importance,
            "body_part": body_part
        }

    # ---------------------------
    # FULL SCRIPT PROCESS
    # ---------------------------
    def process_script(self, script: str) -> List[Dict]:
        scenes = self.split_into_scenes(script)

        analyzed = []
        for i, scene in enumerate(scenes):
            analyzed.append(self.analyze_scene(scene, i))

        return analyzed