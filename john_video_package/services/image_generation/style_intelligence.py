def detect_style(topic: str) -> dict:
    t = topic.lower()

    if any(x in t for x in ["hiv", "disease", "symptom", "infection"]):
        return {
            "mode": "hybrid",
            "emotion": "controlled_concern",
            "visual": "clean_medical_dramatic"
        }

    elif any(x in t for x in ["money", "success", "business"]):
        return {
            "mode": "hybrid",
            "emotion": "curiosity_urgency",
            "visual": "bold_thumbnail"
        }

    elif any(x in t for x in ["story", "life", "experience"]):
        return {
            "mode": "hybrid",
            "emotion": "curiosity",
            "visual": "cinematic"
        }

    return {
        "mode": "hybrid",
        "emotion": "curiosity",
        "visual": "clean_modern"
    }