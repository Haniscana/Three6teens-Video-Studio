"""
Music presets for different medical content types
"""

MEDICAL_MUSIC_PRESETS = {
    # Pregnancy & Prenatal Care
    "pregnancy_education": {
        "style": "patient_friendly",
        "tempo": "slow",
        "instruments": ["harp", "flute", "warm_pads"],
        "mood": "gentle, reassuring, comforting"
    },

    # Medical Procedures & Clinical
    "clinical_procedures": {
        "style": "professional_healthcare",
        "tempo": "medium",
        "instruments": ["clean_synth", "plucked", "electronics"],
        "mood": "precise, clean, authoritative"
    },

    # Health Education
    "health_education": {
        "style": "medical_educational",
        "tempo": "medium-slow",
        "instruments": ["piano", "strings", "soft_percussion"],
        "mood": "trustworthy, clear, warm"
    },

    # Emergency & Urgent Care
    "emergency_care": {
        "style": "scientific_authoritative",
        "tempo": "medium-fast",
        "instruments": ["synth", "precise_rhythm", "strings"],
        "mood": "urgent, competent, reliable"
    },

    # Patient Stories & Empathy
    "patient_stories": {
        "style": "calm_reassuring",
        "tempo": "slow",
        "instruments": ["strings", "piano", "warm_pads"],
        "mood": "empathetic, supportive, hopeful"
    }
}

def get_music_preset_for_topic(topic: str) -> dict:
    """Get appropriate music preset based on topic content"""
    topic_lower = topic.lower()

    if any(word in topic_lower for word in ['pregnancy', 'prenatal', 'baby', 'mother', 'birth']):
        return MEDICAL_MUSIC_PRESETS["pregnancy_education"]
    elif any(word in topic_lower for word in ['procedure', 'surgery', 'clinical', 'treatment', 'operation']):
        return MEDICAL_MUSIC_PRESETS["clinical_procedures"]
    elif any(word in topic_lower for word in ['emergency', 'urgent', 'critical', 'life-threatening']):
        return MEDICAL_MUSIC_PRESETS["emergency_care"]
    elif any(word in topic_lower for word in ['story', 'experience', 'journey', 'recovery', 'support']):
        return MEDICAL_MUSIC_PRESETS["patient_stories"]
    else:
        return MEDICAL_MUSIC_PRESETS["health_education"]  # Default