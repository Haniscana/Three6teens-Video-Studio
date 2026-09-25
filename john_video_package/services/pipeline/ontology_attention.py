"""
ontology_attention.py
=====================
Attention-weighted ontology traversal engine.

Transforms detected medical signals into a weighted distribution over
ontology systems using graph propagation + optional semantic boost.
"""

from typing import Dict
import logging

from .medical_ontology import (
    MEDICAL_ONTOLOGY,
    DISEASE_SYSTEM_OVERRIDES,
    DISEASE_COMPLICATION_MAP,
    SEMANTIC_SIGNAL_MAP,
)

logger = logging.getLogger(__name__)

_STOP_TOKENS = {
    "with", "that", "this", "from", "also", "when", "after",
    "such", "into", "over", "some", "have", "been", "will",
    "more", "than", "type", "most", "both", "many", "well",
    "including", "associated", "related", "chronic", "acute",
}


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
        propagated = self._propagate_graph(base_scores)

        # ── PATCH 3: Disease-system overrides to correct graph mis-routing ──────
        _intent_condition = (intent.get("condition") or "").lower().replace(" ", "_").strip()
        if not _intent_condition:
            # Empty condition → no override can ever fire; skip entirely
            logger.debug("Disease override skipped — condition is empty/None")
        elif not propagated:
            # No medical signal from graph → do not fabricate a system from condition alone
            logger.debug(
                "Disease override skipped — no graph signal for condition='%s'",
                _intent_condition,
            )
        else:
            for _disease_key, _correct_system in DISEASE_SYSTEM_OVERRIDES.items():
                # Require non-empty condition on BOTH sides of the match
                if _disease_key and (
                        _disease_key in _intent_condition or _intent_condition in _disease_key
                ):
                    _current_max = max(propagated.values())
                    propagated[_correct_system] = _current_max * 1.5
                    if _correct_system == "endocrine" and "digestive" in propagated:
                        propagated["digestive"] = propagated["digestive"] * 0.3
                    logger.info(
                        "Disease override applied | condition=%s | system=%s",
                        _intent_condition, _correct_system,
                    )
                    break

                # ── PATCH 4: Disease complication + semantic signal propagation ────────
                # Only run if graph produced signal — prevents non-medical topics from
                # accumulating score through complication/semantic maps on empty input.
            if propagated:
                topic_raw = " ".join([
                    (intent.get("condition") or ""),
                    (intent.get("subject") or ""),
                    (intent.get("topic") or ""),
                    (intent.get("raw_text") or ""),
                    (intent.get("query") or ""),
                ]).lower().replace("-", " ").replace("_", " ")

                propagated = self._apply_disease_complication_map(propagated, topic_raw)
                propagated = self._apply_semantic_signal_boost(propagated, topic_raw)

        normalized = self._normalize(propagated)

        logger.info("Ontology attention computed: %s", normalized)
        return normalized

    # ------------------------------------------------------------
    # STEP 1: DIRECT SIGNALS
    # ------------------------------------------------------------

    def _compute_direct_scores(self, intent: Dict) -> Dict[str, float]:
        """
        Score systems by scanning the full topic string token-by-token
        against every organ and condition in the ontology.

        Falls back gracefully for any disease — known or unknown.
        Scoring tiers:
          - intent.condition exact match in conditions list  → +3.0 (highest signal)
          - intent.subject exact match in organs list        → +2.0
          - topic token partial-matches a condition          → +1.0 per system
          - topic token partial-matches an organ             → +0.5 per system
        """
        scores: Dict[str, float] = {}

        subject = (intent.get("subject") or "").lower().strip()
        condition = (intent.get("condition") or "").lower().strip()

        # Build a single token set from ALL available intent fields
        raw_topic = " ".join([
            subject,
            condition,
            (intent.get("topic") or ""),
            (intent.get("raw_text") or ""),
            (intent.get("query") or ""),
        ]).lower().replace("-", " ").replace("_", " ")

        # Filter out stop words along with short tokens
        tokens = [
            t for t in raw_topic.split()
            if len(t) >= 4 and t not in _STOP_TOKENS
        ]

        for system, data in MEDICAL_ONTOLOGY.items():
            score = 0.0
            organs = data.get("organs", [])
            conditions = data.get("conditions", [])

            # ── Tier 1: exact intent field matches (original behaviour) ──────
            if subject and subject in organs:
                score += 2.0
            if condition and condition in conditions:
                score += 3.0

            # ── Tier 2: token-level scan across full topic string ────────────
            organ_hit = False
            condition_hit = False

            for token in tokens:
                if not condition_hit:
                    for c in conditions:
                        if len(c) >= 5 and (token in c or c in token):
                            score += 1.0
                            condition_hit = True
                            break

                if not organ_hit:
                    for o in organs:
                        if len(o) >= 5 and (token in o or o in token):
                            score += 0.5
                            organ_hit = True
                            break

                if organ_hit and condition_hit:
                    break

            if score >= 1.5:  # suppress single-token noise
                scores[system] = score

        # Gate: total signal must be meaningful — blocks non-medical topic leakage
        total_signal = sum(scores.values())
        if total_signal < 3.0:  # not enough medical evidence across all systems
            logger.debug("_compute_direct_scores: weak signal (%.2f) — returning empty", total_signal)
            return {}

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
    # PATCH 4: DISEASE COMPLICATION PROPAGATION
    # ------------------------------------------------------------

    def _apply_disease_complication_map(
            self,
            scores: Dict[str, float],
            topic: str,
    ) -> Dict[str, float]:
        """
        Apply disease complication map: when a known disease keyword appears
        in the topic, boost all related systems according to the map weights.
        """
        result = dict(scores)
        current_max = max(result.values()) if result else 1.0

        for disease_key, system_weights in DISEASE_COMPLICATION_MAP.items():
            if disease_key in topic:
                for system, weight in system_weights.items():
                    boost = weight * current_max
                    result[system] = max(result.get(system, 0.0), boost)
                logger.debug("ComplicationMap hit: '%s' → %s", disease_key, system_weights)
                break  # first match wins; topic may contain multiple — let graph handle rest

        return result

    # ------------------------------------------------------------
    # PATCH 4: SEMANTIC SIGNAL BOOST
    # ------------------------------------------------------------

    def _apply_semantic_signal_boost(
            self,
            scores: Dict[str, float],
            topic: str,
    ) -> Dict[str, float]:
        """
        Scan topic for known symptom/biomarker/procedure keywords.
        For every hit, additively boost the mapped systems.
        Multiple signals accumulate (capped per system at 1.5× running max).
        """
        result = dict(scores)
        current_max = max(result.values()) if result else 1.0
        cap = current_max * 1.5

        for signal, system_weights in SEMANTIC_SIGNAL_MAP.items():
            if signal in topic:
                for system, weight in system_weights.items():
                    boost = weight * current_max * 0.6  # softer than complication map
                    new_val = result.get(system, 0.0) + boost
                    result[system] = min(new_val, cap)
                logger.debug("SemanticSignal hit: '%s' → %s", signal, system_weights)

        return result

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