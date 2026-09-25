"""
medical_ontology.py
===================
Source-of-truth ontology graph for all allowed anatomical systems,
organs, conditions, and cross-system relationships.

Used by: IntentRefiner, ValidationLayer, FailureSimulator, FallbackController
"""

import re
from typing import Dict, List, Optional, Set

# ---------------------------------------------------------------------------
# MEDICAL ONTOLOGY GRAPH
# ---------------------------------------------------------------------------
MEDICAL_ONTOLOGY: Dict[str, Dict] = {
    "reproductive": {
        "organs": [
            "uterus", "placenta", "ovaries", "ovary", "cervix", "fallopian",
            "vagina", "vulva", "clitoris", "embryo", "fetus", "amniotic",
            "umbilical", "endometrium", "myometrium", "labia",
            "penis", "testes", "testicle", "scrotum", "prostate", "epididymis",
        ],
        "conditions": [
            "placental_abruption", "preeclampsia", "eclampsia", "placenta_praevia",
            "ectopic_pregnancy", "miscarriage", "endometriosis", "fibroids",
            "polycystic_ovary_syndrome", "pcos", "cervical_cancer", "ovarian_cyst",
            "preterm_labour", "gestational_diabetes", "hyperemesis_gravidarum",
            "prostatitis", "testicular_torsion", "erectile_dysfunction",
        ],
        "connected_systems": ["fetal_system", "urinary", "endocrine"],
        "forbidden_systems": ["neurological", "cardiovascular", "respiratory"],
    },

    "fetal_system": {
        "organs": [
            "fetus", "embryo", "placenta", "amniotic", "umbilical", "cord",
            "blastocyst", "zygote", "chorion", "amnion",
        ],
        "conditions": [
            "intrauterine_growth_restriction", "iugr", "fetal_distress",
            "congenital_anomaly", "spina_bifida", "down_syndrome",
        ],
        "connected_systems": ["reproductive"],
        "forbidden_systems": ["neurological", "cardiovascular", "respiratory"],
    },

    "neurological": {
        "organs": [
            "brain", "neurons", "neuron", "spinal_cord", "nerve", "cerebrum",
            "cerebellum", "brainstem", "hippocampus", "amygdala", "cortex",
            "synapse", "axon", "dendrite", "myelin",
        ],
        "conditions": [
            "seizure", "epilepsy", "stroke", "alzheimer", "parkinson",
            "multiple_sclerosis", "meningitis", "encephalitis", "migraine",
            "schizophrenia", "depression", "anxiety", "bipolar",
            "traumatic_brain_injury", "concussion", "neuropathy",
        ],
        "connected_systems": ["endocrine", "musculoskeletal"],
        "forbidden_systems": ["reproductive", "fetal_system"],
    },

    "cardiovascular": {
        "organs": [
            "heart", "artery", "vein", "aorta", "capillary", "ventricle",
            "atrium", "valve", "coronary", "pericardium", "endocardium",
            "myocardium", "pulmonary_artery",
        ],
        "conditions": [
            "myocardial_infarction", "heart_attack", "heart_failure", "arrhythmia",
            "atrial_fibrillation", "hypertension", "hypotension", "angina",
            "atherosclerosis", "cardiomyopathy", "pericarditis", "endocarditis",
            "deep_vein_thrombosis", "dvt", "pulmonary_embolism",
        ],
        "connected_systems": ["respiratory", "blood", "urinary"],
        "forbidden_systems": ["reproductive", "fetal_system"],
    },

    "respiratory": {
        "organs": [
            "lung", "bronchi", "bronchus", "diaphragm", "trachea", "alveoli",
            "alveolus", "pleura", "bronchiole", "larynx", "pharynx", "nasal",
        ],
        "conditions": [
            "asthma", "copd", "pneumonia", "bronchitis", "emphysema",
            "pulmonary_fibrosis", "tuberculosis", "lung_cancer", "pneumothorax",
            "pleural_effusion", "respiratory_failure", "sleep_apnea",
        ],
        "connected_systems": ["cardiovascular", "immune"],
        "forbidden_systems": ["reproductive", "fetal_system"],
    },

    "digestive": {
        "organs": [
            "pancreas", "liver", "gallbladder", "spleen", "colon", "bowel",
            "stomach", "esophagus", "appendix", "intestine", "duodenum",
            "jejunum", "ileum", "rectum", "anus", "bile_duct",
        ],
        "conditions": [
            "diabetes", "pancreatitis", "hepatitis", "cirrhosis", "fatty_liver",
            "gallstones", "crohns", "ulcerative_colitis", "ibs", "appendicitis",
            "gastroenteritis", "peptic_ulcer", "gerd", "colorectal_cancer",
        ],
        "connected_systems": ["endocrine", "immune", "blood"],
        "forbidden_systems": ["neurological", "reproductive"],
    },

    "urinary": {
        "organs": [
            "kidney", "bladder", "ureter", "urethra", "nephron", "renal",
            "glomerulus", "tubule",
        ],
        "conditions": [
            "kidney_disease", "renal_failure", "urinary_tract_infection", "uti",
            "kidney_stones", "nephrolithiasis", "glomerulonephritis", "hydronephrosis",
            "bladder_cancer", "incontinence", "overactive_bladder",
        ],
        "connected_systems": ["cardiovascular", "reproductive"],
        "forbidden_systems": ["neurological", "respiratory"],
    },

    "endocrine": {
        "organs": [
            "thyroid", "adrenal", "pituitary", "hypothalamus", "pancreas",
            "parathyroid", "pineal", "islets_of_langerhans",
        ],
        "conditions": [
            "hypothyroidism", "hyperthyroidism", "diabetes_mellitus",
            "cushing_syndrome", "addison_disease", "hypoglycemia", "hyperglycemia",
            "acromegaly", "dwarfism", "goiter",
        ],
        "connected_systems": ["neurological", "digestive", "reproductive"],
        "forbidden_systems": [],
    },

    "musculoskeletal": {
        "organs": [
            "bone", "joint", "muscle", "spine", "vertebra", "cartilage",
            "tendon", "ligament", "femur", "tibia", "fibula", "humerus",
            "radius", "ulna", "pelvis", "scapula", "clavicle", "patella",
        ],
        "conditions": [
            "arthritis", "osteoporosis", "fracture", "dislocation", "sprain",
            "strain", "tendinitis", "bursitis", "scoliosis", "herniated_disc",
            "osteoarthritis", "rheumatoid_arthritis", "gout",
        ],
        "connected_systems": ["neurological", "blood"],
        "forbidden_systems": [],
    },

    "immune": {
        "organs": [
            "lymph_node", "thymus", "spleen", "bone_marrow", "tonsil",
            "lymphocyte", "macrophage", "antibody", "antigen",
        ],
        "conditions": [
            "hiv", "aids", "lupus", "rheumatoid_arthritis", "allergy",
            "anaphylaxis", "autoimmune", "immunodeficiency", "sepsis",
        ],
        "connected_systems": ["blood", "respiratory", "digestive"],
        "forbidden_systems": [],
    },

    "blood": {
        "organs": [
            "blood", "red_blood", "white_blood", "platelet", "hemoglobin",
            "plasma", "serum", "erythrocyte", "leukocyte", "thrombocyte",
        ],
        "conditions": [
            "anemia", "leukemia", "lymphoma", "polycythemia", "thrombocytopenia",
            "hemophilia", "sickle_cell", "thalassemia", "iron_deficiency",
        ],
        "connected_systems": ["cardiovascular", "immune", "digestive"],
        "forbidden_systems": [],
    },

    "skin": {
        "organs": [
            "skin", "dermis", "epidermis", "sebaceous", "sweat_gland", "hair",
            "nail", "melanocyte", "keratinocyte",
        ],
        "conditions": [
            "dermatitis", "eczema", "psoriasis", "melanoma", "acne",
            "rosacea", "urticaria", "cellulitis", "impetigo",
        ],
        "connected_systems": ["immune", "endocrine"],
        "forbidden_systems": [],
    },
# --- PATCH: added missing systems ---

    "ophthalmic": {
        "organs": [
            "eye", "retina", "cornea", "lens", "iris", "pupil", "optic_nerve",
            "macula", "vitreous", "conjunctiva", "sclera",
        ],
        "conditions": [
            "glaucoma", "cataract", "macular_degeneration", "diabetic_retinopathy",
            "retinal_detachment", "blindness", "amblyopia", "strabismus",
        ],
        "connected_systems": ["neurological", "endocrine"],
        "forbidden_systems": [],
    },

    "psychiatric": {
        "organs": [
            "prefrontal_cortex", "limbic_system", "amygdala", "hippocampus",
            "dopamine", "serotonin", "norepinephrine",
        ],
        "conditions": [
            "depression", "anxiety", "bipolar_disorder", "schizophrenia",
            "ptsd", "ocd", "eating_disorder", "adhd", "autism",
            "borderline_personality", "psychosis", "panic_disorder",
        ],
        "connected_systems": ["neurological", "endocrine"],
        "forbidden_systems": [],
    },

    "metabolic": {
        "organs": [
            "adipose_tissue", "liver", "mitochondria", "pancreas",
            "adrenal_gland",
        ],
        "conditions": [
            "metabolic_syndrome", "obesity", "dyslipidemia", "fatty_liver",
            "insulin_resistance", "hyperuricemia",
        ],
        "connected_systems": ["endocrine", "cardiovascular", "digestive"],
        "forbidden_systems": [],
    },
}


