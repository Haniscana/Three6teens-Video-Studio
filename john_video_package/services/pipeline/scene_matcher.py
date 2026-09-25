"""
Scene Matcher - Connects SceneAnalyzer to AssetSelector
Determines media type (image/video) based on scene content
MEDICAL-FIRST with intelligent generic fallback
"""

from typing import Dict, Optional, List
import logging

logger = logging.getLogger(__name__)


class SceneMatcher:
    """
    Determines best media type and builds search queries for each scene
    MEDICAL CONTENT GETS HIGHEST PRECISION
    """

    # MEDICAL-SPECIFIC VIDEO INDICATORS (highest priority)
    MEDICAL_VIDEO_INDICATORS = [
        # Procedures & Interventions
        'surgery', 'operation', 'surgical', 'incision', 'suture', 'stitch',
        'catheter', 'intubation', 'resuscitation', 'cpr', 'defibrillation',
        'ventilator', 'endoscopy', 'colonoscopy', 'laparoscopy',
        'injection', 'infusion', 'dialysis', 'transfusion',

        # Examinations & Diagnostics
        'ultrasound', 'mri scan', 'ct scan', 'x-ray', 'fluoroscopy',
        'physical exam', 'examination', 'palpation', 'auscultation',
        'speculum', 'colposcopy', 'biopsy', 'endotracheal',

        # Therapeutic & Rehab
        'physical therapy', 'rehabilitation', 'massage', 'manipulation',
        'exercise', 'breathing', 'inhaler', 'nebulizer',

        # Patient Interactions
        'walkthrough', 'demonstration', 'how to', 'step by step',
        'procedure', 'technique', 'method', 'approach'
    ]

    # MEDICAL-SPECIFIC IMAGE INDICATORS
    MEDICAL_IMAGE_INDICATORS = [
        # Anatomical & Diagnostic Images
        'anatomy', 'cross-section', 'dissection', 'specimen',
        'xray', 'x-ray', 'mri', 'ct', 'ct scan', 'pet scan',
        'ultrasound image', 'sonogram', 'echocardiogram',
        'microscope', 'histology', 'pathology', 'cytology',
        'slide', 'stain', 'immunohistochemistry',

        # Diagrams & Visualizations
        'diagram', 'chart', 'graph', 'flowchart', 'algorithm',
        'illustration', 'drawing', 'rendering', '3d render',
        'model', 'animation', 'schematic', 'infographic',

        # Clinical Documentation
        'ecg', 'eeg', 'emg', 'waveform', 'tracing',
        'laboratory result', 'lab value', 'reference range'
    ]

    # GENERIC VIDEO INDICATORS (fallback for non-medical)
    GENERIC_VIDEO_INDICATORS = [
        'process', 'demonstration', 'tutorial', 'walkthrough',
        'how to', 'guide', 'instructions', 'follow along',
        'shows', 'example', 'case study'
    ]

    # GENERIC IMAGE INDICATORS
    GENERIC_IMAGE_INDICATORS = [
        'diagram', 'chart', 'graph', 'illustration', 'visualization',
        'explanation', 'definition', 'concept', 'overview', 'summary',
        'comparison', 'contrast', 'table', 'list'
    ]

    # Importance affects duration
    IMPORTANCE_DURATION = {
        'high': 12,  # Show longer for critical content
        'medium': 8,  # Standard
        'low': 5  # Quick cut for filler
    }

    def __init__(self):
        self.cache = {}
        self.is_medical_content = None

    def set_medical_context(self, is_medical: bool):
        """Set whether current content is medical for priority rules"""
        self.is_medical_content = is_medical

    def determine_media_type(self, scene_data: Dict) -> str:
        """Decide whether scene needs image or video - works for ANY topic"""
        scene_text = scene_data.get('text', '').lower()
        scene_type = scene_data.get('scene_type', '')

        # ========== VIDEO INDICATORS (works for ANY topic) ==========
        # These indicate action/demonstration → use video
        video_indicators = [
            # Process/action words
            'procedure', 'surgery', 'operation', 'technique', 'method',
            'process', 'how to', 'demonstration', 'walkthrough', 'tutorial',
            'guide', 'instructions', 'step by step', 'shows', 'example',
            # Movement/action
            'exercise', 'movement', 'breathing', 'practice', 'perform',
            'apply', 'use', 'take', 'inject', 'administer',
            # Business/Tech
            'demo', 'presentation', 'workshop', 'training', 'webinar',
            'meeting', 'interview', 'discussion', 'talk', 'speech',
            # Lifestyle
            'cooking', 'recipe', 'workout', 'yoga', 'meditation',
            'dance', 'sports', 'game', 'play',
            # Educational
            'lecture', 'class', 'lesson', 'course', 'seminar'
        ]

        if any(ind in scene_text for ind in video_indicators):
            return 'video'

        # ========== IMAGE INDICATORS (works for ANY topic) ==========
        # These indicate static information → use image
        image_indicators = [
            # Visual aids
            'diagram', 'chart', 'graph', 'illustration', 'drawing',
            'infographic', 'map', 'table', 'list', 'checklist',
            # Anatomy/Structure (non-medical too)
            'anatomy', 'structure', 'cross-section', 'layout', 'blueprint',
            'schematic', 'model', 'render', 'visualization',
            # Documents
            'document', 'form', 'template', 'example', 'sample',
            'quote', 'saying', 'definition', 'explanation'
        ]

        if any(ind in scene_text for ind in image_indicators):
            return 'image'

        # ========== ROLE-BASED RULES ==========
        role = scene_data.get('role', '')
        if role == 'hook':
            return 'video'  # Hooks engage better with video
        if role == 'explanation':
            return 'image'  # Explanations work well with static images

        # ========== SCENE TYPE RULES ==========
        # These work for ANY topic, not just medical
        if scene_type == 'treatment':
            # Check if it's describing a process vs static info
            if any(word in scene_text for word in ['take', 'apply', 'use', 'inject', 'follow']):
                return 'video'
            return 'image'

        if scene_type == 'symptom':
            # Patient showing symptom = video, description = image
            if any(word in scene_text for word in ['patient', 'person', 'shows', 'experiences']):
                return 'video'
            return 'image'

        if scene_type == 'diagnosis':
            # Tests/diagnosis often use images
            return 'image'

        if scene_type in ['anatomy', 'infection']:
            # Educational content - images are often better
            return 'image'

        # ========== DEFAULT ==========
        # Default to video for engagement, but image is safer for older systems
        return 'video'

    def get_target_duration(self, scene_data: Dict, media_type: str) -> float:
        """Get target duration for this scene - works for ANY topic"""
        importance = scene_data.get('importance', 'medium')
        role = scene_data.get('role', '')

        # Base duration by importance
        importance_map = {'high': 10, 'medium': 7, 'low': 4}
        base_duration = importance_map.get(importance, 7)

        # Adjust based on role
        if role == 'hook':
            base_duration = min(base_duration * 0.7, 5)  # Hooks are shorter
        elif role == 'explanation':
            base_duration = min(base_duration * 1.2, 12)  # Explanations can be longer
        elif role == 'transition':
            base_duration = max(base_duration * 0.8, 3)  # Transitions are shorter

        # Adjust for media type
        if media_type == 'video':
            base_duration = min(base_duration * 1.2, 15)  # Videos can be slightly longer
        else:
            base_duration = max(base_duration * 0.9, 3)  # Images can be shorter

        # Scene type adjustments
        scene_type = scene_data.get('scene_type', '')
        if scene_type == 'treatment' and media_type == 'video':
            base_duration = min(base_duration * 1.3, 15)  # Treatment videos need more time
        elif scene_type == 'diagnosis' and media_type == 'image':
            base_duration = min(base_duration * 1.1, 12)  # Diagnosis images need reading time

        # Ensure reasonable bounds
        return max(3.0, min(base_duration, 15.0))

    def build_search_query(self, scene_data: Dict, topic: str, topic_analysis: Dict = None) -> str:
        prebuilt = scene_data.get("prebuilt_queries")
        if prebuilt:
            # Return the most specific query (first entry) as the primary
            return prebuilt[0] if prebuilt else ""
        query_parts = []

        # If we have topic analysis, use it
        if topic_analysis and topic_analysis.get('category') == 'medical':
            # MEDICAL QUERY BUILDER - PRECISE
            body_part = scene_data.get('body_part', '')
            if body_part and body_part.strip():
                query_parts.append(body_part)

            medical_condition = scene_data.get('medical_condition', '')
            if medical_condition and medical_condition.strip():
                query_parts.append(medical_condition)

            scene_type = scene_data.get('scene_type', '')
            if scene_type and scene_type not in ['general']:
                if scene_type == 'anatomy':
                    query_parts.append('anatomy')
                elif scene_type == 'infection':
                    query_parts.append('infection')
                elif scene_type == 'treatment':
                    query_parts.append('treatment')
                elif scene_type == 'diagnosis':
                    query_parts.append('diagnosis')

            # Add medical context
            query_parts.append('medical')

        else:
            # GENERIC QUERY BUILDER - Smart keyword extraction
            scene_text = scene_data.get('text', '')
            words = scene_text.split()[:8]  # First 8 words usually contain key info
            for word in words:
                if len(word) > 4 and word.lower() not in ['this', 'that', 'these', 'those', 'what', 'when', 'where']:
                    query_parts.append(word.lower())

        # PATCH: generic medical penalty — penalise stock-photo clichés, boost disease entities
        _GENERIC_MEDICAL_PENALTY = {
            "doctor smiling", "hospital hallway", "medical office",
            "clipboard", "waiting room", "generic healthcare", "corporate nurse",
            "smiling doctor", "nurse smiling",
        }
        _TOPIC_ENTITY_BOOST_TYPES = {'anatomy', 'symptom', 'disease', 'treatment', 'diagnosis', 'infection'}

        # Strip penalised terms from query_parts
        query_parts = [p for p in query_parts if p.lower() not in _GENERIC_MEDICAL_PENALTY]

        # If scene_type is a medical entity type, prepend the topic's key noun as anchor
        _scene_type = scene_data.get('scene_type', '')
        if _scene_type in _TOPIC_ENTITY_BOOST_TYPES and topic:
            _anchor_words = [w.lower() for w in topic.split() if len(w) > 4][:2]
            query_parts = _anchor_words + query_parts

        # If we have nothing specific, use topic
        if not query_parts:
            topic_words = topic.split()[:3]
            query_parts.extend(topic_words)

        # Remove duplicates while preserving order
        seen = set()
        unique_parts = []
        for part in query_parts:
            if part not in seen:
                seen.add(part)
                unique_parts.append(part)

        query = ' '.join(unique_parts[:4])
        logger.info(f"🔍 Built search query: '{query}'")
        return query

    def get_search_priority(self, scene_data: Dict) -> str:
        """
        Get search priority based on importance
        Returns: 'high', 'medium', 'low'
        """
        importance = scene_data.get('importance', 'medium')
        role = scene_data.get('role', '')

        if importance == 'high' or role == 'hook':
            return 'high'
        elif importance == 'medium':
            return 'medium'
        else:
            return 'low'