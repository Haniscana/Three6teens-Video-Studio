"""
Topic Analyzer Module
Dynamically detects topic category and adapts search strategy
MEDICAL CONTENT GETS HIGHEST PRECISION
"""

import logging
import re
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


class TopicAnalyzer:
    """
    Analyzes topic to determine best search strategy
    Works for ANY topic - medical, tech, lifestyle, etc.
    MEDICAL content gets specialized treatment
    """

    def __init__(self, config_path: str = None):
        # Load custom categories from JSON config
        self.custom_categories = self._load_custom_categories(config_path)

        # MEDICAL KEYWORDS - Extensive for precision
        self.medical_keywords = {
            # OBSTETRICS & GYNECOLOGY
            'eclampsia', 'preeclampsia', 'pregnancy', 'pregnant', 'antenatal',
            'prenatal', 'postnatal', 'labor', 'delivery', 'childbirth', 'maternal',
            'uterus', 'cervix', 'placenta', 'amniotic', 'fetus', 'fetal',
            'obstetric', 'midwife', 'gynecology', 'menstrual', 'menopause',

            # CARDIOVASCULAR
            'heart', 'cardiac', 'blood', 'cardiovascular', 'hypertension',
            'blood pressure', 'stroke', 'myocardial', 'artery', 'vein',

            # RESPIRATORY
            'lung', 'pulmonary', 'breathing', 'respiratory', 'asthma',
            'pneumonia', 'ventilator', 'oxygen', 'airway',

            # NEUROLOGICAL
            'brain', 'neurological', 'seizure', 'epilepsy', 'stroke',
            'neuro', 'cerebral', 'spinal', 'nerve',

            # ENDOCRINE
            'diabetes', 'thyroid', 'hormone', 'endocrine', 'insulin',
            'glucose', 'metabolic',

            # INFECTIOUS DISEASE
            'infection', 'bacteria', 'virus', 'fever', 'sepsis',
            'antibiotic', 'antiviral', 'immunization', 'vaccine',

            # ONCOLOGY
            'cancer', 'tumor', 'malignant', 'oncology', 'chemotherapy',
            'radiation', 'metastasis', 'biopsy',

            # SURGERY & PROCEDURES
            'surgery', 'operation', 'procedure', 'surgical', 'incision',
            'suture', 'catheter', 'endoscopy', 'laparoscopy', 'c-section',

            # DIAGNOSTICS
            'diagnosis', 'test', 'screen', 'scan', 'ultrasound', 'mri',
            'ct scan', 'x-ray', 'laboratory', 'pathology', 'biopsy',

            # MEDICATIONS & TREATMENT
            'medication', 'drug', 'therapy', 'treatment', 'prescription',
            'dose', 'dosage', 'pharmaceutical', 'clinical',

            # ANATOMY
            'anatomy', 'anatomical', 'organ', 'tissue', 'cell', 'muscle',
            'bone', 'skeleton', 'skull', 'rib', 'spine', 'pelvis'
        }

        # Topic categories with their keyword patterns
        self.categories = {
            'medical': {
                'keywords': list(self.medical_keywords),
                'search_modifiers': ['medical', 'healthcare', 'clinical', 'anatomy'],
                'visual_style': 'medical',
                'prefer_video': True,
                'min_relevance_score': 5.0,
                'precision_mode': True
            },
            'technology': {
                'keywords': ['tech', 'software', 'hardware', 'coding', 'programming',
                            'computer', 'app', 'application', 'website', 'development',
                            'ai', 'machine learning', 'data', 'algorithm', 'cloud',
                            'cyber', 'security', 'network', 'server', 'database',
                            'api', 'frontend', 'backend', 'devops', 'automation'],
                'search_modifiers': ['technology', 'digital', 'computer', 'software'],
                'visual_style': 'tech',
                'prefer_video': True,
                'min_relevance_score': 4.0,
                'precision_mode': False
            },
            'business': {
                'keywords': ['business', 'marketing', 'sales', 'entrepreneur', 'startup',
                            'management', 'leadership', 'finance', 'investing', 'money',
                            'strategy', 'consulting', 'corporate', 'industry', 'market',
                            'revenue', 'profit', 'customer', 'client', 'growth'],
                'search_modifiers': ['business', 'corporate', 'professional', 'office'],
                'visual_style': 'business',
                'prefer_video': True,
                'min_relevance_score': 4.0,
                'precision_mode': False
            },
            'education': {
                'keywords': ['education', 'learning', 'teaching', 'school', 'university',
                            'student', 'course', 'training', 'lesson', 'tutorial',
                            'study', 'skills', 'knowledge', 'certification', 'degree',
                            'academic', 'classroom', 'curriculum', 'homework'],
                'search_modifiers': ['education', 'learning', 'training', 'classroom'],
                'visual_style': 'educational',
                'prefer_video': True,
                'min_relevance_score': 4.0,
                'precision_mode': False
            },
            'lifestyle': {
                'keywords': ['lifestyle', 'fitness', 'wellness', 'food', 'cooking',
                            'travel', 'fashion', 'beauty', 'home', 'decor',
                            'family', 'parenting', 'relationship', 'hobby', 'sports',
                            'nutrition', 'exercise', 'yoga', 'meditation', 'selfcare'],
                'search_modifiers': ['lifestyle', 'everyday', 'real life', 'wellness'],
                'visual_style': 'lifestyle',
                'prefer_video': False,
                'min_relevance_score': 3.5,
                'precision_mode': False
            },
            'science': {
                'keywords': ['science', 'research', 'study', 'experiment', 'discovery',
                            'space', 'physics', 'chemistry', 'biology', 'environment',
                            'climate', 'nature', 'evolution', 'genetics', 'astronomy',
                            'laboratory', 'scientific', 'hypothesis', 'data'],
                'search_modifiers': ['science', 'research', 'laboratory', 'scientific'],
                'visual_style': 'scientific',
                'prefer_video': True,
                'min_relevance_score': 4.5,
                'precision_mode': False
            },
            'spiritual': {
                'keywords': [
                    'god', 'faith', 'prayer', 'church', 'bible', 'jesus', 'spiritual',
                    'worship', 'sermon', 'gospel', 'scripture', 'salvation', 'grace',
                    'holy', 'divine', 'doubt', 'belief', 'soul', 'heaven', 'blessing',
                    'christian', 'presence', 'spirit', 'sacred', 'religion', 'religious',
                    'meditate', 'meditation', 'mindfulness', 'peace', 'purpose', 'meaning',
                    'prayer', 'prophet', 'covenant', 'sin', 'redemption', 'forgiveness',
                    'eternal', 'lord', 'psalm', 'verse', 'cross', 'resurrection',
                ],
                'search_modifiers': ['spiritual', 'faith', 'peaceful', 'reflective', 'serene'],
                'visual_style': 'spiritual',
                'prefer_video': True,
                'min_relevance_score': 3.5,
                'precision_mode': False
            },
            'spiritual': {
                'keywords': [
                    'god', 'faith', 'prayer', 'church', 'bible', 'jesus', 'spiritual',
                    'worship', 'sermon', 'gospel', 'scripture', 'salvation', 'grace',
                    'holy', 'divine', 'doubt', 'belief', 'soul', 'heaven', 'blessing',
                    'christian', 'presence', 'spirit', 'sacred', 'religion', 'religious',
                    'meditation', 'mindfulness', 'peace', 'purpose', 'meaning',
                    'psalm', 'lord', 'cross', 'resurrection', 'sin', 'redemption',
                    'forgiveness', 'eternal', 'prophet', 'covenant', 'verse',
                ],
                'search_modifiers': ['spiritual', 'faith', 'peaceful', 'reflective', 'serene'],
                'visual_style': 'spiritual',
                'prefer_video': True,
                'min_relevance_score': 3.5,
                'precision_mode': False
            },
            'spiritual': {
                'keywords': [
                    'god', 'faith', 'prayer', 'church', 'bible', 'jesus', 'spiritual',
                    'worship', 'sermon', 'gospel', 'scripture', 'salvation', 'grace',
                    'holy', 'divine', 'doubt', 'belief', 'soul', 'heaven', 'blessing',
                    'christian', 'presence', 'spirit', 'sacred', 'religion', 'religious',
                    'meditation', 'mindfulness', 'peace', 'purpose', 'meaning',
                    'psalm', 'lord', 'cross', 'resurrection', 'sin', 'redemption',
                    'forgiveness', 'eternal', 'prophet', 'covenant', 'verse',
                ],
                'search_modifiers': ['spiritual', 'faith', 'peaceful', 'reflective', 'serene'],
                'visual_style': 'spiritual',
                'prefer_video': True,
                'min_relevance_score': 3.5,
                'precision_mode': False
            },
            'spiritual': {
                'keywords': [
                    'god', 'faith', 'prayer', 'church', 'bible', 'jesus', 'spiritual',
                    'worship', 'sermon', 'gospel', 'scripture', 'salvation', 'grace',
                    'holy', 'divine', 'doubt', 'belief', 'soul', 'heaven', 'blessing',
                    'christian', 'presence', 'spirit', 'sacred', 'religion', 'religious',
                    'meditation', 'mindfulness', 'peace', 'purpose', 'meaning',
                    'psalm', 'lord', 'cross', 'resurrection', 'sin', 'redemption',
                    'forgiveness', 'eternal', 'prophet', 'covenant', 'verse',
                ],
                'search_modifiers': ['spiritual', 'faith', 'peaceful', 'reflective', 'serene'],
                'visual_style': 'spiritual',
                'prefer_video': True,
                'min_relevance_score': 3.5,
                'precision_mode': False
            },
            'general': {
                'keywords': [],
                'search_modifiers': [],
                'visual_style': 'general',
                'prefer_video': False,
                'min_relevance_score': 3.0,
                'precision_mode': False
            }
        }

        # Merge custom categories
        if self.custom_categories:
            for category_name, config in self.custom_categories.items():
                self.categories[category_name] = config

        # Generic stopwords to filter out
        self.stopwords = {
            'the', 'a', 'an', 'this', 'that', 'these', 'those',
            'your', 'their', 'our', 'what', 'when', 'where', 'which',
            'would', 'could', 'should', 'will', 'can', 'may', 'might',
            'how', 'why', 'who', 'whom', 'whose', 'its', 'it', 'is', 'are',
            'was', 'were', 'been', 'being', 'have', 'has', 'had', 'do', 'does'
        }

        logger.info("✅ TopicAnalyzer initialized with medical precision mode")

    def _load_custom_categories(self, config_path: str = None) -> Dict:
        """Load custom topic categories from JSON config"""
        try:
            if config_path is None:
                # Default config path
                config_path = Path(__file__).parent.parent.parent.parent / 'config' / 'topic_categories.json'
            else:
                config_path = Path(config_path)

            if config_path.exists():
                with open(config_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    logger.info(f"✅ Loaded custom topic categories from {config_path}")
                    return data.get('topic_categories', {})
            else:
                logger.debug(f"No custom config found at {config_path}")
        except Exception as e:
            logger.warning(f"⚠️ Failed to load custom categories: {e}")

        return {}

    def analyze_topic(self, topic: str, scene_text: str = "") -> Dict:
        """
        Analyze topic to determine category and search strategy
        MEDICAL gets higher confidence and precision mode

        Returns: {
            'category': str,
            'confidence': float,
            'search_modifiers': List[str],
            'visual_style': str,
            'prefer_video': bool,
            'extracted_keywords': List[str],
            'min_relevance_score': float,
            'precision_mode': bool
        }
        """
        combined_text = f"{topic} {scene_text}".lower()

        # Check custom categories first (highest priority)
        for category_name, config in self.custom_categories.items():
            keywords = config.get('keywords', [])
            if any(kw.lower() in combined_text for kw in keywords):
                logger.info(f"🎯 Matched custom category: {category_name}")
                return {
                    'category': category_name,
                    'confidence': 0.95,
                    'search_modifiers': config.get('search_modifiers', []),
                    'visual_style': config.get('visual_style', 'general'),
                    'prefer_video': config.get('prefer_video', True),
                    'extracted_keywords': self._extract_keywords(combined_text)[:3],
                    'min_relevance_score': config.get('min_relevance_score', 5.0),
                    'precision_mode': config.get('precision_mode', True)
                }

        # Score each category
        scores = {}
        for category, config in self.categories.items():
            if category == 'general':
                continue
            score = 0
            keyword_matches = []

            for keyword in config['keywords']:
                if keyword in combined_text:
                    score += 1
                    keyword_matches.append(keyword)
                    # Bonus for exact match in topic
                    if keyword in topic.lower():
                        score += 2

            scores[category] = {
                'score': score,
                'matches': keyword_matches
            }

        # Get best category
        if scores:
            best_category = max(scores.keys(), key=lambda x: scores[x]['score'])
            best_score = scores[best_category]['score']
            # Calculate confidence based on total possible matches
            total_keywords = len(self.categories[best_category]['keywords'])
            confidence = min(1.0, best_score / max(total_keywords * 0.1, 1))
        else:
            best_category = 'general'
            best_score = 0
            confidence = 0

        # Extract relevant keywords
        extracted_keywords = self._extract_keywords(combined_text)

        # Get category config
        category_config = self.categories.get(best_category, self.categories['general'])

        # Special handling for medical: boost confidence if many medical terms
        if best_category == 'medical':
            medical_term_count = sum(1 for kw in self.medical_keywords if kw in combined_text)
            if medical_term_count >= 3:
                confidence = min(1.0, confidence + 0.2)
                logger.info(f"🏥 Medical content detected: {medical_term_count} medical terms")

        result = {
            'category': best_category,
            'confidence': round(confidence, 2),
            'search_modifiers': category_config['search_modifiers'],
            'visual_style': category_config['visual_style'],
            'prefer_video': category_config['prefer_video'],
            'extracted_keywords': extracted_keywords[:3],
            'min_relevance_score': category_config.get('min_relevance_score', 4.0),
            'precision_mode': category_config.get('precision_mode', False)
        }

        logger.info(f"📊 Topic analysis: {best_category} (confidence: {confidence:.2f})")
        return result

    def _extract_keywords(self, text: str) -> List[str]:
        """Extract meaningful keywords from text"""
        # Remove punctuation
        text = re.sub(r'[^\w\s]', '', text)
        words = text.lower().split()

        # Filter stopwords and short words
        keywords = [w for w in words if w not in self.stopwords and len(w) > 3]

        # Remove duplicates while preserving order
        seen = set()
        unique_keywords = []
        for kw in keywords:
            if kw not in seen:
                seen.add(kw)
                unique_keywords.append(kw)

        return unique_keywords

    def build_search_query(self, scene_data: Dict, topic: str, topic_analysis: Dict) -> str:
        """
        Build optimized search query based on topic analysis
        MEDICAL: Uses precise anatomical + clinical terms
        GENERIC: Uses smart keyword extraction
        """
        scene_text = scene_data.get('text', '').lower()
        category = topic_analysis.get('category', 'general')
        precision_mode = topic_analysis.get('precision_mode', False)

        query_parts = []

        if category == 'medical' or precision_mode:
            # MEDICAL QUERY BUILDER - PRECISE
            body_part = scene_data.get('body_part', '')
            if body_part and body_part not in ['general', '']:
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
            if len(query_parts) < 3:
                query_parts.append('medical')

        else:
            # GENERIC QUERY BUILDER - Smart keyword extraction
            # Extract from scene text first
            scene_keywords = self._extract_keywords(scene_text)
            query_parts.extend(scene_keywords[:2])

            # Add topic keywords
            topic_keywords = self._extract_keywords(topic)
            query_parts.extend(topic_keywords[:2])

        # Add category-specific modifiers
        if topic_analysis.get('confidence', 0) > 0.3:
            modifiers = topic_analysis.get('search_modifiers', [])
            if modifiers:
                query_parts.append(modifiers[0])

        # If still empty, use topic itself
        if not query_parts:
            query_parts = [topic]

        # Remove duplicates while preserving order
        seen = set()
        unique_parts = []
        for part in query_parts:
            if part not in seen:
                seen.add(part)
                unique_parts.append(part)

        query = ' '.join(unique_parts[:4])
        logger.info(f"🔍 Built query for '{category}' topic: '{query}'")

        return query

    def get_media_type_preference(self, scene_data: Dict, topic_analysis: Dict) -> str:
        """
        Determine preferred media type for scene
        MEDICAL: Prefers images for accuracy, videos for procedures
        Returns: 'video' or 'image'
        """
        category = topic_analysis.get('category', 'general')
        scene_text = scene_data.get('text', '').lower()

        # MEDICAL-SPECIFIC RULES
        if category == 'medical':
            # Procedures NEED video
            video_indicators = [
                'procedure', 'surgery', 'operation', 'injection', 'technique',
                'method', 'how to', 'step by step', 'demonstration',
                'cpr', 'resuscitation', 'intubation', 'catheter'
            ]
            if any(ind in scene_text for ind in video_indicators):
                logger.debug("Medical procedure detected - using video")
                return 'video'

            # Anatomy, diagrams, explanations use images (more accurate)
            image_indicators = [
                'anatomy', 'diagram', 'chart', 'illustration', 'cross-section',
                'structure', 'location', 'position', 'diagram'
            ]
            if any(ind in scene_text for ind in image_indicators):
                logger.debug("Medical diagram detected - using image")
                return 'image'

            # Default medical: images (accuracy over engagement)
            return 'image'

        # GENERIC RULES
        # Use category preference as base
        prefer_video = topic_analysis.get('prefer_video', False)

        # Override based on scene content
        video_indicators = [
            'procedure', 'process', 'shows', 'demonstrates', 'how to',
            'step by step', 'tutorial', 'walkthrough', 'example',
            'demonstration', 'technique', 'method', 'approach'
        ]

        if any(ind in scene_text for ind in video_indicators):
            return 'video'

        image_indicators = [
            'diagram', 'chart', 'graph', 'illustration',
            'explanation', 'definition', 'concept', 'idea'
        ]

        if any(ind in scene_text for ind in image_indicators):
            return 'image'

        return 'video' if prefer_video else 'image'

    def get_min_relevance_score(self, topic_analysis: Dict) -> float:
        """Get minimum relevance score based on topic category"""
        return topic_analysis.get('min_relevance_score', 4.0)

    def is_medical_content(self, topic_analysis: Dict) -> bool:
        """Check if content is medical"""
        return topic_analysis.get('category') == 'medical'