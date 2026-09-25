from typing import Dict
from .ontology_attention import OntologyAttention
from .medical_ontology import get_system_for_organ

class SystemResolver:
    """
    Final authority for system detection.
    Combines:
    - IntentRefiner base system
    - OntologyAttention weights
    - lexical fallback
    """

    def __init__(self):
        self.attn = OntologyAttention()

    def resolve(self, intent: Dict) -> Dict:
        base_system = intent.get("system", "unknown")

        # STEP 1: ontology attention distribution
        attention = self.attn.compute_attention(intent)

        # STEP 2: pick strongest system from attention
        if attention:
            top_system = max(attention.items(), key=lambda x: x[1])[0]
        else:
            top_system = base_system

        # STEP 3: fallback lexical correction (strict)
        subject = intent.get("subject")
        if subject:
            lexical_system = get_system_for_organ(subject)
            if lexical_system:
                # small override only if attention is weak
                if attention.get(top_system, 0) < 0.6:
                    top_system = lexical_system

        intent["system"] = top_system
        intent["system_attention"] = attention

        return intent