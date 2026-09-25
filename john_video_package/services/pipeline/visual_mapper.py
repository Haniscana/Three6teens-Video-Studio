"""
visual_mapper.py
================
Maps an abstract topic category → visually concrete search queries.

Rules
-----
- Returns 5–8 queries per category.
- Every query describes something filmable or photographable.
- No abstract, unsafe, or explicit content.
- Topic string is optionally injected to add specificity.
"""

from typing import List

# ---------------------------------------------------------------------------
# Base visual templates per category
# ---------------------------------------------------------------------------

_VISUAL_TEMPLATES = {
    "spiritual": [
        "person praying alone quiet room",
        "sunlight streaming through window",
        "man sitting alone thinking",
        "peaceful nature landscape calm",
        "sunset reflection silhouette person",
        "walking alone on road",
        "candle flame dark room contemplation",
        "person reading book peaceful",
    ],
    "finance": [
        "person working laptop money",
        "business meeting professional discussion",
        "counting cash banknotes close up",
        "stock market charts screen office",
        "entrepreneur working in office",
        "piggy bank savings coins",
        "person reviewing financial documents",
        "handshake business deal agreement",
    ],
    "relationship": [
        "couple talking serious conversation",
        "sad person alone breakup",
        "happy couple walking together",
        "emotional conversation two people",
        "lonely person thinking window",
        "holding hands couple close up",
        "person looking at phone sad",
        "two people arguing disagreement",
    ],
    "motivational": [
        "person running at sunrise",
        "climbing mountain effort determination",
        "focused person working at desk",
        "discipline training gym workout",
        "success celebration achievement moment",
        "person writing goals notebook",
        "alarm clock early morning wake up",
        "team high five win celebration",
    ],
    "general": [
        "people thinking lifestyle daily",
        "life journey road horizon",
        "city lifestyle urban people",
        "calm abstract background neutral",
        "person standing at crossroads decision",
        "sunrise new beginning hope",
    ],
}

# medical is handled by the existing pipeline — no template needed here
_MEDICAL_PASSTHROUGH = []


def generate_visual_queries(category: str, topic: str) -> List[str]:
    """
    Return 5–8 concrete visual search queries for the given category.

    Parameters
    ----------
    category : str
        One of: medical | spiritual | finance | relationship | motivational | general
    topic : str
        The raw topic string (used to inject specificity into the first query).

    Returns
    -------
    List[str]
        Between 5 and 8 filmable/photographable search queries.
        Returns an empty list for "medical" (existing pipeline handles it).
    """
    if category == "medical":
        return _MEDICAL_PASSTHROUGH

    base_queries = list(_VISUAL_TEMPLATES.get(category, _VISUAL_TEMPLATES["general"]))

    # Inject the topic into the first query for extra relevance, but only if
    # the topic is short enough to be useful as a prefix (≤ 40 chars).
    topic_clean = topic.strip()
    if topic_clean and len(topic_clean) <= 40 and base_queries:
        # Prepend a topic-specific variant as the highest-priority query
        topic_query = f"{topic_clean.lower()} person emotion"
        base_queries.insert(0, topic_query)

    # Cap at 8 queries
    return base_queries[:8]
