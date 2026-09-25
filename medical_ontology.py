# NEW
"""
medical_ontology.py (root shim)
================================
DEPRECATED as a source of truth. Re-exports the pipeline package's
medical_ontology.py so that bare `import medical_ontology` (used by
validation_layer.py, scoring_engine.py, scene_director.py) resolves
to the SAME ontology data as the pipeline-relative/absolute imports
used by ontology_attention.py and intelligent_orchestrator.py.

Do not add new organs/conditions/systems here — edit
john_video_package/services/pipeline/medical_ontology.py only.
"""
from john_video_package.services.pipeline.medical_ontology import (
    MEDICAL_ONTOLOGY,
    DISEASE_SYSTEM_OVERRIDES,
    DISEASE_COMPLICATION_MAP,
    SEMANTIC_SIGNAL_MAP,
    get_system_for_organ,
    get_system_for_condition,
    are_systems_compatible,
    is_system_forbidden,
    get_all_organs,
    get_all_conditions,
    all_known_organs,
    all_known_conditions,
)
