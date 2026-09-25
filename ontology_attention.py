"""
ontology_attention.py
=====================
Attention-weighted ontology traversal engine.

Transforms detected medical signals into a weighted distribution over
ontology systems using graph propagation + optional semantic boost.
"""

from typing import Dict, List, Tuple
import math
import logging

from medical_ontology import MEDICAL_ONTOLOGY

logger = logging.getLogger(__name__)


class OntologyAttention:
    """
    Graph-based attention propagation over medical ontology.
    """

    def __init__(self, decay_1: float = 0.4, decay_2: float = 0.2):
        self.decay_1 = decay_1
        self.decay_2 = decay_2

    # ------------------------------------------------------------
    # PUBLIC API
    # ------------------------------------------------------------

    def compute_attention(
        self,
        intent: Dict,
    ) -> Dict[str, float]:
        """
        Returns:
            {
                system_name: attention_weight (0–1 normalized)
            }
        """

        base_scores = self._compute_direct_scores(intent)
        propagated  = self._propagate_graph(base_scores)

        normalized = self._normalize(propagated)

        logger.info("Ontology attention computed: %s", normalized)
        return normalized

    # ------------------------------------------------------------
    # STEP 1: DIRECT SIGNALS
    # ------------------------------------------------------------

    def _compute_direct_scores(self, intent: Dict) -> Dict[str, float]:
        scores: Dict[str, float] = {}

        subject = intent.get("subject")
        condition = intent.get("condition")

        for system, data in MEDICAL_ONTOLOGY.items():
            score = 0.0

            if subject and subject in data.get("organs", []):
                score += 2.0

            if condition and condition in data.get("conditions", []):
                score += 3.0

            if score > 0:
                scores[system] = score

        return scores

    # ------------------------------------------------------------
    # STEP 2: GRAPH PROPAGATION
    # ------------------------------------------------------------

    def _propagate_graph(self, scores: Dict[str, float]) -> Dict[str, float]:
        propagated = dict(scores)

        for system, score in scores.items():
            neighbors = MEDICAL_ONTOLOGY.get(system, {}).get("connected_systems", [])

            for n in neighbors:
                propagated[n] = propagated.get(n, 0.0) + score * self.decay_1

                # second hop (soft expansion)
                second_neighbors = MEDICAL_ONTOLOGY.get(n, {}).get("connected_systems", [])
                for nn in second_neighbors:
                    propagated[nn] = propagated.get(nn, 0.0) + score * self.decay_2

        return propagated

    # ------------------------------------------------------------
    # STEP 3: NORMALIZATION
    # ------------------------------------------------------------

    def _normalize(self, scores: Dict[str, float]) -> Dict[str, float]:
        if not scores:
            return {}

        max_val = max(scores.values()) or 1.0

        return {
            k: round(v / max_val, 4)
            for k, v in scores.items()
        }