DISEASE_SYSTEM_OVERRIDES: Dict[str, str] = {
    # endocrine-metabolic cluster
    "diabetes":              "endocrine",
    "diabetes_mellitus":     "endocrine",
    "gestational_diabetes":  "endocrine",
    "insulin":               "endocrine",
    "glucose":               "blood",
    "blood_sugar":           "endocrine",
    "hyperglycemia":         "endocrine",
    "hypoglycemia":          "endocrine",
    "insulin_resistance":    "endocrine",
    "thyroid":               "endocrine",
    "hypothyroidism":        "endocrine",
    "hyperthyroidism":       "endocrine",
    "obesity":               "metabolic",
    "metabolic_syndrome":    "metabolic",
    "cholesterol":           "metabolic",
    # cardiovascular cluster
    "hypertension":          "cardiovascular",
    "heart_attack":          "cardiovascular",
    "myocardial_infarction": "cardiovascular",
    "atherosclerosis":       "cardiovascular",
    # neurological cluster
    "stroke":                "neurological",
    "epilepsy":              "neurological",
    "alzheimer":             "neurological",
    "parkinson":             "neurological",
    "multiple_sclerosis":    "neurological",
    "neuropathy":            "neurological",
    # psychiatric cluster
    "depression":            "psychiatric",
    "anxiety":               "psychiatric",
    "schizophrenia":         "psychiatric",
    "bipolar":               "psychiatric",
    # renal
    "kidney_disease":        "urinary",
    "renal_failure":         "urinary",
    # immune
    "hiv":                   "immune",
    "aids":                  "immune",
    "lupus":                 "immune",
    "sepsis":                "immune",
    # ophthalmic
    "glaucoma":              "ophthalmic",
    "diabetic_retinopathy":  "ophthalmic",
    "cataract":              "ophthalmic",
}

