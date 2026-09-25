"""
Lightweight Gender Detection based on topic/scene analysis
No ML - pure keyword matching for Celeron compatibility
"""

from typing import Dict, List, Optional

class GenderDetector:
    """
    Determines gender focus based on topic and scene content
    Rules:
    - uterus/vagina/pregnancy/ovary → FEMALE only
    - penis/prostate/testicle → MALE only
    - General → neutral allowed
    """

    # Female-specific keywords (strict)
    FEMALE_KEYWORDS = [
        "uterus", "vagina", "cervix", "ovary", "ovaries", "fallopian",
        "pregnancy", "pregnant", "menstrual", "period", "menopause",
        "breastfeeding", "lactation", "cervical", "endometriosis",
        "fibroid", "mammogram", "pap smear", "obgyn", "ob-gyn",
        "clitoris", "vulva", "labia", "hysterectomy", "oophorectomy",
        "estrogen", "progesterone", "menarche", "preeclampsia",
        "gestational", "amniotic", "placenta", "umbilical"
    ]

    # Male-specific keywords (strict)
    MALE_KEYWORDS = [
        "penis", "prostate", "testicle", "testes", "testicular",
        "scrotum", "semen", "sperm", "ejaculation", "erectile",
        "erection", "impotence", "androgen", "testosterone",
        "vasectomy", "circumcision", "foreskin", "glans",
        "epididymis", "vas deferens", "seminal vesicle",
        "benign prostatic hyperplasia", "bph", "prostatitis",
        "priapism", "premature ejaculation", "andropause"
    ]

    # Gender-neutral body parts (allow any)
    NEUTRAL_BODY_PARTS = [
        "heart", "lungs", "lung", "brain", "kidney", "liver",
        "stomach", "intestine", "colon", "spine", "bone",
        "muscle", "skin", "blood", "vein", "artery", "nerve",
        "cell", "tissue", "organ", "skeleton", "rib", "skull",
        "pancreas", "thyroid", "adrenal", "spleen", "bladder",
        "ureter", "urethra", "diaphragm", "esophagus", "trachea"
    ]

    def __init__(self):
        self.cache = {}

    def detect_gender_focus(self, text: str) -> str:
        """
        Determine gender focus from text
        Returns: "female", "male", or "neutral"
        """
        # Check cache first
        cache_key = text.lower().strip()
        if cache_key in self.cache:
            return self.cache[cache_key]

        text_lower = text.lower()

        # Check female keywords (strict)
        for keyword in self.FEMALE_KEYWORDS:
            if keyword in text_lower:
                self.cache[cache_key] = "female"
                return "female"

        # Check male keywords (strict)
        for keyword in self.MALE_KEYWORDS:
            if keyword in text_lower:
                self.cache[cache_key] = "male"
                return "male"

        # Default neutral
        self.cache[cache_key] = "neutral"
        return "neutral"

    def is_female_specific(self, text: str) -> bool:
        """Check if text is female-specific"""
        text_lower = text.lower()
        return any(kw in text_lower for kw in self.FEMALE_KEYWORDS)

    def is_male_specific(self, text: str) -> bool:
        """Check if text is male-specific"""
        text_lower = text.lower()
        return any(kw in text_lower for kw in self.MALE_KEYWORDS)

    def get_preferred_gender(self, scene_data: Dict, topic: str) -> str:
        """
        Get preferred gender based on scene + topic
        Returns: "female", "male", or "neutral"
        """
        # Check scene text first
        scene_text = scene_data.get('text', '')
        scene_gender = self.detect_gender_focus(scene_text)

        if scene_gender != "neutral":
            return scene_gender

        # Check body part from scene analyzer
        body_part = scene_data.get('body_part', '')
        if body_part in self.FEMALE_KEYWORDS:
            return "female"
        if body_part in self.MALE_KEYWORDS:
            return "male"

        # Check topic
        topic_gender = self.detect_gender_focus(topic)
        if topic_gender != "neutral":
            return topic_gender

        return "neutral"

    def score_gender_match(self, asset: Dict, preferred_gender: str) -> float:
        """
        Score how well asset matches preferred gender
        Returns: 1.0 (perfect), 0.5 (neutral acceptable), 0.0 (wrong gender)
        """
        if preferred_gender == "neutral":
            return 1.0  # Neutral prefers everything equally

        asset_gender = asset.get('detected_gender', 'neutral')

        if asset_gender == preferred_gender:
            return 1.0
        elif asset_gender == "neutral":
            return 0.5  # Neutral is acceptable but not ideal
        else:
            return 0.0  # Wrong gender - exclude