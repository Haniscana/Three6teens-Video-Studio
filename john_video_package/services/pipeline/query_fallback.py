"""
query_fallback.py
=================
Central fallback dispatcher for the visual intelligence layer.

Logic
-----
IF ontology attention dict is NOT empty  →  return None  (medical path, untouched)
ELSE                                      →  classify topic, generate visual queries

This module is the ONLY entry point consumed by the orchestrator.
It never modifies medical pipeline behavior.
"""

from typing import List, Optional, Dict

from .category_classifier import detect_category
from .visual_mapper import generate_visual_queries

# Safe defaults returned when query generation unexpectedly yields nothing
_EMERGENCY_FALLBACK: List[str] = ["people lifestyle daily life", "daily life activity"]



def build_queries(
    topic: str,
    ontology: Dict,
    prebuilt: Optional[List[str]] = None,   # ← NEW PARAM
) -> Optional[List[str]]:
    """
    Build visual search queries for non-medical topics.

    Parameters
    ----------
    topic    : raw topic string from the pipeline
    ontology : OntologyAttention dict — non-empty means medical path active
    prebuilt : pre-built queries from script agent (zero extra LLM cost).
               If supplied and ontology is empty, return these directly.

    Returns
    -------
    Optional[List[str]]
        None  → keep existing pipeline behaviour (medical path)
        List  → use these queries (non-medical or prebuilt path)
    """
    # === MEDICAL GUARD: never interfere with an active ontology ===
    if ontology:
        return None

    # === FAST PATH: pre-built queries already available ===
    if prebuilt:
        return prebuilt

    # === NON-MEDICAL PATH ===
    category = detect_category(topic)
    if category == "medical":
        return None

    queries = generate_visual_queries(category, topic)
    return queries if queries else _EMERGENCY_FALLBACK