# ---------------------------------------------------------------------------
# DISEASE COMPLICATION MAP
# Maps disease/condition keywords → multi-system weighted boosts.
# Used by OntologyAttention._apply_disease_complication_map()
# ---------------------------------------------------------------------------
DISEASE_COMPLICATION_MAP: Dict[str, Dict[str, float]] = {
    "diabetes": {
        "endocrine": 1.0, "blood": 0.9, "cardiovascular": 0.7,
        "neurological": 0.6, "urinary": 0.6, "ophthalmic": 0.5,
        "immune": 0.4, "metabolic": 1.0, "skin": 0.3,
    },
    "hypertension": {
        "cardiovascular": 1.0, "blood": 0.8, "neurological": 0.6,
        "urinary": 0.5, "ophthalmic": 0.4,
    },
    "stroke": {
        "neurological": 1.0, "cardiovascular": 0.8, "blood": 0.6,
        "musculoskeletal": 0.4, "psychiatric": 0.4,
    },
    "heart_attack": {
        "cardiovascular": 1.0, "blood": 0.7, "respiratory": 0.4,
    },
    "asthma": {
        "respiratory": 1.0, "immune": 0.7, "cardiovascular": 0.3,
    },
    "copd": {
        "respiratory": 1.0, "cardiovascular": 0.6, "blood": 0.4,
    },
    "hiv": {
        "immune": 1.0, "blood": 0.8, "respiratory": 0.4,
        "neurological": 0.4, "skin": 0.3,
    },
    "cancer": {
        "immune": 0.8, "blood": 0.6,
    },
    "obesity": {
        "metabolic": 1.0, "cardiovascular": 0.7, "endocrine": 0.6,
        "musculoskeletal": 0.5, "respiratory": 0.4,
    },
    "kidney_disease": {
        "urinary": 1.0, "cardiovascular": 0.7, "blood": 0.6, "endocrine": 0.4,
    },
    "renal_failure": {
        "urinary": 1.0, "cardiovascular": 0.7, "blood": 0.7, "endocrine": 0.4,
    },
    "depression": {
        "psychiatric": 1.0, "neurological": 0.8, "endocrine": 0.4,
    },
    "anxiety": {
        "psychiatric": 1.0, "neurological": 0.7, "cardiovascular": 0.3,
    },
    "alzheimer": {
        "neurological": 1.0, "psychiatric": 0.6,
    },
    "parkinson": {
        "neurological": 1.0, "musculoskeletal": 0.5,
    },
    "multiple_sclerosis": {
        "neurological": 1.0, "immune": 0.7, "musculoskeletal": 0.4,
    },
    "sepsis": {
        "immune": 1.0, "blood": 0.9, "cardiovascular": 0.7,
        "respiratory": 0.6, "urinary": 0.4,
    },
    "anemia": {
        "blood": 1.0, "cardiovascular": 0.5, "immune": 0.3,
    },
    "thyroid": {
        "endocrine": 1.0, "metabolic": 0.7, "cardiovascular": 0.4,
    },
    "arthritis": {
        "musculoskeletal": 1.0, "immune": 0.6, "blood": 0.3,
    },
    "osteoporosis": {
        "musculoskeletal": 1.0, "endocrine": 0.5,
    },
    "lupus": {
        "immune": 1.0, "blood": 0.7, "urinary": 0.5,
        "skin": 0.5, "cardiovascular": 0.4, "neurological": 0.4,
    },
    "pneumonia": {
        "respiratory": 1.0, "immune": 0.7, "blood": 0.4,
    },
    "tuberculosis": {
        "respiratory": 1.0, "immune": 0.6, "blood": 0.4,
    },
    "hepatitis": {
        "digestive": 1.0, "immune": 0.7, "blood": 0.5,
    },
    "cirrhosis": {
        "digestive": 1.0, "blood": 0.7, "cardiovascular": 0.4,
    },
    "epilepsy": {
        "neurological": 1.0, "psychiatric": 0.4,
    },
    "schizophrenia": {
        "psychiatric": 1.0, "neurological": 0.7,
    },
    "bipolar": {
        "psychiatric": 1.0, "neurological": 0.6, "endocrine": 0.3,
    },
    "psoriasis": {
        "skin": 1.0, "immune": 0.7, "musculoskeletal": 0.3,
    },
    "gout": {
        "musculoskeletal": 1.0, "urinary": 0.6, "metabolic": 0.5,
    },
    "preeclampsia": {
        "reproductive": 1.0, "cardiovascular": 0.7, "urinary": 0.5,
    },
    "metabolic_syndrome": {
        "metabolic": 1.0, "cardiovascular": 0.8, "endocrine": 0.7,
        "blood": 0.5, "urinary": 0.3,
    },
}


