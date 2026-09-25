"""
system_enhancer.py
==================
Post-step clinical-grade system correction layer.

Input: Intent dict from IntentRefiner
Output: refined system + confidence boost + optional secondary systems

This does NOT replace IntentRefiner.
It corrects and stabilizes system classification.
"""

from typing import Dict, List, Tuple
import logging

from .medical_ontology import (
    MEDICAL_ONTOLOGY,
    get_system_for_organ,
    get_system_for_condition,
)

from .ontology_attention import OntologyAttention

logger = logging.getLogger(__name__)


class SystemEnhancer:
    """
    Clinical precision system enhancer:
    - ontology graph reasoning
    - lexical confirmation
    - fuzzy synonym matching
    - optional transformer disambiguation hook
    """

    def __init__(self, use_transformer: bool = False):
        self.attention = OntologyAttention()
        self.use_transformer = use_transformer
        self._transformer = None

        # ----------------------------
        # SYNONYM MAP (expand as needed)
        # ----------------------------
        self.synonyms = {
            "heart attack": ["myocardial_infarction", "cardiac_event"],
            "stroke": ["cerebrovascular_accident"],
            "high blood pressure": ["hypertension"],
            "low blood pressure": ["hypotension"],
            "kidney failure": ["renal_failure"],
            "fits": ["seizure", "epilepsy"],
            "convulsion": ["seizure"],
            "pregnancy complication": ["placental_abruption", "preeclampsia"],
        }

    # ------------------------------------------------------------
    # PUBLIC API
    # ------------------------------------------------------------

    def refine_system(self, intent: Dict, raw_text: str, topic: str = "") -> Dict:
        """
        Returns enhanced system classification.
        """

        base_system = intent.get("system", "unknown")

        # STEP 1: Ontology attention distribution
        attention_scores = self.attention.compute_attention(intent)

        # STEP 2: lexical reinforcement
        lexical_scores = self._lexical_scan(raw_text)

        # STEP 3: synonym expansion boost
        synonym_scores = self._synonym_scan(raw_text)

        # STEP 4: merge all signals (weighted clinical fusion)
        merged = self._merge_scores(
            attention_scores,
            lexical_scores,
            synonym_scores
        )

        # STEP 5: enforce strict clinical suppression rules
        merged = self._apply_safety_constraints(intent, merged)

        # STEP 6: final decision
        best_system, confidence = self._select_best(base_system, merged)

        # STEP 7: optional transformer override (ONLY if uncertain)
        if self.use_transformer and confidence < 0.55:
            best_system, confidence = self._transformer_override(
                raw_text, merged, best_system, confidence
            )

        return {
            "system": best_system,
            "confidence": round(confidence, 3),
            "distribution": merged
        }

    # ------------------------------------------------------------
    # LEXICAL SCAN (STRICT MATCH)
    # ------------------------------------------------------------

    def _lexical_scan(self, text: str) -> Dict[str, float]:
        text = text.lower()
        scores = {}

        for system, data in MEDICAL_ONTOLOGY.items():
            score = 0

            for o in data.get("organs", []):
                if o in text:
                    score += 2.0

            for c in data.get("conditions", []):
                if c in text:
                    score += 3.0

            if score > 0:
                scores[system] = score

        return scores

    # ------------------------------------------------------------
    # SYNONYM SCAN (FUZZY LAYER)
    # ------------------------------------------------------------

    def _synonym_scan(self, text: str) -> Dict[str, float]:
        text = text.lower()
        scores = {}

        for phrase, systems in self.synonyms.items():
            if phrase in text:
                for sys in systems:
                    scores[sys] = scores.get(sys, 0) + 2.5

        return scores

    # ------------------------------------------------------------
    # MERGE STRATEGY (CLINICAL WEIGHTING)
    # ------------------------------------------------------------

    def _merge_scores(self, att, lex, syn):
        merged = {}

        systems = set(att) | set(lex) | set(syn)

        for s in systems:
            merged[s] = (
                att.get(s, 0) * 0.50 +
                lex.get(s, 0) * 0.35 +
                syn.get(s, 0) * 0.15
            )

        return merged

    # ------------------------------------------------------------
    # SAFETY CONSTRAINTS (STRICT MODE)
    # ------------------------------------------------------------

    def _apply_safety_constraints(self, intent, scores):
        """
        Prevent cross-system leakage.
        """

        forbidden = intent.get("forbidden_terms", [])

        for system in list(scores.keys()):
            for term in forbidden:
                if term in system:
                    scores[system] *= 0.2  # hard suppression

        return scores

    # ------------------------------------------------------------
    # FINAL SELECTION
    # ------------------------------------------------------------

    def _select_best(self, base_system: str, scores: Dict[str, float]):

        if not scores:
            return base_system or "unknown", 0.0

        best = max(scores, key=scores.get)
        max_val = scores[best]
        total = sum(scores.values()) or 1.0

        confidence = max_val / total

        # stability rule: don't override strong base unless clearly better
        if base_system != "unknown" and base_system in scores:
            if scores[base_system] >= max_val * 0.9:
                return base_system, confidence

        return best, confidence

    # ------------------------------------------------------------
    # OPTIONAL TRANSFORMER OVERRIDE (SAFE FALLBACK)
    # ------------------------------------------------------------

    def _transformer_override(self, text, scores, current, conf):
        try:
            from transformers import pipeline

            if self._transformer is None:
                self._transformer = pipeline(
                    "zero-shot-classification",
                    model="facebook/bart-large-mnli",
                    device=-1
                )

            labels = list(scores.keys())[:6] or list(MEDICAL_ONTOLOGY.keys())

            result = self._transformer(text, candidate_labels=labels)

            top = result["labels"][0]
            score = result["scores"][0]

            blended = (conf * 0.4) + (score * 0.6)

            return top, round(blended, 3)

        except Exception:
            return current, conf