# ---------------------------------------------------------------------------
# SEMANTIC SIGNAL MAP
# Maps symptom / biomarker / procedure keywords → system boosts.
# OntologyAttention scans the raw topic string against these keys.
# ---------------------------------------------------------------------------
SEMANTIC_SIGNAL_MAP: Dict[str, Dict[str, float]] = {
    # --- Metabolic / Endocrine ---
    "insulin":        {"endocrine": 0.9, "blood": 0.6, "metabolic": 0.8},
    "glucose":        {"endocrine": 0.7, "blood": 0.8, "metabolic": 0.8},
    "hba1c":          {"endocrine": 0.8, "blood": 0.7, "metabolic": 0.7},
    "blood sugar":    {"endocrine": 0.8, "blood": 0.8, "metabolic": 0.7},
    "glycemic":       {"endocrine": 0.7, "blood": 0.6, "metabolic": 0.7},
    "ketone":         {"endocrine": 0.6, "metabolic": 0.8, "blood": 0.5},
    "cholesterol":    {"cardiovascular": 0.7, "metabolic": 0.9, "blood": 0.5},
    "triglyceride":   {"metabolic": 0.9, "blood": 0.6, "cardiovascular": 0.5},
    "bmi":            {"metabolic": 0.9, "cardiovascular": 0.5},
    "metabolism":     {"metabolic": 1.0, "endocrine": 0.6},
    "neuropathy":     {"neurological": 0.8, "endocrine": 0.5},
    "foot ulcer":     {"skin": 0.7, "cardiovascular": 0.6, "endocrine": 0.4},
    # --- Cardiovascular ---
    "chest pain":     {"cardiovascular": 0.9, "blood": 0.5},
    "artery":         {"cardiovascular": 0.9, "blood": 0.5},
    "blood pressure": {"cardiovascular": 0.9, "blood": 0.5, "urinary": 0.4},
    "ecg":            {"cardiovascular": 0.8},
    "ekg":            {"cardiovascular": 0.8},
    "stent":          {"cardiovascular": 0.8, "blood": 0.4},
    "clot":           {"blood": 0.8, "cardiovascular": 0.6},
    "angioplasty":    {"cardiovascular": 0.9},
    "palpitation":    {"cardiovascular": 0.8},
    "circulation":    {"cardiovascular": 0.7, "blood": 0.6},
    # --- Neurological ---
    "numbness":       {"neurological": 0.8},
    "seizure":        {"neurological": 1.0},
    "paralysis":      {"neurological": 0.9, "musculoskeletal": 0.4},
    "memory":         {"neurological": 0.8, "psychiatric": 0.4},
    "tremor":         {"neurological": 0.8},
    "migraine":       {"neurological": 0.8},
    "mri brain":      {"neurological": 0.9},
    "cognitive":      {"neurological": 0.7, "psychiatric": 0.5},
    "dementia":       {"neurological": 0.9, "psychiatric": 0.5},
    # --- Respiratory ---
    "wheezing":       {"respiratory": 0.9, "immune": 0.4},
    "oxygen":         {"respiratory": 0.8, "cardiovascular": 0.4},
    "inhaler":        {"respiratory": 0.9, "immune": 0.4},
    "dyspnea":        {"respiratory": 0.8, "cardiovascular": 0.4},
    "cough":          {"respiratory": 0.7, "immune": 0.4},
    "spirometry":     {"respiratory": 0.9},
    # --- Renal ---
    "creatinine":     {"urinary": 0.9, "blood": 0.5},
    "dialysis":       {"urinary": 1.0, "blood": 0.6, "cardiovascular": 0.4},
    "proteinuria":    {"urinary": 0.8, "blood": 0.4},
    "gfr":            {"urinary": 0.9, "blood": 0.4},
    # --- Immune / Inflammatory ---
    "inflammation":   {"immune": 0.8, "blood": 0.4},
    "autoimmune":     {"immune": 0.9, "blood": 0.5},
    "antibody":       {"immune": 0.8, "blood": 0.5},
    "cytokine":       {"immune": 0.8, "blood": 0.5},
    "fever":          {"immune": 0.6, "blood": 0.4},
    # --- Blood ---
    "hemoglobin":     {"blood": 0.9, "cardiovascular": 0.4},
    "platelet":       {"blood": 0.9, "immune": 0.3},
    "transfusion":    {"blood": 0.9, "cardiovascular": 0.4},
    "coagulation":    {"blood": 0.8, "cardiovascular": 0.5},
    # --- Psychiatric ---
    "hallucination":  {"psychiatric": 0.9, "neurological": 0.5},
    "psychosis":      {"psychiatric": 1.0, "neurological": 0.6},
    "mood":           {"psychiatric": 0.7, "neurological": 0.4},
    "antidepressant": {"psychiatric": 0.9, "neurological": 0.5},
    # --- Ophthalmic ---
    "retina":         {"ophthalmic": 0.9, "neurological": 0.3},
    "vision":         {"ophthalmic": 0.8},
    "glaucoma":       {"ophthalmic": 0.9},
    "cataract":       {"ophthalmic": 0.9},
    "blindness":      {"ophthalmic": 1.0, "neurological": 0.3},
    "macular":        {"ophthalmic": 0.9},
    "eye exam":       {"ophthalmic": 0.8},
}


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------

def get_system_for_organ(organ: str) -> Optional[str]:
    """Return the system name that owns this organ term (case-insensitive partial match)."""
    organ_lower = organ.lower()
    for system, data in MEDICAL_ONTOLOGY.items():
        for o in data["organs"]:
            if o in organ_lower or organ_lower in o:
                return system
    return None


def get_system_for_condition(condition: str) -> Optional[str]:
    """Return the system name that owns this condition (case-insensitive partial match)."""
    # PATCH 3: disease-level overrides take precedence
    cond_lower = condition.lower().replace(" ", "_")
    for key, system in DISEASE_SYSTEM_OVERRIDES.items():
        if key in cond_lower or cond_lower in key:
            return system
    for system, data in MEDICAL_ONTOLOGY.items():
        for c in data["conditions"]:
            if c in cond_lower or cond_lower in c:
                return system
    return None


def are_systems_compatible(system_a: str, system_b: str) -> bool:
    """Return True if system_b is the same as system_a or is a connected_system."""
    if system_a == system_b:
        return True
    data = MEDICAL_ONTOLOGY.get(system_a, {})
    return system_b in data.get("connected_systems", [])


def is_system_forbidden(primary_system: str, candidate_system: str) -> bool:
    """Return True if candidate_system is explicitly forbidden from primary_system."""
    data = MEDICAL_ONTOLOGY.get(primary_system, {})
    return candidate_system in data.get("forbidden_systems", [])


def get_all_organs(system: str) -> List[str]:
    return MEDICAL_ONTOLOGY.get(system, {}).get("organs", [])


def get_all_conditions(system: str) -> List[str]:
    return MEDICAL_ONTOLOGY.get(system, {}).get("conditions", [])


def all_known_organs() -> Set[str]:
    result = set()
    for data in MEDICAL_ONTOLOGY.values():
        result.update(data.get("organs", []))
    return result


def all_known_conditions() -> Set[str]:
    result = set()
    for data in MEDICAL_ONTOLOGY.values():
        result.update(data.get("conditions", []))
    return result


# ---------------------------------------------------------------------------
# SHARED MORPHOLOGY-AWARE MATCHING PRIMITIVE (P0)
# ---------------------------------------------------------------------------
# Single source of truth for recognizing regular inflectional forms (plural/
# singular) of a KNOWN ontology term. This intentionally does NOT perform
# general fuzzy or derivational matching (e.g. it will not turn "glomerulus"
# into "glomerular") — only closed, deterministic English inflection rules,
# applied only to terms that already exist in MEDICAL_ONTOLOGY. This keeps
# the ontology itself as the single canonical vocabulary; this function only
# makes *consumption* of that vocabulary morphology-aware.

def _ontology_term_variants(term: str) -> Set[str]:
    """
    Return the small, deterministic set of regular inflectional variants for
    a canonical singular ontology term: the term itself, plus its most
    likely plural form, plus (if applicable) the irregular Latin -us/-i
    plural (e.g. glomerulus/glomeruli). No derivational forms (e.g.
    "glomerular") are generated — only inflection.
    """
    term = term.lower().strip()
    variants = {term}

    if len(term) > 1 and term.endswith("y") and term[-2] not in "aeiou":
        # consonant + y -> ies (artery -> arteries)
        variants.add(term[:-1] + "ies")
    elif term.endswith(("s", "x", "z", "ch", "sh")):
        # sibilant endings take -es (avoids malformed forms like "gases" -> "gasess")
        variants.add(term + "es")
    else:
        variants.add(term + "s")

    if term.endswith("us") and len(term) > 2:
        # required irregular scientific/Latin plural: glomerulus -> glomeruli
        variants.add(term[:-2] + "i")

    return variants


def matches_ontology_term(term: str, token: str) -> bool:
    """
    Token-level match: True if `token` is exactly `term` or one of its
    regular inflectional variants. Intended for use against pre-tokenised,
    already-lowercased single words (no substring risk).
    """
    if not term or not token:
        return False
    return token.lower().strip() in _ontology_term_variants(term.lower().strip())


def ontology_term_in_text(term: str, text: str) -> bool:
    """
    Text-level match: True if `term` or one of its regular inflectional
    variants appears as a whole word in `text` (word-boundary protected —
    this does not do raw substring containment, to avoid false positives
    like matching "ear" inside "heart").
    """
    if not term or not text:
        return False
    text_lower = text.lower()
    for variant in _ontology_term_variants(term.lower().strip()):
        if re.search(rf"\b{re.escape(variant)}\b", text_lower):
            return True
    return False


def first_match_position(term: str, text: str) -> Optional[int]:
    """
    Text-level match, position-aware (P1.3): returns the character index of
    the EARLIEST word-boundary match of `term` (or one of its regular
    inflectional variants) in `text`, or None if it doesn't appear at all.
    Same matching rules as ontology_term_in_text() — this exists so callers
    can rank several candidate ontology terms that all appear somewhere in
    the same text by which one the text actually introduces first, instead
    of only by raw string length (see IntentRefiner._detect_subject: a scene
    about "kidney filtration" that also mentions "bladder" in passing must
    not have its subject hijacked by "bladder" merely because that word is
    longer than "kidney").
    """
    if not term or not text:
        return None
    text_lower = text.lower()
    best: Optional[int] = None
    for variant in _ontology_term_variants(term.lower().strip()):
        m = re.search(rf"\b{re.escape(variant)}\b", text_lower)
        if m and (best is None or m.start() < best):
            best = m.start()
    return best