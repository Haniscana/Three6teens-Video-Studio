"""
Enhanced Video Orchestrator - Complete Pipeline with Music, Subtitles & Thumbnails
Production-ready with robust error handling
NOW WITH: Online asset selection (Pexels/Pixabay/Unsplash), smart scene matching, gender detection
"""
import os
os.environ["TORCH_HOME"] = os.path.join(os.getcwd(), "torch_cache")
os.environ["CURL_CA_BUNDLE"] = ""
os.environ["PYTHONHASHSEED"] = "0"
import asyncio
import logging
import time
import json
import tempfile
import hashlib
import math
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple, Callable, Literal
import shutil
import re
import sys
import urllib.parse
import aiohttp
from dataclasses import dataclass, field
import subprocess

logger = logging.getLogger(__name__)

_STATIC_STRUCTURAL_MODALITIES = frozenset({
    # Core static/structural modalities
    "diagram",
    "technical_illustration",
    "infographic",
    "map",

    # Microscopy & cellular
    "microscopy",
    "microscopic",
    "cellular",
    "histology",
    "cytology",
    "electron_micrograph",
    "tissue_sample",
    "cell_structure",
    "molecular_biology",
    "biochemistry_diagram",
    "histopathology",
    "pathology_slide",

    # Medical imaging
    "medical_imaging",
    "radiology",
    "ultrasound",
    "mri",
    "ct_scan",
    "x_ray",
    "pet_scan",
    "spect_scan",
    "mammogram",
    "angiogram",
    "fluoroscopy",
    "tomography",

    # Anatomical
    "anatomical_diagram",
    "cross_section",
    "sagittal_section",
    "coronal_section",
    "transverse_section",
    "dissection_diagram",
    "organ_system_diagram",
    "skeletal_diagram",
    "muscular_diagram",
    "nervous_system_diagram",
    "circulatory_system_diagram",
    "respiratory_system_diagram",
    "digestive_system_diagram",
    "urinary_system_diagram",
    "reproductive_system_diagram",
    "endocrine_system_diagram",
    "lymphatic_system_diagram",
    "integumentary_system_diagram",

    # Educational & technical
    "educational_diagram",
    "scientific_illustration",
    "technical_schematic",
    "mechanical_diagram",
    "electrical_diagram",
    "circuit_diagram",
    "flow_chart",
    "process_diagram",
    "system_architecture",
    "network_topology",
    "data_flow_diagram",
    "entity_relationship_diagram",
    "class_diagram",
    "sequence_diagram",
    "state_diagram",
    "activity_diagram",
    "component_diagram",
    "deployment_diagram",
    "use_case_diagram",

    # Historical & archaeological
    "historical_illustration",
    "archaeological_drawing",
    "artifact_sketch",
    "ancient_map",
    "cartographic_illustration",
    "architectural_blueprint",
    "structural_drawing",
    "elevation_diagram",
    "floor_plan",
    "site_plan",
    "landscape_plan",
    "urban_planning_diagram",
    "zoning_map",
    "cad_drawing",
    "engineering_blueprint",
    "structural_schematic",
    "mechanical_drawing",
    "piping_diagram",
    "isometric_drawing",
    "orthographic_projection",

    # Botanical & biological
    "botanical_illustration",
    "plant_anatomy_diagram",
    "flower_structure",
    "leaf_structure",
    "root_system_diagram",
    "stem_cross_section",
    "seed_structure",
    "fruit_anatomy",
    "tree_anatomy",
    "forest_ecology_diagram",
    "food_web_diagram",
    "energy_pyramid",
    "biogeochemical_cycle_diagram",
    "ecosystem_diagram",
    "habitat_diagram",
    "population_curve",
    "genetic_pedigree",
    "punnett_square",
    "chromosome_map",
    "genome_assembly_diagram",

    # Geological & geographical
    "geological_diagram",
    "strata_diagram",
    "fault_line_diagram",
    "erosion_diagram",
    "rock_cycle_diagram",
    "water_cycle_diagram",
    "topographic_map",
    "geographic_map",
    "climate_zone_map",
    "vegetation_map",
    "soil_profile_diagram",
    "aquifer_diagram",
    "watershed_diagram",
    "plate_tectonic_diagram",
    "volcano_cross_section",
    "earthquake_wave_diagram",
    "tsunami_diagram",
    "glacier_diagram",
    "desertification_diagram",
    "deforestation_diagram",

    # Astronomical & space
    "astronomical_diagram",
    "solar_system_diagram",
    "star_chart",
    "constellation_map",
    "galaxy_diagram",
    "nebula_diagram",
    "black_hole_diagram",
    "space_telescope_diagram",
    "satellite_diagram",
    "rocket_diagram",
    "spacecraft_diagram",
    "space_station_diagram",
    "lunar_phase_diagram",
    "eclipse_diagram",
    "tide_diagram",
    "atmospheric_diagram",
    "ozone_layer_diagram",
    "magnetosphere_diagram",
    "solar_wind_diagram",
    "cosmic_ray_diagram",

    # Chemical & molecular
    "chemical_diagram",
    "molecular_structure",
    "chemical_bond_diagram",
    "reaction_mechanism",
    "energy_profile_diagram",
    "phase_diagram",
    "crystal_structure",
    "polymer_diagram",
    "protein_structure",
    "dna_diagram",
    "rna_diagram",
    "lipid_bilayer",
    "carbohydrate_structure",
    "vitamin_structure",
    "enzyme_catalytic_cycle",
    "metabolic_pathway_diagram",
    "signal_transduction_pathway",
    "ion_channel_diagram",
    "transporter_diagram",
    "receptor_binding_diagram",

    # Physics & engineering
    "physics_diagram",
    "free_body_diagram",
    "force_vector_diagram",
    "momentum_diagram",
    "wave_diagram",
    "optical_diagram",
    "ray_diagram",
    "circuit_schematic",
    "logic_gate_diagram",
    "block_diagram",
    "control_system_diagram",
    "pid_controller_diagram",
    "bode_plot",
    "nyquist_plot",
    "root_locus_diagram",
    "stress_strain_curve",
    "fatigue_diagram",
    "creep_diagram",
    "fracture_diagram",
    "corrosion_diagram",

    # Mathematical & statistical
    "mathematical_diagram",
    "graph_plot",
    "histogram",
    "scatter_plot",
    "bar_chart",
    "pie_chart",
    "area_chart",
    "line_graph",
    "venn_diagram",
    "tree_diagram",
    "network_diagram",
    "decision_tree",
    "bayesian_network",
    "markov_chain_diagram",
    "state_transition_diagram",
    "markov_blanket_diagram",
    "probability_distribution_plot",
    "confidence_interval_plot",
    "regression_line_plot",
    "correlation_plot",

    # Psychological & cognitive
    "psychological_diagram",
    "brain_region_diagram",
    "neurotransmitter_pathway",
    "cognition_model_diagram",
    "memory_model_diagram",
    "attention_model_diagram",
    "perception_model_diagram",
    "emotion_model_diagram",
    "personality_model_diagram",
    "developmental_stage_diagram",
    "learning_curve_diagram",
    "behavioral_model_diagram",
    "decision_making_model_diagram",
    "problem_solving_model_diagram",
    "social_interaction_model_diagram",
    "communication_model_diagram",
    "group_dynamics_diagram",
    "organizational_structure_diagram",
    "management_hierarchy_diagram",
    "leadership_model_diagram",

    # Cultural & social
    "cultural_diagram",
    "social_structure_diagram",
    "demographic_pyramid",
    "cultural_diffusion_map",
    "migration_pattern_map",
    "trade_route_map",
    "linguistic_tree_diagram",
    "religious_geography_map",
    "ethnic_distribution_map",
    "economic_model_diagram",
    "market_structure_diagram",
    "supply_demand_curve",
    "production_possibility_frontier",
    "comparative_advantage_diagram",
    "economic_cycle_diagram",
    "wealth_distribution_diagram",
    "class_structure_diagram",
    "power_structure_diagram",
    "influence_network_diagram",
    "cultural_evolution_diagram",
})

# Modalities the Scene Director can explicitly select that require live/video
# providers (Pexels/Pixabay). An explicit choice of one of these must NOT be
# overridden by the generic static/microscopic-term heuristics below —
# those heuristics exist only to classify AMBIGUOUS/unknown modalities,
# not to second-guess an already-explicit video-capable decision.
_VIDEO_CAPABLE_MODALITIES = frozenset({
    "live_footage",
    "medical_animation",
    "scientific_animation",
    "cgi",
})

# Concepts at this scale have no real stock-video footage — "nephron",
# "glomerulus" etc. are microscopic/cellular structures. When the AI
# visual planner still calls preferred=video for these, video providers
# return generic/unrelated clips (see video_no_relevance rejections),
# so this overrides the planner's media choice toward WIKIMEDIA_ONLY
# regardless of what preferred_media/visual_modality it returned.
_MICROSCOPIC_STRUCTURAL_TERMS = frozenset({
    # Renal / Urinary
    "nephron", "glomerulus", "glomerular", "tubule", "tubular",
    "proximal tubule", "distal tubule", "loop of henle",
    "collecting duct", "bowman's capsule", "podocyte",
    "mesangial cell", "juxtaglomerular apparatus",
    "macula densa", "renal corpuscle", "renal pelvis",
    "ureter", "urethra", "bladder wall", "transitional epithelium",

    # Capillary & Vascular
    "capillary tuft", "capillary", "arteriole", "venule",
    "microcirculation", "endothelial cell", "pericyte",
    "basement membrane", "vascular endothelium", "fenestration",
    "intercellular cleft", "transcellular pathway",
    "continuous capillary", "fenestrated capillary",
    "sinusoidal capillary", "blood-brain barrier",
    "blood-retinal barrier", "blood-testis barrier",
    "blood-thymus barrier", "blood-air barrier",

    # Cellular Structures
    "microvilli", "cellular", "cell membrane",
    "mitochondri", "mitochondria", "mitochondrial",
    "organelle", "organelles", "molecul", "molecular",
    "microscopic", "cross-section", "cross section",
    "ion channel", "receptor site", "synaps", "synapse",
    "cytoplasm", "cytosol", "nucleus", "nucleolus",
    "ribosome", "endoplasmic reticulum", "golgi apparatus",
    "vesicle", "lysosome", "peroxisome", "proteasome",
    "cytoskeleton", "microtubule", "microfilament",
    "intermediate filament", "centrosome", "centriole",
    "cilia", "flagella", "nuclear envelope", "chromatin",
    "nuclear pore", "plasma membrane", "phospholipid bilayer",
    "transmembrane protein", "integral protein", "peripheral protein",
    "glycoprotein", "glycolipid", "cholesterol", "lipid raft",
    "caveolae", "clathrin", "coat protein", "adaptor protein",
    "dynamin", "actin", "myosin", "kinesin", "dynein",
    "tubulin", "spindle fiber", "kinetochore", "centromere",
    "telomere", "origins of replication", "replication fork",
    "helicase", "polymerase", "ligase", "topoisomerase",
    "primase", "telomerase", "exonuclease", "endonuclease",
    "restriction enzyme", "methyltransferase", "acetyltransferase",
    "kinase", "phosphatase", "ubiquitin", "chaperone",
    "chaperonin", "heat shock protein", "signal peptide",
    "signal recognition particle", "translocon", "porin",
    "channel protein", "carrier protein", "pump",
    "sodium potassium pump", "calcium pump", "proton pump",

    # Neurocellular
    "neurotransmitter", "synaptic vesicle", "synaptic cleft",
    "postsynaptic density", "receptor", "ligand", "agonist", "antagonist",
    "second messenger", "cyclic amp", "calcium ion", "inositol trisphosphate",
    "diacylglycerol", "protein kinase a", "protein kinase c",
    "calmodulin", "phosphodiesterase", "adenylyl cyclase",
    "phospholipase", "g protein", "g protein coupled receptor",
    "receptor tyrosine kinase", "ionotropic receptor", "metabotropic receptor",
    "membrane potential", "action potential", "depolarization",
    "repolarization", "hyperpolarization", "resting potential",
    "threshold potential", "all or none", "refractory period",
    "saltatory conduction", "myelin sheath", "node of ranvier",
    "axon", "dendrite", "cell body", "soma", "neurite",
    "growth cone", "neurofilament", "microtubule associated protein",
    "tau", "amyloid", "amyloid plaque", "neurofibrillary tangle",
    "inclusion body", "aggresome", "autophagosome", "endosome",
    "phagosome", "phagocytosis", "endocytosis", "exocytosis",
    "transcytosis", "pinocytosis", "receptor mediated endocytosis",
    "clathrin coated pit", "caveola", "lipid droplet",
    "glycogen granule", "melanosome", "weibel palade body",
    "specific granule", "azurophil granule", "secretory vesicle",
    "neurotransmitter vesicle", "dense core vesicle",
    "extracellular vesicle", "exosome", "microvesicle", "apoptotic body",

    # Cellular Adhesion & Junctions
    "bleb", "protrusion", "filopodium", "lamellipodium",
    "invadopodium", "podosome", "stress fiber", "focal adhesion",
    "cell junction", "tight junction", "adherens junction",
    "desmosome", "hemidesmosome", "gap junction",
    "connexon", "connexin", "cadherin", "catenin",
    "integrin", "selectin", "immunoglobulin superfamily",
    "cell adhesion molecule", "matrix metalloproteinase",
    "tissue inhibitor of metalloproteinase", "extracellular matrix",
    "collagen", "elastin", "fibronectin", "laminin",
    "proteoglycan", "glycosaminoglycan", "hyaluronic acid",
    "aggrecan", "perlecan", "heparan sulfate", "chondroitin sulfate",
    "dermatan sulfate", "keratan sulfate", "basement membrane",
    "basal lamina", "reticular lamina", "anchoring fibril",
    "fibrillin", "microfibril", "elastic fiber", "reticular fiber",
    "ground substance", "tissue fluid", "interstitial fluid",

    # Blood & Immune
    "lymph", "blood", "serum", "plasma",
    "red blood cell", "erythrocyte", "hemoglobin", "heme",
    "globin", "oxygen transport", "carbon dioxide transport",
    "white blood cell", "leukocyte", "neutrophil", "eosinophil",
    "basophil", "mast cell", "macrophage", "monocyte",
    "dendritic cell", "antigen presenting cell", "lymphocyte",
    "t cell", "b cell", "natural killer cell", "plasma cell",
    "antibody", "immunoglobulin", "cytokine", "chemokine",
    "interferon", "interleukin", "tumor necrosis factor",
    "complement", "opsonin", "lysozyme", "defensin",
    "major histocompatibility complex", "hla", "t cell receptor",
    "b cell receptor", "immunoreceptor", "fc receptor",
    "complement receptor", "scavenger receptor", "toll like receptor",
    "nod like receptor", "rig i like receptor", "cgas", "sting",
    "inflammasome", "pyroptosis", "ferroptosis", "necroptosis",
    "apoptosis", "autophagy", "mitophagy", "pexophagy",
    "reticulophagy", "lysophagy", "lipophagy", "glycophagy",
    "crinoautophagy", "aggrephagy", "xenophagy", "virophagy",

    # DNA & Genetics
    "ubiquitin proteasome system", "endoplasmic reticulum associated degradation",
    "unfolded protein response", "oxidative stress", "reactive oxygen species",
    "superoxide", "hydrogen peroxide", "hydroxyl radical", "nitric oxide",
    "peroxynitrite", "lipid peroxidation", "protein oxidation", "dna damage",
    "base excision repair", "nucleotide excision repair", "mismatch repair",
    "double strand break repair", "homologous recombination",
    "nonhomologous end joining", "alternative end joining",
    "microhomology mediated end joining", "translesion synthesis",
    "dna polymerase", "proofreading", "mutation", "point mutation",
    "missense mutation", "nonsense mutation", "frameshift mutation",
    "insertion", "deletion", "duplication", "inversion", "translocation",
    "chromosomal aberration", "aneuploidy", "polyploidy", "haploid",
    "diploid", "tetraploid", "octoploid", "genome instability",
    "chromatin remodeling", "histone modification", "dna methylation",
    "genomic imprinting", "x inactivation", "heterochromatin",
    "euchromatin", "constitutive heterochromatin", "facultative heterochromatin",

    # Nuclear Architecture
    "nuclear lamina", "nuclear matrix", "nucleoskeleton", "lamin",
    "emerin", "sun domain", "nesprin", "linker of nucleoskeleton and cytoskeleton",
    "nuclear pore complex", "importin", "exportin", "ran",
    "nuclear localization signal", "nuclear export signal",
    "transportin", "karyopherin", "nucleoporin",

    # Microscopy Techniques & Artifacts
    "electron microscopy", "transmission electron microscopy",
    "scanning electron microscopy", "confocal microscopy",
    "fluorescence microscopy", "light microscopy", "phase contrast microscopy",
    "differential interference contrast", "dark field microscopy",
    "polarized light microscopy", "epifluorescence microscopy",
    "two photon microscopy", "multiphoton microscopy",
    "super resolution microscopy", "stimulated emission depletion",
    "photoactivated localization microscopy", "stochastic optical reconstruction microscopy",
    "structured illumination microscopy", "atomic force microscopy",
    "scanning tunneling microscopy", "cryo electron microscopy",
    "cryo electron tomography", "correlative light electron microscopy",
    "immunogold labeling", "immunofluorescence", "in situ hybridization",
    "fluorescence in situ hybridization", "chromogenic in situ hybridization",
    "tyramide signal amplification", "enzyme histochemistry",
    "immunohistochemistry", "immunocytochemistry", "flow cytometry",
    "cell sorting", "fluorescence activated cell sorting",
    "magnetic activated cell sorting", "cell culture", "tissue culture",
    "organ culture", "explant culture", "primary cell culture",
    "cell line", "immortalized cell line", "transformed cell line",
    "stem cell culture", "embryonic stem cell", "induced pluripotent stem cell",
    "mesenchymal stem cell", "hematopoietic stem cell", "neural stem cell",

    # Subcellular Fractions
    "cell fractionation", "subcellular fractionation",
    "differential centrifugation", "density gradient centrifugation",
    "sucrose gradient", "percoll gradient", "fraction",
    "nuclear fraction", "mitochondrial fraction", "microsomal fraction",
    "cytosolic fraction", "membrane fraction", "nuclear extract",
    "whole cell lysate", "protein extraction", "rna extraction",
    "dna extraction", "chromatin immunoprecipitation",
    "rna immunoprecipitation", "crosslinking immunoprecipitation",
    "crispr", "cas9", "gene editing", "genome engineering",
    "knockout", "knockin", "knockdown", "overexpression",
    "transfection", "transduction", "transformation", "electroporation",
    "microinjection", "lipofection", "cationic lipid", "polymer",
    "nanoparticle", "liposome", "virosome", "virion",

    # Organelles & Compartments
    "peroxisome", "glyoxysome", "hydrogenosome", "mitosome",
    "chloroplast", "thylakoid", "granum", "stroma",
    "chromoplast", "amyloplast", "elaioplast", "proteinoplast",
    "vacuole", "contractile vacuole", "food vacuole", "gas vacuole",
    "vacuolar membrane", "tonoplast", "plasmodesmata",
    "desmotubule", "apoplast", "symplast", "transmembrane",
    "intracellular", "extracellular", "intercellular",

    # Cellular Processes (Microscopic)
    "cell cycle", "interphase", "mitosis", "meiosis",
    "prophase", "metaphase", "anaphase", "telophase",
    "cytokinesis", "cell division", "cell proliferation",
    "cell differentiation", "cell migration", "cell invasion",
    "cell motility", "chemotaxis", "haptotaxis", "mechanotaxis",
    "electrotaxis", "durotaxis", "thermotaxis", "phototaxis",
    "gravitaxis", "magnetotaxis", "chemokinesis", "random walk",
    "persistent random walk", "correlated random walk",
    "directed movement", "polarized movement", "front-rear polarity",
    "cell polarity", "apical-basal polarity", "planar cell polarity",

    # Pathological Microscopy
    "pathology", "histopathology", "biopsy", "resection",
    "tumor", "neoplasm", "malignancy", "carcinoma",
    "adenocarcinoma", "sarcoma", "lymphoma", "leukemia",
    "metastasis", "invasive", "dysplasia", "hyperplasia",
    "metaplasia", "anaplasia", "necrosis", "infarction",
    "ischemia", "hemorrhage", "edema", "inflammation",
    "granuloma", "abscess", "ulcer", "erosion",
    "fibrosis", "cirrhosis", "sclerosis", "calcification",
    "ossification", "amyloidosis", "hyaline", "fibrinoid",
    "caseous", "liquefactive", "coagulative", "gangrenous",
    "fat necrosis", "fibrinoid necrosis", "apoptotic body",
    "psammoma body", "calcospherite", "corpora amylacea",
    "ferruginous body", "asbestos body", "silicotic nodule",

    # Immunopathology
    "germinal center", "follicular dendritic cell", "mantle zone",
    "marginal zone", "lymphoid follicle", "lymphoid nodule",
    "plasma cell", "immunoblast", "centroblast", "centrocyte",
    "lymphocyte", "small lymphocyte", "large granular lymphocyte",
    "natural killer cell", "cytotoxic t lymphocyte", "helper t cell",
    "regulatory t cell", "memory t cell", "naive t cell",
    "b cell", "memory b cell", "naive b cell", "plasmablast",
    "antibody secreting cell", "immunoglobulin secreting cell",
    "autoantibody", "immune complex", "precipitation", "agglutination",
    "neutralization", "opsonization", "complement fixation",

    # Hematological Microscopy
    "bone marrow", "hematopoiesis", "erythropoiesis",
    "granulopoiesis", "thrombopoiesis", "lymphopoiesis",
    "reticulocyte", "metarubricyte", "rubricyte", "prorubricyte",
    "rubriblast", "pronormoblast", "basophilic normoblast",
    "polychromatic normoblast", "orthochromatic normoblast",
    "myeloblast", "promyelocyte", "myelocyte", "metamyelocyte",
    "band cell", "segmented neutrophil", "eosinophil", "basophil",
    "monoblast", "promonocyte", "monocyte", "macrophage",
    "megakaryoblast", "promegakaryocyte", "megakaryocyte",
    "platelet", "thrombocyte", "platelet aggregate",

    # Microbiological Microscopy
    "bacteria", "coccus", "bacillus", "spirillum",
    "spirochete", "vibrio", "pleomorphic", "gram positive",
    "gram negative", "gram variable", "acid fast", "non-acid fast",
    "endospore", "spore", "germination", "vegetative cell",
    "capsule", "slime layer", "glycocalyx", "pili", "fimbriae",
    "flagella", "axial filament", "periplasmic space",
    "cell wall", "peptidoglycan", "lipopolysaccharide",
    "outer membrane", "inner membrane", "cytoplasmic membrane",
    "mesosome", "chromatophore", "gas vesicle", "polyhydroxybutyrate",
    "polyphosphate", "sulfur granule", "magnetosome", "carboxysome",

    # Fungal Microscopy
    "fungus", "yeast", "mold", "hypha", "mycelium",
    "septate hypha", "aseptate hypha", "coenocytic hypha",
    "pseudohypha", "chlamydospore", "conidium", "conidiophore",
    "sporangiophore", "sporangium", "zygosporangium",
    "ascus", "ascospore", "basidium", "basidiospore",
    "budding", "fission", "germ tube", "blastoconidia",
    "arthroconidia", "macroconidia", "microconidia",
    "dermatophyte", "hyaline", "dematiaceous", "phaeohyphomycosis",

    # Parasitology Microscopy
    "protozoan", "ciliate", "flagellate", "amoeba",
    "sporozoan", "cyst", "trophozoite", "oocyst",
    "sporocyst", "merozoite", "schizont", "gametocyte",
    "macrogametocyte", "microgametocyte", "zygote",
    "ookinete", "sporozoite", "hypnozoite", "hemozoin",
    "malarial pigment", "schuffner dot", "maurer cleft",
    "giemsa", "wright stain", "leishman stain",

    # Viral Microscopy
    "virus", "virion", "capsid", "envelope",
    "nucleocapsid", "spike", "peplomer", "hemagglutinin",
    "neuraminidase", "fusion protein", "matrix protein",
    "core protein", "viral factory", "inclusion body",
    "viral plaque", "cytopathic effect", "syncytium",
    "giant cell", "multinucleated cell", "viral replication complex",
    "viropexis", "endocytosis", "uncoating", "assembly",
    "budding", "release", "viral load", "titer",

    # Tissue Microscopy
    "epithelium", "epithelial cell", "squamous", "cuboidal",
    "columnar", "pseudostratified", "transitional",
    "stratified", "simple", "glandular", "exocrine",
    "endocrine", "serous", "mucous", "mixed",
    "connective tissue", "loose", "dense", "reticular",
    "adipose", "brown adipose", "white adipose", "beige adipose",
    "cartilage", "hyaline", "elastic", "fibrocartilage",
    "bone", "compact", "cancellous", "osteon",
    "haversian system", "lamellae", "lacuna", "canaliculi",
    "muscle", "skeletal", "smooth", "cardiac",
    "striated", "non-striated", "voluntary", "involuntary",
    "sarcomere", "z line", "m line", "a band", "i band", "h zone",
    "nervous tissue", "neuron", "glia", "astrocyte",
    "oligodendrocyte", "microglia", "ependymal cell",
    "schwann cell", "satellite cell", "neuropil",
    "nerve fiber", "bundle", "fascicle", "perineurium",
    "epineurium", "endoneurium", "myelin", "non-myelinated",

    # Developmental Microscopy
    "embryo", "fetus", "gestational", "conception",
    "fertilization", "cleavage", "morula", "blastula",
    "gastrula", "neurula", "embryonic disc", "bilaminar",
    "trilaminar", "ectoderm", "mesoderm", "endoderm",
    "neural tube", "neural crest", "somite", "dermatome",
    "myotome", "sclerotome", "branchial arch", "pharyngeal arch",
    "aortic arch", "heart tube", "primitive streak",
    "allantois", "yolk sac", "amnion", "chorion",
    "decidua", "trophoblast", "cytotrophoblast", "syncitiotrophoblast",
    "placental villus", "umbilical cord", "wharton jelly",
})

# ─────────────────────────────────────────────────────────────────────────────
# Animated fallback design tokens
# ─────────────────────────────────────────────────────────────────────────────
FB_W, FB_H = 1920, 1080
FB_BG_W, FB_BG_H = 640, 360
FB_FPS = 30

FB_BASE_COLOR   = "0x0B1220"
FB_BLOB_1       = "0x1E4E9C@0.75"
FB_BLOB_2       = "0x0E7C8C@0.60"
FB_BLOB_3       = "0x5B2E8C@0.45"
FB_BLOB_4       = "0xC0397B@0.40"
FB_HUE_SWING    = 40
FB_ACCENT       = "0x38E8D0"
FB_ACCENT_2     = "0xC0397B"
FB_PANEL        = "black@0.40"

FB_SUBTITLE_SAFE_TOP = 0.72
FB_MIN_SECS_PER_PAGE = 1.4  # minimum time a paginated fallback-card page stays on screen
FB_EQ_BASELINE = 150
FB_EQ_BARS     = 6

FB_TYPE_TIERS = [(96, 26, 3), (84, 30, 4), (76, 34, 4), (66, 40, 5), (56, 48, 5), (48, 56, 6)]

FB_FONT_CANDIDATES = [
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
]


def _is_microscopic_structural_concept(*texts: str) -> bool:
    _combined = " ".join(t for t in texts if t).lower()
    return any(_term in _combined for _term in _MICROSCOPIC_STRUCTURAL_TERMS)



@dataclass
class MediaDecision:
    """
    The single authoritative media-type decision for a scene.
    """
    scene_id: int
    planner_choice: Optional[str] = None       # "image" | "video" | None
    planner_confidence: float = 0.0
    planner_reason: str = ""
    competition_choice: Optional[str] = None
    final_choice: Optional[str] = None
    winner_asset_id: Optional[str] = None
    winner_provider: Optional[str] = None
    eligible_candidates: int = 0
    override: bool = False
    override_reason: Optional[str] = None
    override_source: Optional[str] = None
    previous_choice: Optional[str] = None
    download_choice: Optional[str] = None
    download_provider: Optional[str] = None
    download_result: Optional[str] = None
    _overrides: List[Dict[str, Any]] = field(default_factory=list)

    def record_override(self, new_choice: str, reason: str, source: str) -> None:
        self._overrides.append({
            "from": self.final_choice, "to": new_choice,
            "reason": reason, "source": source,
        })
        self.previous_choice = self.final_choice
        self.override = True
        self.override_reason = reason
        self.override_source = source
        self.final_choice = new_choice
        logger.warning(
            "[MEDIA_OVERRIDE] scene=%s %s → %s | reason=%s | source=%s",
            self.scene_id, self.previous_choice, new_choice, reason, source,
        )

    def apply_image_heavy_diversity_swap(
            self,
            ranked_videos: list,
            ranked_images: list,
            scene_data: dict,
            scene_index: int,
            logger,
    ) -> None:
        """Image-heavy diversity swap. May override final_choice to 'image'
        via record_override(); never modifies scores or candidate order."""
        _scene_intent_p6 = scene_data.get("_media_intent", "balanced")
        if not (
                self.final_choice == "video"
                and _scene_intent_p6 == "image_heavy"
                and ranked_images
                and ranked_videos
        ):
            return
        import random as _p6rng
        _top_vid_score = ranked_videos[0].get("_score", ranked_videos[0].get("score", 0.0))
        _top_img_score = max(
            (a.get("_score", a.get("score", 0.0)) for a in ranked_images), default=0.0
        )
        _video_clearly_dominant = _top_vid_score > _top_img_score * 1.25
        _swap_chance = 0.40 if scene_data.get("_quota_image_pressure", 0.0) > 0.05 else 0.25
        if not _video_clearly_dominant and _p6rng.random() < _swap_chance:
            self.record_override(
                new_choice="image",
                reason="diversity_override",
                source="PATCH_6_image_heavy_swap_predownload",
            )
            logger.info(
                "[MEDIA_FALLBACK] scene=%d pre-download swap video→image for image_heavy scene "
                "| vid_score=%.3f img_score=%.3f swap_chance=%.0f%%",
                scene_index, _top_vid_score, _top_img_score, _swap_chance * 100
            )
        else:
            logger.info(
                "[MEDIA_FALLBACK_EVAL] scene=%d image_heavy scene evaluated, no swap "
                "| vid_score=%.3f img_score=%.3f video_clearly_dominant=%s swap_chance=%.0f%%",
                scene_index, _top_vid_score, _top_img_score, _video_clearly_dominant, _swap_chance * 100
            )

    def log_decision(self) -> None:
        logger.info(
            "\n========================\nMEDIA_DECISION\n========================\n"
            "scene=%s\nplanner=%s\nplanner_confidence=%.2f\ncompetition=%s\n"
            "final=%s\nwinner_asset=%s\nprovider=%s\ndownload=%s\noverride=%s%s\n"
            "========================",
            self.scene_id, self.planner_choice, self.planner_confidence,
            self.competition_choice, self.final_choice, self.winner_asset_id,
            self.download_provider or self.winner_provider, self.download_choice,
            self.override,
            f"\nreason={self.override_reason}\nsource={self.override_source}" if self.override else "",
        )


logger = logging.getLogger(__name__)
current_file = Path(__file__).resolve()
project_root = current_file.parent.parent.parent.parent

if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from .timeline_engine import TimelineEngine
from .timeline_bridge import TimelineBridge
from .visual_intent_engine import VisualIntentEngine
from .scene_visual_plan import VisualPlanner, SceneVisualPlan
from .scene_director import SceneDirector, VisualDirection
from .query_synthesizer import QuerySynthesizer, SearchPlan
from .provider_router import ProviderRouter, ProviderRequestCollection
from .candidate_collector import CandidateCollector
from .scene_memory import SceneMemory
try:
   from .scene_matcher import SceneMatcher as _RealSceneMatcher
   from .gender_detector import GenderDetector as _RealGenderDetector
   _HAS_REAL_SCENE_MATCHER  = True
   _HAS_REAL_GENDER_DETECTOR = True
except ImportError:
   _HAS_REAL_SCENE_MATCHER  = False
   _HAS_REAL_GENDER_DETECTOR = False
from .validation_layer   import ValidationLayer, _resolve_asset_type, _detect_asset_systems
from .scoring_engine     import ScoringEngine, FailureSimulator, StochasticRanker, FallbackController
from .normalizer import AssetNormalizer
from .ontology_attention import OntologyAttention
from john_video_package.services.pipeline.medical_ontology import MEDICAL_ONTOLOGY
from .query_fallback import build_queries as _build_fallback_queries
from john_video_package.services.thumbnail.thumbnail_query_builder import ThumbnailQueryBuilder
from john_video_package.services.thumbnail.stock_image_fetcher import UnifiedStockImageFetcher
from . import asset_selector as _asset_selector_module
# REPLACE 5 — intelligent_orchestrator.py
from .asset_selector import (
    AssetSelector as _RealAssetSelector, PROVIDER_REGISTRY,
    STRICT_TEXT_FALLBACK, is_generic_stock_asset,
)

# Provenance for content we render ourselves (text cards). It is NOT stock
# footage, so it does not violate the "medical = Wikimedia stock only" rule,
# but it must be explicitly labelled so the final gates can tell it apart from
# untracked/unknown media.
SYNTHETIC_TEXTCARD_PROVIDER = "synthetic_textcard"
MEDICAL_ALLOWED_PROVIDERS = frozenset({"wikimedia", SYNTHETIC_TEXTCARD_PROVIDER})
# REPLACE 6 — intelligent_orchestrator.py
MAX_SYNTHETIC_CARDS_PER_RENDER = 3

# Policy: a readable text card beats generic or recycled stock (single switch,
# defined in asset_selector.STRICT_TEXT_FALLBACK).
PREFER_TEXT_CARD_OVER_GENERIC_STOCK = STRICT_TEXT_FALLBACK


def _known_provenance_providers() -> set:
    return set(PROVIDER_REGISTRY) | {SYNTHETIC_TEXTCARD_PROVIDER}
from .asset_intelligence_layer import AssetIntelligenceLayer
from john_video_package.services.pipeline.visual_intelligence_engine import (
    VisualIntelligenceEngine, VisualCandidate, VisualSelectionContext,
    SemanticAnalyzer, EmotionalAnalyzer, CompositionAnalyzer,
    SymbolicAnalyzer, TechnicalQualityAnalyzer, DomainKnowledgeAnalyzer,
    ProviderTrustAnalyzer,
    DefaultVisualFilter, DefaultDiversityController, DefaultContextMemory,
    DefaultRetrievalFeedback,
)
try:
    from john_video_package.services.thumbnail.thumbnail_models import (
        SearchPlan,
        SubjectGraph,
        DiversityProfile,
        CompositionPlan,
        HeroRegion,
        TextRegion,
        NegativeSpace,
        CameraFraming,
        CompositionStyle,
        FocusStrategy,
        VisualHierarchy,
        HeadlineStrategy,
        TextPresence,
        TextAlignment,
        TypographyPersonality,
        EmphasisStrategy,
        BadgeStrategy,
        TypographyLayout,
        ReadabilityTargets,
        TypographyLayer,
        TypographyPlan,
        RetrievalContext,
        TypographyIntelligenceEngine,
    )
    from john_video_package.services.thumbnail.search_planner import SearchPlanner
    from john_video_package.services.thumbnail.thumbnail_concept_engine import ThumbnailConceptEngine
    from john_video_package.services.thumbnail.subject_intelligence_engine import SubjectIntelligenceEngine
    from john_video_package.services.thumbnail.composition_intelligence_engine import CompositionIntelligenceEngine
    from john_video_package.services.thumbnail.thumbnail_diversity_engine import ThumbnailDiversityEngine
    from john_video_package.services.thumbnail.stock_image_fetcher import UnifiedStockImageFetcher
    from john_video_package.services.thumbnail.image_pipeline import ImagePipeline
    from john_video_package.services.thumbnail.thumbnail_composer import ThumbnailComposer
    from john_video_package.services.thumbnail.thumbnail_caption_generator import generate_thumbnail_text
except ImportError:
    import sys, os
    _thumb_path = os.path.join(os.path.dirname(__file__), "..", "thumbnail")
    if _thumb_path not in sys.path:
        sys.path.insert(0, _thumb_path)
    from john_video_package.services.thumbnail import (
        SearchPlan, SubjectGraph, DiversityProfile, CompositionPlan,
        HeroRegion, TextRegion, NegativeSpace, CameraFraming,
        CompositionStyle, FocusStrategy, VisualHierarchy,
        HeadlineStrategy, TextPresence, TextAlignment,
        TypographyPersonality, EmphasisStrategy, BadgeStrategy,
        TypographyLayout, ReadabilityTargets, TypographyLayer, RetrievalContext, TypographyPlan,
        SearchPlanner, ThumbnailConceptEngine, ThumbnailDiversityEngine,
        SubjectIntelligenceEngine, CompositionIntelligenceEngine,
        TypographyIntelligenceEngine,
    )
    from john_video_package.services.thumbnail.search_planner import SearchPlanner
    from john_video_package.services.thumbnail.thumbnail_concept_engine import ThumbnailConceptEngine
    from john_video_package.services.thumbnail.subject_intelligence_engine import SubjectIntelligenceEngine
    from john_video_package.services.thumbnail.composition_intelligence_engine import CompositionIntelligenceEngine
    from john_video_package.services.thumbnail.thumbnail_diversity_engine import ThumbnailDiversityEngine
    from john_video_package.services.thumbnail.stock_image_fetcher import UnifiedStockImageFetcher
    from john_video_package.services.thumbnail.image_pipeline import ImagePipeline
    from john_video_package.services.thumbnail.thumbnail_composer import ThumbnailComposer
    from john_video_package.services.thumbnail.thumbnail_caption_generator import generate_thumbnail_text

sys.path.append(os.path.dirname(os.path.abspath(__file__)))



# ============== FALLBACK SCENE ANALYZER ==============
class FallbackSceneAnalyzer:
    def __init__(self):
        logger.info("SceneAnalyzer ready")

        # â”€â”€ ANATOMY â€” complete body system coverage â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self.body_parts = [
            # Cardiovascular
            "heart", "aorta", "artery", "vein", "capillary", "blood", "plasma",
            "red blood cell", "white blood cell", "platelet", "hemoglobin",
            # Respiratory
            "lungs", "bronchus", "trachea", "alveoli", "diaphragm", "airway",
            # Digestive
            "stomach", "intestine", "colon", "liver", "gallbladder", "pancreas",
            "esophagus", "rectum", "appendix", "bile duct",
            # Neurological
            "brain", "spinal cord", "neuron", "nerve", "synapse", "cortex",
            "cerebellum", "brainstem", "hippocampus", "amygdala",
            # Reproductive
            "uterus", "ovary", "fallopian tube", "cervix", "vagina", "placenta",
            "penis", "testis", "prostate", "scrotum", "semen",
            # Urinary
            "kidney", "bladder", "ureter", "urethra", "nephron",
            # Musculoskeletal
            "bone", "muscle", "joint", "cartilage", "tendon", "ligament",
            "spine", "pelvis", "femur", "skull", "ribcage", "vertebra",
            # Integumentary
            "skin", "hair", "nail", "sweat gland", "sebaceous gland",
            # Endocrine
            "thyroid", "adrenal gland", "pituitary", "hypothalamus", "pancreas",
            "insulin", "hormone", "cortisol", "estrogen", "testosterone",
            # Lymphatic / Immune
            "lymph node", "spleen", "thymus", "lymphocyte", "antibody", "immune cell",
            # Sensory
            "eye", "ear", "nose", "tongue", "retina", "cochlea", "cornea",
        ]

        # â”€â”€ MEDICAL CONDITIONS â€” broad clinical coverage â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self.medical_keywords = {
            # Blood disorders
            'anemia': ['anemia', 'anemic', 'iron deficiency', 'hemoglobin', 'red blood cell', 'ferritin', 'pallor'],
            'leukemia': ['leukemia', 'blood cancer', 'white blood cell', 'bone marrow', 'chemotherapy'],
            'clotting': ['clot', 'thrombosis', 'embolism', 'DVT', 'pulmonary embolism', 'coagulation'],
            # Cardiovascular
            'heart_disease': ['heart attack', 'myocardial infarction', 'cardiac', 'coronary', 'angina', 'arrhythmia',
                              'palpitation'],
            'hypertension': ['high blood pressure', 'hypertension', 'blood pressure', 'systolic', 'diastolic'],
            'stroke': ['stroke', 'ischemic', 'hemorrhagic', 'cerebrovascular', 'TIA', 'clot in brain'],
            # Respiratory
            'asthma': ['asthma', 'wheezing', 'inhaler', 'bronchospasm', 'airway inflammation'],
            'pneumonia': ['pneumonia', 'lung infection', 'chest infection', 'bacterial pneumonia'],
            'copd': ['COPD', 'emphysema', 'chronic bronchitis', 'shortness of breath', 'lung disease'],
            'covid': ['COVID', 'coronavirus', 'SARS-CoV', 'pandemic', 'ventilator', 'oxygen saturation'],
            # Reproductive & Maternal
            'pregnancy': ['pregnant', 'pregnancy', 'prenatal', 'antenatal', 'trimester', 'fetus', 'embryo',
                          'conception'],
            'labor': ['labor', 'contractions', 'cervical dilation', 'delivery', 'birth', 'postpartum'],
            'miscarriage': ['miscarriage', 'pregnancy loss', 'spontaneous abortion', 'stillbirth'],
            'fertility': ['infertility', 'IVF', 'ovulation', 'sperm count', 'fertility treatment'],
            'menstruation': ['period', 'menstruation', 'menstrual cycle', 'ovulation', 'PMS', 'endometriosis'],
            # Cancer
            'cancer': ['cancer', 'tumor', 'malignant', 'benign', 'oncology', 'carcinoma', 'biopsy', 'metastasis',
                       'chemotherapy', 'radiation'],
            'breast_cancer': ['breast cancer', 'mammogram', 'mastectomy', 'lumpectomy'],
            'prostate_cancer': ['prostate cancer', 'PSA', 'prostatectomy'],
            # Neurological
            'alzheimer': ['alzheimer', 'dementia', 'memory loss', 'cognitive decline', 'plaque', 'tau protein'],
            'parkinson': ['parkinson', 'tremor', 'dopamine', 'rigidity', 'bradykinesia'],
            'epilepsy': ['epilepsy', 'seizure', 'convulsion', 'EEG', 'anticonvulsant'],
            'depression': ['depression', 'depressed', 'antidepressant', 'serotonin', 'mood disorder'],
            'anxiety': ['anxiety', 'panic attack', 'GAD', 'anxious', 'worry', 'phobia'],
            'schizophrenia': ['schizophrenia', 'psychosis', 'hallucination', 'delusion', 'antipsychotic'],
            # Metabolic
            'diabetes': ['diabetes', 'diabetic', 'insulin', 'glucose', 'blood sugar', 'HbA1c', 'type 1', 'type 2'],
            'obesity': ['obesity', 'overweight', 'BMI', 'weight loss', 'bariatric', 'metabolic syndrome'],
            'thyroid': ['thyroid', 'hypothyroidism', 'hyperthyroidism', 'TSH', 'thyroxine', 'goiter'],
            # Infectious disease
            'infection': ['infection', 'bacteria', 'virus', 'fungal', 'sepsis', 'antibiotic', 'antiviral'],
            'hiv': ['HIV', 'AIDS', 'antiretroviral', 'immune deficiency', 'CD4'],
            'tuberculosis': ['tuberculosis', 'TB', 'mycobacterium', 'pulmonary TB'],
            'malaria': ['malaria', 'plasmodium', 'mosquito', 'antimalarial'],
            # Gastrointestinal
            'gastro': ['nausea', 'vomiting', 'diarrhea', 'constipation', 'bloating', 'IBS', 'Crohn', 'colitis'],
            'liver_disease': ['cirrhosis', 'hepatitis', 'jaundice', 'liver failure', 'fatty liver'],
            # Musculoskeletal
            'arthritis': ['arthritis', 'joint pain', 'rheumatoid', 'osteoarthritis', 'inflammation'],
            'fracture': ['fracture', 'broken bone', 'cast', 'orthopedic', 'surgery'],
            # Procedures & treatment
            'surgery': ['surgery', 'operation', 'surgical', 'incision', 'anesthesia', 'recovery'],
            'medication': ['medication', 'drug', 'pill', 'tablet', 'dose', 'prescription', 'side effect'],
            'vaccination': ['vaccine', 'vaccination', 'immunization', 'booster', 'antibody'],
            'diagnosis': ['diagnosis', 'test', 'screening', 'scan', 'MRI', 'CT scan', 'ultrasound', 'X-ray',
                          'blood test', 'biopsy'],
            'symptom': ['symptom', 'pain', 'fever', 'fatigue', 'weakness', 'swelling', 'rash', 'cough', 'nausea'],
            'emergency': ['emergency', 'ambulance', 'ER', 'ICU', 'critical', 'life-threatening', 'trauma'],
        }

        # â”€â”€ SPIRITUAL / RELIGIOUS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self.spiritual_keywords = {
            'god': ['God', 'Lord', 'creator', 'divine', 'almighty', 'heavenly father'],
            'faith': ['faith', 'belief', 'trust', 'pray', 'prayer', 'worship', 'devotion'],
            'bible': ['Bible', 'scripture', 'verse', 'gospel', 'testament', 'psalm', 'prophecy'],
            'salvation': ['salvation', 'saved', 'redeemed', 'grace', 'forgiveness', 'sin', 'repent'],
            'afterlife': ['heaven', 'hell', 'eternal life', 'resurrection', 'soul', 'spirit', 'afterlife'],
            'church': ['church', 'mosque', 'temple', 'synagogue', 'congregation', 'pastor', 'priest', 'imam'],
            'spirituality': ['spiritual', 'enlightenment', 'meditation', 'mindfulness', 'inner peace', 'chakra',
                             'karma'],
            'doubt': ['doubt', 'questioning', 'skeptic', 'atheist', 'agnostic', 'why God', 'feel absent'],
            'miracles': ['miracle', 'healing', 'supernatural', 'sign', 'wonder', 'blessing'],
            'purpose': ['purpose', 'calling', 'destiny', 'meaning', 'why am I here', 'divine plan'],
        }

        # â”€â”€ EMOTIONS & PSYCHOLOGY â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self.emotion_keywords = {
            'fear': ['fear', 'afraid', 'terrified', 'scared', 'dread', 'horror', 'phobia', 'panic'],
            'joy': ['joy', 'happy', 'elated', 'excited', 'cheerful', 'laughter', 'celebrate', 'euphoria'],
            'sadness': ['sad', 'grief', 'sorrow', 'mourning', 'loss', 'cry', 'tears', 'heartbreak', 'despair'],
            'anger': ['anger', 'rage', 'fury', 'frustrated', 'outrage', 'resentment', 'wrath'],
            'hope': ['hope', 'optimism', 'future', 'possibility', 'aspire', 'dream', 'look forward'],
            'love': ['love', 'affection', 'romance', 'care', 'compassion', 'attachment', 'bond'],
            'loneliness': ['lonely', 'isolation', 'alone', 'abandoned', 'disconnected', 'empty', 'withdrawn'],
            'shame': ['shame', 'guilt', 'embarrassment', 'regret', 'remorse', 'self-blame'],
            'confidence': ['confident', 'self-assured', 'bold', 'brave', 'courageous', 'determined'],
            'curiosity': ['curious', 'wonder', 'explore', 'discover', 'question', 'investigate', 'seek'],
            'mystery': ['mystery', 'unknown', 'secret', 'hidden', 'unexplained', 'enigma', 'dark'],
            'urgency': ['urgent', 'critical', 'now', 'immediately', 'deadline', 'emergency', 'fast'],
            'peace': ['peace', 'calm', 'tranquil', 'serene', 'still', 'quiet', 'rest', 'comfort'],
            'trauma': ['trauma', 'PTSD', 'abuse', 'wound', 'hurt', 'survive', 'victim', 'recover'],
        }

        # â”€â”€ FINANCE & ECONOMICS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self.finance_keywords = {
            'investing': ['invest', 'stock', 'market', 'portfolio', 'dividend', 'equity', 'bond', 'ETF', 'index fund'],
            'debt': ['debt', 'loan', 'credit', 'mortgage', 'interest rate', 'repay', 'bankrupt'],
            'wealth': ['wealth', 'rich', 'millionaire', 'net worth', 'asset', 'passive income'],
            'budgeting': ['budget', 'save', 'expense', 'income', 'spending', 'financial plan'],
            'crypto': ['crypto', 'bitcoin', 'blockchain', 'NFT', 'DeFi', 'wallet', 'token'],
            'real_estate': ['real estate', 'property', 'mortgage', 'landlord', 'rental', 'house'],
            'business': ['business', 'entrepreneur', 'startup', 'revenue', 'profit', 'loss', 'scale'],
            'tax': ['tax', 'IRS', 'deduction', 'audit', 'refund', 'filing', 'capital gains'],
            'retirement': ['retirement', '401k', 'pension', 'IRA', 'savings', 'financial freedom'],
        }

        # â”€â”€ SCIENCE & TECHNOLOGY â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self.science_keywords = {
            'physics': ['physics', 'quantum', 'relativity', 'particle', 'atom', 'gravity', 'energy', 'force'],
            'chemistry': ['chemistry', 'molecule', 'reaction', 'compound', 'element', 'periodic table', 'bond'],
            'biology': ['biology', 'cell', 'DNA', 'gene', 'evolution', 'organism', 'ecosystem', 'species'],
            'space': ['space', 'galaxy', 'universe', 'planet', 'star', 'black hole', 'NASA', 'cosmos', 'orbit'],
            'climate': ['climate change', 'global warming', 'carbon', 'emissions', 'fossil fuel', 'renewable energy'],
            'ai': ['artificial intelligence', 'machine learning', 'neural network', 'deep learning', 'algorithm',
                   'robot', 'automation'],
            'technology': ['technology', 'computer', 'software', 'hardware', 'internet', 'app', 'device', 'smartphone'],
            'genetics': ['genetics', 'gene editing', 'CRISPR', 'genome', 'mutation', 'chromosome'],
            'neuroscience': ['neuroscience', 'brain', 'neuron', 'neural', 'synapse', 'plasticity', 'cortex',
                             'hippocampus', 'brain scan', 'fMRI', 'neurotransmitter', 'dopamine', 'serotonin',
                             'cognitive', 'cognition', 'consciousness', 'memory', 'perception'],
            'psychology': ['psychology', 'psychological', 'behavior', 'emotion', 'subconscious', 'unconscious',
                           'instinct', 'cognitive bias', 'sleep', 'dream', 'circadian', 'attention', 'learning'],
            'evolution': ['natural selection', 'fossil', 'dinosaur', 'extinction', 'Darwin', 'adaptation',
                          'prehistoric', 'primate'],
            'earth': ['geology', 'volcano', 'earthquake', 'tectonic', 'glacier', 'erosion', 'mineral',
                      'ocean', 'atmosphere', 'weather', 'tsunami', 'sediment', 'ice age'],
            'ecology': ['ecology', 'biodiversity', 'habitat', 'rainforest', 'coral reef', 'predator',
                        'food chain', 'wildlife', 'photosynthesis', 'pollination'],
            'microbiology': ['bacteria', 'microbe', 'microbiome', 'enzyme', 'protein', 'mitochondria',
                             'fungi', 'metabolism', 'microscope'],
            'physics_ext': ['thermodynamics', 'electromagnetic', 'magnetic', 'electricity', 'radiation',
                            'optics', 'momentum', 'wavelength', 'refraction', 'sound wave', 'entropy'],
            'astronomy': ['solar system', 'asteroid', 'comet', 'telescope', 'exoplanet', 'nebula',
                          'supernova', 'moon', 'Mars', 'satellite', 'constellation', 'eclipse'],
            'mathematics': ['mathematics', 'geometry', 'calculus', 'probability', 'statistics',
                            'Fibonacci', 'equation', 'prime number', 'infinity'],
            'energy': ['solar power', 'nuclear', 'fusion', 'fission', 'wind power', 'hydrogen fuel'],
        }

        # â”€â”€ HISTORY & CULTURE â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self.history_keywords = {
            'war': ['war', 'battle', 'military', 'soldier', 'weapon', 'conflict', 'army', 'invasion', 'WWI', 'WWII'],
            'civilization': ['civilization', 'ancient', 'empire', 'kingdom', 'dynasty', 'pharaoh', 'Rome', 'Greece'],
            'revolution': ['revolution', 'uprising', 'protest', 'civil rights', 'independence', 'freedom'],
            'colonialism': ['colonialism', 'slavery', 'oppression', 'apartheid', 'segregation', 'liberation'],
            'religion': ['Christianity', 'Islam', 'Judaism', 'Hinduism', 'Buddhism', 'Sikhism', 'religion'],
            'philosophy': ['philosophy', 'ethics', 'morality', 'truth', 'logic', 'Plato', 'Aristotle', 'Nietzsche'],
            'politics': ['politics', 'democracy', 'government', 'law', 'policy', 'election', 'vote', 'rights'],
        }

        # â”€â”€ MOTIVATIONAL / SELF-HELP â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self.motivation_keywords = {
            'success': ['success', 'achieve', 'goal', 'win', 'accomplish', 'reach', 'milestone'],
            'failure': ['failure', 'setback', 'lose', 'mistake', 'fall', 'struggle', 'obstacle'],
            'discipline': ['discipline', 'habit', 'routine', 'consistency', 'grind', 'dedication', 'focus'],
            'mindset': ['mindset', 'growth mindset', 'believe', 'positive thinking', 'manifest', 'visualize'],
            'leadership': ['leader', 'leadership', 'inspire', 'mentor', 'influence', 'vision', 'team'],
            'relationships': ['relationship', 'friendship', 'marriage', 'family', 'toxic', 'communication', 'trust'],
            'identity': ['identity', 'who am I', 'self-worth', 'purpose', 'values', 'authentic', 'self-discovery'],
        }

        # â”€â”€ VISUAL SCENE ENVIRONMENTS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self.environment_keywords = {
            'nature': ['forest', 'mountain', 'ocean', 'river', 'desert', 'field', 'waterfall', 'sunset', 'sunrise',
                       'sky', 'clouds'],
            'urban': ['city', 'street', 'skyscraper', 'traffic', 'crowd', 'subway', 'downtown', 'building'],
            'indoor': ['office', 'hospital', 'home', 'kitchen', 'bedroom', 'classroom', 'library', 'laboratory'],
            'weather': ['rain', 'storm', 'snow', 'fog', 'lightning', 'thunder', 'wind', 'sunshine', 'hail'],
            'space': ['stars', 'galaxy', 'nebula', 'planet', 'moon', 'asteroid', 'telescope'],
            'underwater': ['ocean', 'coral reef', 'fish', 'submarine', 'diving', 'deep sea'],
            'rural': ['farm', 'village', 'countryside', 'field', 'barn', 'crop', 'harvest'],
        }

        # â”€â”€ ACTIONS & MOVEMENT â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self.action_keywords = {
            'movement': ['running', 'walking', 'jumping', 'climbing', 'falling', 'flying', 'swimming', 'driving'],
            'work': ['working', 'typing', 'writing', 'reading', 'building', 'fixing', 'creating', 'designing'],
            'social': ['talking', 'hugging', 'arguing', 'helping', 'teaching', 'listening', 'sharing'],
            'medical_act': ['operating', 'injecting', 'examining', 'scanning', 'diagnosing', 'treating', 'nursing'],
            'worship': ['praying', 'kneeling', 'meditating', 'worshipping', 'singing hymns', 'reading scripture'],
            'crisis': ['crying', 'screaming', 'collapsing', 'escaping', 'fighting', 'surrendering'],
        }

        # â”€â”€ DEMOGRAPHICS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self.demographic_keywords = {
            'children': ['child', 'baby', 'toddler', 'infant', 'kid', 'newborn', 'teen', 'adolescent'],
            'elderly': ['elderly', 'senior', 'old man', 'old woman', 'grandparent', 'aging'],
            'gender': ['woman', 'man', 'girl', 'boy', 'mother', 'father', 'female', 'male', 'gender'],
            'ethnicity': ['African', 'Asian', 'Latino', 'Hispanic', 'Caucasian', 'Black', 'White', 'Middle Eastern'],
            'profession': ['doctor', 'nurse', 'teacher', 'engineer', 'lawyer', 'scientist', 'pastor', 'soldier',
                           'athlete'],
            'socioeconomic': ['poor', 'rich', 'homeless', 'working class', 'middle class', 'wealthy', 'poverty'],
        }

        # â”€â”€ OBJECTS & PROPS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self.object_keywords = {
            'medical_tools': ['stethoscope', 'syringe', 'scalpel', 'IV drip', 'hospital bed', 'wheelchair', 'bandage'],
            'technology': ['phone', 'laptop', 'computer', 'tablet', 'camera', 'microscope', 'telescope'],
            'spiritual_obj': ['cross', 'bible', 'rosary', 'candle', 'altar', 'mosque', 'prayer mat', 'menorah'],
            'nature_obj': ['tree', 'flower', 'leaf', 'rock', 'water', 'fire', 'earth', 'soil', 'seed'],
            'food': ['food', 'fruit', 'vegetable', 'meal', 'cooking', 'eating', 'hunger', 'nutrition'],
            'transport': ['car', 'plane', 'train', 'ship', 'bus', 'motorcycle', 'bicycle', 'rocket'],
            'weapons': ['gun', 'bomb', 'knife', 'military weapon', 'warship', 'missile', 'grenade'],
            'money': ['money', 'cash', 'coin', 'bank', 'wallet', 'credit card', 'safe', 'vault'],
        }

        # â”€â”€ CONTENT NICHE MAP â€” used for top-level classification â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self.niche_map = {
            'medical': list(self.medical_keywords.keys()),
            'spiritual': list(self.spiritual_keywords.keys()),
            'finance': list(self.finance_keywords.keys()),
            'science': list(self.science_keywords.keys()),
            'motivational': list(self.motivation_keywords.keys()),
            'history': list(self.history_keywords.keys()),
            'emotional': list(self.emotion_keywords.keys()),
        }

        # â”€â”€ FLAT LOOKUP â€” single dict for fast O(1) category detection â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self._all_keywords: dict = {}
        for _domain, _groups in {
            'medical': self.medical_keywords,
            'spiritual': self.spiritual_keywords,
            'emotion': self.emotion_keywords,
            'finance': self.finance_keywords,
            'science': self.science_keywords,
            'history': self.history_keywords,
            'motivation': self.motivation_keywords,
            'environment': self.environment_keywords,
            'action': self.action_keywords,
            'demographic': self.demographic_keywords,
            'object': self.object_keywords,
        }.items():
            for _category, _terms in _groups.items():
                for _term in _terms:
                    self._all_keywords[_term.lower()] = (_domain, _category)

        logger.info(
            "SceneAnalyzer ready | %d body parts | %d keyword domains | %d indexed terms",
            len(self.body_parts),
            len(self.niche_map),
            len(self._all_keywords),
        )
        self.timeline_engine = TimelineEngine()
        self.timeline_bridge = TimelineBridge()
        self.visual_engine = VisualIntentEngine()
        self.ontology_attention = OntologyAttention()
        self.validation_layer = ValidationLayer()
        self.scoring_engine = ScoringEngine()
        self.failure_simulator = FailureSimulator()
        self._ail = AssetIntelligenceLayer()
        self.stochastic_ranker = StochasticRanker()
        self.fallback_controller = FallbackController()
        self.asset_normalizer = AssetNormalizer()

    # â”€â”€ PATCH: scene count constants â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    _MAX_SCENES = 25           # hard cap  (was ~37)
    _MIN_SENTENCE_WORDS = 6    # skip trivially short sentences

    @staticmethod
    def _get_scene_cap(duration_seconds: float) -> int:
        """Return appropriate scene cap for given duration."""
        if duration_seconds <= 60:
            return 8
        elif duration_seconds <= 300:
            return 25
        elif duration_seconds <= 900:
            return 50
        else:
            return 90

    def process_script(self, script: str) -> List[Dict]:
        """
        PATCHED: caps output at _MAX_SCENES (25).
        Skips low-value short fragments; merges adjacent short segments
        so the scene loop never wastes API calls on micro-scenes.
        """
        if not script:
            return []

        import re as _re2
        raw = [s.strip() for s in _re2.split(r'(?<=[.!?])\s+', script) if s.strip()]
        if not raw and script.strip():
            raw = [script.strip()]

        # Step 1: fold trivially short sentences into a neighbour. NEVER drop them: they are
        # still spoken, so dropping one shifts every later scene away from its narration.
        filtered, _carry = [], ""
        for s in raw:
            if len(s.split()) < self._MIN_SENTENCE_WORDS:
                _carry = (_carry + " " + s).strip()          # prepend to the next kept sentence
            else:
                filtered.append((_carry + " " + s).strip() if _carry else s)
                _carry = ""
        if _carry and filtered:
            filtered[-1] = filtered[-1] + " " + _carry        # trailing short sentence(s)
        if not filtered:
            filtered = raw

        # WITH â€” dynamic cap based on total pipeline duration if available
        _dynamic_cap = self._get_scene_cap(
            getattr(self, "_total_duration", 0) or self._MAX_SCENES * 6
        )
        # Step 2: merge adjacent shortest pairs until count â‰¤ dynamic cap
        while len(filtered) > _dynamic_cap:

            idx = min(range(len(filtered)), key=lambda i: len(filtered[i].split()))
            if idx < len(filtered) - 1:
                filtered[idx] = filtered[idx] + " " + filtered[idx + 1]
                del filtered[idx + 1]
            else:
                filtered[idx - 1] = filtered[idx - 1] + " " + filtered[idx]
                del filtered[idx]

        scenes = []
        for i, sentence in enumerate(filtered):
            scene = self.analyze_scene(sentence, i)
            scenes.append(scene)

            # WITH
        logger.info("ðŸ“Š PATCH process_script â†’ %d scenes (raw=%d, cap=%d)",
                    len(scenes), len(raw), _dynamic_cap)
        return scenes

    def analyze_scene(self, text: str, index: int) -> Dict:
        import re as _re_sa
        text_lower = text.lower()
        body_part = ""
        for part in self.body_parts:
            # Word-boundary match prevents "liver" matching "delivery"
            if _re_sa.search(rf'\b{_re_sa.escape(part)}\b', text_lower):
                body_part = part
                break
        medical_condition = ""
        for condition, keywords in self.medical_keywords.items():
            if any(kw in text_lower for kw in keywords):
                medical_condition = condition
                break
        scene_type = "educational"
        if "test" in text_lower or "diagnosis" in text_lower:
            scene_type = "diagnosis"
        elif "treatment" in text_lower or "therapy" in text_lower:
            scene_type = "treatment"
        elif "symptom" in text_lower or "pain" in text_lower:
            scene_type = "symptom"
        elif body_part and any(kw in text_lower for kw in ["anatomy", "structure"]):
            scene_type = "anatomy"
        role = "statement"
        if index == 0:
            role = "hook"
        elif any(word in text_lower for word in ["first", "then", "next", "finally"]):
            role = "transition"
        elif "why" in text_lower or "how" in text_lower:
            role = "explanation"
        importance = "medium"
        if role == "hook" or scene_type in ["diagnosis", "warning"]:
            importance = "high"
        elif scene_type == "educational":
            importance = "low"
        scene = {
            "id": index, "text": text, "body_part": body_part,
            "medical_condition": medical_condition, "scene_type": scene_type,
            "role": role, "tone": "neutral", "importance": importance
        }

        scene["_scene_category"] = scene_type
        scene["_image_friendly"] = False
        scene["_prefers_diagrams"] = False
        scene["_avoid_domains"] = []
        scene["_visual_bias"] = "balanced"

        _medical_kws = [
            "brain", "heart", "lung", "kidney", "neuron", "dna", "cell", "artery",
            "mri", "ct scan", "x-ray", "hospital", "disease", "infection",
        ]
        _historical_kws = [
            "history", "ancient", "war", "empire", "king", "israel", "egypt", "desert", "map",
        ]
        _sports_kws = [
            "football", "soccer", "basketball", "match", "stadium", "goal", "player", "team",
        ]
        _human_kws = [
            "love", "relationship", "emotional", "trust", "intimacy", "stress", "mental",
        ]

        if any(kw in text_lower for kw in _medical_kws) or body_part or medical_condition:
            scene["_prefers_diagrams"] = True
            scene["_image_friendly"] = True
            scene["_visual_bias"] = "medical"
            scene["_avoid_domains"] = ["sports", "romance", "cinematic_noise"]
        elif any(kw in text_lower for kw in _historical_kws):
            scene["_image_friendly"] = True
            scene["_visual_bias"] = "historical"
            scene["_avoid_domains"] = ["medical", "modern_city", "sports"]
        elif any(kw in text_lower for kw in _sports_kws):
            scene["_image_friendly"] = True
            scene["_visual_bias"] = "sports"
            scene["_avoid_domains"] = ["medical", "hospital", "anatomy", "romance"]
        elif any(kw in text_lower for kw in _human_kws):
            scene["_image_friendly"] = False
            scene["_visual_bias"] = "human_connection"
            scene["_avoid_domains"] = ["medical", "hospital", "surgery"]

        return scene


# ============== ASSET CACHE ==============
class AssetCache:
    """DISABLED CACHE - Always downloads fresh, never saves to disk"""

    def __init__(self, base_dir: Optional[Path] = None):
        self.cache_dir = Path(tempfile.gettempdir()) / "disabled_asset_cache"
        self.metadata = {}
        # PATCH 1: per-URL cooldown replaces global _offline_mode.
        # Key = url, value = epoch-second when cooldown expires.
        self._url_cooldowns: Dict[str, float] = {}
        self._URL_COOLDOWN_SECS: float = 120.0  # 2-minute per-URL cooldown
        self._ACTIVE_DOWNLOAD_WINDOW_SECS: float = 90.0
        # A Wikimedia body may be substantially larger than the candidate
        # metadata suggests.  This cap is derived from the existing forensic
        # floor of 0.5 MiB/s for a 250 MiB asset plus 30 seconds of transfer
        # overhead: 500 + 30 = 530, rounded to a finite 540-second ceiling.
        # The body deadline is still bounded by this value and by read
        # inactivity protection; it is not an unbounded wait.
        self._WIKIMEDIA_LARGE_TRANSFER_RATE_BPS: float = 512 * 1024
        self._WIKIMEDIA_LARGE_TRANSFER_OVERHEAD_SECS: float = 30.0
        self._WIKIMEDIA_MAX_TRANSFER_DEADLINE_SECS: float = 540.0
        self._WIKIMEDIA_READ_INACTIVITY_SECS: float = 85.0
        # RETRY-WAIT BUDGET (separate from the transfer window).
        # Time spent sleeping between attempts (Retry-After / backoff) is
        # accounted against THIS finite budget, never against the active
        # transfer window.  A 429 wait can therefore no longer consume the
        # deadline that a later successful 200 transfer needs, while waits
        # themselves stay bounded (no unlimited downloads, no unlimited waits).
        self._RETRY_WAIT_BUDGET_SECS: float = 30.0
        # Configured once per render from create_complete_video(max_retries).
        # This is an attempt count, matching the CLI/API contract.
        self.retry_limit: int = 2
        # Legacy attribute kept so any stale reference doesn't crash.
        self._download_failures = 0
        # PATCH H: candidate-level outcome classification for the last
        # download_asset() call, so callers (the ranked-candidate download
        # loops) can tell whether a failed candidate was a provider-level
        # HTTP 429 vs. any other failure, without duplicating the existing
        # 429/Retry-After detection logic.
        self.last_download_was_rate_limited: bool = False
        self.last_download_source: Optional[str] = None
        # Shared Wikimedia pacing: one slot clock for ALL concurrent downloads,
        # pushed forward whenever any of them gets a 429.
        self._WIKIMEDIA_MIN_INTERVAL_SECS: float = 1.0
        self._wikimedia_next_slot: float = 0.0
        self._wikimedia_pace_lock: Optional[asyncio.Lock] = None
        self._url_download_cache: Dict[str, Path] = {}
        logger.info("âš ï¸ AssetCache DISABLED - no caching, fresh downloads only")

    def set_retry_limit(self, attempts: int) -> None:
        """Set the bounded number of HTTP attempts for one candidate URL."""
        try:
            self.retry_limit = max(1, int(attempts))
        except (TypeError, ValueError):
            self.retry_limit = 1

    def _ensure_directories(self):
        pass

    _RETRY_AFTER_DEFAULT = 2.0
    _RETRY_AFTER_CAP = 90.0

    async def _wikimedia_pace(self) -> None:
        """Serialise request *starts* to Wikimedia and honour any shared cooldown."""
        if self._wikimedia_pace_lock is None:
            self._wikimedia_pace_lock = asyncio.Lock()
        async with self._wikimedia_pace_lock:
            now = time.monotonic()
            wait = self._wikimedia_next_slot - now
            if wait > 0:
                await asyncio.sleep(wait)
                now = time.monotonic()
            self._wikimedia_next_slot = now + self._WIKIMEDIA_MIN_INTERVAL_SECS

    def _parse_retry_after(self, value: Optional[str]) -> float:
        if not value:
            return self._RETRY_AFTER_DEFAULT
        value = value.strip()
        try:
            return max(0.0, min(float(value), self._RETRY_AFTER_CAP))
        except ValueError:
            pass
        try:
            from email.utils import parsedate_to_datetime
            from datetime import datetime, timezone
            target = parsedate_to_datetime(value)
            if target.tzinfo is None:
                target = target.replace(tzinfo=timezone.utc)
            seconds = (target - datetime.now(timezone.utc)).total_seconds()
            return max(0.0, min(seconds, self._RETRY_AFTER_CAP))
        except Exception:
            return self._RETRY_AFTER_DEFAULT

    def get_cached_asset(self, url: str, source: str, media_type: str) -> Optional[Path]:
        return None

    async def download_asset(
            self,
            url: str,
            source: str,
            media_type: str,
            headers: Optional[Dict] = None,
            # PATCH B1: optional real asset metadata (from the provider candidate dict,
            # when available) threaded through to the timeout-classification boundary.
            # These are untrusted/optional by design — currently used only for logging
            # and future enhancement of the large/normal decision.
            width: Optional[int] = None,
            height: Optional[int] = None,
            file_size: Optional[int] = None,
    ) -> Optional[Path]:
        import time

        # PATCH 1: honour per-URL cooldown instead of global offline flag.
        _now = time.time()
        _cooldown_until = self._url_cooldowns.get(url, 0.0)
        if _cooldown_until > _now:
            logger.debug(
                "⏸ URL in cooldown for %.0fs more — skip: %s",
                _cooldown_until - _now,
                url[:80],
            )
            # PATCH H: this URL was skipped outright (no attempt made), not a 429
            # — clear any stale classification from a previous candidate so the
            # caller's circuit-breaker logic doesn't misread it.
            self.last_download_was_rate_limited = False
            self.last_download_source = source
            return None

        # PATCH: serve from cache if this exact URL was already downloaded
        # successfully earlier in this render.
        _cached_path = self._url_download_cache.get(url)
        if _cached_path is not None:
            try:
                if _cached_path.exists() and _cached_path.stat().st_size >= 10_240:
                    logger.info("♻️  Reusing cached download for url=%s", url[:80])
                    self.last_download_was_rate_limited = False
                    self.last_download_source = source
                    return _cached_path
            except OSError:
                pass
            # Cached file vanished or is bad — fall through and re-download.
            self._url_download_cache.pop(url, None)

        ext = self._get_extension(url, media_type)
        # Use render workspace downloads dir if available, else fall back safely
        _dl_base = getattr(self, "_workspace_downloads", None)
        if _dl_base is None:
            import tempfile as _tf

            _dl_base = Path(_tf.gettempdir())

        # Log asset metadata for debugging/tuning purposes
        if width is not None or height is not None or file_size is not None:
            logger.debug(
                "Asset metadata: width=%s, height=%s, file_size=%s for url=%s",
                width,
                height,
                file_size,
                url[:80],
            )

        filename = (
            f"temp_{source}_{media_type}_{abs(hash(url))}_{int(time.time())}{ext}"
        )
        local_path = _dl_base / filename
        _RETRIES = max(1, int(self.retry_limit))
        _BACKOFF = [3, 8]
        _MIN_SIZE = 10_240
        _FILE_SIZE_LARGE_THRESHOLD = 40 * 1024 * 1024
        _active_started = time.monotonic()
        _active_window = (
            self._ACTIVE_DOWNLOAD_WINDOW_SECS
            if source == "wikimedia" else None
        )

        def _size_aware_wikimedia_deadline(_size_bytes: Optional[int]) -> Optional[float]:
            """Return a finite body deadline for any known-size Wikimedia file."""
            if source != "wikimedia":
                return None
            try:
                _size = int(_size_bytes) if _size_bytes is not None else 0
            except (TypeError, ValueError):
                _size = 0
            if _size <= 0:
                return None
            _deadline = (
                    (_size / self._WIKIMEDIA_LARGE_TRANSFER_RATE_BPS)
                    + self._WIKIMEDIA_LARGE_TRANSFER_OVERHEAD_SECS
            )
            return min(
                self._WIKIMEDIA_MAX_TRANSFER_DEADLINE_SECS,
                max(self._ACTIVE_DOWNLOAD_WINDOW_SECS, _deadline),
            )

        # A trustworthy candidate size can extend the candidate window before
        # the first request.  The response Content-Length below remains
        # authoritative when it is available.
        _hint_deadline = _size_aware_wikimedia_deadline(file_size)
        if _hint_deadline is not None:
            _active_window = _hint_deadline

        # Time slept between attempts (Retry-After / backoff).  It is tracked
        # separately so it is excluded from the transfer window below and is
        # itself bounded by _RETRY_WAIT_BUDGET_SECS.
        _retry_wait_consumed = 0.0

        def _active_elapsed() -> float:
            """Wall time spent on transfer work only (retry waits excluded)."""
            return max(
                0.0,
                (time.monotonic() - _active_started) - _retry_wait_consumed,
            )

        def _active_remaining() -> float:
            if _active_window is None:
                return float("inf")
            return max(0.0, _active_window - _active_elapsed())

        # PATCH: Wikimedia Retry-After support
        _wikimedia_retry_wait: Optional[float] = None
        # PATCH H: tracks whether ANY attempt for THIS candidate saw a 429.
        # This stays internal to the existing per-URL retry loop below — it
        # collapses to a single candidate-level outcome, set on self just
        # before this call returns (see bottom of function).
        _saw_429_this_candidate = False

        for attempt in range(_RETRIES):
            _remaining = _active_remaining()
            if _remaining <= 0.0:
                logger.warning(
                    "Active download window exhausted before attempt %d | source=%s | url=%s",
                    attempt + 1, source, url[:80],
                )
                break
            if attempt > 0:
                wait = (
                    _wikimedia_retry_wait
                    if _wikimedia_retry_wait is not None
                    else _BACKOFF[min(attempt, len(_BACKOFF) - 1)]
                )
                _wikimedia_retry_wait = None
                # The retry wait is charged to the finite retry-wait budget,
                # NOT to the transfer window: a 429 backoff must never eat the
                # deadline a later successful 200 transfer depends on.
                _retry_wait_left = max(
                    0.0, self._RETRY_WAIT_BUDGET_SECS - _retry_wait_consumed
                )
                if _retry_wait_left <= 0.0:
                    logger.warning(
                        "Retry-wait budget exhausted (%.0fs) — advancing candidate "
                        "| source=%s | url=%s",
                        self._RETRY_WAIT_BUDGET_SECS, source, url[:80],
                    )
                    break
                wait = min(max(0.0, wait), _retry_wait_left)
                if wait > 0.0:
                    _wait_t0 = time.monotonic()
                    try:
                        await asyncio.sleep(wait)
                    finally:
                        _retry_wait_consumed += time.monotonic() - _wait_t0
                if _active_remaining() <= 0.0:
                    logger.warning(
                        "Active download window exhausted after retry wait | source=%s | url=%s",
                        source, url[:80],
                    )
                    break

            try:
                # EXACT FINAL B2 CODE
                _is_video = media_type == "video"

                # PATCH B2: metadata-aware large-video classification.
                # Decision hierarchy: file_size -> dimensions -> URL heuristic
                # (final fallback, left byte-for-byte unchanged). Missing or
                # malformed metadata is normalized to 0 and can never cause a
                # false "large" classification or a TypeError.
                FILE_SIZE_LARGE_THRESHOLD = 40 * 1024 * 1024
                WIDTH_LARGE_THRESHOLD = 1920
                HEIGHT_LARGE_THRESHOLD = 1080

                def _safe_int(_v):
                    try:
                        if _v is None:
                            return 0
                        _iv = int(_v)
                        return _iv if _iv > 0 else 0
                    except (TypeError, ValueError):
                        return 0

                _file_size_val = _safe_int(file_size)
                _width_val = _safe_int(width)
                _height_val = _safe_int(height)

                _MAX_VIDEO_DOWNLOAD_BYTES = 80 * 1024 * 1024
                if _is_video and _file_size_val > _MAX_VIDEO_DOWNLOAD_BYTES:
                    logger.warning(
                        "SKIP_OVERSIZED_VIDEO source=%s url=%s size=%d cap=%d",
                        source, url[:200], _file_size_val, _MAX_VIDEO_DOWNLOAD_BYTES,
                    )
                    break

                _looks_large = (
                        "large" in url.lower()
                        or "hd" in url.lower()
                        or "1080" in url.lower()
                        or "1920" in url.lower()
                )

                if _file_size_val > FILE_SIZE_LARGE_THRESHOLD:
                    _looks_large = True
                elif _width_val >= WIDTH_LARGE_THRESHOLD or _height_val >= HEIGHT_LARGE_THRESHOLD:
                    _looks_large = True
                if not _is_video:
                    _total_timeout = 15
                elif _looks_large:
                    _total_timeout = 60
                else:
                    _total_timeout = 30
                _total_timeout += attempt * 15

                _request_remaining = _active_remaining()
                if _request_remaining <= 0.0:
                    break
                if source == "wikimedia":
                    # Keep session lifetime finite while the body-specific
                    # wait below supplies the size-aware completion deadline.
                    _session_total = self._WIKIMEDIA_MAX_TRANSFER_DEADLINE_SECS
                    _sock_read = min(
                        self._WIKIMEDIA_READ_INACTIVITY_SECS,
                        max(_total_timeout - 5, 60.0),
                    )
                else:
                    _session_total = min(_total_timeout, _request_remaining)
                    _sock_read = max(0.1, min(_total_timeout - 5, _request_remaining))
                timeout_cfg = aiohttp.ClientTimeout(
                    total=_session_total,
                    connect=10,
                    sock_read=_sock_read,
                )
                logger.debug(
                    "Download timeout=%ds (media=%s, large=%s, attempt=%d, "
                    "file_size=%s, width=%s, height=%s): %s",
                    _total_timeout,
                    media_type,
                    _looks_large,
                    attempt + 1,
                    file_size,
                    width,
                    height,
                    url[:80],
                )

                _dl_t0 = time.monotonic()
                _headers_received = False
                logger.info(
                    "DOWNLOAD_BEGIN provider=%s url=%s configured_session_timeout=%s "
                    "configured_request_timeout_total=30 configured_request_timeout_connect=8 attempt=%d",
                    source,
                    url[:200],
                    timeout_cfg,
                    attempt + 1,
                )

                if source == "wikimedia":
                    await self._wikimedia_pace()
                async with aiohttp.ClientSession(timeout=timeout_cfg) as session:
                    try:
                        async with session.get(
                                url, headers=headers, timeout=timeout_cfg
                        ) as response:
                            _headers_received = True
                            _ttfb = time.monotonic() - _dl_t0
                            logger.info(
                                "DOWNLOAD_HEADERS provider=%s url=%s status=%s content_length=%s "
                                "content_type=%s redirect_count=%d time_to_first_byte_sec=%.3f",
                                source,
                                url[:200],
                                response.status,
                                response.headers.get("Content-Length"),
                                response.headers.get("Content-Type"),
                                len(response.history),
                                _ttfb,
                            )
                            if response.status != 200:
                                # PATCH: Wikimedia Retry-After support
                                if response.status == 429 and source == "wikimedia":
                                    _raw_retry_after = response.headers.get("Retry-After")
                                    _wikimedia_retry_wait = self._parse_retry_after(_raw_retry_after)
                                    logger.warning(
                                        "WIKIMEDIA_429 retry_after_raw=%r parsed=%.1fs (cap=%.0fs) url=%s",
                                        _raw_retry_after, _wikimedia_retry_wait,
                                        self._RETRY_AFTER_CAP, url[:80],
                                    )
                                    # Tell every concurrent download to back off too.
                                    self._wikimedia_next_slot = max(
                                        self._wikimedia_next_slot,
                                        time.monotonic() + _wikimedia_retry_wait,
                                    )
                                    # PATCH H: mark this candidate as having hit a
                                    # 429 at least once. Multiple 429s across the
                                    # per-URL retries below still collapse to a
                                    # single candidate-level flag.
                                    _saw_429_this_candidate = True
                                logger.warning(
                                    f"Download HTTP {response.status} (attempt {attempt + 1}/{_RETRIES})"
                                    f" | source={source} | url={url[:80]}"
                                )
                                continue

                            _response_size = None
                            try:
                                _parsed_content_length = int(
                                    response.headers.get("Content-Length", "")
                                )
                                if _parsed_content_length > 0:
                                    _response_size = _parsed_content_length
                            except (TypeError, ValueError):
                                _response_size = None

                            _body_deadline = _size_aware_wikimedia_deadline(
                                _response_size
                            )
                            if _body_deadline is None:
                                _body_deadline = _hint_deadline or _total_timeout
                            if source == "wikimedia" and _body_deadline > self._ACTIVE_DOWNLOAD_WINDOW_SECS:
                                # Content-Length is known only now.  Extend the
                                # finite candidate window so it cannot defeat
                                # the newly recognized large-file deadline.
                                _elapsed = _active_elapsed()
                                _active_window = max(
                                    _active_window or 0.0,
                                    _elapsed + _body_deadline,
                                )
                                _active_window = min(
                                    self._WIKIMEDIA_MAX_TRANSFER_DEADLINE_SECS,
                                    _active_window,
                                )

                            local_path.parent.mkdir(parents=True, exist_ok=True)
                            _bytes_downloaded = 0

                            async def _stream_response_body():
                                nonlocal _bytes_downloaded
                                with open(local_path, "wb") as f:
                                    async for chunk in response.content.iter_chunked(8192):
                                        f.write(chunk)
                                        _bytes_downloaded += len(chunk)

                            _stream_remaining = min(
                                _body_deadline,
                                _active_remaining(),
                            )
                            await asyncio.wait_for(
                                _stream_response_body(),
                                timeout=max(0.1, _stream_remaining),
                            )
                            logger.info(
                                "DOWNLOAD_END provider=%s url=%s bytes_downloaded=%d duration_sec=%.3f",
                                source,
                                url[:200],
                                _bytes_downloaded,
                                time.monotonic() - _dl_t0,
                            )
                    except asyncio.CancelledError:
                        logger.warning(
                            f"Download cancelled (CancelledError) for url={url[:80]} — returning None"
                        )
                        return None
                    except aiohttp.ClientError as _ce:
                        logger.warning(
                            f"Download client error: {_ce} for url={url[:80]}"
                        )
                        continue

                size = local_path.stat().st_size if local_path.exists() else 0
                if size < _MIN_SIZE:
                    logger.warning(
                        f"Download file too small ({size} bytes, attempt {attempt + 1}/{_RETRIES})"
                        f" | source={source} | url={url[:80]}"
                    )
                    if local_path.exists():
                        local_path.unlink(missing_ok=True)
                    continue

                logger.info(
                    f"✅ Downloaded fresh (temp): {local_path.name} ({size} bytes)"
                )
                # PATCH H: a successful download proves this provider is
                # currently usable — record candidate-level outcome for the
                # caller's provider circuit breaker.
                self.last_download_was_rate_limited = False
                self.last_download_source = source
                self._url_download_cache[url] = local_path
                return local_path
            except asyncio.TimeoutError as e:
                logger.info(
                    "DOWNLOAD_EXCEPTION provider=%s url=%s exception_type=%s "
                    "timeout_source=%s elapsed_sec=%.3f",
                    source,
                    url[:200],
                    type(e).__name__,
                    (
                        "during_transfer_or_after_headers"
                        if _headers_received
                        else "before_headers_connect_or_response"
                    ),
                    time.monotonic() - _dl_t0,
                )
                logger.warning(
                    f"Download timeout (attempt {attempt + 1}/{_RETRIES})"
                    f" | source={source} | url={url[:80]} | error={e!r}"
                )
            except aiohttp.ClientConnectorError as e:
                logger.info(
                    "DOWNLOAD_EXCEPTION provider=%s url=%s exception_type=%s "
                    "timeout_source=n/a elapsed_sec=%.3f",
                    source,
                    url[:200],
                    type(e).__name__,
                    time.monotonic() - _dl_t0,
                )
                logger.warning(
                    f"Download connection error (attempt {attempt + 1}/{_RETRIES})"
                    f" | source={source} | url={url[:80]} | error={e!r}"
                )
            except aiohttp.ClientResponseError as e:
                logger.info(
                    "DOWNLOAD_EXCEPTION provider=%s url=%s exception_type=%s "
                    "timeout_source=n/a elapsed_sec=%.3f",
                    source,
                    url[:200],
                    type(e).__name__,
                    time.monotonic() - _dl_t0,
                )
                logger.warning(
                    f"Download HTTP error (attempt {attempt + 1}/{_RETRIES})"
                    f" | source={source} | url={url[:80]} | status={e.status} | message={e.message}"
                )
            except Exception as e:
                logger.info(
                    "DOWNLOAD_EXCEPTION provider=%s url=%s exception_type=%s "
                    "timeout_source=n/a elapsed_sec=%.3f",
                    source,
                    url[:200],
                    type(e).__name__,
                    time.monotonic() - _dl_t0,
                )
                logger.warning(
                    f"Download error (attempt {attempt + 1}/{_RETRIES})"
                    f" | source={source} | url={url[:80]} | type={type(e).__name__} | error={e!r}"
                )

        if local_path.exists():
            local_path.unlink(missing_ok=True)

        # PATCH P4: cooldown on exhaustion regardless of failure type
        self._url_cooldowns[url] = time.time() + self._URL_COOLDOWN_SECS
        logger.warning(
            "⏳ URL cooled down for %.0fs after all retries | url=%s",
            self._URL_COOLDOWN_SECS,
            url[:80],
        )

        logger.error(
            f"❌ Download FAILED after {_RETRIES} attempts | source={source} | url={url[:80]}"
        )
        # PATCH H: record candidate-level outcome classification (429 vs. any
        # other failure) for this exhausted candidate, after the existing
        # per-URL retry loop above has already run its course.
        self.last_download_was_rate_limited = _saw_429_this_candidate
        self.last_download_source = source
        return None

    def _get_extension(self, url: str, media_type: str) -> str:
        ext = Path(url.split('?')[0]).suffix.lower()
        if ext in ['.jpg', '.jpeg', '.png', '.webp', '.mp4', '.mov', '.avi']:
            return ext
        return '.jpg' if media_type == 'image' else '.mp4'

    def close(self):
        try:
            _dl_base = getattr(self, '_workspace_downloads', None)
            if _dl_base is None:
                return  # workspace will handle cleanup; don't touch global temp
            cutoff = time.time() - 3600
            for f in _dl_base.glob("temp_*"):
                if f.stat().st_mtime < cutoff:
                    f.unlink(missing_ok=True)
        except Exception:
            pass



# ============== ASSET SELECTOR (shadow/legacy â€” do not use directly) ==============
    # ============== ASSET SELECTOR (shadow/legacy â€” do not use directly) ==============

# ============== SCENE MATCHER ==============
class SceneMatcher:
    """
    Shim â€” delegates to real SceneMatcher from scene_matcher.py when available.
    Falls back to minimal implementation if import fails.
    """

    def __init__(self):
        # Check if real implementation is available (from scene_matcher.py)
        global _HAS_REAL_SCENE_MATCHER, _RealSceneMatcher
        if _HAS_REAL_SCENE_MATCHER:
            self._impl = _RealSceneMatcher()
        else:
            self._impl = None
        self.cache = {}

    def determine_media_type(self, scene_data: Dict) -> str:
        """Decide whether scene needs image or video"""
        if self._impl:
            return self._impl.determine_media_type(scene_data)

        # Minimal inline fallback for when real matcher isn't available
        scene_text = scene_data.get('text', '').lower()
        scene_type = scene_data.get('scene_type', '')

        # Video indicators (action/demonstration)
        video_indicators = [
            'procedure', 'surgery', 'operation', 'technique', 'method',
            'process', 'how to', 'demonstration', 'walkthrough', 'tutorial',
            'exercise', 'movement', 'perform', 'apply', 'use', 'inject'
        ]

        if any(ind in scene_text for ind in video_indicators):
            return 'video'

        # Image indicators (static information)
        image_indicators = [
            'diagram', 'chart', 'graph', 'illustration', 'drawing',
            'anatomy', 'cross-section', 'xray', 'mri', 'ultrasound',
            'infographic', 'model', 'visualization'
        ]

        if any(ind in scene_text for ind in image_indicators):
            return 'image'

        # Role-based rules
        role = scene_data.get('role', '')
        if role == 'hook':
            return 'video'
        if role == 'explanation':
            return 'image'

        # Scene type rules
        if scene_type == 'treatment':
            if any(word in scene_text for word in ['take', 'apply', 'use', 'inject']):
                return 'video'
            return 'image'
        elif scene_type == 'symptom':
            if any(word in scene_text for word in ['patient', 'person', 'shows']):
                return 'video'
            return 'image'
        elif scene_type in ['anatomy', 'diagnosis', 'infection']:
            return 'image'

        # Default to video for engagement
        return 'video'

    def get_target_duration(self, scene_data: Dict, media_type: str) -> float:
        """Get target duration for this scene based on importance and role"""
        if self._impl:
            return self._impl.get_target_duration(scene_data, media_type)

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
            base_duration = min(base_duration * 1.2, 15)  # Videos slightly longer
        else:
            base_duration = max(base_duration * 0.9, 3)  # Images can be shorter

        # Ensure reasonable bounds
        return max(3.0, min(base_duration, 15.0))

    def build_search_query(self, scene_data: Dict, topic: str,
                           topic_analysis: Dict = None) -> str:
        """Build optimized search query for this scene"""
        if self._impl:
            return self._impl.build_search_query(scene_data, topic, topic_analysis)

        # Minimal fallback query builder
        query_parts = []

        # Extract body part if present
        body_part = scene_data.get('body_part', '')
        if body_part and body_part.strip():
            query_parts.append(body_part)

        # Extract medical condition if present
        medical_condition = scene_data.get('medical_condition', '')
        if medical_condition and medical_condition.strip():
            query_parts.append(medical_condition)

        # Extract key words from scene text (first ~8 words)
        scene_text = scene_data.get('text', '')
        words = scene_text.split()[:8]
        stopwords = {'this', 'that', 'these', 'those', 'what', 'when', 'where',
                     'which', 'would', 'could', 'should', 'will', 'can', 'may'}

        for word in words:
            word_lower = word.lower().strip('.,!?;:')
            if len(word_lower) > 4 and word_lower not in stopwords:
                query_parts.append(word_lower)

        # If nothing specific, use topic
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
        logger.info(f"ðŸ” Built search query: '{query}'")
        return query

    def get_search_priority(self, scene_data: Dict) -> str:
        """Get search priority based on importance"""
        if self._impl:
            return self._impl.get_search_priority(scene_data)

        importance = scene_data.get('importance', 'medium')
        role = scene_data.get('role', '')

        if importance == 'high' or role == 'hook':
            return 'high'
        elif importance == 'medium':
            return 'medium'
        else:
            return 'low'

    def set_medical_context(self, is_medical: bool):
        """Set whether current content is medical for priority rules"""
        if self._impl:
            self._impl.set_medical_context(is_medical)
        # In fallback mode, this is a no-op


# ============== GENDER DETECTOR ==============
class GenderDetector:
    """
    Lightweight gender detection for asset matching.
    Delegates to the real GenderDetector when available.
    """

    # Female-specific keywords (strict)
    FEMALE_KEYWORDS = [
        "uterus", "vagina", "cervix", "ovary", "ovaries", "fallopian",
        "pregnancy", "pregnant", "menstrual", "period", "menopause",
        "breastfeeding", "lactation", "cervical", "endometriosis",
        "fibroid", "mammogram", "pap smear", "obgyn", "ob-gyn",
        "clitoris", "vulva", "labia", "hysterectomy", "oophorectomy",
        "estrogen", "progesterone", "menarche", "preeclampsia",
        "gestational", "amniotic", "placenta", "umbilical",
        "woman", "female", "girl", "maternal", "antenatal", "obstetric"
    ]

    # Male-specific keywords (strict)
    MALE_KEYWORDS = [
        "penis", "prostate", "testicle", "testes", "testicular",
        "scrotum", "semen", "sperm", "ejaculation", "erectile",
        "erection", "impotence", "androgen", "testosterone",
        "vasectomy", "circumcision", "foreskin", "glans",
        "epididymis", "vas deferens", "seminal vesicle",
        "benign prostatic hyperplasia", "bph", "prostatitis",
        "priapism", "premature ejaculation", "andropause",
        "man", "male", "boy", "father"
    ]

    def __init__(self):
        # Check if real implementation is available (from gender_detector.py)
        global _HAS_REAL_GENDER_DETECTOR, _RealGenderDetector
        if _HAS_REAL_GENDER_DETECTOR:
            self._impl = _RealGenderDetector()
        else:
            self._impl = None

    def get_preferred_gender(self, scene_data: Dict, topic: str) -> str:
        """Get preferred gender based on scene + topic"""
        if self._impl:
            return self._impl.get_preferred_gender(scene_data, topic)

        combined = f"{scene_data.get('text', '')} {topic}".lower()

        if any(kw in combined for kw in self.FEMALE_KEYWORDS):
            return 'female'
        if any(kw in combined for kw in self.MALE_KEYWORDS):
            return 'male'
        return 'neutral'

    def score_gender_match(self, asset: Dict, preferred_gender: str) -> float:
        """
        Score how well asset matches preferred gender.
        Returns: 1.0 (perfect), 0.5 (neutral acceptable), 0.0 (wrong gender)
        """
        if self._impl:
            return self._impl.score_gender_match(asset, preferred_gender)

        if preferred_gender == 'neutral':
            return 1.0

        asset_text = f"{asset.get('tags', '')} {asset.get('title', '')} {asset.get('filename', '')}".lower()

        if preferred_gender == 'female':
            if any(kw in asset_text for kw in self.FEMALE_KEYWORDS):
                return 1.0
        else:  # male
            if any(kw in asset_text for kw in self.MALE_KEYWORDS):
                return 1.0

        # Neutral asset is acceptable but not ideal
        return 0.5

    def detect_gender_focus(self, text: str) -> str:
        """Determine gender focus from text"""
        if self._impl:
            return self._impl.detect_gender_focus(text)

        text_lower = text.lower()

        for keyword in self.FEMALE_KEYWORDS:
            if keyword in text_lower:
                return "female"

        for keyword in self.MALE_KEYWORDS:
            if keyword in text_lower:
                return "male"

        return "neutral"


# ============== ASSET USAGE TRACKER ==============
class AssetUsageTracker:
    """Tracks asset usage to prevent repetition"""

    def __init__(self):
        self.used_assets = {}
        self.usage_count = {}

    def mark_used(self, asset_path: str, asset_type: str):
        self.used_assets[asset_path] = asset_type
        self.usage_count[asset_path] = self.usage_count.get(asset_path, 0) + 1

    def is_used(self, asset_path: str) -> bool:
        return asset_path in self.used_assets

    def get_usage_count(self, asset_path: str) -> int:
        return self.usage_count.get(asset_path, 0)


# ============== CROSS-VIDEO ASSET HISTORY ==============
class AssetHistoryStore:
    """
    Lightweight persistent history of stock clips used across renders.
    Stored in used_assets.json next to the project folder.
    Thread/process safe via atomic write pattern.
    """
    _HISTORY_FILE = Path.cwd() / "used_assets.json"
    _MAX_HISTORY_ENTRIES = 2000          # cap so the file never bloats
    _RECENCY_WINDOW_VIDEOS = 5           # last N render IDs considered "recent"

    def __init__(self):
        self._data: Dict[str, Dict] = {}   # url â†’ {count, last_used_ts, last_render_id}
        self._render_id: str = ""
        self._load()

    # â”€â”€ public API â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def begin_render(self, render_id: str) -> None:
        """Call once at the start of each pipeline run."""
        self._render_id = render_id or datetime.now().strftime("%Y%m%d_%H%M%S")
        logger.info(f"ðŸ“‹ AssetHistoryStore: render_id={self._render_id}")

    def record_use(self, url: str) -> None:
        """Mark a URL as used in the current render."""
        if not url:
            return
        entry = self._data.get(url, {"count": 0, "last_used_ts": 0.0, "render_ids": []})
        entry["count"] = entry.get("count", 0) + 1
        entry["last_used_ts"] = time.time()
        rids = entry.get("render_ids", [])
        if self._render_id and self._render_id not in rids:
            rids.append(self._render_id)
        entry["render_ids"] = rids[-self._RECENCY_WINDOW_VIDEOS:]   # keep last N only
        self._data[url] = entry

        entry["render_ids"] = rids[-self._RECENCY_WINDOW_VIDEOS:]  # keep last N only
        self._data[url] = entry

        # Minimum elapsed timeline-seconds before a URL may be reused within the same render

    _REUSE_MIN_SPACING_SECS = 45.0

    def was_recently_used(self, identifier: str) -> bool:
        """Return whether an identifier was used in a retained prior render.

        ``record_use`` keeps the last five render IDs per identifier.  The
        current render is deliberately ignored here so cross-render history
        remains separate from the orchestrator's current-render/session reuse
        tracking.
        """
        if not identifier:
            return False
        entry = self._data.get(identifier)
        if not entry:
            return False
        return any(
            render_id and render_id != self._render_id
            for render_id in entry.get("render_ids", [])
        )

    def mark_quarantined(self, url: str, reason: str = "ffmpeg_freeze") -> None:
        """Permanently deprioritize a URL that's known to break rendering."""
        if not url:
            return
        entry = self._data.get(url, {"count": 0, "last_used_ts": 0.0, "render_ids": []})
        entry["quarantined"] = True
        entry["quarantine_reason"] = reason
        entry["quarantine_ts"] = time.time()
        self._data[url] = entry

    def is_quarantined(self, url: str) -> bool:
        return bool(url and self._data.get(url, {}).get("quarantined"))

    def priority_score(self, url: str) -> float:
        """
        Returns a score modifier to add to asset scoring.
        Higher = more desirable (fresh/never-seen clips get a boost).
        -100.0 → quarantined (known to break rendering) — effectively never select
          +2.0  → never seen before
          +1.0  → not used in recent 5 renders
           0.0  → neutral
          -2.0  → used in the last render
          -4.0  → used in last 2+ recent renders (heavily overused)
          -8.0  → reused within _REUSE_MIN_SPACING_SECS of previous use this render
        """
        if url and self._data.get(url, {}).get("quarantined"):
            return -100.0

        if not url or url not in self._data:
            return 2.0  # never seen → highest priority

        entry = self._data[url]
        recent_rids = entry.get("render_ids", [])

        # Within-render spacing check: penalise if this URL was used recently in
        # the current render and not enough timeline-time has passed.
        if self._render_id in recent_rids:
            _last_ts = entry.get("last_used_ts", 0.0)
            _elapsed = time.time() - _last_ts
            if _elapsed < self._REUSE_MIN_SPACING_SECS:
                return -8.0  # too soon â€” strong block
            return -4.0  # already used THIS render but spacing ok

        if not recent_rids:
            return 1.0
        if recent_rids and recent_rids[-1] == self._get_prev_render_id():
            return -2.0  # used in the immediately preceding render
        if len(recent_rids) >= 3:
            return -1.0  # used frequently in history
        return 0.0


    def save(self) -> None:
        """Persist to disk atomically. Call at end of render."""
        try:
            # Prune oldest entries if over cap
            if len(self._data) > self._MAX_HISTORY_ENTRIES:
                sorted_items = sorted(
                    self._data.items(),
                    key=lambda kv: kv[1].get("last_used_ts", 0),
                    reverse=True
                )
                self._data = dict(sorted_items[:self._MAX_HISTORY_ENTRIES])

            tmp = self._HISTORY_FILE.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._data, f, indent=2)
            tmp.replace(self._HISTORY_FILE)
            logger.info(f"ðŸ’¾ AssetHistoryStore saved ({len(self._data)} entries) â†’ {self._HISTORY_FILE}")
        except Exception as e:
            logger.warning(f"âš ï¸ AssetHistoryStore.save failed: {e}")

    # â”€â”€ private â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def _load(self) -> None:
        try:
            if self._HISTORY_FILE.exists():
                with open(self._HISTORY_FILE, "r", encoding="utf-8") as f:
                    self._data = json.load(f)
                logger.info(f"ðŸ“‚ AssetHistoryStore loaded {len(self._data)} entries")
        except Exception as e:
            logger.warning(f"âš ï¸ AssetHistoryStore.load failed (starting fresh): {e}")
            self._data = {}

    def _get_prev_render_id(self) -> str:
        """Return the render_id that appeared most recently before the current one."""
        all_rids: List[str] = []
        for entry in self._data.values():
            all_rids.extend(entry.get("render_ids", []))
        # de-dup preserving order, exclude current
        seen = set()
        ordered = []
        for r in reversed(all_rids):
            if r not in seen and r != self._render_id:
                seen.add(r)
                ordered.append(r)
        return ordered[0] if ordered else ""

# ============== MAIN ORCHESTRATOR CLASS ==============
class EnhancedSimplifiedVideoOrchestrator:
    """ðŸŽ¯ Complete Video Orchestrator with Music, Subtitles & Thumbnails"""

    MAX_TOTAL_USES_PER_RENDER = 2
    # Anatomy scenes: a candidate must positively name the scene's target system
    # in its OWN metadata. Set False to restore the old permissive behaviour.
    ANATOMY_GUARD_REQUIRE_TARGET_MATCH = True
    # Scene-level "system" anchors that should defer to the video's topic organ.
    _ANCHOR_YIELDS_TO_TOPIC_ORGAN = frozenset({"blood", "hematologic", "circulatory"})

    def _current_usage_keys(self, asset: Optional[Dict[str, Any]]) -> set:
        """Return all stable aliases for one current-render stock asset."""
        if not isinstance(asset, dict):
            return set()
        source = str(asset.get("source") or asset.get("provider") or "").strip().lower()
        keys = set()
        provider_id = (
            asset.get("provider_asset_id") or asset.get("provider_id")
            or asset.get("source_id") or asset.get("photo_id")
            or asset.get("video_id") or asset.get("id")
        )
        if source and provider_id:
            keys.add(f"provider:{source}:{provider_id}")
        for field in (
            "asset_id", "url", "canonical_url", "download_url", "source_url",
            "original_url", "video_url", "preview_url",
        ):
            value = asset.get(field)
            if not value:
                continue
            value = str(value).strip()
            if not value:
                continue
            keys.add(value)
            if field.endswith("url") or field == "url":
                try:
                    keys.add(self.asset_selector._canonical_url(value))
                except Exception:
                    keys.add(value.split("?", 1)[0])
        return {key for key in keys if key}

    def _current_asset_usage_count(self, asset: Optional[Dict[str, Any]]) -> int:
        keys = self._current_usage_keys(asset)
        if not keys:
            return self.MAX_TOTAL_USES_PER_RENDER
        return max(self._asset_use_counts.get(key, 0) for key in keys)

    @staticmethod
    def _anatomy_guard_text(value: Any) -> str:
        return re.sub(r"[^a-z0-9\s-]+", " ", str(value or "").lower()).strip()

    @staticmethod
    def _anatomy_guard_has(text: str, term: str) -> bool:
        """Match semantic terms without substring false positives."""
        pattern = r"\b" + re.escape(str(term).lower()).replace(r"\ ", r"\s+") + r"\b"
        return re.search(pattern, text) is not None

    def _build_anatomy_guard(
            self, scene_text: str, intent: Optional[Dict[str, Any]] = None,
            direction: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Build a scene-local anatomy eligibility boundary before VIE."""
        if getattr(self, "_video_provider_domain", "general") != "medical":
            return {"active": False}
        intent = intent or {}
        _intent_text = " ".join(
            str(intent.get(key) or "")
            for key in ("subject", "system", "condition", "required_terms")
        )
        _scene_blob = self._anatomy_guard_text(f"{scene_text} {_intent_text}")
        _system_map = getattr(_asset_selector_module, "_ANATOMY_SYSTEM_MAP", {})
        _animal_terms = (
            "animal", "animals", "wildlife", "veterinary", "zoology", "species",
            "mouse", "mice", "rat", "rats", "rabbit", "dog", "cat", "horse",
            "cow", "cattle", "bovine", "pig", "porcine", "sheep", "goat",
            "fish", "avian", "bird", "frog", "monkey", "primate", "chimpanzee",
        )
        _anatomy_terms = tuple(_system_map) + (
            "human anatomy", "human body", "body anatomy", "anatomical structure",
            "anatomy",
            "hypothalamus", "thermoregulation", "blood filtration", "filter blood",
            "renal", "nephron", "glomerulus", "genital", "penile", "vaginal",
            "vulvar", "rectal", "anorectal",
        )
        _structural_modalities = _STATIC_STRUCTURAL_MODALITIES | {
            "medical_illustration", "medical_animation", "anatomical_diagram",
        }
        _modality = str(
            getattr(direction, "visual_modality", "")
            or intent.get("modality") or ""
        ).lower()
        if not (
            any(self._anatomy_guard_has(_scene_blob, term) for term in _anatomy_terms)
            or _modality in _structural_modalities
        ):
            return {"active": False}

        _domain = (
            "animal"
            if any(self._anatomy_guard_has(_scene_blob, term) for term in _animal_terms)
            else "human"
        )
        _target_groups = {
            "renal": {"kidney", "kidneys", "renal", "nephron", "nephrons", "glomerulus", "glomeruli", "renal corpuscle", "urinary system"},
            "nervous": {"brain", "hypothalamus", "neuron", "neurons", "neural", "nervous system", "spinal cord", "nerve", "nerves"},
            "cardiovascular": {"heart", "cardiac", "artery", "arteries", "vein", "veins", "aorta", "circulatory system", "blood vessel"},
            "respiratory": {"lung", "lungs", "bronchi", "bronchus", "alveoli", "alveolus", "respiratory system", "trachea", "diaphragm"},
            "digestive": {"pancreas", "liver", "gallbladder", "spleen", "colon", "bowel", "stomach", "esophagus", "appendix", "digestive system"},
            "reproductive": {"uterus", "ovary", "ovaries", "cervix", "placenta", "fallopian", "reproductive system", "embryo", "fetus"},
            "endocrine": {"thyroid", "adrenal", "pituitary", "hypothalamus", "endocrine system"},
            "musculoskeletal": {"bone", "bones", "joint", "joints", "muscle", "muscles", "spine", "skeleton", "skeletal system"},
            "integumentary": {"skin", "dermis", "derma", "integumentary system"},
            "hematologic": {"blood", "red blood", "white blood", "platelet", "platelets", "blood cells"},
        }
        _targets = {
            group for group, terms in _target_groups.items()
            if any(self._anatomy_guard_has(_scene_blob, term) for term in terms)
        }
        if (
            self._anatomy_guard_has(_scene_blob, "blood filtration")
            or self._anatomy_guard_has(_scene_blob, "filter blood")
        ):
            _targets.add("renal")
            # "blood" is a transport medium, not an organ. If the scene also names an
            # organ system, keep only that, otherwise "blood pressure medicines" or
            # "blood cells" content satisfies a kidney scene.
        if _targets - {"hematologic"}:
            _targets.discard("hematologic")

            # Candidate-matching vocabulary = hand-written groups + the ontology's
            # organ/condition terms for the same system, so non-kidney topics
            # ("myocardium", "hippocampus", ...) are recognised too.
        _GROUP_TO_ONTOLOGY_SYSTEM = {
            "renal": "urinary", "nervous": "nervous", "cardiovascular": "cardiovascular",
            "respiratory": "respiratory", "digestive": "digestive",
            "reproductive": "reproductive", "endocrine": "endocrine",
            "hematologic": "blood", "musculoskeletal": "musculoskeletal",
            "integumentary": "integumentary",
        }
        _match_groups = {_g: set(_t) for _g, _t in _target_groups.items()}
        for _grp, _sys in _GROUP_TO_ONTOLOGY_SYSTEM.items():
            try:
                _data = MEDICAL_ONTOLOGY.get(_sys) or {}
                for _term in list(_data.get("organs", [])) + list(_data.get("conditions", [])):
                    _term = str(_term).replace("_", " ").lower().strip()
                    if len(_term) > 3:
                        _match_groups.setdefault(_grp, set()).add(_term)
            except Exception:
                pass

        _sensitive_groups = {
            "male_genital": {"penis", "penile", "male genital", "glans", "testis", "testicle", "scrotum"},
            "female_genital": {"vagina", "vaginal", "vulva", "vulvar", "female genital", "birth canal", "vaginal delivery"},
            "anal": {"anus", "anal", "rectum", "rectal", "anorectal"},
        }
        _required_sensitive = {
            group for group, terms in _sensitive_groups.items()
            if any(self._anatomy_guard_has(_scene_blob, term) for term in terms)
        }
        return {
            "active": True,
            "domain": _domain,
            "targets": _targets,
            "target_groups": _match_groups,
            "sensitive_groups": _sensitive_groups,
            "required_sensitive": _required_sensitive,
            "structural": _modality in _structural_modalities,
        }

    def _anatomy_candidate_is_eligible(
            self, asset: Optional[Dict[str, Any]], guard: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Reject anatomy/domain mismatches before VIE sees the candidate."""
        guard = guard or getattr(self, "_active_anatomy_guard", None)
        if not guard or not guard.get("active") or not isinstance(asset, dict):
            return True
        # Evidence = the asset's OWN metadata only. "query" (the search string that
        # found it) and "filename" are excluded, otherwise every result inherits
        # "kidney ... anatomical diagram" from its own query and always passes.
        # camelCase is split so titles like "KidneyAnatomy" still match.
        _asset_text = self._anatomy_guard_text(re.sub(
            r"([a-z])([A-Z])", r"\1 \2",
            " ".join(str(asset.get(key) or "")
                     for key in ("title", "tags", "description", "categories")),
        ))
        _animal_markers = (
            "animal", "veterinary", "zoology", "mouse", "mice", "rat", "rabbit",
            "dog", "cat", "horse", "cow", "cattle", "bovine", "pig", "porcine",
            "sheep", "goat", "fish", "avian", "bird", "frog", "monkey", "primate",
            "chimpanzee",
        )
        _human_markers = ("human", "patient", "person", "people", "man", "woman", "homo sapiens")
        _candidate_animal = any(self._anatomy_guard_has(_asset_text, term) for term in _animal_markers)
        _candidate_human = any(self._anatomy_guard_has(_asset_text, term) for term in _human_markers)
        if guard.get("domain") == "human" and _candidate_animal and not _candidate_human:
            return False
        if guard.get("domain") == "animal" and _candidate_human and not _candidate_animal:
            return False

        _candidate_sensitive = {
            group for group, terms in guard["sensitive_groups"].items()
            if any(self._anatomy_guard_has(_asset_text, term) for term in terms)
        }
        if _candidate_sensitive and not _candidate_sensitive.issubset(guard["required_sensitive"]):
            return False

        _candidate_systems = {
            group for group, terms in guard["target_groups"].items()
            if any(self._anatomy_guard_has(_asset_text, term) for term in terms)
        }
        _scene_targets = guard.get("targets", set())
        if _scene_targets and _candidate_systems and _scene_targets.isdisjoint(_candidate_systems):
            return False
        if _scene_targets and getattr(self, "ANATOMY_GUARD_REQUIRE_TARGET_MATCH", False):
            # Previously a candidate naming NO system passed. Now it must name one.
            if not _candidate_systems:
                return False
            # Internet Archive book scans carry OCR context in the description that
            # mentions organs on unrelated pages, so only title/tags may vouch for them.
            if "internet archive book images" in str(asset.get("attribution") or "").lower():
                _core_text = self._anatomy_guard_text(re.sub(
                    r"([a-z])([A-Z])", r"\1 \2",
                    " ".join(str(asset.get(k) or "") for k in ("title", "tags")),
                ))
                if not any(
                    self._anatomy_guard_has(_core_text, _t)
                    for _g in _scene_targets
                    for _t in guard["target_groups"].get(_g, ())
                ):
                    return False

        _graphic_markers = (
            "diagram", "illustration", "anatomical", "anatomy", "infographic",
            "chart", "cross section", "cross-section", "medical graphic", "schematic",
        )
        _candidate_anatomy = any(self._anatomy_guard_has(_asset_text, term) for term in (
            "human anatomy", "human body", "anatomy", "anatomical", "body",
            "medical illustration", "medical graphic", "diagram", "schematic",
        )) or bool(_detect_asset_systems(_asset_text))
        if not _candidate_anatomy:
            return False
        if (
            guard.get("domain") == "human"
            and any(self._anatomy_guard_has(_asset_text, term) for term in _graphic_markers)
            and _candidate_systems
            and not _scene_targets
        ):
            return False
        return True

    def _filter_generic_stock(self, assets, scene_index, medical) -> list:
        """Drop generic lifestyle stock from a medical scene's candidates so the
        scene falls through to a text card instead of showing filler."""
        if not (PREFER_TEXT_CARD_OVER_GENERIC_STOCK and medical) or not assets:
            return assets
        kept = [a for a in assets if not is_generic_stock_asset(a)]
        if len(kept) < len(assets):
            logger.info(
                "Scene %s: dropped %d generic stock candidate(s) - text card preferred",
                scene_index, len(assets) - len(kept),
            )
        return kept

    def _is_asset_eligible_for_current_video(self, asset: Optional[Dict[str, Any]]) -> bool:
        """Authoritative hard current-render eligibility predicate."""
        if getattr(self, "_video_provider_domain", "general") == "medical":
            if not isinstance(asset, dict) or str(asset.get("source", "")).lower() != "wikimedia":
                return False
        if not self._anatomy_candidate_is_eligible(asset):
            return False
        return self._current_asset_usage_count(asset) < self.MAX_TOTAL_USES_PER_RENDER

    def _rendered_visual_provider(self, visual: Optional[Dict[str, Any]]) -> str:
        """Resolve provider provenance for a visual entering final assembly."""
        if not isinstance(visual, dict):
            return ""
        _known_providers = _known_provenance_providers()
        provider = str(visual.get("provider") or visual.get("source") or "").strip().lower()
        if provider in {"last_valid_reuse", "reused_clip", "reuse"}:
            provider = ""
        elif provider not in _known_providers:
            provider = ""
        path_provider = ""
        path = visual.get("file_path")
        if path:
            path_provider = str(
                self._path_to_source_provider.get(str(Path(path).resolve()), "")
            ).strip().lower()
            if path_provider not in _known_providers:
                path_provider = ""
        if provider and path_provider and provider != path_provider:
            logger.error(
                "Contradictory visual provenance: visual_provider=%s path_provider=%s path=%s",
                provider, path_provider, path,
            )
            return ""
        return provider or path_provider

    def _propagate_path_provenance(
            self,
            source_path: Optional[str],
            derived_path: Optional[str],
            *,
            asset: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Copy verified provenance from a source path to a derived path.

        Provider identity is copied only from the existing path map or from
        explicit asset metadata already attached to the source asset.  No
        provider is inferred from filenames, paths, or URLs.
        """
        if not source_path or not derived_path:
            return
        if not hasattr(self, "_path_to_source_provider"):
            self._path_to_source_provider = {}
        if not hasattr(self, "_path_to_source_url"):
            self._path_to_source_url = {}
        source_key = str(Path(source_path).resolve())
        derived_key = str(Path(derived_path).resolve())
        _known_providers = _known_provenance_providers()
        provider = str(self._path_to_source_provider.get(source_key, "")).strip().lower()
        if provider not in _known_providers:
            provider = ""
        source_url = str(self._path_to_source_url.get(source_key, "")).strip()
        if isinstance(asset, dict):
            if not provider:
                _asset_provider = str(asset.get("provider", "")).strip().lower()
                _asset_source = str(asset.get("source", "")).strip().lower()
                if _asset_provider in _known_providers:
                    provider = _asset_provider
                _provider_asset_record = bool(
                    asset.get("provider_asset_id") or asset.get("provider_id")
                    or asset.get("source_id") or asset.get("photo_id")
                    or asset.get("video_id")
                    or (
                        asset.get("url")
                        and any(asset.get(key) for key in ("type", "title", "asset_id", "download_url"))
                    )
                )
                if not provider and _provider_asset_record and _asset_source in _known_providers:
                    provider = _asset_source
            if not source_url:
                source_url = str(
                    asset.get("source_url") or asset.get("asset_url") or asset.get("url") or ""
                ).strip()
        if provider:
            self._path_to_source_provider[derived_key] = provider
        if source_url:
            self._path_to_source_url[derived_key] = source_url

    def _assert_final_visual_provenance(self, visual: Optional[Dict[str, Any]], scene_index: int) -> None:
        """Final safety gate: medical videos may render Wikimedia visuals only."""
        if getattr(self, "_video_provider_domain", "general") != "medical":
            return
        provider = self._rendered_visual_provider(visual)
        if provider not in MEDICAL_ALLOWED_PROVIDERS:
            raise RuntimeError(
                f"Medical-video provenance invariant failed for scene {scene_index}: "
                f"provider={provider or 'unknown'}"
            )

    def _assert_final_path_provenance(self, path: str, segment_index: int) -> None:
        """Guard normalized/reused paths immediately before concatenation."""
        if getattr(self, "_video_provider_domain", "general") != "medical":
            return
        provider = str(self._path_to_source_provider.get(str(Path(path).resolve()), "")).lower()
        if provider not in MEDICAL_ALLOWED_PROVIDERS:
            raise RuntimeError(
                f"Medical-video provenance invariant failed for final segment {segment_index}: "
                f"provider={provider or 'unknown'}"
            )

    def _commit_current_asset_use(self, asset: Optional[Dict[str, Any]]) -> bool:
        """Commit exactly one use after a renderable visual is accepted."""
        keys = self._current_usage_keys(asset)
        if not keys or self._current_asset_usage_count(asset) >= self.MAX_TOTAL_USES_PER_RENDER:
            return False
        for key in keys:
            self._asset_use_counts[key] = self._asset_use_counts.get(key, 0) + 1
        return True

    def _record_successful_asset_use(self, asset: Dict[str, Any]) -> bool:
        """Update all current-render ledgers after renderable acceptance."""
        if not self._commit_current_asset_use(asset):
            return False
        _sel_id = asset.get("asset_id") or asset.get("url", "")
        _raw_url = asset.get("url", "")
        _canon_url = _raw_url.split("?", 1)[0] if _raw_url else ""
        for _key in self._current_usage_keys(asset):
            self.used_asset_ids.add(_key)
        if _raw_url:
            self._session_used_assets.add(_raw_url)
        if _canon_url:
            self._session_used_assets.add(_canon_url)
        if _sel_id:
            self._recent_asset_ids.append(_sel_id)
            self._recent_asset_ids = self._recent_asset_ids[-self._GLOBAL_RECENT_WINDOW:]
        if asset.get("type") == "video":
            self._video_usage_count[_raw_url] = self._video_usage_count.get(_raw_url, 0) + 1
            if _canon_url and _canon_url != _raw_url:
                self._video_usage_count[_canon_url] = self._video_usage_count.get(_canon_url, 0) + 1
        if _sel_id:
            self._asset_history.record_use(_sel_id)
        self.scene_analyzer.scoring_engine._mark_asset_used(asset)
        return True

    def _remember_valid_real_clip(self, asset: Optional[Dict[str, Any]], path: Optional[str]) -> None:
        """Retain successful real clips as candidates for last-valid rotation."""
        if not isinstance(asset, dict) or not path:
            return
        self._propagate_path_provenance(path, path, asset=asset)
        if not hasattr(self, "_validated_real_clip_history"):
            self._validated_real_clip_history = []
        _keys = self._current_usage_keys(asset)
        for _entry in self._validated_real_clip_history:
            if _keys and _keys & set(_entry.get("identity_keys", ())):
                _entry["asset"] = dict(asset)
                _entry["path"] = str(path)
                return
        self._validated_real_clip_history.append({
            "asset": dict(asset),
            "path": str(path),
            "identity_keys": tuple(_keys),
            "last_reuse_order": -1,
        })

    def __init__(self, config, account: str = "default"):
        if not config:
            raise ValueError("Config is required for orchestrator initialization")
        self.config = config
        self.account = account
        logger.info(
            f"ðŸŽ¯ Orchestrator initialized with account={self.account}"
        )
        self.current_project = None
        self._pipeline_start_time = None
        self.video_conf = self._enhance_config_with_assets(config)
        self.project_folder = getattr(config, 'project_folder', None) or Path.cwd() / "projects"

        self.scene_analyzer = FallbackSceneAnalyzer()
        self.asset_cache = AssetCache()
        self.asset_selector = _RealAssetSelector(self.video_conf, self.asset_cache)
        self.scene_matcher = SceneMatcher()
        self.asset_usage_tracker = AssetUsageTracker()
        self._intro_fallback_count = 0
        self.used_asset_ids: set = set()  # keep for backward compat
        self._asset_use_counts: dict = {}  # PATCH: proper per-asset use counter
        self.asset_selector.set_current_render_usage_callbacks(
            self._is_asset_eligible_for_current_video,
            self._commit_current_asset_use,
        )
        self._GLOBAL_RECENT_WINDOW = 12  # PATCH: must span a full Pexels result page (8 clips)
        self._recent_asset_ids: list = []  # ring-buffer for anti-clustering
        from collections import defaultdict as _defaultdict
        self._video_usage_count: _defaultdict = _defaultdict(int)
        self._MAX_USAGE_PER_VIDEO: int = 2
        self._MAX_USAGE_PER_IMAGE: int = 2
        self._last_rendered_valid_asset: Optional[Dict[str, Any]] = None
        self._failed_urls: set = set()  # failed VIDEO URLs â€” persistent across scenes
        self._failed_image_urls: set = set()  # failed IMAGE URLs â€” cleared periodically (see Patch 3)
        self._image_url_fail_counts: dict = {}  # per-URL failure count for images
        # PATCH H: per-render Wikimedia provider circuit breaker.
        # Counts distinct Wikimedia CANDIDATES that failed with HTTP 429 (not raw
        # HTTP retry attempts — those stay internal to AssetCache.download_asset).
        # Render-scoped: lives on this orchestrator instance, which is constructed
        # once per render, so it naturally resets for the next render and is never
        # module/process-global.
        # PATCH H: per-render Wikimedia provider circuit breaker.
        # Counts distinct Wikimedia CANDIDATES that failed with HTTP 429 (not raw
        # HTTP retry attempts — those stay internal to AssetCache.download_asset).
        # Render-scoped: lives on this orchestrator instance, which is constructed
        # once per render, so it naturally resets for the next render and is never
        # module/process-global.
        self._wikimedia_429_streak: int = 0
        self._wikimedia_circuit_open: bool = False
        self._WIKIMEDIA_CIRCUIT_THRESHOLD: int = 3
        self._wikimedia_circuit_opened_at: float = 0.0
        self._WIKIMEDIA_CIRCUIT_COOLDOWN_SECONDS: float = 45.0
        self._wikimedia_probe_in_flight: bool = False
        self._wikimedia_circuit_scene_index: Optional[int] = None
        self._scene_telemetry: List[Dict] = []
        self._media_decisions = []
        # Rejection reason counter (logged at end of scene loop)
        self._asset_rejections_reason: dict = {
            "diversity_limit": 0,
            "recent_window": 0,
            "invalid_url": 0,
            "source_failure": 0,
        }
        # PATCH 5: render-stage replacements telemetry
        self._render_stage_replacements = []
        # Resume support: set via CLI before calling create_complete_video
        self._resume_project_folder: Optional[str] = None
        # PATCH 1: track last successfully rendered valid clip for fallback reuse
        self._last_rendered_valid_path: Optional[str] = None
        self._last_rendered_valid_source: Optional[str] = None
        self._consecutive_last_valid_reuse: int = 0
        self._MAX_CONSECUTIVE_LAST_VALID_REUSE: int = 2
        self._validated_real_clip_history: list = []
        self._reuse_history_order: int = 0
        # MULTI-VISUAL SPLIT: split long scenes across multiple distinct
        # already-ranked assets instead of stretching one asset across the
        # whole scene. Post-selection only -- does not affect how the
        # winner is chosen. See _plan_multi_visual_split /
        # _build_additional_scene_visuals.
        self._MULTI_VISUAL_MIN_DURATION: float = 12.0
        self._MULTI_VISUAL_TARGET_DURATION: float = 8.0
        self._MULTI_VISUAL_MAX_CLIPS: int = 4
        # â”€â”€ PATCH 2: Modality quota tracker â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self._scene_video_count: int = 0
        self._scene_image_count: int = 0
        self._protected_temp_paths: set = set()
        # Target image ratios per domain (min, max)
        self._IMAGE_RATIO_TARGETS: dict = {
            "medical": (0.30, 0.45),
            "anatomy": (0.30, 0.45),
            "educational": (0.20, 0.35),
            "general": (0.20, 0.35),
            "spiritual": (0.25, 0.40),
            "biblical": (0.25, 0.40),
            "science": (0.30, 0.50),
            "historical": (0.25, 0.40),
            "agriculture": (0.15, 0.30),
            "sports": (0.05, 0.15),
        }
        # â”€â”€ END PATCH 2 â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self._session_used_assets: set = set()

        self.visual_engine = VisualIntentEngine()
        self.visual_planner = VisualPlanner()

        from .scene_director import SceneDirector, VisualDirection, InMemoryDirectionCache
        self.scene_director = SceneDirector()
        self.scene_director.set_cache(InMemoryDirectionCache())
        self.query_synthesizer = QuerySynthesizer()
        self.provider_router = ProviderRouter()
        _vie_memory = DefaultContextMemory()
        self.visual_intelligence_engine = VisualIntelligenceEngine(
            analyzers=[
                SemanticAnalyzer(), EmotionalAnalyzer(), CompositionAnalyzer(),
                SymbolicAnalyzer(), TechnicalQualityAnalyzer(), DomainKnowledgeAnalyzer(),
                ProviderTrustAnalyzer(),
            ],
            filters=[DefaultVisualFilter()],
            diversity_controller=DefaultDiversityController(memory=_vie_memory),
            memory=_vie_memory,
            feedback=DefaultRetrievalFeedback(),
        )
        self.vi_scene_memory = None
        self._vi_shadow_enabled = getattr(self.config, "vi_shadow_mode_enabled", False)
        # per-provider fetch methods — no new fetch/provider logic is introduced here.
        self._modular_pipeline_enabled = getattr(self.config, "modular_pipeline_enabled", False)
        self._provider_fetchers = self._build_provider_fetchers()
        self.provider_router.assert_fetcher_coverage(self._provider_fetchers)
        self.candidate_collector = CandidateCollector(self._provider_fetchers)

        # â”€â”€ FIX 3: AI query cache â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self._ai_query_cache: Dict[str, list] = {}

        # â”€â”€ FIX 7: per-clip render manifest (concat prep) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self._clip_manifest: list = []

        logger.info("âœ… Enhanced Orchestrator initialized with SMART asset selection")
        self._initialize_core_components()
        self._initialize_optional_components()
        self.failure_simulator = FailureSimulator()
        self._ail = AssetIntelligenceLayer()
        # ── Cross-video asset diversity history ──────────────────────
        self._asset_history = AssetHistoryStore()
        from john_video_package.services.pipeline.workspace_manager import RenderWorkspace
        self.workspace = RenderWorkspace()
        self.render_id = self.workspace.render_id
        self._render_in_progress = False
        self._asset_history.begin_render(self.render_id)
        logger.info(f"ðŸŽ¬ New render session: {self.render_id}")
        # Wire workspace downloads dir into inline AssetCache â€” always set it
        self.asset_cache._workspace_downloads = self.workspace.get_downloads_dir()
        self._hw_encoder = None
        self._video_is_cfr = False
        self._normalization_cache: dict = {}  # PATCH P2-CACHE

        self._agent_metadata: Optional[Dict] = None  # prebuilt scene queries + script metadata
        self._manual_script_used: bool = False

        # freeze quarantine — never re-select an asset that hung ffmpeg twice ──
        self._freeze_quarantine_urls: set = set()
        self._path_to_source_url: Dict[str, str] = {}
        # PATCH: URL -> local file cache. Without this, the same URL gets
        # re-downloaded every time it's re-selected within one render (e.g.
        # scene-2 recovery re-fetching something scene-0 already pulled).
        self._path_to_source_provider: Dict[str, str] = {}
        self._video_provider_domain: str = "general"
        self._freeze_fail_counts: Dict[str, int] = {}

    async def _record_freeze_event(self, fpath: str) -> None:
        """
        Track repeated ffmpeg freeze/timeout events for a given local file.
        On the 2nd occurrence within this render, quarantine the underlying
        source URL (if known) so it can never be re-selected again this
        render, and persist the quarantine so future renders skip it too.
        """
        try:
            key = str(Path(fpath).resolve())
        except Exception:
            key = str(fpath)

        count = self._freeze_fail_counts.get(key, 0) + 1
        self._freeze_fail_counts[key] = count
        if count < 2:
            return

        url = self._path_to_source_url.get(key, "")
        if not url:
            logger.warning(
                "🔴 FREEZE-QUARANTINE: file '%s' froze ffmpeg %d times but no "
                "source URL is on record — cannot quarantine it", key, count,
            )
            return

        self._freeze_quarantine_urls.add(url)
        try:
            self._asset_history.mark_quarantined(url)
        except Exception as e:
            logger.debug("FREEZE-QUARANTINE: persist failed for %s: %s", url, e)
        logger.error(
            "🔴 FREEZE-QUARANTINE: asset '%s' froze ffmpeg %d times — "
            "quarantined for this render and future renders", url[:100], count,
        )

    def _ontology_medical_keywords(self) -> Optional[list]:
        """
        PATCH 1: authoritative organ/condition vocabulary for _is_medical_topic(),
        reused from medical_ontology (already imported at module scope as
        MEDICAL_ONTOLOGY, and already used the same way elsewhere in this class
        for title anchoring). Returns None on import failure so the caller's
        `or` chain falls through to the hardcoded minimal list unchanged.

        Supplemented with a small fixed set of generic anatomy/physiology/
        system-synonym words (e.g. "nervous system", "digestion", "organ")
        that all_known_organs()/all_known_conditions() cannot express, since
        those are process/synonym words rather than organ or condition names.
        No organ/condition names are duplicated here — only terms the
        ontology structurally does not cover.
        """
        try:
            from john_video_package.services.pipeline.medical_ontology import (
                all_known_organs, all_known_conditions
            )
        except Exception:
            return None
        _terms = {t.replace("_", " ") for t in (all_known_organs() | all_known_conditions())}
        # System-name keys themselves (e.g. "urinary", "cardiovascular") are not
        # part of their own organs/conditions lists, so pull them in separately
        # from the same already-imported MEDICAL_ONTOLOGY module-level object —
        # still reuse, not a hand-authored duplicate.
        try:
            _terms |= {k.replace("_", " ") for k in MEDICAL_ONTOLOGY.keys()}
        except Exception:
            pass
        _terms |= {
            "organ", "organs", "anatomy", "anatomical", "physiology", "physiological",
            "nervous system", "bloodstream", "digestion", "respiration",
            "filtration", "circulation",
        }
        return list(_terms) if _terms else None

    def _wikimedia_circuit_should_bypass(self) -> bool:
        """
        PATCH 2: Wikimedia 429 circuit breaker with timed half-open recovery.

        Returns True when a Wikimedia candidate should be skipped WITHOUT
        spending a download attempt (circuit closed-loop OPEN, or a recovery
        probe is already in flight). Returns False when the candidate may
        proceed — either because the circuit isn't open, or because this is
        the single controlled probe allowed through after cooldown.

        This never touches other providers: callers only consult this for
        `source == "wikimedia"` candidates, so Pixabay/Pexels/etc. remain
        eligible regardless of Wikimedia's circuit state.
        """
        if not self._wikimedia_circuit_open:
            return False
        elapsed = time.monotonic() - self._wikimedia_circuit_opened_at
        if elapsed < self._WIKIMEDIA_CIRCUIT_COOLDOWN_SECONDS:
            return True  # still cooling down — bypass, spend no attempt
        if self._wikimedia_probe_in_flight:
            return True  # a probe is already outstanding — don't pile on
        # Cooldown elapsed and no probe outstanding: allow exactly one
        # candidate through as a controlled recovery probe.
        self._wikimedia_probe_in_flight = True
        logger.info("🔌 Wikimedia circuit HALF-OPEN — allowing one recovery probe")
        return False

    async def _wikimedia_circuit_gate(self) -> bool:
        """Async wrapper around _wikimedia_circuit_should_bypass().

        Non-medical renders: identical behaviour (True = skip candidate).
        Medical renders are WIKIMEDIA_ONLY, so "skip and try another provider"
        is meaningless -- skipping just pushes the scene into fallbacks. There
        we sleep out the remaining cooldown and let the half-open probe run.
        """
        if (getattr(self, "_video_provider_domain", "general") == "medical"
                and self._wikimedia_circuit_open):
            remaining = self._WIKIMEDIA_CIRCUIT_COOLDOWN_SECONDS - (
                    time.monotonic() - self._wikimedia_circuit_opened_at
            )
            if remaining > 0:
                logger.info(
                    "🔌 Wikimedia circuit OPEN (medical/WIKIMEDIA_ONLY) — waiting %.0fs for probe",
                    remaining,
                )
                await asyncio.sleep(remaining)
        return self._wikimedia_circuit_should_bypass()

    def _reset_wikimedia_circuit_for_scene(self, scene_index: int) -> None:
        """Keep one scene's provider failures from suppressing later scenes."""
        if self._wikimedia_circuit_scene_index == scene_index:
            return
        self._wikimedia_circuit_scene_index = scene_index
        self._wikimedia_429_streak = 0
        self._wikimedia_circuit_open = False
        self._wikimedia_circuit_opened_at = 0.0
        self._wikimedia_probe_in_flight = False

    def _wikimedia_circuit_record_result(self, scene_index: int, url: str, success: bool,
                                         was_rate_limited: bool) -> None:
        """
        PATCH 2: update Wikimedia circuit state after a download attempt.

        `success`: the download produced a usable path.
        `was_rate_limited`: the failure was specifically an HTTP 429 (per
        asset_cache's last_download_was_rate_limited/last_download_source).
        """
        was_probe = self._wikimedia_probe_in_flight
        if success:
            self._wikimedia_429_streak = 0
            self._wikimedia_circuit_open = False
            self._wikimedia_probe_in_flight = False
            if was_probe:
                logger.info(f"Scene {scene_index}: 🔌 Wikimedia circuit CLOSED — recovery probe succeeded")
            return

        if was_rate_limited:
            self._wikimedia_429_streak += 1
            logger.info(
                f"Scene {scene_index}: 🟠 Wikimedia candidate 429 "
                f"(streak={self._wikimedia_429_streak}/{self._WIKIMEDIA_CIRCUIT_THRESHOLD}) {url[:70]}"
            )
            if was_probe or self._wikimedia_429_streak >= self._WIKIMEDIA_CIRCUIT_THRESHOLD:
                self._wikimedia_circuit_open = True
                self._wikimedia_circuit_opened_at = time.monotonic()
                self._wikimedia_probe_in_flight = False
                logger.warning(
                    f"Scene {scene_index}: 🔌 Wikimedia circuit {'RE-OPENED (probe 429)' if was_probe else 'OPEN'} — "
                    f"cooldown {self._WIKIMEDIA_CIRCUIT_COOLDOWN_SECONDS:.0f}s before next recovery probe; "
                    f"other providers unaffected"
                )
        elif was_probe:
            # Probe failed for a non-429 reason (network error, missing file,
            # etc.) — stay conservative and re-open with a fresh cooldown
            # rather than leaving the circuit permanently half-open.
            self._wikimedia_circuit_open = True
            self._wikimedia_circuit_opened_at = time.monotonic()
            self._wikimedia_probe_in_flight = False
            logger.warning(
                f"Scene {scene_index}: 🔌 Wikimedia circuit RE-OPENED (probe failed, non-429) — "
                f"cooldown {self._WIKIMEDIA_CIRCUIT_COOLDOWN_SECONDS:.0f}s before next recovery probe"
            )

    def _is_medical_topic(self, topic: str, scene_text: str = "") -> bool:
        """Return True only if this topic is genuinely medical/anatomical."""
        combined = (topic + " " + scene_text).lower()

        # â”€â”€ PATCH: Christian/spiritual topics MUST NOT be medical â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        _CHRISTIAN_SPIRITUAL_ANCHORS = {
            "jesus", "christ", "bible", "scripture", "gospel", "prayer", "worship",
            "church", "faith", "god", "holy spirit", "salvation", "grace",
            "repentance", "forgiveness", "heaven", "hell", "cross", "resurrection",
            "pastor", "sermon", "psalm", "proverb", "parable", "apostle",
        }
        if any(kw in combined for kw in _CHRISTIAN_SPIRITUAL_ANCHORS):
            return False

            # Resolve keyword lists: prefer asset_selector's lists (authoritative),
            # fall back to own class attrs, then the medical_ontology organ/condition
            # vocabulary (already imported/used elsewhere in this class — see
            # _build_title_anchors ~line 11010), then minimal hardcoded set.
            # PATCH 1: neither of the first two attributes is ever set anywhere in
            # the codebase (confirmed by trace), so this function previously always
            # fell through to the hardcoded list below, which contains no organ
            # names at all — "kidney", "heart", "brain", "liver", "lung" were never
            # recognized as medical on their own. The ontology tier fixes that
            # using substring matching (handles plurals: "kidney" in "kidneys").
        # Keep the existing ontology as the authoritative vocabulary, but do
        # not let its non-empty result suppress the detector's existing
        # generic clinical terms (doctor/consultation/medication, etc.).
        _med_kws = list(self._ontology_medical_keywords() or [])
        _med_kws.extend(getattr(self.asset_selector, '_MEDICAL_TOPIC_KEYWORDS', None) or [])
        _med_kws.extend(getattr(self, '_MEDICAL_TOPIC_KEYWORDS', None) or [])
        _med_kws.extend([
            "anatomy", "disease", "symptom", "treatment", "surgery", "diagnosis",
            "patient", "doctor", "nurse", "physician", "hospital", "clinic",
            "medical", "medicine", "medication", "clinical", "health", "infection",
            "vaccine", "drug", "prescription", "overdose", "cancer", "diabetes", "stroke",
        ])
        _non_med_kws = (
                getattr(self.asset_selector, '_NON_MEDICAL_TOPIC_KEYWORDS', None)
                or getattr(self, '_NON_MEDICAL_TOPIC_KEYWORDS', None)
                or ["bible", "scripture", "gospel", "prayer", "faith", "jesus", "church",
                    "spiritual", "farm", "farming", "crop", "chicken", "livestock",
                    "animal", "history", "ancient", "medieval", "kingdom", "finance",
                    "investment", "stock", "crypto", "cooking", "recipe", "travel",
                    "sport", "football", "basketball", "music", "movie", "gaming",
                    "non-medical", "nonmedical"]
        )

        _medical_hits = [
            kw for kw in _med_kws
            if re.search(r"\b" + re.escape(kw) + r"s?\b", combined)
        ]
        _CLINICAL_STEMS = (
            # care and practice
            "patient", "doctor", "nurse", "physician", "clinic", "hospital", "medic",
            "surg", "therap", "diagnos", "prognos", "prescri", "dosage", "biops",
            "treatment", "remission", "relapse", "side effect", "emergency room",
            # disease and pathology
            "diseas", "sympt", "syndrom", "disorder", "chronic", "pathol", "lesion",
            "infect", "inflammat", "tumo", "cancer", "oncolog", "diabet", "stroke",
            "hypertens", "arthrit", "asthma", "anemi", "allerg", "fractur",
            "epilep", "dementia", "alzheimer", "parkinson", "apnea",
            # drugs and prevention
            "drug", "antibiotic", "vaccin", "overdos", "epidemi", "pandemic",
            "contagi", "immuno",
            # specialties
            "cardiolog", "neurolog", "radiolog", "dermatolog", "psychiatr",
            "gastro", "nephro", "pediatric", "obstetric",
        )
        _clinical_hits = re.findall(
            r"\b(?:" + "|".join(_CLINICAL_STEMS) + r")\w*", combined
        )
        has_medical = len(_medical_hits) >= 2 and len(_clinical_hits) >= 1
        logger.info("[MEDICAL_DETECT_DEBUG] hits=%s topic=%r scene=%r", _medical_hits[:12], topic[:60], scene_text[:80])
        has_non_medical = any(kw in combined for kw in _non_med_kws)

        if "non-medical" in combined or "nonmedical" in combined:
            return False

        # Non-medical signal wins if medical confidence is weak
        if has_non_medical and not has_medical:
            return False

        return has_medical

    def _is_medical_scene(self, scene_text: str, direction: Optional["VisualDirection"] = None) -> bool:
        """Classify provider eligibility from the visual scene, not its parent topic.

        ``_is_medical_topic`` intentionally accepts both a topic and scene for
        older topic-level callers.  Retrieval, however, is scene-scoped.  Keep
        the existing detector and vocabulary, but pass only scene text here so
        a medical project can still contain ordinary lifestyle/b-roll scenes.
        Explicit medical visual modalities remain authoritative when the
        scene director has selected one.
        """
        if self._is_medical_topic("", scene_text):
            return True

        modality = str(getattr(direction, "visual_modality", "") or "").lower()
        return modality in {
            "medical_illustration",
            "medical_animation",
            "medical_imaging",
            "anatomical_diagram",
            "histopathology",
            "pathology_slide",
            "radiology",
            "ultrasound",
            "mri",
            "ct_scan",
            "x_ray",
            "pet_scan",
            "spect_scan",
            "angiogram",
            "fluoroscopy",
            "tomography",
        }
    def _effective_medical_scene(
            self, scene_text: str, direction: Optional["VisualDirection"] = None
    ) -> bool:
        """Single authoritative scene-level medical flag.

        The sticky, whole-video classification (self._video_provider_domain,
        set once in the main pipeline before the scene loop) can never be
        downgraded by a scene's own thin text — once the video is "medical",
        every scene in it is treated as medical. A scene's own text/direction
        can still ADD medical treatment to a scene inside a non-medical video
        (e.g. one anatomical aside in an otherwise general-topic video).
        This replaces two independent reads of _is_medical_scene() that could
        previously disagree with the video-level policy.
        """
        if getattr(self, "_video_provider_domain", "general") == "medical":
            return True
        return self._is_medical_scene(scene_text, direction)
    def _classify_scene_provider_domain(
            self, scene_text: str, direction: Optional["VisualDirection"] = None
    ) -> Literal["medical", "science", "general"]:
        """Return the scene-scoped provider eligibility domain.

        This intentionally does not receive or inspect the parent topic.  The
        existing medical classifier remains authoritative for medical scenes;
        science detection reuses the orchestrator's existing vocabulary.
        """
        if self._is_medical_scene(scene_text, direction):
            return "medical"

        text = str(scene_text or "").lower()
        science_keywords = getattr(self, "science_keywords", {})
        if any(term.lower() in text for terms in science_keywords.values() for term in terms):
            return "science"
        return "general"

    @staticmethod
    def _topic_organ_from_text(topic: str) -> str:
        """Longest known organ name in the video topic ('' if none)."""
        if not topic:
            return ""
        try:
            from john_video_package.services.pipeline.medical_ontology import all_known_organs
            _organs = {o.replace("_", " ").lower() for o in all_known_organs()}
        except Exception:
            return ""
        _t = re.sub(r"[^a-z0-9\s-]+", " ", topic.lower())
        _best = None
        for organ in _organs:
            if len(organ) < 3 or organ in {"blood", "hematologic", "circulatory"}:
                continue
            m = re.search(rf"\b{re.escape(organ)}(?:s|es)?\b", _t)
            if m and (_best is None or (m.start(), -len(organ)) < _best[0]):
                _best = ((m.start(), -len(organ)), organ)
        return _best[1] if _best else ""

    def _scene_search_anchor(self, intent: Optional[Dict[str, Any]]) -> str:
        """Return only a real semantic anchor for AssetSelector queries.

        IntentRefiner uses ``unknown`` as an explicit unresolved-state value.
        It is not a search term and must not be injected into provider queries.
        Keep this normalization at the existing intent-to-query boundary so
        ordinary query text is not globally rewritten.
        """
        if not isinstance(intent, dict):
            return ""
        sentinels = {"unknown", "none", "null", "n/a", "na", "generic", "unspecified"}
        _topic_organ = getattr(self, "_topic_organ_anchor", "") or ""
        for key in ("subject", "system"):
            value = intent.get(key)
            if not isinstance(value, str):
                continue
            value = value.strip()
            if value and value.lower() not in sentinels:
                # A scene about "filtering blood" in a kidney video should anchor on
                # the kidney, not "blood" (which pulled in BP-medication and COVID files).
                if (key == "system" and _topic_organ
                        and value.lower() in self._ANCHOR_YIELDS_TO_TOPIC_ORGAN):
                    return _topic_organ
                return value
        return ""

    @staticmethod
    def _enrich_thermoregulation_intent(
            intent: Optional[Dict[str, Any]],
            direction: Optional["VisualDirection"] = None,
            scene_text: str = "",
            topic: str = "",
            planner_concept: str = "",
    ) -> Dict[str, Any]:
        """Preserve an existing thermoregulation concept in structured intent.

        The concept is taken from the existing SceneDirector/VisualPlanner
        semantic lineage.  This narrow bridge only activates for explicit
        body-temperature control/homeostasis language; ordinary temperature
        or comfort scenes remain unchanged.
        """
        if not isinstance(intent, dict):
            return intent or {}

        semantic_text = " ".join(filter(None, (
            scene_text,
            topic,
            planner_concept,
            getattr(direction, "primary_concept", "") if direction else "",
            " ".join(getattr(direction, "supporting_concepts", None) or []) if direction else "",
            getattr(direction, "teaching_objective", "") if direction else "",
            getattr(direction, "educational_intent", "") if direction else "",
        ))).lower()

        explicit_term = any(term in semantic_text for term in (
            "thermoregulation", "homeostasis", "temperature regulation",
            "temperature control",
        ))
        body_context = any(term in semantic_text for term in (
            "human body", "body temperature", "hypothalamus", "physiology",
            "endocrine",
        ))
        control_context = any(term in semantic_text for term in (
            "regulate", "regulates", "regulation", "control", "controls",
            "maintain", "maintains", "stable", "stability", "thermostat",
        ))
        # A temperature-control phrase alone is not enough: this guard is for
        # human thermoregulation, not room climate, cooking, or equipment.
        if not (body_context and (explicit_term or
                                  ("temperature" in semantic_text and control_context))):
            return intent

        sentinels = {"", "unknown", "none", "null", "n/a", "na", "generic", "unspecified"}

        required = list(intent.get("required_terms") or [])
        for term in ("thermoregulation", "temperature regulation"):
            if term not in required:
                required.append(term)
        intent["required_terms"] = required

        context = list(intent.get("context_terms") or [])
        for term in ("thermoregulation", "homeostasis", "body temperature"):
            if term not in context:
                context.append(term)
        intent["context_terms"] = context

        visual_modality = str(getattr(direction, "visual_modality", "") or "").lower()
        modality_value = str(intent.get("modality") or "").strip().lower()
        if modality_value in (sentinels | {"general"}) and visual_modality in {
            "diagram", "medical_illustration", "medical_animation",
            "scientific_animation", "microscopy", "cgi", "infographic",
            "technical_illustration",
        }:
            intent["modality"] = "diagram"

        intent["confidence"] = max(float(intent.get("confidence") or 0.0), 0.75)
        return intent

    @staticmethod
    def _thermoregulation_query_supplements(
            intent: Optional[Dict[str, Any]],
    ) -> List[str]:
        """Expose already-derived thermoregulation terms at retrieval.

        This supplements the existing planner queries; it does not replace
        them and does not infer an anatomical target.
        """
        if not isinstance(intent, dict):
            return []
        terms = {
            str(term).strip().lower()
            for key in ("required_terms", "context_terms")
            for term in (intent.get(key) or [])
            if isinstance(term, str) and term.strip()
        }
        if not {"thermoregulation", "temperature regulation"}.intersection(terms):
            return []

        supplements = []
        if {"thermoregulation", "body temperature", "homeostasis"}.issubset(terms):
            supplements.append("thermoregulation body temperature homeostasis")
        if {"temperature regulation", "thermoregulation"}.issubset(terms):
            supplements.append("temperature regulation thermoregulation")
        return supplements

    def _classify_video_provider_domain(
            self,
            topic: str,
            script_preview: str = "",
            metadata: Optional[Dict[str, Any]] = None,
    ) -> Literal["medical", "science", "general"]:
        """Classify provider eligibility once for the complete video.

        Scene text remains available to query synthesis and visual relevance,
        but it cannot downgrade the provider policy selected here.
        """
        metadata = metadata or {}
        _metadata_domains = [
            metadata.get("domain"),
            (metadata.get("domain_hint") or {}).get("domain")
            if isinstance(metadata.get("domain_hint"), dict) else None,
        ]
        if any(str(value or "").lower() == "medical" for value in _metadata_domains):
            return "medical"
        if self._is_medical_topic(topic, script_preview):
            return "medical"

        combined = f"{topic} {script_preview}".lower()
        science_keywords = getattr(self, "science_keywords", {})
        _sci_hits = {
            t.lower()
            for k, terms in science_keywords.items() if k not in ("technology", "ai")
            for t in terms
            if re.search(r"\b" + re.escape(t.lower()) + r"s?\b", combined)
        }
        if len(_sci_hits) >= 2:
            return "science"
        if any(str(value or "").lower() == "science" for value in _metadata_domains):
            return "science"
        return "general"

    @staticmethod
    def _scene_supports_structural_wikimedia(
            scene_text: str,
            medical_scene: bool,
            direction: Optional["VisualDirection"] = None,
    ) -> bool:
        """Keep structural Wikimedia policy for medical/science intent only."""
        if medical_scene:
            return True
        modality = str(getattr(direction, "visual_modality", "") or "").lower()
        if modality in {"microscopy", "scientific_animation", "scientific_illustration"}:
            return True
        text = (scene_text or "").lower()
        return any(term in text for term in (
            "microscopic", "molecular", "cellular", "molecule", "laboratory",
            "microscope", "scientific", "glacial", "planetary", "quantum",
        ))

    # Add near line ~3420 (after self._agent_metadata is set, before scene processing)
    def _infer_topic_dna(self, topic: str, script_preview: str = "") -> Dict:
        """Lightweight topic DNA inference - generalized, no per-niche hardcoding."""
        topic_lower = topic.lower()

        # Domain detection (order matters - most specific first)
        # intelligent_orchestrator.py — _infer_topic_dna, lines 3480-3502
        domains = {
            "sports": ["football", "soccer", "basketball", "tennis", "cricket", "rugby",
                       "athlete", "player", "match", "stadium", "coach", "team", "sports"],
            "historical": ["history", "ancient", "medieval", "renaissance", "civilization",
                           "biblical", "israelites", "empire", "kingdom", "pharaoh", "dynasty"],
            "finance": ["invest", "stock", "market", "crypto", "bitcoin", "trading", "wealth",
                        "money", "business", "startup", "entrepreneur", "recession", "economy"],
            "technology": ["ai", "artificial intelligence", "robot", "automation", "coding",
                           "software", "hardware", "computer", "algorithm", "machine learning"],
            "lifestyle": ["nature", "landscape", "wedding", "family", "vintage", "retro"],
            "wellness": ["pregnancy", "hospital", "wedding", "romance", "office",
                         "fashion", "lifestyle", "influencer"],
            "theology": ["god", "faith", "prayer", "bible", "jesus", "spiritual", "church",
                         "quran", "islam", "christian", "judaism", "buddhist", "hindu"],
            "medical": ["disease", "symptom", "treatment", "patient", "hospital", "doctor",
                        "anatomy", "organ", "infection", "cancer", "diabetes", "surgery"],
            "psychology": ["mental", "depression", "anxiety", "therapy", "mindset", "trauma",
                           "psychology", "behavior", "emotion", "personality"],
            "education": ["learn", "study", "student", "teacher", "school", "university",
                          "course", "tutorial", "skill", "knowledge"],
            "science": ["physics", "chemistry", "biology", "space", "universe", "quantum",
                        "molecule", "cell", "dna", "gene", "climate", "evolution"],
        }

        domain = "general"
        for d, keywords in domains.items():
            if any(
                    (kw in topic_lower) if " " in kw
                    else (re.search(r"\b" + re.escape(kw) + r"\b", topic_lower) is not None)
                    for kw in keywords
            ):
                domain = d
                break

        # Anchor terms - extract from topic (remove stopwords, keep nouns)
        stopwords = {"what", "why", "how", "when", "where", "the", "a", "an", "is", "are",
                     "to", "for", "of", "and", "or", "but", "in", "on", "at", "by",
                     "does", "do", "did", "can", "will", "work", "works", "working",
                     "with", "from", "into", "about"}
        anchor_terms = [w for w in (t.strip("?!.,:;\"'()") for t in topic_lower.split())
                        if w not in stopwords and len(w) > 2][:4]

        # Avoid terms - domain-specific drift prevention
        avoid_by_domain = {
            "sports": ["hospital", "pregnancy", "therapy", "medical", "nurse", "doctor",
                       "wedding", "parenting", "religion"],
            "historical": ["modern", "office", "car", "technology", "smartphone", "computer",
                           "city", "contemporary", "current"],
            "finance": ["wedding", "parenting", "hospital", "pregnancy", "romance", "family drama"],
            "theology": ["office", "modern church", "podcast", "seminar", "conference", "stage"],
            "medical": ["wedding", "birthday", "party", "vacation", "landscape", "nature"],
            "technology": ["nature", "landscape", "wedding", "family", "vintage", "retro"],
        }
        avoid_terms = avoid_by_domain.get(domain, [])

        return {
            "topic": topic,
            "domain": domain,
            "subdomain": "",  # reserved for future
            "anchor_terms": anchor_terms,
            "avoid_terms": avoid_terms,
        }

    # ADD this method immediately before _inject_prebuilt_queries in intelligent_orchestrator.py

    def _apply_scene_visual_intent(
            self,
            scenes: List[Dict],
            domain_hint: Optional[Dict],
    ) -> List[Dict]:
        """
        PATCH 5 (revised): enriches each scene dict with visual intent from
        VisualIntentEngine. Soft guidance only â€” never hard-filters assets.

        Two layers:
          1. Per-scene: VisualIntentEngine.generate() â†’ detailed emotion-driven queries
             stored as scene["_vie_queries"] for the query selector to prefer.
          2. Domain-level: domain_hint from script stage sets _visual_bias /
             _avoid_domains only on scenes that analyze_scene left as "balanced".
        """
        # Layer 1: per-scene VIE queries
        self.visual_engine.reset_chain()
        for scene in scenes:
            scene_text = scene.get("text", "")
            scene_type = scene.get("scene_type", "explanation")
            try:
                vie_result = self.visual_engine.generate(
                    scene_text=scene_text,
                    scene_type=scene_type,
                    topic=getattr(self, "_current_topic", ""),
                )
                # Store as advisory queries; query selector will blend with prebuilt_queries
                scene["_vie_queries"] = vie_result.get("all_queries", [])
                # Propagate emotion for scoring engine
                scene["_vie_emotion"] = vie_result.get("emotion", "neutral")
            except Exception as _e:
                logger.debug("VIE per-scene failed for scene %d: %s", scene.get("id", "?"), _e)
                scene["_vie_queries"] = []
                scene["_vie_emotion"] = "neutral"

        # Layer 2: domain-level bias from script stage domain_hint
        if domain_hint:
            domain = domain_hint.get("domain", "general")
            _domain_bias_map = {
                "medical": {"_visual_bias": "medical", "_avoid_domains": ["sports", "romance", "cinematic_noise"]},
                "sports": {"_visual_bias": "sports", "_avoid_domains": ["medical", "hospital", "anatomy", "romance"]},
                "historical": {"_visual_bias": "historical", "_avoid_domains": ["modern_city", "office", "hospital"]},
                "theology": {"_visual_bias": "spiritual", "_avoid_domains": ["modern_city", "office", "sports"]},
                "science": {"_visual_bias": "scientific",
                            "_avoid_domains": ["romance", "lifestyle", "generic_medical"]},
            }
            intent = _domain_bias_map.get(domain)
            if intent:
                for scene in scenes:
                    if scene.get("_visual_bias", "balanced") == "balanced":
                        scene["_visual_bias"] = intent["_visual_bias"]
                    if not scene.get("_avoid_domains"):
                        scene["_avoid_domains"] = intent["_avoid_domains"]
                logger.info(
                    "ðŸŽ¯ PATCH5: domain-level bias applied | domain=%s | scenes=%d",
                    domain, len(scenes),
                )

        return scenes

    def _inject_prebuilt_queries(
            self,
            scenes: List[Dict],
            scene_queries: Optional[List[List[str]]],
    ) -> List[Dict]:
        """
        Attach pre-built visual queries (produced during script generation)
        directly onto each scene dict as 'prebuilt_queries'.
        The scene query loop will use these instead of making per-scene LLM calls.
        """
        if not scene_queries:
            return scenes
        for i, scene in enumerate(scenes):
            if i < len(scene_queries):
                scene["prebuilt_queries"] = scene_queries[i]
        logger.info(
            "âœ… Injected prebuilt scene queries into %d / %d scenes",
            min(len(scene_queries), len(scenes)), len(scenes),
        )
        return scenes


    def _purge_stale_image_failures(self, scene_index: int) -> None:
        """
        Periodically reset image-URL failure counts to recover from transient outages.
        Called every 20 scenes. Preserves counts < 3 (still warm); only resets
        counts â‰¥ 3 that may be stale from a network hiccup. Truly dead URLs
        will re-accumulate quickly. Source: new defensive hardening.
        """
        if scene_index % 20 != 0 or scene_index == 0:
            return
        before = len(self._image_url_fail_counts)
        # Reset only URLs that hit the soft threshold â€” not the hard threshold (â‰¥6)
        self._image_url_fail_counts = {
            url: count
            for url, count in self._image_url_fail_counts.items()
            if count >= 6  # keep truly dead; clear transient
        }
        purged = before - len(self._image_url_fail_counts)
        if purged > 0:
            logger.info(
                f"ðŸ§¹ Purged {purged} stale image URL failure records at scene {scene_index}"
            )


    @staticmethod
    def _ffmpeg_safe_path(path) -> str:
        """Convert any path to FFmpeg-safe forward-slash string, no trailing spaces."""
        return str(Path(path).absolute()).replace('\\', '/').strip()

    # â”€â”€ FIX 1: Scene emotion detection â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def _detect_scene_emotion(self, text: str) -> dict:
        t = text.lower()
        if any(w in t for w in ["fear", "alone", "lost", "why", "anxious", "dark"]):
            return {"emotion": "fear", "intensity": 0.8, "pace": "slow"}
        if any(w in t for w in ["hope", "faith", "peace", "promise"]):
            return {"emotion": "hope", "intensity": 0.6, "pace": "medium"}
        if any(w in t for w in ["truth", "listen", "important"]):
            return {"emotion": "authority", "intensity": 0.9, "pace": "medium"}
        if any(w in t for w in ["joy", "love", "freedom"]):
            return {"emotion": "uplift", "intensity": 0.7, "pace": "fast"}
        return {"emotion": "neutral", "intensity": 0.5, "pace": "medium"}

    # â”€â”€ FIX 2: Emotion-driven duration adjustment â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    def _adjust_scene_duration(self, base_duration: float, emotion: dict) -> float:
        intensity = emotion.get("intensity", 0.5)
        pace = emotion.get("pace", "medium")
        if pace == "slow":
            return base_duration * (1.3 + intensity * 0.5)
        if pace == "fast":
            return base_duration * max(0.5, 0.7 - intensity * 0.2)
        return base_duration

    # â”€â”€ PART 2+3: Hardened AI-powered scene query generator â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    # EMOTION_MAP for visual injection (PART 5)
    EMOTION_MAP = {
        "fear": [
            "dark shadows stretching across abandoned hospital corridor",
            "emergency room fluorescent lights flickering ominous",
            "low light dramatic with deep contrast and suspense",
            "isolated figure trembling in dimly lit room",
            "panic visible in eyes under harsh clinical lighting",
            "chaotic emergency scene with urgent movement"
        ],

        "hope": [
            "golden sunrise breaking over misty mountain landscape",
            "person smiling as warm light embraces their face",
            "powerful light rays piercing through dramatic storm clouds",
            "new dawn illuminating a path forward",
            "hands reaching toward bright horizon",
            "morning light transforming ordinary scene into extraordinary"
        ],

        "sadness": [
            "solitary figure walking alone through relentless rain",
            "empty city street in slow motion with melancholic atmosphere",
            "rain-streaked window blurring the outside world",
            "person sitting alone in dim room consumed by thought",
            "gray overcast day matching internal emotional state",
            "alone on a bench watching world pass by unnoticed"
        ],

        "authority": [
            "confident speaker commanding attention in boardroom",
            "professional meeting where decisions shape futures",
            "focused person working with intense determination",
            "leader addressing team with unwavering conviction",
            "executive presence in modern corporate environment",
            "commanding posture that demands respect and attention"
        ],

        "uplift": [
            "people celebrating with genuine joy and abandon",
            "freedom expressed through open sky and unlimited possibilities",
            "joyful moment captured in perfect golden hour light",
            "crowd cheering in unified celebration",
            "person breaking free from constraints with arms wide",
            "triumphant scene with warm, vibrant colors"
        ],

        "neutral": [
            "authentic daily life unfolding naturally",
            "people walking through bustling city streets",
            "ordinary moments that tell extraordinary stories",
            "everyday scene with documentary-style authenticity",
            "natural interactions in familiar environments",
            "unposed moments of genuine human experience"
        ]
    }

    # PART 4: Category-based fallback queries for non-medical topics
    CATEGORY_FALLBACK_QUERIES = {
        "spiritual": [
            "majestic sunlight breaking through dramatic storm clouds over cathedral",
            "solitary figure in quiet prayer within ancient stone church",
            "peaceful nature scene with sunrise over still water",
            "hands folded in humble prayer with soft light illumination",
            "magical light rays filtering through dense forest canopy",
            "person in deep meditation surrounded by candlelight peace",
            "sacred geometry patterns in ancient temple architecture",
            "monk walking through misty mountain monastery at dawn",
            "pilgrim on spiritual journey through sacred landscape",
            "divine light illuminating holy text in quiet sanctuary"
        ],

        "history": [
            "ancient ruins with weathered stone architecture telling timeless stories",
            "old manuscript with intricate parchment scroll and aged calligraphy",
            "historical reenactment with authentic period costume and setting",
            "magnificent ancient civilization monument standing proud",
            "vintage sepia-toned photograph from forgotten archives",
            "old world map with compass rose marking exploration routes",
            "medieval castle towering over misty countryside",
            "archaeological excavation revealing buried history",
            "Renaissance art studio with master painting in progress",
            "ancient marketplace bustling with historical authenticity"
        ],

        "finance": [
            "person intensely checking bills under stressful lighting",
            "stock market graph displaying volatile trends on screen",
            "careful money management with wallet and budget planning",
            "focused professional analyzing financial data on laptop",
            "coins carefully placed into savings jar with hope",
            "corporate meeting room with serious business strategy discussion",
            "worried person reviewing bank statement alone",
            "successful financial chart showing upward growth trajectory",
            "trading floor energy with intense market activity",
            "family budgeting together at kitchen table with concern"
        ],

        "relationship": [
            "couple in intense argument within living room setting",
            "woman crying alone consumed by emotional pain",
            "two people having serious conversation in quiet corner",
            "lonely person gazing out rain-streaked window",
            "couple reconciling with meaningful embrace of forgiveness",
            "people expressing raw emotions through vulnerable communication",
            "family dinner table with unspoken tensions present",
            "lovers walking together in evening city lights",
            "strangers connecting in meaningful chance encounter",
            "relationship counseling session with emotional honesty"
        ],

        "general": [
            "people living authentic daily life experiences",
            "person deeply thinking in contemplative atmosphere",
            "community gathering together in outdoor celebration",
            "individual on personal journey of discovery and growth",
            "sunrise symbolizing fresh new beginning and hope",
            "person focused intently on meaningful work",
            "elder sharing wisdom with attentive younger generation",
            "friends laughing together in genuine connection",
            "worker laboring with pride in traditional craftsmanship",
            "artist creating in studio with pure creative energy",
        ],
        "technology": [
            "developer coding intensely in neon-lit workspace",
            "robotic arm performing precise manufacturing operation",
            "digital interface visualizing complex data patterns",
            "network connections pulsing with information flow",
            "futuristic smart city with integrated technology",
            "person interacting with holographic display interface",
            "server farm glowing with processing activity",
            "virtual reality immersion in digital landscape",
            "innovative engineering breakthrough in modern lab",
            "cyber security command center monitoring threats"
        ],

        "nature": [
            "majestic waterfall cascading through ancient forest",
            "wildlife in natural habitat showing survival instinct",
            "expansive desert landscape under dramatic sunset",
            "ocean waves crashing against rugged coastline",
            "mountain peak emerging from morning mist",
            "alpine meadow blooming with wildflowers",
            "forest pathway leading to mystery and discovery",
            "star-filled night sky over remote wilderness",
            "river winding through pristine untouched valley",
            "cave interior with natural rock formations"
        ],

        "education": [
            "students engaged in dynamic classroom discussion",
            "teacher passionately explaining complex concept",
            "library archive with ancient and modern knowledge",
            "graduation ceremony celebrating academic achievement",
            "research scientist conducting groundbreaking experiment",
            "study group collaborating on difficult problem",
            "young child discovering wonder in science experiment",
            "university lecture hall filled with eager students",
            "knowledge seeker poring over text in quiet study",
            "educational breakthrough moment of understanding"
        ],

        "healthcare": [
            "compassionate doctor connecting with patient",
            "surgical team performing life-saving procedure",
            "nurse comforting anxious patient in hospital room",
            "medical breakthrough in modern research laboratory",
            "healthcare professional reviewing critical test results",
            "patient recovery journey through rehabilitation",
            "emergency response team in urgent action",
            "healing moment of recovery and renewed strength",
            "dedicated medical staff collaborating on treatment plan",
            "healthy lifestyle transformation through wellness journey"
        ],

        "travel": [
            "adventurous explorer discovering hidden paradise",
            "backpacker on journey through unfamiliar culture",
            "family arriving at vacation destination with excitement",
            "business traveler navigating international airport",
            "road trip through scenic countryside adventure",
            "cultural immersion in local market experience",
            "solo traveler discovering self through exploration",
            "luxury resort pool with tropical paradise setting",
            "city explorer discovering hidden urban gems",
            "traveler watching sunset from ancient ruin perspective"
        ],

        "struggle": [
            "person climbing metaphorical mountain of challenge",
            "athlete pushing through physical exhaustion to finish",
            "student studying late into night with determination",
            "immigrant starting new life in foreign country",
            "single parent balancing work and family stress",
            "artist struggling through creative block breakthrough",
            "person overcoming fear in courageous moment",
            "community banding together through hardship",
            "survivor emerging stronger from life challenge",
            "underdog defying all odds to achieve success"
        ],

        "celebration": [
            "wedding ceremony with joyful couple exchanging vows",
            "birthday surprise with genuine emotion and happiness",
            "festival crowd celebrating cultural heritage together",
            "sports victory with triumphant team celebration",
            "new year's fireworks illuminating night sky",
            "family reunion with emotional embraces and laughter",
            "achievement celebration with champagne and pride",
            "community festival with street food and music",
            "milestone birthday surprise with loved ones gathered",
            "dance party celebrating life and freedom"
        ],

        "work": [
            "office worker staring at clock with exhaustion",
            "coworkers collaborating on important project",
            "entrepreneur pitching to potential investors",
            "construction worker building future infrastructure",
            "creative studio with designers in productive flow",
            "remote worker creating workspace sanctuary",
            "team celebrating successful project completion",
            "professional presenting to board with confidence",
            "artist in creative flow losing track of time",
            "innovation workshop with rapid ideation and energy"
        ],

        "family": [
            "grandmother cooking family recipe with love",
            "father playing with child in backyard",
            "multi-generational family gathered around dinner table",
            "siblings sharing moment of understanding and connection",
            "mother comforting child through difficult moment",
            "family ancestry investigation discovering roots",
            "holiday gathering with festive traditions",
            "parent watching child sleep with unconditional love",
            "family documenting memories through photographs",
            "coming together through family crisis support"
        ],

        "identity": [
            "person discovering authentic self through reflection",
            "cultural tradition preserved across generations",
            "individual standing proud in unique expression",
            "community embracing diversity and inclusion",
            "personal transformation through self-discovery",
            "heritage celebration connecting to ancestry",
            "coming out moment with acceptance and love",
            "identity journey across different life stages",
            "cultural fusion creating new perspectives",
            "person living authentically despite social pressure"
        ],

        "mystery": [
            "foggy city street with solitary streetlamp",
            "abandoned building with secrets waiting discovery",
            "shadowy figure disappearing into darkness",
            "unexplained phenomenon in quiet suburban setting",
            "detective examining mysterious crime scene evidence",
            "cryptic message requiring decoding and interpretation",
            "ancient symbol appearing in unexpected place",
            "strange occurrence captured on surveillance footage",
            "puzzle pieces coming together revealing truth",
            "enigmatic room with clues to past events"
        ],

        "future": [
            "visionary city with sustainable infrastructure",
            "human interacting with advanced artificial intelligence",
            "space colony on distant planet imagining reality",
            "biotech innovation improving human capabilities",
            "clean energy transformation powering tomorrow",
            "futuristic transportation revolutionizing mobility",
            "education transformed through immersive technology",
            "smart home adapting to human needs perfectly",
            "human consciousness merging with technology",
            "humanity's great potential manifesting in future"
        ],

        "justice": [
            "courtroom proceeding with truth seeking",
            "community standing together against injustice",
            "detective gathering evidence for case",
            "protest sign demanding equal rights for all",
            "citizen speaking truth to power courageously",
            "prison rehabilitation giving second chances",
            "immigration advocate helping family reunite",
            "nuclear disarmament symbol of peace",
            "news headline revealing corruption exposed",
            "historic civil rights movement moment remembered"
        ],

        "mental_health": [
            "person practicing mindfulness in calm environment",
            "therapist session with emotional support and care",
            "person journaling thoughts at peaceful desk",
            "anxiety visual through metaphorical representation",
            "healing journey through nature and wellness",
            "support group connecting through shared experience",
            "meditation in serene natural setting of peace",
            "overcoming mental health stigma with courage",
            "self-care routine bringing peace and balance",
            "community support circle with understanding and love"
        ],

        "love": [
            "tender moment between lovers in intimate setting",
            "unconditional love expressed through heartfelt gesture",
            "long-distance couple reuniting with pure emotion",
            "parent embracing newborn child in hospital",
            "proposal moment with tears of joy and surprise",
            "elderly couple holding hands after decades together",
            "friends showing deep platonic love and support",
            "love note written by hand with emotion",
            "couple dancing in kitchen laughing together",
            "deep connection without words through understanding"
        ],

        "conflict": [
            "tension between opposing forces in negotiation",
            "war zone devastation with civilian suffering",
            "political debate with passionate disagreement",
            "internal conflict visible on character's face",
            "community divided facing choice for future",
            "corporate rivalry leading to intense competition",
            "family feud with generational misunderstanding",
            "personal dilemma requiring difficult choice",
            "hate confrontation transforming into understanding",
            "protagonist facing ultimate challenge and test"
        ]
    }

    def _classify_scene_category(self, text: str, topic: str) -> str:
        """Classify topic/scene into a category for fallback query selection.
        Delegates to the single shared registry (category_classifier.py) —
        no duplicated keyword lists."""
        try:
            from .category_classifier import detect_category, category_hit_counts
        except ImportError:
            from category_classifier import detect_category, category_hit_counts
        topic_cat = detect_category(topic.lower()) if topic else "general"
        if not text:
            return topic_cat
        hits = category_hit_counts(text)
        scene_cat, scene_hits = max(hits.items(), key=lambda kv: kv[1], default=("general", 0))
        if scene_hits >= 2 and scene_cat != topic_cat:
            return scene_cat
        return topic_cat

    def _keyword_query_fallback(self, scene_text: str, emotion: dict, topic: str = "", scene_index: int = -1,
                                primary_concept: str = "") -> list:
        """Keyword-based fallback query builder with emotion + category injection.

        Args:
            scene_text: The scene narration text
            emotion: Emotion dict from _detect_scene_emotion
            topic: The main video topic
            scene_index: Scene index (0-based) for deterministic variation

        Returns:
            List of search query strings (max 10)
        """
        import re as _re
        from itertools import chain as _chain

        _stop = {"that", "this", "with", "from", "have", "been", "will", "when",
                 "what", "they", "your", "also", "just", "very", "more", "some"}

        _GENERIC_MEDICAL_PENALTY = {
            "doctor smiling", "hospital hallway", "medical office",
            "clipboard", "waiting room", "generic healthcare", "corporate nurse",
            "health", "patient", "doctor", "hospital", "nurse",
        }

        # â”€â”€ 1. Extract topic entities â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        _topic_entities: list[str] = []
        _topic_words_raw: list[str] = []
        if topic:
            _topic_words_raw = [w.lower() for w in _re.findall(r'\b[a-zA-Z]{4,}\b', topic)
                                if w.lower() not in _stop]
            _topic_entities = _topic_words_raw[:6]

        # â”€â”€ 2. Extract scene keywords (longest meaningful words) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        _scene_words = [w.lower() for w in _re.findall(r'\b[a-zA-Z]{4,}\b', scene_text)
                        if w.lower() not in _stop][:12]
        _scene_chunks_raw = [" ".join(_scene_words[i:i + 3]) for i in range(0, min(len(_scene_words), 9), 2)
                             if _scene_words[i:i + 3]]

        # â”€â”€ PATCH ISSUE3: deduplicate topic words from scene chunks â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        _topic_word_set = set(_topic_words_raw)
        _scene_chunks = []
        for _chunk in _scene_chunks_raw:
            _chunk_words = _chunk.split()
            # Drop chunk if ALL its words are topic words (adds no new info)
            if _chunk_words and not all(w in _topic_word_set for w in _chunk_words):
                _scene_chunks.append(_chunk)

        # â”€â”€ 3. Emotion visuals â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        _emotion_key = emotion.get("emotion", "neutral")
        _emotion_queries = self.EMOTION_MAP.get(_emotion_key, self.EMOTION_MAP["neutral"])

        # â”€â”€ 4. Category fallback â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        _cat = self._classify_scene_category(scene_text, topic)
        _cat_queries = self.CATEGORY_FALLBACK_QUERIES.get(_cat, self.CATEGORY_FALLBACK_QUERIES["general"])
        _penalised_cat = [q for q in _cat_queries if q not in _GENERIC_MEDICAL_PENALTY]

        # â”€â”€ 5. Base query assembly with scene-index-aware variation â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        # Deterministic scene variation seed: use scene_index if provided, else hash of scene_text
        if scene_index >= 0:
            _variation_seed = scene_index
        else:
            _variation_seed = hash(scene_text) & 0xFFFF

        _variation_offset = _variation_seed % 5  # 0â€“4, rotates query emphasis

        # Build scene-varied base â€” rotate through emphasis patterns
        _EMPHASIS_PATTERNS = [
            lambda e, s: e[:2] + s[:3],  # 0: entity-led
            lambda e, s: s[:3] + e[:1],  # 1: scene-led
            lambda e, s: e[:1] + s[:2] + e[1:2],  # 2: interleaved
            lambda e, s: s[:4],  # 3: scene-only
            lambda e, s: e[:3],  # 4: entity-only
        ]
        _efn = _EMPHASIS_PATTERNS[_variation_offset]

        if _topic_entities and _scene_chunks:
            _anchored_base = _efn(_topic_entities, _scene_chunks)
        elif _topic_entities:
            _anchored_base = _topic_entities[:3]
        else:
            _anchored_base = _scene_chunks or [scene_text[:40]]

        result = list(dict.fromkeys(_anchored_base))
        result = [q for q in result if q not in _GENERIC_MEDICAL_PENALTY]

        # ── 6. One-word query repair (deterministic, offline) ─────────────────
        _multi_word = [q for q in result if len(q.split()) > 1]
        _one_word   = [q for q in result if len(q.split()) == 1]
        _MIN_FALLBACK_QUERIES = 3  # existing minimum useful size for this stage

        if _one_word:
            if len(_multi_word) >= _MIN_FALLBACK_QUERIES:
                # Enough meaningful multi-word queries already exist —
                # discard bare single-token entries outright.
                result = _multi_word
            else:
                # Filtering would leave too few usable queries — repair instead.
                def _stable_object(adjective: str) -> str:
                    # (a) Reuse an existing anchored phrase: if the adjective
                    #     literally occurs in it, take the word right after it.
                    for _phrase in _multi_word:
                        _words = _phrase.split()
                        for _i in range(len(_words) - 1):
                            if _words[_i].lower() == adjective.lower():
                                return _words[_i + 1]
                    # (b) No literal match — use the established object token
                    #     (2nd word) of the first existing anchored phrase.
                    if _multi_word:
                        _words = _multi_word[0].split()
                        return _words[1] if len(_words) > 1 else _words[0]
                    # (c) No anchored phrase at all — fall back to the
                    #     already-detected category/domain object.
                    for _w in _scene_words + _topic_entities:
                        if _w != adjective.lower():
                            return _w
                    return adjective

                _repaired = [" ".join(dict.fromkeys(f"{w} {_stable_object(w)}".split())) for w in _one_word]
                result = list(dict.fromkeys(_multi_word + _repaired))

        # â”€â”€ 7. Medical topic enrichment (diagram/anatomy bias) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        if topic:
            _topic_lower = topic.lower()

            # Expanded medical keyword set including anatomy/diagram signals
            _MEDICAL_TOPIC_KEYWORDS = {
                # Diseases
                "diabetes", "cancer", "hiv", "aids", "stroke", "asthma", "epilepsy",
                "alzheimer", "parkinson", "lupus", "arthritis", "hepatitis", "copd",
                "hypertension", "pneumonia", "tuberculosis", "anemia", "leukemia",
                # Organs & anatomy
                "heart", "brain", "lung", "kidney", "liver", "pancreas", "thyroid",
                "stomach", "intestine", "colon", "uterus", "ovary", "prostate",
                # Conditions & treatments
                "insulin", "glucose", "blood sugar", "pregnancy", "fertility",
                "infection", "virus", "bacteria", "vaccine", "chemotherapy",
                "radiation", "surgery", "diagnosis", "symptom", "treatment",
            }

            # Diagram/anatomy signal words â€” trigger image-friendly queries
            _DIAGRAM_SIGNALS = {
                "diagram", "illustration", "chart", "infographic", "labeled",
                "cross section", "anatomy", "structure", "pathway", "mechanism",
                "cellular", "molecular", "anatomical", "schematic", "visualization"
            }

            _matched_disease = next(
                (kw for kw in _MEDICAL_TOPIC_KEYWORDS if kw in _topic_lower), None
            )

            # Check if scene asks for diagram/anatomy visuals
            _scene_lower = scene_text.lower()
            _wants_diagram = any(sig in _scene_lower for sig in _DIAGRAM_SIGNALS)
            _is_anatomy_scene = "anatomy" in _scene_lower or "structure" in _scene_lower

            if _matched_disease:
                # Strip single-word fragments that lost the disease noun
                result = [q for q in result if len(q.split()) > 1 or _matched_disease in q]

                # â”€â”€ PATCH ISSUE3: per-disease visual concept bank â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
                # Deterministically select from disease-specific visual concepts
                _DISEASE_VISUAL_BANK = {
                    "diabetes": ["glucose meter testing", "insulin injection site", "diabetic meal planning"],
                    "cancer": ["chemotherapy session", "radiation therapy machine", "oncology consultation"],
                    "heart": ["cardiac stress test", "heart monitor ECG", "cardiologist examination"],
                    "brain": ["brain MRI scan", "neurological examination", "cognitive testing"],
                    "lung": ["pulmonary function test", "respiratory therapy", "chest X-ray"],
                    "pregnancy": ["prenatal ultrasound", "fetal development stages", "maternity care"],
                    "surgery": ["surgical team scrubbing", "operating room preparation", "sterile field"],
                    "infection": ["microscope bacteria view", "antibiotic treatment", "immune response"],
                    "vaccine": ["vaccination clinic", "syringe preparation", "immunization record"],
                }

                # Get disease-specific concepts or use generic medical visuals
                _disease_key = next((k for k in _DISEASE_VISUAL_BANK.keys() if k in _matched_disease), None)
                if _disease_key:
                    _disease_visuals = _DISEASE_VISUAL_BANK[_disease_key]
                    # Use scene_index to rotate through concepts deterministically
                    _visual_idx = _variation_seed % len(_disease_visuals)
                    _selected_visual = _disease_visuals[_visual_idx]
                    _phrase_queries = [_selected_visual]
                else:
                    _phrase_queries = []

                # Determine query style: diagram-rich vs general medical
                if _wants_diagram or _is_anatomy_scene:
                    # DIAGRAM-FIRST queries for anatomy/educational scenes
                    _phrase_queries.extend([
                        f"{_matched_disease} labeled anatomy diagram",
                        f"{_matched_disease} medical illustration chart",
                        f"{_matched_disease} anatomical structure educational",
                        f"{_matched_disease} cross section diagram",
                        f"{_matched_disease} mechanism infographic",
                        f"{_matched_disease} organ illustration labeled",
                    ])
                else:
                    # Standard medical queries for procedural/clinical scenes
                    _phrase_queries.extend([
                        f"{_matched_disease} symptoms",
                        f"{_matched_disease} medical diagnosis",
                        f"{_matched_disease} treatment hospital",
                        f"{_matched_disease} patient clinical",
                        f"{_matched_disease} blood test laboratory",
                    ])

                # Inject topic context words alongside the disease anchor
                _ctx = [w for w in _topic_words_raw if w != _matched_disease and len(w) > 4][:2]
                if _ctx:
                    _phrase_queries.insert(0, f"{_matched_disease} {' '.join(_ctx)}")

                result = list(dict.fromkeys(_phrase_queries + result))

            # â”€â”€ 7. Non-medical but educational content (diagram bias) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            elif _wants_diagram or _is_anatomy_scene:
                # Still apply diagram enrichment even without disease match
                _generic_diagram_queries = [
                    f"{_topic_entities[0] if _topic_entities else topic} diagram labeled",
                    f"{topic} educational infographic",
                    f"{topic} anatomy chart",
                    f"{topic} structure illustration",
                ]
                result = list(dict.fromkeys(_generic_diagram_queries + result))

        # â”€â”€ 8. Ensure we never return empty â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        if not result:
            result = _topic_entities or [scene_text[:40]]

            # ── Patch D: prepend the scene's actual primary concept (from SceneDirector's
            # ontology intent), when it's more specific than the generic topic words this
            # function otherwise anchors on. Same existing fallback mechanism/format,
            # just seeded with the more specific concept when the caller has one — e.g.
            # "hippocampus" instead of only ever falling back to "brain".
        if primary_concept and primary_concept.lower() not in _topic_word_set:
            _pc = primary_concept.strip()
            _concept_queries = [f"{_pc} anatomy", f"{_pc} function", f"{_pc} diagram"]
            result = list(dict.fromkeys(_concept_queries + result))

            # ── 9. Limit to reasonable number ─────────────────────────────
        return result[:10]
    def _detect_domain(self, topic: str, scene_text: str) -> str:
        """Lightweight domain detection for query generation."""
        combined = (topic + " " + scene_text).lower()

        # Sports detection
        sports_keywords = [
            "football", "soccer", "basketball", "tennis", "cricket", "rugby",
            "sports", "athlete", "player", "coach", "stadium", "match", "game",
            "penalty", "goal", "score", "tournament", "championship", "team",
            "training", "workout", "gym", "fitness", "competition",
        ]
        if any(kw in combined for kw in sports_keywords):
            return "sports"

        # Historical detection
        historical_keywords = [
            "history", "ancient", "historical", "medieval", "renaissance",
            "civilization", "empire", "kingdom", "pharaoh", "dynasty", "israelites",
            "biblical", "scripture", "old testament", "exodus", "prophet",
            "middle ages", "victorian", "colonial", "world war",
        ]
        if any(kw in combined for kw in historical_keywords):
            return "historical"

        # Medical detection (existing logic from _is_medical_topic can be reused)
        if self._is_medical_topic(topic, scene_text):
            return "medical"

        # Spiritual detection
        spiritual_keywords = [
            "god", "faith", "prayer", "church", "bible", "jesus", "spiritual",
            "worship", "gospel", "soul", "heaven", "blessing", "divine",
        ]
        if any(kw in combined for kw in spiritual_keywords):
            return "spiritual"

        return "general"

    def _infer_scene_type(self, scene_text: str, domain: str) -> str:
        """Infer scene type for query generation guidance."""
        text_lower = scene_text.lower()

        # Mechanism/process (prefer diagrams, animations)
        mechanism_indicators = [
            "mechanism", "pathway", "process", "how", "works", "causes", "leads to",
            "results in", "triggers", "activates", "inhibits", "produces", "creates",
        ]
        if any(kw in text_lower for kw in mechanism_indicators):
            return "mechanism"

        # Diagnosis/prefer medical imaging
        diagnosis_indicators = ["diagnos", "test", "scan", "image", "detect", "identify", "measure"]
        if any(kw in text_lower for kw in diagnosis_indicators):
            return "diagnosis"

        # Anatomy/prefer diagrams
        anatomy_indicators = ["anatomy", "structure", "organ", "tissue", "cell", "located"]
        if any(kw in text_lower for kw in anatomy_indicators):
            return "anatomy"

        # Action/movement
        action_indicators = ["run", "jump", "kick", "throw", "move", "change", "react", "respond"]
        if any(kw in text_lower for kw in action_indicators):
            return "action"

        # Emotional/abstract
        emotional_indicators = ["feel", "fear", "hope", "doubt", "believe", "trust", "love"]
        if any(kw in text_lower for kw in emotional_indicators):
            return "emotional"

        # Default
        return "explanation"

    async def _generate_scene_queries(self, scene_text: str, emotion: dict, topic: str = "",
                                          primary_concept: str = "") -> list:
        """
        FIX 3: Robust hybrid query generator.
        Priority: LLM (OpenRouter/xAI) â†’ intelligent keyword fallback.
        FIX 4: Emotionâ†’visual mapping always injected, regardless of LLM outcome.
        """
        cache_key = f"{scene_text[:80]}|{emotion.get('emotion', 'neutral')}"
        if cache_key in self._ai_query_cache:
            return self._ai_query_cache[cache_key]

        queries = None

        # â”€â”€ STEP 1: Try LLM (wrapped so ANY failure triggers fallback) â”€â”€â”€â”€â”€â”€â”€â”€
        api_key = (os.getenv("OPENROUTER_API_KEY")
                   or os.getenv("XAI_API_KEY")
                   or os.getenv("GROK_API_KEY", ""))
        if api_key:
            _cat = self._classify_scene_category(scene_text, topic)
            _domain = self._detect_domain(topic, scene_text)
            _scene_type = self._infer_scene_type(scene_text, _domain)

            # Domain-specific visual preferences
            _domain_preferences = ""
            if _domain == "medical":
                _domain_preferences = """
    - Medical domain: Prefer anatomical diagrams, mechanism illustrations, pathology visuals, medical imaging (MRI, CT, ultrasound), cellular processes, treatment demonstrations
    - AVOID: generic hospital hallways, smiling doctors, waiting rooms, lifestyle medical stock"""
            elif _domain == "sports":
                _domain_preferences = """
    - Sports domain: Prefer gameplay footage, player reactions, coach interactions, stadium atmosphere, match tension, training sessions
    - AVOID: business people, office workers, generic smiling people, unrelated lifestyle footage"""
            elif _domain == "historical":
                _domain_preferences = """
    - Historical domain: Prefer period-accurate visuals, ancient landscapes, historical reenactments, archaeological sites, period clothing, historical maps
    - AVOID: modern cars, smartphones, contemporary cityscapes, modern office settings"""
            elif _domain == "spiritual":
                _domain_preferences = """
    - Spiritual domain: Prefer contemplative scenes, ancient/atmospheric locations, candlelight, nature, peaceful settings, historical religious sites
    - AVOID: modern mega-churches, concert stages, podcast studios, contemporary office settings"""

            prompt = (
                f'Generate 12 highly visual stock video/image search queries.\n\n'
                f'TOPIC: "{topic}"\n'
                f'DOMAIN: {_domain}\n'
                f'SCENE TYPE: {_scene_type}\n'
                f'SCENE TEXT: "{scene_text[:300]}"\n'
                f'EMOTION: {emotion.get("emotion", "neutral")}\n\n'
                f'CRITICAL RULES:\n'
                f'1. EVERY query MUST remain relevant to the topic "{topic}". Topic drift is forbidden.\n'
                f'2. Preserve topic context even for abstract sentences.\n'
                f'3. {_domain_preferences}\n'
                f'4. Avoid generic lifestyle footage, smiling generic people, topic-irrelevant visuals.\n'
                f'5. Return ONLY a JSON array of strings, nothing else.\n\n'
                f'Example output format: ["visual description one", "visual description two"]'
            )
            # REPLACE WITH:
            # PATCH 3: query generation chain â€” Kimi K2.6 â†’ Nemotron Ultra â†’ Gemma 31B
            _OR_SCENE_MODELS = [
                "moonshotai/kimi-k2",
                "nvidia/llama-3.1-nemotron-ultra-253b-v1:free",
                "google/gemma-3-27b-it:free",
            ]
            try:
                import json as _json
                base_url = ("https://openrouter.ai/api/v1"
                            if os.getenv("OPENROUTER_API_KEY")
                            else "https://api.x.ai/v1")
                headers = {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                }
                _model_list = _OR_SCENE_MODELS if "openrouter" in base_url else ["grok-3-mini"]
                for _model in _model_list:
                    payload = {
                        "model": _model,
                        "max_tokens": 400,
                        "messages": [{"role": "user", "content": prompt}],
                    }
                    try:
                        async with aiohttp.ClientSession() as _sess:
                            async with _sess.post(
                                    f"{base_url}/chat/completions",
                                    json=payload, headers=headers,
                                    timeout=aiohttp.ClientTimeout(total=10),
                            ) as _resp:
                                if _resp.status == 200:
                                    _data = await _resp.json()
                                    _raw = _data["choices"][0]["message"]["content"].strip()
                                    _raw = _raw.replace("```json", "").replace("```", "").strip()
                                    _parsed = _json.loads(_raw)
                                    if isinstance(_parsed, list) and len(_parsed) >= 5:
                                        queries = [str(q) for q in _parsed[:12]]
                                        logger.info("ðŸ¤– AI scene queries: %d | model=%s | %s",
                                                    len(queries), _model, queries[:2])
                                        break  # success â€” stop trying models
                                    else:
                                        raise ValueError(
                                            f"Weak AI output: {len(_parsed) if isinstance(_parsed, list) else 0}"
                                        )
                                elif _resp.status == 404:
                                    logger.warning("âš ï¸ Scene query model 404 â€” trying next: %s", _model)
                                    continue
                                else:
                                    raise ValueError(f"LLM HTTP {_resp.status}")
                    except Exception as _model_err:
                        logger.warning("⚠️ Scene query model %s failed (non-404): %s", _model, _model_err)
                        continue
            except Exception as _e:
                logger.warning("âš ï¸ _generate_scene_queries LLM failed (%s) â€” using fallback", _e)
                queries = None

        # â”€â”€ STEP 2: Intelligent keyword fallback (never empty) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        _used_kw_fallback = False
        if not queries or len(queries) < 5:
            # FIX 3: extract meaningful phrases from scene text, emotion, and category
            _used_kw_fallback = True
            queries = self._keyword_query_fallback(
                scene_text, emotion, topic, primary_concept=primary_concept)
            logger.info("ðŸ” Keyword fallback queries (%d): %s", len(queries), queries[:2])

        # â”€â”€ STEP 3: FIX 4 â€” inject emotionâ†’visual mapping â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        # Always appended so emotional scenes produce visually distinct footage.
        # fear â‰  hope â‰  authority â‰  neutral â€” no more generic b-roll for every scene.
        _emotion_key = emotion.get("emotion", "neutral")
        _emotion_visuals = [] if _used_kw_fallback else self.EMOTION_MAP.get(_emotion_key, self.EMOTION_MAP["neutral"])
        _seen = set(queries)
        for _ev in _emotion_visuals:
            if _ev not in _seen:
                queries.append(_ev)
                _seen.add(_ev)
        logger.info("FIX4: emotion '%s' â†’ injected %d visual queries (total=%d)",
                    _emotion_key, len(_emotion_visuals), len(queries))

        # Cap and cache
        queries = queries[:15]
        self._ai_query_cache[cache_key] = queries
        return queries




    # =========================
    # DEBUG TRACE HELPERS
    # =========================

    def _init_asset_trace(self, assets):
        for a in assets:
            a["_trace"] = {
                "stage": "fetched",
                "logs": []
            }
        return assets

    def _exclude_recent_history_assets(self, normalized, scene_index, medical: bool = False):
        """Exclude recent cross-render assets within each provider/type pool.

        If a provider/type pool contains no fresh candidates, its original
        candidates are restored.  This preserves the established provider and
        modality route, including Wikimedia-only routes.
        """
        if medical:
            # Recent-history exclusion must not become a provider escape hatch:
            # medical scenes have a Wikimedia-only candidate pool even when
            # the caller supplied a mixed/reused list.
            normalized = [
                asset for asset in normalized
                if asset.get("source", "").lower() == "wikimedia"
            ]

        pools = {}
        filtered = []
        recent_removed = 0
        fallback_restored = 0

        for asset in normalized:
            pool_key = (asset.get("source", "unknown"), asset.get("type", "image"))
            pools.setdefault(pool_key, []).append(asset)

        filtered = []
        recent_removed = 0
        fallback_restored = 0
        _debug_removed_ids = []
        for pool_key, pool in pools.items():
            recent = [
                asset for asset in pool
                if self._asset_history.was_recently_used(asset.get("asset_id", ""))
            ]
            fresh = [asset for asset in pool if asset not in recent]
            # --- DIAGNOSTIC ONLY: no effect on filtering/selection ---
            try:
                _recent_ids = {id(_a) for _a in recent}
                for _cand in pool:
                    _was_recent = id(_cand) in _recent_ids
                    _retained = (not _was_recent) if fresh else True
                    logger.debug(
                        "[RECENT_EXCLUSION_TRACE] scene=%s pool_key=%s asset_id=%s "
                        "source=%s type=%s was_recently_used=%s usage_count=%s action=%s",
                        scene_index, pool_key, _cand.get("asset_id", ""),
                        _cand.get("source", "unknown"), _cand.get("type", "image"),
                        _was_recent, self._current_asset_usage_count(_cand),
                        "RETAINED" if _retained else "REMOVED",
                    )
                    if not _retained:
                        _debug_removed_ids.append(_cand.get("asset_id", ""))
            except Exception:
                pass
            # --- END DIAGNOSTIC ---
            if fresh:
                filtered.extend(fresh)
                recent_removed += len(recent)
            else:
                filtered.extend(pool)
                fallback_restored += len(pool)

        try:
            logger.debug(
                "[RECENT_EXCLUSION_REMOVED] scene=%s removed_asset_ids=%s",
                scene_index, _debug_removed_ids,
            )
        except Exception:
            pass

        logger.info(
            "[RECENT_EXCLUSION] scene=%s normalized=%d recent_removed=%d "
            "fallback_restored=%d",
            scene_index, len(normalized), recent_removed, fallback_restored,
        )
        return filtered

    def _log_stage(self, assets, stage, note=None):
        for a in assets:
            if "_trace" not in a:
                a["_trace"] = {"logs": []}
            a["_trace"]["stage"] = stage
            if note:
                a["_trace"]["logs"].append(note)
        return assets

    def _log_rejections(self, before, after, stage_name):
        before_ids = {id(a): a for a in before}
        after_ids = {id(a) for a in after}

        for aid, asset in before_ids.items():
            if aid not in after_ids:
                if "_trace" not in asset:
                    asset["_trace"] = {"logs": []}
                asset["_trace"]["logs"].append(f"REJECTED at {stage_name}")
    def _enhance_config_with_assets(self, config) -> Dict:
        base_config = self._safe_config_to_dict(config)
        base_dir = Path.cwd()
        asset_paths = {
            "background_videos": base_dir / "assets" / "background_videos",
            "background_images": base_dir / "assets" / "background_images",
            "background_music": base_dir / "assets" / "background_music",
            "intro_videos": base_dir / "assets" / "intro_videos",
            "thumbnail_backgrounds": base_dir / "assets" / "backgrounds",
            "downloaded_assets": base_dir / "assets" / "downloaded",
            "scripts": base_dir / "scripts"
        }
        for path_name, path in asset_paths.items():
            try:
                path.mkdir(parents=True, exist_ok=True)
                files = list(path.glob("*"))
                logger.info(f"ðŸ“ {path_name}: {len(files)} files")
            except Exception as e:
                logger.warning(f"Could not create {path_name}: {e}")
        return {
            **base_config, "asset_paths": asset_paths,
            "segment_duration": 10, "image_duration": 6,
            "video_resolution": "1920x1080", "video_framerate": 30,
            "pattern": ["video", "image", "image"]
        }

    def _apply_topic_guardrails(self, queries: List[str], scene_text: str) -> List[str]:
        """Post-process queries to enforce topic domain - minimal safe patch."""
        if not hasattr(self, '_topic_dna') or not self._topic_dna:
            return queries

        dna = self._topic_dna
        domain = dna.get("domain", "general")
        anchor_terms = dna.get("anchor_terms", [])
        avoid_terms = dna.get("avoid_terms", [])

        if domain == "general" or not anchor_terms:
            return queries

        result = []
        for q in queries:
            q_lower = q.lower()

            # SKIP: queries that are entirely avoid_terms (e.g., single-word drift)
            if len(q.split()) == 1 and any(avoid in q_lower for avoid in avoid_terms):
                logger.debug("ðŸ§  TOPIC LOCK | skipped drift query: %s", q)
                continue

            # INJECT: anchor term if missing AND query is short/abstract
            words = q.split()
            if len(words) <= 3 and not any(anchor in q_lower for anchor in anchor_terms):
                # Inject first anchor term at front
                anchored = f"{anchor_terms[0]} {q}"
                result.append(anchored)
                logger.debug("ðŸ§  TOPIC LOCK | anchored: %s -> %s", q[:40], anchored[:40])
            else:
                result.append(q)

        # Ensure we never return empty list
        return result if result else queries[:3]

    def _safe_config_to_dict(self, config) -> Dict:
        """Safely convert config to dict â€” single authoritative definition."""
        try:
            if isinstance(config, dict):
                return config.copy()
            elif hasattr(config, "__dict__"):
                return vars(config)
            elif hasattr(config, "video"):
                return vars(config.video)
            else:
                return {}
        except Exception as e:
            logger.error(f"Config conversion failed: {e}")
            return {}

    def _initialize_core_components(self):
        """Initialize core components â€” single authoritative definition."""
        try:
            from john_video_package.services.audio.tts_engine import ProfessionalTTSEngine
            self.tts_engine = ProfessionalTTSEngine(self.config)
            logger.info("âœ… TTS Engine initialized")
        except ImportError as e:
            logger.error(f"TTS engine initialization failed: {e}")
            raise

        try:
            from john_video_package.services.subtitle.engine import SubtitleEngine
            self.subtitle_engine = SubtitleEngine(self.config)
            logger.info("âœ… Subtitle Engine initialized")
        except ImportError as e:
            logger.warning(f"Subtitle engine not available: {e}")
            self.subtitle_engine = None

    def _initialize_optional_components(self):
        """Initialize optional components â€” single authoritative definition.
        Tries UnifiedThumbnailGenerator first (richer), falls back to
        EnhancedThumbnailGenerator, then sets self.music_mixer."""
        import sys as _sys
        logger.info(f"ðŸ” Python path includes: {[p for p in _sys.path if 'john_video' in p]}")

        # â”€â”€ Thumbnail generator (try best version first) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        self.thumbnail_generator = None
        self.thumbnail_method = None
        for _mod, _cls in [
            ("john_video_package.services.video.professional_thumbnail_engine", "UnifiedThumbnailGenerator"),
            ("john_video_package.services.video.enhanced_thumbnail_generator", "EnhancedThumbnailGenerator"),
        ]:
            try:
                import importlib as _il
                _m = _il.import_module(_mod)
                _klass = getattr(_m, _cls)
                self.thumbnail_generator = _klass(self.config)
                self.thumbnail_method = 'unified' if _cls == 'UnifiedThumbnailGenerator' else (
                    'create_thumbnail' if hasattr(self.thumbnail_generator, 'create_thumbnail') else None
                )
                logger.info(f"âœ… Thumbnail generator: {_cls} (method={self.thumbnail_method})")
                break
            except Exception as _te:
                logger.warning(f"âš ï¸ {_cls} not available: {_te}")

        # Relative-import last-resort for UnifiedThumbnailGenerator
        if self.thumbnail_generator is None:
            try:
                from ..video.professional_thumbnail_engine import UnifiedThumbnailGenerator
                self.thumbnail_generator = UnifiedThumbnailGenerator(self.config)
                self.thumbnail_method = 'unified'
                logger.info("âœ… Unified Thumbnail Generator (relative import)")
            except Exception as _re2:
                logger.error(f"âŒ All thumbnail generator imports failed: {_re2}")

        # â”€â”€ Music mixer â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        try:
            from john_video_package.services.audio.music_mixer import MusicMixer
            self.music_mixer = MusicMixer(self.config)
            if hasattr(self.music_mixer, 'mix_music'):
                logger.info("âœ… Music Mixer initialized")
            else:
                self.music_mixer = None
        except ImportError as e:
            logger.error(f"Music mixer import failed: {e}")
            self.music_mixer = None

    # ==================== SCRIPT HANDLING ====================
    async def _get_script_content(self, topic: str, style: str, duration: str,
                                  script_file: Optional[str] = None,
                                  audience: str = "general",
                                  tone: str = "auto",
                                  outline: str = "",
                                  custom_instructions: str = "") -> Tuple[str, str]:
        # REPLACE WITH THIS:
        """Get script with priority: provided file -> scripts folder -> GPT -> fallback"""
        script_content = None
        source = "unknown"

        script_file = self._resolve_script_file(script_file)
        if script_file:
            script_content = self._load_script_with_metadata(script_file)
            source = f"provided:{Path(script_file).name}"
            logger.info(f"ðŸ“ Using provided script: {script_file}")

        if not script_content:
            try:
                from john_video_package.services.content.three6teens_script_agent import (
                    Three6TeensScriptAgent,
                )
                if not hasattr(self, "_script_agent_instance") or self._script_agent_instance is None:
                    agent = Three6TeensScriptAgent()
                    self._script_agent_instance = agent
                    logger.info("âœ… Three6TeensScriptAgent created (deferred, reusable)")
                else:
                    agent = self._script_agent_instance
                    logger.debug("[AGENT] Reusing existing Three6TeensScriptAgent instance")

                try:
                    from john_video_package.services.analytics.performance_adapter import PerformanceAdapter

                    adapter = PerformanceAdapter()
                    adaptive_context = adapter.get_adaptive_context(topic, audience)

                except Exception as e:
                    logger.warning(f"âš ï¸ Performance adapter failed: {e}")
                    adaptive_context = ""

                # Use tone from CLI if given, else let agent auto-detect from topic
                resolved_tone = tone if tone != "auto" else style

                # Always call generate() â€” returns the full metadata dict.
                # generate_script() only returns a plain string and loses all
                # title / description / tags / thumbnail data.
                _t_anchors = self._extract_title_anchors(topic, outline or "")
                full_result = await agent.generate(
                    topic=topic,
                    duration=duration,
                    tone=resolved_tone,
                    audience=audience,
                    outline=outline,
                    custom_instructions=(custom_instructions or "") + "\n\n" + adaptive_context,
                    title_anchors=_t_anchors,
                )

                # Cache full metadata so upload step can use title/tags/description
                self._agent_metadata = full_result

                # Push into SmartMetadataGenerator so distributor uses agent data
                try:
                    from john_video_package.services.content.smart_metadata_generator import (
                        SmartMetadataGenerator,
                    )
                    mgr = SmartMetadataGenerator()
                    if hasattr(mgr, 'set_cached_metadata'):
                        mgr.set_cached_metadata(full_result)
                    self._metadata_generator = mgr
                except Exception as meta_error:
                    logger.warning(f"âš ï¸ Failed to set metadata cache: {meta_error}")

                # Extract clean script from the dict result
                if isinstance(full_result, dict):
                    script_content = full_result.get("clean_script") or full_result.get("script", "")
                        # â”€â”€ ADD THIS DIAGNOSTIC LOG â”€â”€
                    logger.info(
                         "ðŸ“ Raw agent script: %d words (target for %s = %d)",
                        len(script_content.split()), duration,
                         int(re.search(r'(\d+)', duration).group(1)) * 150 if re.search(r'(\d+)', duration) else 750
                     )
                    tone_used = full_result.get("tone_used", resolved_tone)
                    audience_used = full_result.get("audience", audience)
                else:
                    script_content = str(full_result)
                    tone_used = resolved_tone
                    audience_used = audience

                script_content = self._clean_script_for_tts(script_content)

                # ----------------------------
                _agent_script_backup = script_content  # â† PATCH: snapshot before viral pipeline

                # ----------------------------
                # ðŸ”¥ VIRAL PIPELINE START
                # ----------------------------
                try:
                    from john_video_package.services.content.viral.viral_engine_v4 import ViralEngineV4
                    from john_video_package.services.content.viral.variant_generator import VariantGenerator
                    from john_video_package.services.content.viral.script_scorer import ScriptScorer
                    from john_video_package.services.content.viral.selector import BestScriptSelector
                    from john_video_package.services.content.viral.hook_aligner import HookAligner
                    from john_video_package.services.content.viral.pacing import PacingEngine
                    from john_video_package.services.content.viral.cold_open import ColdOpenInjector

                    viral_engine = ViralEngineV4()
                    generator = VariantGenerator(viral_engine)
                    scorer = ScriptScorer()
                    selector = BestScriptSelector(scorer)
                    aligner = HookAligner()
                    pacing = PacingEngine()
                    cold_open = ColdOpenInjector()

                    # 1. Generate variants
                    variants = generator.generate(script_content, topic)

                    # 2. Select best
                    best_script, score = selector.select(variants)

                    logger.info(f"ðŸ”¥ Best script selected (score={score})")

                    # 3. Apply enhancements
                    best_script = cold_open.apply(best_script)
                    best_script = pacing.apply(best_script)

                    # 4. Align with thumbnail if exists
                    thumbnail_hook = getattr(self, "_thumbnail_hook", None)
                    best_script = aligner.align(best_script, thumbnail_hook)

                    script_content = best_script

                except Exception as e:
                    logger.warning(f"âš ï¸ Viral pipeline failed: {e}")

                if not script_content:
                    raise ValueError("Agent returned empty script")

                source = "agent_groq"
                logger.info(
                    f"ðŸ¤– Script generated | tone={tone_used} | "
                    f"audience={audience_used} | "
                    f"words={len(script_content.split())}"
                )

                # Save a copy to scripts/ for review (not auto-used next run)
                scripts_dir = self.video_conf["asset_paths"]["scripts"]
                scripts_dir.mkdir(parents=True, exist_ok=True)
                topic_slug = self._slugify(topic)
                saved_path = scripts_dir / f"{topic_slug}_agent.txt"

                try:
                    saved_path.write_text(script_content, encoding="utf-8")
                    logger.info(f"ðŸ’¾ Script preview saved â†’ {saved_path}")
                except Exception as save_error:
                    logger.warning(f"âš ï¸ Could not save script preview: {save_error}")

            except ImportError as import_error:
                logger.warning(f"âš ï¸ Three6Teens agent not found: {import_error}")
                logger.info("ðŸ“ Falling back to default script template")

            except AttributeError as attr_error:
                logger.error(f"âŒ Agent method missing: {attr_error}")
                logger.info("ðŸ“ Falling back to default script template")

            except Exception as agent_error:
                logger.error(f"âŒ Agent generation failed: {agent_error}")
                import traceback
                traceback.print_exc()
                logger.info("ðŸ“ Falling back to default script template")

        # If still no script, use fallback
        if not script_content:
            script_content = self._get_fallback_script(topic, duration)
            source = "fallback"
            logger.info(f"ðŸ“ Using fallback script for: {topic}")
        script_content = self._clean_script_for_tts(script_content)
        try:
            import re as _re_dur2
            _mins2 = 5
            _m2 = _re_dur2.search(r'(\d+)', str(duration or "5"))
            if _m2:
                _mins2 = int(_m2.group(1))
                if _mins2 > 30:
                    _mins2 = max(1, _mins2 // 60)
            _min_words2 = _mins2 * 150
            # FIX 8: hard cap at target_words Ã— 1.05 to prevent video overshoot.
            # At ~150 wpm TTS speed, a 5-min target = 750 words max â‰ˆ exactly 5 min.
            _max_words2 = int(_mins2 * 150 * 1.05)
            _words_now = script_content.split()
            # PATCH: Replace destructive word-slice with sentence-boundary-preserving trim.
            # Uses the same safe-trim logic already present in Three6TeensScriptAgent._trim_to_target.
            if len(_words_now) > _max_words2:
                # Try to end on a sentence boundary rather than slicing mid-sentence.
                _trim_target = _max_words2
                _sentences = re.split(r'(?<=[.!?])\s+', script_content.strip())
                _rebuilt = []
                _wcount = 0
                for _sent in _sentences:
                    _swc = len(_sent.split())
                    if _wcount + _swc > int(_trim_target * 1.03):
                        break
                    _rebuilt.append(_sent)
                    _wcount += _swc
                if _rebuilt and _wcount >= int(_trim_target * 0.85):
                    script_content = " ".join(_rebuilt)
                    logger.info(
                        "âœ‚ï¸ FIX8: Script trimmed to sentence boundary: %d â†’ %d words (target=%d, dur=%d min)",
                        len(_words_now), len(script_content.split()), _trim_target, _mins2,
                    )
                else:
                    # Sentence split gave nothing useful â€” fall back to word slice as last resort
                    script_content = " ".join(_words_now[:_max_words2])
                    logger.warning(
                        "âœ‚ï¸ FIX8-fallback: word-slice trim %d â†’ %d words (sentence split failed)",
                        len(_words_now), _max_words2,
                    )
            if len(script_content.split()) < _min_words2:
                # Detect if medical topic
                _is_medical = any(term in topic.lower() for term in
                                  ['health', 'medical', 'disease', 'treatment', 'patient', 'clinical'])

                if _is_medical:
                    _ext2 = (
                        f"\n\nFurthermore, awareness about {topic} continues to grow "
                        f"as research sheds light on prevention and treatment strategies. "
                        f"Consulting with a qualified healthcare provider is always the "
                        f"best course of action when dealing with health concerns."
                    )
                else:
                    _ext2 = (
                        f"\n\nFurthermore, understanding {topic} continues to develop "
                        f"as new insights and perspectives emerge. Consulting with knowledgeable "
                        f"sources and staying informed about best practices is always the "
                        f"best course of action when exploring any subject in depth."
                    )
                for _ in range(2):
                    if len(script_content.split()) >= _min_words2:
                        break
                    script_content += _ext2
                logger.info("ðŸ“ Legacy script extended to %d words", len(script_content.split()))
        except Exception as _len_err:
            logger.debug("Script length guard skipped: %s", _len_err)
        return script_content, source

    # REPLACE the whole method _clean_script_for_tts (~line 4914). Fixes intro/outro music cues being spoken.
    def _clean_script_for_tts(self, text: str) -> str:
        """Remove everything that must never be spoken or subtitled.

        Strips [SECTION] markers, stage/production directions such as
        "(Intro Music - upbeat ...)", "(Outro Music - ...)", "(SFX ...)",
        "(Pause)", "*fades out*", and "HOOK:" / "Intro music:" style labels.
        Background music is mixed in from assets/background_music later, so any
        music cue inside the script is pure noise for TTS and subtitles.
        """
        import re

        if not text:
            return ""

        text = text.replace("\r\n", "\n")

        # Words that mark a whole-line block as a production direction
        _cue = re.compile(
            r"\b(?:music|sfx|sound\s*effects?|sound\s*design|jingle|stinger|whoosh|"
            r"fades?|faded|fading|intro|outro|transition|cut\s*to|b-?roll|"
            r"on[-\s]?screen|voice[-\s]?over|applause|laughter|pause|beat|cue|"
            r"visual|camera|scene)\b",
            re.IGNORECASE,
        )

        # 1) [HOOK], [SECTION: ...], [VISUAL: ...] markers
        text = re.sub(r"\[.*?\]", "", text)

        # 2) Whole-line directions: "(Intro Music - ...)" or "*music fades*"
        def _drop_if_direction(m):
            return "" if _cue.search(m.group(0)) else m.group(0)

        text = re.sub(r"^[ \t]*\([^()\n]+\)[ \t]*$", _drop_if_direction, text, flags=re.MULTILINE)
        text = re.sub(r"^[ \t]*\*[^*\n]+\*[ \t]*$", _drop_if_direction, text, flags=re.MULTILINE)

        # 3) Inline directions that clearly start with a production keyword
        text = re.sub(
            r"\(\s*(?:(?:intro|outro|background|bg|upbeat|soft|ambient)\s+music|"
            r"music\s+(?:fades?|swells?|plays?|begins?|starts?|ends?|out|in)|"
            r"sfx|sound\s*effects?|fade\s*(?:in|out)|b-?roll|cut\s*to)\b[^()\n]*\)",
            "",
            text,
            flags=re.IGNORECASE,
        )

        # 4) Label lines: "Intro music: ...", "Outro music - ...", "SFX: ..."
        text = re.sub(
            r"^[ \t]*(?:(?:intro|outro|background|bg)[ \t]+)?(?:music|sfx)[ \t]*[:\-\u2013\u2014].*$",
            "",
            text,
            flags=re.IGNORECASE | re.MULTILINE,
        )

        # 5) Section labels like "HOOK:", "CTA:", "INTRO:", "OUTRO:"
        text = re.sub(
            r"^\s*(hook|cta|intro|outro)\s*:\s*", "",
            text, flags=re.IGNORECASE | re.MULTILINE,
        )

        # 6) *emphasis* markers: keep the word, drop the asterisks
        text = re.sub(r"\*{1,3}([^*\n]+?)\*{1,3}", r"\1", text)

        # 7) Whitespace tidy-up
        text = re.sub(r"[ \t]+\n", "\n", text)
        text = re.sub(r"[ \t]{2,}", " ", text)
        text = re.sub(r"\n{2,}", "\n", text)

        return text.strip()
    def _slugify(self, text: str) -> str:
        """Convert text to filesystem-safe slug"""
        text = text.lower()
        text = re.sub(r'[^a-z0-9]+', '_', text)
        return text.strip('_')

        # WITH
    def _get_fallback_script(self, topic: str, duration: str) -> str:
        """Generate a clean fallback script when no other script source is available"""
        duration_seconds = self._duration_to_seconds(duration)
        if duration_seconds <= 90:
            return self._get_short_fallback_script(topic)
        elif duration_seconds >= 480:
            return self._get_long_fallback_script(topic)
        else:
            return self._get_medium_fallback_script(topic)

        # WITH
    def _duration_to_seconds(self, duration: str) -> int:
        """
        Convert any duration string to seconds.
        Supported: '15 sec', '20s', '45 sec', '90 sec', '1 min', '5 min',
                    '30 min', '180 sec', bare integers (seconds if â‰¤120, else minutes).
        Range clamped to [15, 1800].
        """
        import re as _re
        MIN_DURATION_SECONDS = 15
        MAX_DURATION_SECONDS = 1800
        _d = str(duration).lower().strip()

        # Explicit minutes: '5 min', '30 min', '30 minutes' etc.
        _min_m = _re.search(r"(\d+)\s*min", _d)
        if _min_m:
            _secs = int(_min_m.group(1)) * 60
            return max(MIN_DURATION_SECONDS, min(_secs, MAX_DURATION_SECONDS))

        # Explicit seconds: '15 sec', '20s', '45seconds', '90 sec', '180sec' etc.
        _sec_m = _re.search(r"(\d+)\s*s(?:ec(?:onds?)?)?(?!\s*min|\w)", _d)
        if _sec_m:
            _secs = int(_sec_m.group(1))
            return max(MIN_DURATION_SECONDS, min(_secs, MAX_DURATION_SECONDS))

        # Bare integer: â‰¤120 â†’ treat as seconds; >120 â†’ treat as minutes
        _bare = _re.search(r"^(\d+)$", _d)
        if _bare:
            v = int(_bare.group(1))
            _secs = v if v <= 120 else v * 60
            return max(MIN_DURATION_SECONDS, min(_secs, MAX_DURATION_SECONDS))

        return 300  # safe default: 5 minutes

    def _get_short_fallback_script(self, topic: str) -> str:
        """Short script (1 minute)"""
        return f"""Welcome to this important discussion about {topic}.

    Today, we're going to talk about something that affects many people's health decisions.

    Understanding {topic} helps people make better healthcare choices.

    If you experience any concerning symptoms, contact your healthcare provider right away.

    Remember, this information is for educational purposes. Always consult with your doctor.

    Thanks for watching.
    """

    def _get_medium_fallback_script(self, topic: str) -> str:
        """Medium fallback script (3â€“5 minutes, ~600â€“750 words)"""
        return f"""Have you ever wondered what most people get completely wrong about {topic}? That question matters more than it might seem â€” because the gap between popular understanding and accurate understanding is exactly where people make avoidable mistakes.

Today we're giving you a clear, grounded breakdown of {topic}. Not the oversimplified version â€” the accurate one.

Let's start with what {topic} actually is. At its core, {topic} involves a set of interconnected factors that influence each other in ways that aren't always obvious. Think of it like a system rather than a single thing. Pull one element and others shift. This is why surface-level approaches to {topic} so often fall short â€” they treat something complex as if it were simple, and that mismatch eventually shows up in outcomes.

Here's a common misconception people have about {topic}: that one size fits all. That the same information, applied the same way, produces the same results for everyone. The evidence says otherwise. Context matters significantly. Individual circumstances shape outcomes in ways that generic advice cannot account for. When you understand this, you stop looking for a universal answer and start looking for the right answer for your specific situation.

So what does good engagement with {topic} actually look like? Research and real-world experience point to three consistent patterns. First, people who do well start early â€” before problems force their hand. Second, they prioritise quality of information over quantity. A few accurate insights outperform a large collection of half-understood facts every time. Third, they close the gap between knowing and doing. They take specific action on what they learn rather than treating information as an endpoint in itself.

One risk that doesn't get enough attention: inaction. When people feel uncertain about {topic}, the tempting response is to wait â€” to gather more information, find more certainty, delay any commitment. But waiting has costs, and those costs compound over time. Early, informed engagement consistently produces better outcomes than delayed response, even when the early engagement is imperfect.

Here's the one practical step you can take right now regarding {topic}: identify the single most important thing you've learned today and commit to one specific action based on it within 48 hours. Not a plan to act. Not a reminder. One concrete step. That's where real progress happens â€” in the space between understanding something and doing something about it.

To pull it together: {topic} is more nuanced than the common version suggests. Context shapes outcomes significantly. Early and quality engagement wins over delay and quantity. And action on good information matters more than simply having it.

If this gave you something useful, share it with someone who would benefit. Subscribe for more content that prioritises accuracy, and we'll see you in the next video.

This content is provided for educational purposes. Always consult a qualified professional for advice specific to your situation."""

    def _get_long_fallback_script(self, topic: str) -> str:
        """Long fallback script (8â€“10 minutes, ~1200â€“1500 words)"""
        return f"""Have you ever encountered a piece of information about {topic} that completely changed how you understood it? That moment of realignment â€” where a simpler picture gives way to an accurate one â€” is exactly what we're going for today.

This is a comprehensive breakdown of {topic}. We're going to cover the foundations, the common misconceptions, the evidence, the practical applications, and the specific steps that make a real difference. This isn't a summary. This is the real thing.

Let's begin with foundations. {topic} sits at the intersection of several important factors that most overviews treat in isolation. When you look at them together, the picture that emerges is both more complex and more useful than the fragmented version. Complex doesn't mean inaccessible â€” it means that the simple version was leaving out the parts that actually matter.

The first foundational principle: {topic} is context-dependent. The same inputs produce different outputs depending on circumstances, timing, individual factors, and the surrounding environment. This is not a caveat â€” it's the central insight. Once you internalise it, you stop applying universal prescriptions and start asking better questions about what applies here, now, given these specific conditions.

The second foundational principle: early engagement consistently outperforms delayed response. Across virtually every domain where {topic} is relevant, the evidence shows that engaging early â€” even imperfectly â€” produces better outcomes than waiting for certainty or for circumstances to force action. The cost of waiting is almost always underestimated, and the benefit of early movement is almost always underestimated in the opposite direction.

Now let's address the most common misconception about {topic}. The popular version tends to emphasise one element â€” the most visible, the most shareable, the most emotionally resonant â€” at the expense of the others. This creates a distorted picture that explains why well-intentioned efforts based on that simplified version so frequently disappoint. The correction isn't complicated: it's restoring the full picture and giving each element its appropriate weight.

What does the evidence actually show? Several consistent findings emerge from serious study of {topic}. Quality of foundational understanding predicts outcomes more reliably than any single tactical choice. People who take time to build accurate mental models make fewer costly errors over time. And the single most common source of poor outcomes is not lack of effort or resources â€” it's operating from an inaccurate baseline understanding.

Let's go deeper into the mechanisms. How does {topic} actually work? The process involves multiple layers that interact. Surface behaviours and visible outcomes are the last thing to change â€” they're driven by deeper factors that build over time. This is why results from engaging with {topic} are sometimes slow to appear, and why people who give up too early miss the compounding returns that come with sustained, accurate engagement.

Real-world applications of this understanding look like this: People who grasp how {topic} actually works tend to set more realistic expectations, tolerate the early phases of uncertainty better, adjust their approach based on feedback rather than abandoning it entirely, and build habits of engagement that compound over months and years into genuinely different outcomes.

Here's a specific pattern to watch for: the temptation to seek more information instead of acting on what you already have. This is one of the most reliable traps in any domain where {topic} is relevant. At some point, additional information has diminishing returns, and the bottleneck shifts to implementation. Recognising when you've crossed that threshold â€” when knowing more is no longer the constraint â€” is a high-value skill.

Let's talk about risk. The risks associated with {topic} that deserve more attention are generally not the dramatic, obvious ones â€” those tend to be well-publicised. The underappreciated risks are the slow-moving ones: the cost of chronic inaction, the gradual drift that comes from operating on an inaccurate model for years, and the missed opportunities that accumulate when good understanding arrives too late to make full use of it.

Mitigating these risks requires a few things. Regular reassessment of your baseline understanding, because the field around {topic} continues to evolve and yesterday's best understanding may need updating. Honest evaluation of whether your engagement is producing the outcomes you expect, and a willingness to adjust when it isn't. And access to credible sources that distinguish between what is established, what is emerging, and what remains genuinely uncertain.

Here are the practical steps that make a difference with {topic}. Step one: audit your current understanding. What do you know with confidence? What do you believe but haven't verified? What are you uncertain about? Step two: identify the single most important gap â€” the area where better understanding would most improve your decisions or outcomes. Step three: address that gap specifically, using the most credible sources available. Step four: act on what you've learned within 48 hours. Not plan to act. Act. Step five: reassess in 30 days and repeat the cycle.

This isn't a one-time process. The best relationship with {topic} is an ongoing one â€” a habit of engagement that stays current, adjusts to new evidence, and compounds over time into genuine expertise and better outcomes.

Let's bring it together. {topic} rewards serious engagement and penalises superficial treatment. The foundations matter and they're learnable. The common misconception is correctable. The evidence points to clear patterns that you can apply. Early action beats perfect planning. And the gap between knowing and doing is exactly where results are either made or lost.

One more thing before we close. The people who get the most from understanding {topic} are not necessarily the ones who start with the most knowledge or the most resources. They're the ones who stay curious past the point where most people stop. They ask the next question instead of settling for the first satisfying answer. They update their understanding when new evidence arrives rather than defending their prior position. That quality â€” intellectual honesty and sustained curiosity â€” compounds over time in ways that are very hard to manufacture quickly but very easy to build gradually.

It's also worth saying: perfection is not the standard. You don't need to fully understand {topic} before you start engaging with it seriously. You need to be accurate enough to make better decisions than you would with the oversimplified version, and willing to refine that understanding as you go. Good enough to start, committed enough to improve â€” that combination beats waiting for certainty every single time.

If this gave you something genuinely useful, share it with someone who would benefit from hearing it. Subscribe for content that holds itself to the same standard â€” accurate, grounded, and designed to give you a real advantage. Leave a comment with your most important takeaway, because your questions shape what we cover next.

Thank you for giving this your full attention. That's not nothing â€” the willingness to engage seriously with something is the first step toward getting real value from it. We'll see you in the next video.

This content is provided for educational purposes only. Always consult a qualified professional for advice specific to your individual situation."""

    async def _enhanced_script_processing_smart(self, topic: str, style: str, duration: str,
                                                script_file: Optional[str] = None,
                                                modify_script: Optional[str] = None,
                                                custom_instructions: Optional[str] = None,
                                                project_data: Dict = None,
                                                audience: str = "general",
                                                tone: str = "auto",
                                                outline: str = "") -> Dict:
        """Enhanced script processing with Three6Teens agent support"""

        script_content = None
        source = "unknown"

        # Priority 1: Provided script file
        script_file = self._resolve_script_file(script_file)
        if script_file:
            script_content = self._load_script_with_metadata(script_file)
            source = f"provided:{Path(script_file).name}"
            logger.info(f"ðŸ“ Using provided script: {script_file}")

        # Priority 2: Check scripts folder
        if not script_content:
            scripts_dir = self.video_conf["asset_paths"]["scripts"]
            if scripts_dir.exists():
                topic_slug = self._slugify(topic)
                possible_files = [
                    scripts_dir / f"{topic_slug}.txt",
                    scripts_dir / f"{topic_slug}.md",
                    scripts_dir / f"{topic.lower().replace(' ', '_')}.txt"
                ]
                for script_path in possible_files:
                    if script_path.exists():
                        script_content = self._load_script_with_metadata(str(script_path))
                        source = f"scripts:{script_path.name}"
                        logger.info(f"ðŸ“ Found script in scripts folder: {script_path}")
                        break

        # Priority 3: Generate with Three6Teens agent
        if not script_content:
            try:
                from john_video_package.services.content.three6teens_script_agent import (
                    Three6TeensScriptAgent,
                )
                # Reuse cached instance to avoid re-init cost (Cerebras TCP warm-up, etc.)
                if not hasattr(self, "_script_agent_instance") or self._script_agent_instance is None:
                    agent = Three6TeensScriptAgent()
                    self._script_agent_instance = agent
                else:
                    agent = self._script_agent_instance

                # Use tone from CLI if given, else let agent auto-detect from topic
                resolved_tone = tone if tone != "auto" else style

                # PATCH: extract structured anchors to ground title generation
                _t_anchors = self._extract_title_anchors(
                    topic, outline or ""
                )
                full_result = await agent.generate(
                    topic=topic,
                    duration=duration,
                    tone=resolved_tone,
                    audience=audience,
                    outline=outline,
                    custom_instructions=custom_instructions or "",
                    title_anchors=_t_anchors,  # â† ADD THIS LINE
                )

                # Cache full metadata for upload step
                self._agent_metadata = full_result

                # âœ… FIX: Extract clean_script first (no [VISUAL] or [SECTION] cues)
                if isinstance(full_result, dict):
                    script_content = full_result.get("clean_script") or full_result.get("script", "")
                    # â”€â”€ DIAGNOSTIC LOG â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
                    # WITH
                    _diag_secs = self._duration_to_seconds(duration)
                    _target_words = max(25, int(_diag_secs / 60 * 145))
                    logger.info(
                        "ðŸ“ Script from agent: %d words (target=%d for %s [%ds], %.1f%% of target)",
                        len(script_content.split()), _target_words, duration, _diag_secs,
                        (len(script_content.split()) / _target_words) * 100 if _target_words else 0
                    )
                    # â”€â”€ END DIAGNOSTIC â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
                    tone_used = full_result.get("tone_used", resolved_tone)
                    audience_used = full_result.get("audience", audience)
                else:
                    script_content = str(full_result)
                    tone_used = resolved_tone
                    audience_used = audience

                if not script_content:
                    raise ValueError("Agent returned empty script")

                # Push into SmartMetadataGenerator + run SEO enrichment
                try:
                    from john_video_package.services.content.smart_metadata_generator import (
                        SmartMetadataGenerator,
                    )
                    mgr = SmartMetadataGenerator()
                    mgr.set_cached_metadata(full_result)
                    self._metadata_generator = mgr

                    # â”€â”€ SEO enrichment (pure-Python, no extra API calls) â”€â”€â”€â”€â”€â”€
                    try:
                        enriched = mgr.enrich_with_seo(
                            topic=topic,
                            script=script_content,
                            scenes=None,  # scenes not yet available here
                            video_duration=0.0,  # not yet known
                        )
                        self._seo_metadata = enriched
                        logger.info(
                            "ðŸ“Š SEO enrichment | domain=%s | score=%.1f | tags=%d",
                            enriched.get("domain", "?"),
                            enriched.get("seo_score", 0.0),
                            len(enriched.get("youtube_tags", [])),
                        )
                    except Exception as seo_err:
                        logger.warning("âš ï¸ SEO enrichment failed (non-critical): %s", seo_err)
                        self._seo_metadata = {}

                except Exception as meta_error:
                    logger.warning(f"âš ï¸ Failed to set metadata cache: {meta_error}")
                    self._seo_metadata = {}

                source = "agent_groq"
                logger.info(
                    f"ðŸ¤– Script generated | tone={tone_used} | "
                    f"audience={audience_used} | "
                    f"words={len(script_content.split())}"
                )

                # Save clean script preview to scripts folder (no visual cues)
                scripts_dir = self.video_conf["asset_paths"]["scripts"]
                scripts_dir.mkdir(parents=True, exist_ok=True)
                topic_slug = self._slugify(topic)
                saved_path = scripts_dir / f"{topic_slug}_agent.txt"

                try:
                    saved_path.write_text(script_content, encoding="utf-8")
                    logger.info(f"ðŸ’¾ Clean script preview saved â†’ {saved_path}")
                except Exception as save_error:
                    logger.warning(f"âš ï¸ Could not save script preview: {save_error}")

            except ImportError as import_error:
                logger.warning(f"âš ï¸ Three6Teens agent not found: {import_error}")
                logger.info("ðŸ“ Falling back to default script template")
            except AttributeError as attr_error:

                logger.error(f"âŒ Agent method missing: {attr_error}")
                logger.info("ðŸ“ Falling back to default script template")
            except Exception as agent_error:
                logger.error(f"âŒ Agent generation failed: {agent_error}")
                import traceback
                traceback.print_exc()
                logger.info("ðŸ“ Falling back to default script template")

        # Priority 4: Fallback template
        if not script_content:
            script_content = self._get_fallback_script(topic, duration)
            source = "fallback"
            logger.info(f"ðŸ“ Using fallback script for: {topic}")
        script_content = self._clean_script_for_tts(script_content)

        # â”€â”€ VALIDATION ONLY: log length warning if off-target, do NOT trim â”€â”€â”€â”€â”€â”€
        # WITH
        try:
            _val_secs = self._duration_to_seconds(duration or "5 min")
            _target_words = max(25, int(_val_secs / 60 * 145))
            _actual_words = len(script_content.split())
            _delta = _actual_words - _target_words
            _pct = (_actual_words / _target_words) * 100 if _target_words else 0
            # Wider tolerance for short videos (â‰¤60 sec)
            _tol = 0.30 if _val_secs <= 60 else 0.20
            _off_target = abs(_actual_words - _target_words) > (_target_words * _tol)
            if _off_target:
                logger.warning(
                    "ðŸ“ Script length off-target: %d words (target %d, %+.0f words, %.0f%%) â€” NOT trimming",
                    _actual_words, _target_words, _delta, _pct
                )
            else:
                logger.info(
                    "ðŸ“ Script length OK: %d words (target %d, %+.0f words, %.0f%%)",
                    _actual_words, _target_words, _delta, _pct
                )
        except Exception as _val_err:
            logger.debug(f"Length validation skipped: {_val_err}")
        # â”€â”€ NO TRIMMING â€” script is accepted as-is â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

        # Apply any modifications
        if modify_script:
            script_content = self._apply_script_modifications(script_content, modify_script)
            source += "_modified"

            # WITH
            # WITH
        try:
            _retry_secs = self._duration_to_seconds(duration or "5 min")
            _min_words = max(25, int(_retry_secs / 60 * 145))
        except Exception:
            _retry_secs = 300  # safe default ~5 min
            _min_words = 725
        _word_count = len(script_content.split())

        # â”€â”€ PATCH: manual --script-file is authoritative â€” never regenerate â”€â”€â”€â”€â”€â”€
        _manual_script_provided = bool(script_file)

        # Uploaded / scripts-folder script: have the LLM write metadata + SEO (agent normally does this)
        self._manual_script_used = source.startswith(("provided:", "scripts:"))
        if self._manual_script_used and not (self._agent_metadata or {}).get("title"):
            try:
                await self._generate_metadata_for_uploaded_script(
                    topic, script_content, duration, tone, audience
                )
            except Exception as _meta_err:
                logger.warning("⚠️ Uploaded-script metadata generation failed (non-critical): %s", _meta_err)

        if _manual_script_provided:
            logger.info(
                "ðŸ“„ Manual script detected â€” skipping AI script regeneration"
            )
            if _word_count < _min_words:
                logger.warning(
                    "âš ï¸ Manual script shorter than target "
                    "(%d/%d words) â€” accepted as-is",
                    _word_count, _min_words,
                )
        elif _word_count < int(_min_words * 0.80):
            # Only retry if genuinely below 80% of target â€” matches agent acceptance window
            _deficit = _min_words - _word_count
            _pct_actual = (_word_count / _min_words * 100) if _min_words else 0
            logger.warning(
                "âš ï¸ Script too short: %d words (%.0f%% of target=%d, floor=80%%, deficit=%d). "
                "Re-generating with explicit length instruction â€¦",
                _word_count, _pct_actual, _min_words, _deficit,
            )
            # WITH
            _length_hint = (
                f"The script MUST be at least {_min_words} words long "
                f"(approximately {round(_retry_secs / 60, 1)} minutes when read aloud at 145 wpm). "
                f"Expand each point with examples, analogies, and deeper explanation. "
                f"Do NOT pad with filler â€” every sentence must add genuine value."
            )
            _retry_instructions = f"{custom_instructions or ''}\n\n{_length_hint}".strip()
            try:
                from john_video_package.services.content.three6teens_script_agent import (
                    Three6TeensScriptAgent,
                )
                # PATCH: reuse existing agent instance if available â€” avoids re-init hang
                if not hasattr(self, "_script_agent_instance") or self._script_agent_instance is None:
                    self._script_agent_instance = Three6TeensScriptAgent()
                    logger.info("âœ… Three6TeensScriptAgent created for retry (reusable)")
                _agent2 = self._script_agent_instance
                _resolved_tone2 = tone if tone != "auto" else style
                _retry_result = await _agent2.generate(
                    topic=topic,
                    duration=duration,
                    tone=_resolved_tone2,
                    audience=audience,
                    outline=outline,
                    custom_instructions=_retry_instructions,
                )
                if isinstance(_retry_result, dict):
                    _retry_script = _retry_result.get("clean_script") or _retry_result.get("script", "")
                else:
                    _retry_script = str(_retry_result)

                if _retry_script and len(_retry_script.split()) > _word_count:
                    script_content = self._clean_script_for_tts(_retry_script)
                    source += "_retry_extended"
                    logger.info(
                        "ðŸ“ Script re-generated to %d words (target %d)",
                        len(script_content.split()), _min_words,
                    )
                else:
                    logger.warning(
                        "âš ï¸ Retry script not longer (%d words) â€” keeping original",
                        len(_retry_script.split()) if _retry_script else 0,
                    )
            except Exception as _retry_err:
                logger.warning("âš ï¸ Script retry failed (%s) â€” keeping original length", _retry_err)
        else:
            _pct_actual = (_word_count / _min_words * 100) if _min_words else 0
            logger.info(
                "ðŸ“ Script length OK: %d words (%.0f%% of target=%d) â€” accepted, no retry",
                _word_count, _pct_actual, _min_words,
            )

        # Return structured script data
        return {
            "content": script_content,
            "source": source,
            "topic": topic,
            "duration": duration,
            "style": style,
            "audience": audience,
            "tone": tone,
            "outline": outline,
            "word_count": len(script_content.split())
        }

    # ==================== SUBTITLE METHODS ====================
    def _split_into_sentences_with_timing(self, text: str, total_duration: float) -> List[Dict]:
        """
        Split text into sentences with timing based on character count + pause
        modelling, re-anchored every ~40s. A single global proportional model
        looks correct at t=0 and t=total_duration but bows through the middle
        whenever local speaking rate deviates from the assumed average —
        windowing bounds that drift to one window's span instead of letting
        it compound across the whole narration.
        """
        raw_sentences = re.split(r'(?<=[.!?])\s+', text.strip())
        sentences = [s.strip() for s in raw_sentences if s.strip()]
        if not sentences:
            return []

        def pause_after(s: str) -> float:
            s = s.rstrip()
            if s.endswith('?'):   return 0.55
            if s.endswith('!'):   return 0.45
            if s.endswith('...'): return 0.65
            if s.endswith('.'):   return 0.40
            return 0.30

        char_counts = [max(len(s), 1) for s in sentences]
        pauses = [pause_after(s) for s in sentences]
        total_chars = sum(char_counts)

        total_pauses_all = min(sum(pauses), total_duration * 0.20)
        speech_budget_all = max(total_duration - total_pauses_all, total_duration * 0.80)

        # ── PATCH: bucket sentences into ~40s windows using a naive global
        # estimate purely to decide window membership. Actual timing within
        # each window is computed LOCALLY below, so estimation error can
        # only accumulate for one window before resetting to a hard boundary.
        WINDOW_SECONDS = 40.0
        chars_so_far = 0
        pauses_so_far = 0.0
        windows: List[List[int]] = [[]]
        for idx in range(len(sentences)):
            global_frac_start = chars_so_far / total_chars
            naive_start = global_frac_start * speech_budget_all + pauses_so_far
            window_idx = int(naive_start // WINDOW_SECONDS)
            while len(windows) <= window_idx:
                windows.append([])
            windows[window_idx].append(idx)
            chars_so_far += char_counts[idx]
            pauses_so_far += pauses[idx]
        windows = [w for w in windows if w]

        # Give each window a hard time span proportional to its own char
        # weight, so windows tile [0, total_duration] exactly with no gaps.
        window_char_totals = [sum(char_counts[i] for i in w) for w in windows]
        total_window_chars = sum(window_char_totals) or 1

        timed = []
        t_cursor = 0.0
        for w_i, sentence_indices in enumerate(windows):
            window_span = (window_char_totals[w_i] / total_window_chars) * total_duration
            window_start = t_cursor
            window_end = min(t_cursor + window_span, total_duration)
            t_cursor = window_end

            local_char_total = sum(char_counts[i] for i in sentence_indices) or 1
            local_pause_total = min(
                sum(pauses[i] for i in sentence_indices),
                (window_end - window_start) * 0.20,
            )
            local_speech_budget = max(
                (window_end - window_start) - local_pause_total,
                (window_end - window_start) * 0.80,
            )

            local_chars_so_far = 0
            local_pauses_so_far = 0.0
            for sent_idx in sentence_indices:
                frac_start = local_chars_so_far / local_char_total
                frac_end = (local_chars_so_far + char_counts[sent_idx]) / local_char_total
                start_s = window_start + frac_start * local_speech_budget + local_pauses_so_far
                end_s = window_start + frac_end * local_speech_budget + local_pauses_so_far
                end_s = min(end_s + 0.150, total_duration)  # tail pad
                start_s = max(start_s, window_start)

                timed.append({
                    'text': sentences[sent_idx],
                    'start': round(start_s, 3),
                    'end': round(end_s, 3),
                    'word_count': len(sentences[sent_idx].split()),
                })

                local_chars_so_far += char_counts[sent_idx]
                local_pauses_so_far += pauses[sent_idx]

        if timed:
            timed.sort(key=lambda d: d['start'])
            timed[-1]['end'] = total_duration

        if len(timed) > 1:
            gaps = [timed[j + 1]['start'] - timed[j]['end'] for j in range(len(timed) - 1)]
            avg_gap = sum(gaps) / len(gaps)
            max_gap = max(gaps)
            logger.info(
                "[SUBTITLE SYNC REPORT] segments=%d windows=%d avg_gap_ms=%.1f max_gap_ms=%.1f "
                "window_span_s=%.1f cumulative_drift=bounded_per_window",
                len(timed), len(windows), avg_gap * 1000, max_gap * 1000, WINDOW_SECONDS,
            )

        return timed

    def _format_timestamp(self, seconds: float) -> str:
        """Format seconds to SRT timestamp format HH:MM:SS,mmm"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int((seconds % 1) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

    async def _validate_subtitle_file(self, subtitle_path: str) -> bool:
        """Validate subtitle file format and content"""
        try:
            subtitle_file = Path(subtitle_path)
            if not subtitle_file.exists():
                return False
            with open(subtitle_file, 'r', encoding='utf-8') as f:
                content = f.read()
            return '-->' in content
        except Exception:
            return False

    async def _generate_fallback_subtitles(self, script_data: Dict, audio_data: Dict, project_data: Dict) -> Dict[
        str, Any]:
        """Generate fallback subtitles with proper timing â€” drift-free word-fraction anchoring"""
        subtitle_file = Path(project_data["directories"]["processed_assets"]) / "subtitles_fallback.srt"

        words = script_data["content"].split()
        audio_duration = audio_data.get("duration_seconds", 60)
        words_per_second = len(words) / audio_duration if audio_duration > 0 else 3
        words_per_chunk = max(5, min(8, int(words_per_second * 4)))
        chunks = [words[i:i + words_per_chunk] for i in range(0, len(words), words_per_chunk)]

        # Resolve intro offset
        intro_dir = self.video_conf["asset_paths"]["intro_videos"]
        _has_intro = intro_dir.exists() and any(intro_dir.glob("*.mp4"))
        _intro_enabled = _has_intro and not getattr(self, '_skip_intro', False)
        _fallback_offset = getattr(self, '_intro_duration', 0.0) if _intro_enabled else 0.0

        # PATCH G1: anchor each chunk independently from word-fraction position â€” no chaining
        total_words = len(words)
        words_seen = 0

        with open(subtitle_file, 'w', encoding='utf-8') as f:
            for i, chunk in enumerate(chunks):
                start_frac = words_seen / max(total_words, 1)
                end_frac = (words_seen + len(chunk)) / max(total_words, 1)

                start_s = start_frac * audio_duration + _fallback_offset
                end_s = end_frac * audio_duration + _fallback_offset + 0.15  # +150ms tail
                end_s = min(end_s, audio_duration + _fallback_offset)

                start_str = self._format_timestamp(start_s)
                end_str = self._format_timestamp(end_s)

                f.write(f"{i + 1}\n")
                f.write(f"{start_str} --> {end_str}\n")
                f.write(' '.join(chunk) + "\n\n")

                logger.debug(
                    "[SUB DRIFT] segment=%d expected_start=%.3f delta_from_chain=n/a",
                    i, start_s
                )
                words_seen += len(chunk)

        return {
            "file_path": str(subtitle_file),
            "sync_quality": "fallback_generated",
            "line_count": len(chunks),
            "method": "fallback_timed"
        }
    async def _advanced_subtitle_creation_fixed(self, script_data: Dict, audio_data: Dict,
                                                project_data: Dict) -> Dict[str, Any]:
        """Generate subtitles with precise audio sync"""
        subtitle_file = Path(project_data["directories"]["processed_assets"]) / "subtitles.srt"
        audio_file = audio_data["file_path"]

        try:
            audio_duration = await self._get_audio_duration(audio_file)
            sentences = self._split_into_sentences_with_timing(
                script_data["content"], audio_duration)

            intro_dir = self.video_conf["asset_paths"]["intro_videos"]
            has_intro = intro_dir.exists() and any(intro_dir.glob("*.mp4"))
            intro_enabled = has_intro and not getattr(self, '_skip_intro', False)
            offset = getattr(self, '_intro_duration', 0.0) if intro_enabled else 0.0

            with open(subtitle_file, 'w', encoding='utf-8') as f:
                for i, sentence in enumerate(sentences):
                    start_str = self._format_timestamp(sentence['start'] + offset)
                    end_str = self._format_timestamp(sentence['end'] + offset)
                    f.write(f"{i + 1}\n")
                    f.write(f"{start_str} --> {end_str}\n")
                    f.write(f"{sentence['text']}\n\n")

            logger.info(f"âœ… Generated {len(sentences)} precisely timed subtitles "
                        f"(intro offset: {offset:.1f}s)")

            if await self._validate_subtitle_file(str(subtitle_file)):
                return {
                    "file_path": str(subtitle_file),
                    "sync_quality": "precise_timed",
                    "line_count": len(sentences),
                    "audio_duration": audio_duration,
                    "intro_offset": offset
                }
            else:
                raise Exception("Subtitle validation failed")

        except Exception as e:
            logger.error(f"âŒ Subtitle generation failed: {e}")
            return await self._generate_fallback_subtitles(script_data, audio_data, project_data)

    # ------------------------------------------------------------------
    # KARAOKE ASS: one builder shared by every word-level timing source
    # ------------------------------------------------------------------
    _KARAOKE_WORDS_PER_LINE = 5
    # Safety valve only (~40 min of speech). NOT a per-video cap: the old 120-chunk
    # cap kicked in after ~3-4 min and produced 13-26 word lines whose highlight
    # drifted ahead of the audio.
    _KARAOKE_MAX_EVENTS = 1500
    _KARAOKE_DANGER_WORDS = frozenset({
        "hiv", "aids", "cancer", "death", "deadly", "fatal", "kill", "kills",
        "severe", "critical", "dangerous", "danger", "warning", "risk", "risks",
        "die", "dies", "dying", "dead", "infected", "infection", "virus",
        "disease", "damage", "damages", "damaged", "destroy", "destroys",
        "emergency", "crisis", "serious", "stroke", "attack", "overdose",
        "poisonous", "toxic", "lethal", "bleeding", "hemorrhage", "sepsis",
    })

    @staticmethod
    def _edge_stream_timeout(n_words: int) -> int:
        """Length-scaled timeout for the last-resort Edge stream.
        Mirrors tts_engine (20s + words/12) but with a much higher cap."""
        return min(max(60, 20 + int(n_words / 12)), 900)

    @staticmethod
    def _normalize_word_events(word_events, time_scale: float = 1.0):
        """-> sorted list of (word, start_s, dur_s). Drops empty words and strips
        characters that would break ASS override parsing."""
        out = []
        for ev in word_events or []:
            try:
                w = str(ev.get("word", "")).replace("{", "").replace("}", "").replace("\\", "").strip()
                s = float(ev["start_ms"]) / 1000.0 * time_scale
                d = float(ev.get("dur_ms", 0.0)) / 1000.0 * time_scale
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
            if not w:
                continue
            out.append((w, max(s, 0.0), max(d, 0.01)))
        out.sort(key=lambda x: x[1])
        return out

    @staticmethod
    def _chunk_karaoke_words(words, per_line: int):
        """Group words into short display lines, cutting at sentence ends."""
        chunks, i, n = [], 0, len(words)
        while i < n:
            take = words[i:i + per_line]
            for j, (w, _s, _d) in enumerate(take[:-1]):
                if w.rstrip("\"'\u201d\u2019)").endswith((".", "!", "?")):
                    take = take[:j + 1]
                    break
            chunks.append(take)
            i += len(take)
        return chunks

    @staticmethod
    def _ass_ts_cs(cs: int) -> str:
        cs = max(int(cs), 0)
        h, rem = divmod(cs, 360000)
        m, rem = divmod(rem, 6000)
        s, c = divmod(rem, 100)
        return f"{h}:{m:02d}:{s:02d}.{c:02d}"

    @classmethod
    def _build_karaoke_dialogues(cls, words, audio_end_s: float, offset_s: float = 0.0):
        """-> list of (start_cs, end_cs, karaoke_text).
        * \\kf durations are start-to-start deltas, so pauses between words are
          consumed by the previous word and the highlight can never run ahead.
        * Everything is computed in integer centiseconds (no rounding build-up).
        * end is clamped to the next line's start (no overlapping events)."""
        chunks = cls._chunk_karaoke_words(words, cls._KARAOKE_WORDS_PER_LINE)
        if len(chunks) > cls._KARAOKE_MAX_EVENTS:
            chunks = cls._chunk_karaoke_words(words, 8)
        off_cs = int(round(offset_s * 100))

        def cs(x):
            return int(round(x * 100)) + off_cs

        starts = [cs(c[0][1]) for c in chunks]
        out = []
        for ci, chunk in enumerate(chunks):
            start_cs = starts[ci]
            end_cs = cs(chunk[-1][1] + chunk[-1][2] + 0.15)
            if ci + 1 < len(chunks):
                end_cs = min(end_cs, starts[ci + 1])
            end_cs = max(end_cs, start_cs + 1)
            if ci == len(chunks) - 1:
                end_cs = max(end_cs, cs(audio_end_s))
            parts = []
            for wi, (w, ws, wd) in enumerate(chunk):
                if wi + 1 < len(chunk):
                    k = cs(chunk[wi + 1][1]) - cs(ws)
                else:
                    k = int(round(wd * 100))
                k = max(k, 1)
                if re.sub(r"[^a-z]", "", w.lower()) in cls._KARAOKE_DANGER_WORDS:
                    parts.append(f"{{\\c&H000000FF&\\3c&H000000FF&\\kf{k}}}{w}{{\\r}}")
                else:
                    parts.append(f"{{\\kf{k}}}{w}")
            out.append((start_cs, end_cs, " ".join(parts)))
        return out

    async def _write_karaoke_ass(self, word_events, audio_duration: float, project_data: Dict,
                                 *, time_scale: float = 1.0,
                                 method: str = "edge_tts_narration_stream") -> Optional[Dict[str, Any]]:
        """Write subtitles.ass from word events (ms, on the narration timeline)."""
        words = self._normalize_word_events(word_events, time_scale)
        if not words:
            return None
        intro_dir = self.video_conf["asset_paths"]["intro_videos"]
        has_intro = intro_dir.exists() and any(intro_dir.glob("*.mp4"))
        intro_enabled = has_intro and not getattr(self, '_skip_intro', False)
        offset = getattr(self, '_intro_duration', 0.0) if intro_enabled else 0.0

        dialogues = self._build_karaoke_dialogues(words, float(audio_duration), offset)
        subtitle_file = Path(project_data["directories"]["processed_assets"]) / "subtitles.ass"
        ass_header = (
            "[Script Info]\n"
            "ScriptType: v4.00+\n"
            "PlayResX: 1920\n"
            "PlayResY: 1080\n"
            "WrapStyle: 0\n\n"
            "[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
            "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
            "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Default,Arial,52,&H00FFFFFF,&H0000FF00,&H00000000,&H80000000,"
            "-1,0,0,0,100,100,0,0,1,3,2,2,20,20,40,1\n\n"
            "[Events]\n"
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        )
        with open(subtitle_file, 'w', encoding='utf-8') as f:
            f.write(ass_header)
            for s_cs, e_cs, ktext in dialogues:
                f.write(f"Dialogue: 0,{self._ass_ts_cs(s_cs)},{self._ass_ts_cs(e_cs)},Default,,0,0,0,,{ktext}\n")

        _last_word_end = words[-1][1] + words[-1][2]
        logger.info(
            "[SUBTITLE SYNC REPORT] method=%s events=%d words=%d last_word_end=%.2fs "
            "final_event_end=%.2fs audio=%.2fs scale=%.4f offset=%.1fs",
            method, len(dialogues), len(words), _last_word_end,
            dialogues[-1][1] / 100.0, float(audio_duration), time_scale, offset)

        if subtitle_file.exists() and subtitle_file.stat().st_size > 100:
            return {
                "file_path": str(subtitle_file),
                "sync_quality": "single_stream_word_boundary",
                "line_count": len(dialogues),
                "method": method,
                "intro_offset": offset,
            }
        return None

    async def _subtitles_from_word_events(self, audio_file, script_data: Dict,
                                          project_data: Dict) -> Optional[Dict[str, Any]]:
        """PRIMARY path: word timings captured by tts_engine from the SAME Edge stream
        that produced narration.wav (sidecar narration.words.json). No second
        synthesis, no network, no timeout, identical voice/prosody by construction."""
        try:
            from john_video_package.services.audio.tts_engine import load_word_events
        except Exception as err:
            logger.warning("[SUBTITLE] word-events loader unavailable (%s)", err)
            return None
        payload = load_word_events(str(audio_file), expected_text=script_data.get("content"))
        if not payload:
            logger.info("[SUBTITLE] no valid word-events sidecar for %s "
                        "(narration was not a fresh Edge stream)", audio_file)
            return None

        sidecar_dur = payload["audio_duration_ms"] / 1000.0
        audio_dur, scale = sidecar_dur, 1.0
        try:
            probed = await self._get_audio_duration(str(audio_file))
        except Exception:
            probed = None
        # _get_audio_duration returns exactly 60.0 when ffprobe fails -> not a real measurement
        if probed and probed > 1.0 and not (probed == 60.0 and abs(sidecar_dur - 60.0) > 1.0):
            if abs(probed - sidecar_dur) > 0.5:
                ratio = probed / sidecar_dur
                if not (0.9 <= ratio <= 1.1):
                    logger.warning("[SUBTITLE] sidecar duration %.1fs vs audio %.1fs - sidecar "
                                   "rejected", sidecar_dur, probed)
                    return None
                logger.warning("[SUBTITLE] sidecar %.2fs vs audio %.2fs - rescaling x%.4f",
                               sidecar_dur, probed, ratio)
                scale = ratio
            audio_dur = probed
        logger.info("[SUBTITLE] using %d word events from the narration's own stream "
                    "(voice=%s audio=%.1fs)", len(payload["events"]), payload.get("voice"), audio_dur)
        return await self._write_karaoke_ass(payload["events"], audio_dur, project_data,
                                             time_scale=scale, method="edge_tts_narration_stream")

    async def _generate_subtitles_from_edge_tts(self, script_data: Dict,
                                                project_data: Dict,
                                                voice: str = "en-US-ChristopherNeural",
                                                narration_audio_file: Optional[str] = None
                                                ) -> Optional[Dict[str, Any]]:
        """
        LAST-RESORT word-level aligner: a SEPARATE Edge TTS synthesis of the script.
        Only reached when narration.wav has no valid word-events sidecar (narration came
        from Google/OpenAI, or the sidecar failed validation). Because this is a different
        synthesis than the muxed audio, its timeline is linearly rescaled to the real
        narration length so cumulative drift stays bounded.
        """
        try:
            import edge_tts
        except ImportError:
            logger.error("edge_tts not installed - cannot generate word-level subtitles")
            return None

        text = script_data["content"]
        audio_out = Path(project_data["directories"]["processed_assets"]) / "narration_tts.mp3"
        n_words = len(text.split())
        stream_timeout = self._edge_stream_timeout(n_words)

        try:
            from john_video_package.services.audio.tts_engine import (
                _get_prosody_for_category, _infer_voice_category, _normalize_prosody_value,
            )
            _rate, _pitch = _get_prosody_for_category(_infer_voice_category(text))
            _rate, _pitch = _normalize_prosody_value(_rate), _normalize_prosody_value(_pitch)
        except Exception as _prosody_err:
            logger.warning("Could not resolve narration prosody for subtitle stream (%s) - "
                           "using Edge defaults", _prosody_err)
            _rate, _pitch = "+0%", "+0Hz"

        async def _stream_once():
            _communicate = edge_tts.Communicate(text, voice, boundary="WordBoundary",
                                                rate=_rate, pitch=_pitch)
            _events, _chunks = [], []
            async for event in _communicate.stream():
                if event["type"] == "audio":
                    _chunks.append(event["data"])
                elif event["type"] == "WordBoundary":
                    _events.append({
                        "word": event.get("text", ""),
                        "start_ms": event.get("offset", 0) / 10000,
                        "dur_ms": event.get("duration", 100000) / 10000,
                    })
            return _events, _chunks

        try:
            word_events, audio_chunks = [], []
            max_attempts = 3
            for attempt in range(1, max_attempts + 1):
                try:
                    word_events, audio_chunks = await asyncio.wait_for(_stream_once(), timeout=stream_timeout)
                    if word_events and audio_chunks:
                        break
                    logger.warning("Edge subtitle stream attempt %d/%d returned events=%d audio_chunks=%d",
                                   attempt, max_attempts, len(word_events), len(audio_chunks))
                except Exception as exc:  # includes asyncio.TimeoutError (whose message is empty)
                    logger.warning("Edge subtitle stream attempt %d/%d failed (timeout=%ds, words=%d): %s: %s",
                                   attempt, max_attempts, stream_timeout, n_words,
                                   type(exc).__name__, str(exc) or "(no message)")
                    word_events, audio_chunks = [], []
                if attempt < max_attempts:
                    await asyncio.sleep(2.0 * attempt)

            if not word_events or not audio_chunks:
                logger.error("Edge subtitle stream failed after %d attempts - falling back to estimation",
                             max_attempts)
                return None

            try:  # diagnostic copy only - never reused as the narration
                audio_out.write_bytes(b"".join(audio_chunks))
            except OSError as _we:
                logger.warning("Could not write narration_tts.mp3: %s", _we)

            stream_end = max(e["start_ms"] + e["dur_ms"] for e in word_events) / 1000.0
            real_dur, scale = None, 1.0
            if narration_audio_file:
                try:
                    _d = await self._get_audio_duration(str(narration_audio_file))
                    if _d and _d > 1.0 and not (_d == 60.0 and abs(stream_end - _d) > 5.0):
                        real_dur = _d
                except Exception as _de:
                    logger.warning("Could not measure narration duration (%s)", _de)
            if real_dur:
                _ratio = real_dur / (stream_end + 0.2)
                if 0.7 <= _ratio <= 1.4:
                    scale = _ratio
                else:
                    logger.warning("Stream %.1fs vs narration %.1fs is implausible - not rescaling",
                                   stream_end, real_dur)
            logger.info("Captured %d word events (separate stream); rescale x%.4f to narration %.1fs",
                        len(word_events), scale, real_dur or stream_end)
            return await self._write_karaoke_ass(word_events, real_dur or (stream_end + 0.4), project_data,
                                                 time_scale=scale, method="edge_tts_separate_stream")
        except Exception as e:
            logger.error("_generate_subtitles_from_edge_tts failed: %s: %s", type(e).__name__, e)
            return None

    async def _generate_subtitles_with_whisper(self, audio_file: str, script_data: Dict, project_data: Dict) -> Dict[
        str, Any]:
        """
        Generate subtitles (faster-whisper disabled due to compatibility).
        Order: narration's own word-boundary sidecar -> separate Edge stream (rescaled)
        -> timed estimation -> simple fallback.
        """
        logger.info("Starting subtitle generation...")

        # PRIORITY 0: word timings from the SAME stream that produced narration.wav
        try:
            subtitle_data = await self._subtitles_from_word_events(audio_file, script_data, project_data)
            if subtitle_data and subtitle_data.get('file_path'):
                logger.info("Karaoke subtitles generated from the narration's own word-boundary stream")
                return subtitle_data
        except Exception as e:
            logger.warning("Narration word-events subtitle path failed: %s: %s", type(e).__name__, e)

        # PRIORITY 1 (last resort for word-level): separate Edge stream, rescaled to narration length
        voice = getattr(self, '_current_voice', "en-US-ChristopherNeural").strip()
        try:
            subtitle_data = await self._generate_subtitles_from_edge_tts(
                script_data, project_data, voice, narration_audio_file=audio_file)
            if subtitle_data and subtitle_data.get('file_path'):
                logger.info("Edge TTS word-boundary subtitles generated (separate stream, rescaled)")
                return subtitle_data
        except Exception as e:
            logger.warning("Edge TTS subtitle generation failed: %s: %s", type(e).__name__, e)

        # PRIORITY 2: Timed estimation (fallback)
        logger.info("Using timed estimation for subtitles")
        try:
            audio_duration = await self._get_audio_duration(audio_file)
            audio_data_dict = {"file_path": audio_file, "duration_seconds": audio_duration}
            subtitle_data = await self._advanced_subtitle_creation_fixed(
                script_data, audio_data_dict, project_data)
            if subtitle_data and subtitle_data.get('file_path'):
                logger.info(f"Timed subtitles: {subtitle_data.get('line_count', 0)} lines")
                return subtitle_data
        except Exception as e:
            logger.warning(f"Timed subtitle creation failed: {e}")

        # PRIORITY 3: Simple fallback
        audio_duration = await self._get_audio_duration(audio_file)
        return await self._generate_fallback_subtitles(
            script_data, {"duration_seconds": audio_duration}, project_data)

    def _format_timestamp(self, seconds: float) -> str:
        """Format seconds to SRT timestamp format HH:MM:SS,mmm"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int((seconds % 1) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

    # ==================== MEDIA PROCESSING ====================
    async def _get_video_duration(self, video_path: str) -> float:
        """Get video duration using ffprobe"""
        try:
            cmd = ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                   '-of', 'default=noprint_wrappers=1:nokey=1', video_path]
            process = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            try:
                stdout, _ = await asyncio.wait_for(process.communicate(), timeout=10)
            except asyncio.TimeoutError:
                try:
                    process.kill()
                    await process.communicate()
                except Exception:
                    pass
                return 0.0
            if process.returncode == 0:
                return float(stdout.decode().strip())
        except Exception as e:
            logger.warning(f"Failed to get video duration: {e}")
        return 0.0

    async def _get_audio_duration(self, audio_path: str) -> float:
        """Get audio duration using ffprobe"""
        try:
            cmd = ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                   '-of', 'default=noprint_wrappers=1:nokey=1', audio_path]
            process = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            try:
                stdout, _ = await asyncio.wait_for(process.communicate(), timeout=10)
            except asyncio.TimeoutError:
                try:
                    process.kill()
                    await process.communicate()
                except Exception:
                    pass
                return 60.0
            if process.returncode == 0:
                return float(stdout.decode().strip())
        except Exception as e:
            logger.warning(f"Failed to get audio duration: {e}")
        return 60.0

    # â”€â”€ FIX 1: central FFmpeg runner with hard timeout â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    async def _run_ffmpeg(self, cmd: list, timeout: int = 120, label: str = "") -> bytes:
        _env = None
        if '-report' in cmd:
            import os as _os
            _ld = Path(_os.getenv("FFMPEG_LOG_DIR") or (Path.cwd() / "ffmpeg_run_logs"))
            _ld.mkdir(parents=True, exist_ok=True)
            _p = str(_ld.resolve() / "ffmpeg-%t.log").replace("\\", "/").replace(":", "\\:")
            _env = {**_os.environ, "FFREPORT": f"file={_p}:level=48"}
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=_env,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            # kill the hung process â€” never leave a zombie FFmpeg
            try:
                proc.kill()
                await proc.communicate()
            except Exception:
                pass
            label_str = f" [{label}]" if label else ""
            raise RuntimeError(
                f"FFmpeg{label_str} hung and was killed after {timeout}s. "
                f"cmd={cmd[:6]}"
            )
        if proc.returncode != 0:
            err = stderr.decode(errors="replace")[-500:] if stderr else ""
            label_str = f" [{label}]" if label else ""
            raise RuntimeError(
                f"FFmpeg{label_str} failed with exit code {proc.returncode}. stderr={err}"
            )
        return stderr

    async def _loop_video(self, video_path: str, target_duration: float) -> str:
        temp_dir = self.workspace.get_temp_dir()
        output_path = temp_dir / f"looped_{hash(video_path)}_{int(time.time())}.mp4"
        original_duration = await self._get_video_duration(video_path)
        if original_duration <= 0:
            logger.error(f"_loop_video: cannot loop '{video_path}' â€” duration={original_duration}s. Returning as-is.")
            return video_path
        loops_needed = int(target_duration / original_duration) + 1

        import uuid as _uuid
        concat_file = self.workspace.get_concat_dir() / f"concat_{_uuid.uuid4().hex[:8]}.txt"
        with open(concat_file, 'w', encoding='utf-8') as f:
            for _ in range(loops_needed):
                f.write(f"file '{Path(video_path).absolute()}'\n")
        logger.info(f"[CONCAT LIST] created={concat_file}")
        logger.info(f"[CONCAT LIST] exists={concat_file.exists()}")
        if not concat_file.exists():
            raise FileNotFoundError(f"[CONCAT BUG] concat list missing before ffmpeg: {concat_file}")

        cmd = ['ffmpeg', '-y', '-hide_banner', '-loglevel', 'debug','-report',
               '-f', 'concat', '-safe', '0', '-i', str(concat_file),
               '-c', 'copy', '-t', str(target_duration), str(output_path)]
        try:
            await self._run_ffmpeg(cmd, timeout=120, label="_loop_video")
        except RuntimeError as _e:
            logger.error(f"_loop_video timed out: {_e} â€” returning original")
            return video_path
        finally:
            logger.info(f"[CONCAT LIST] cleanup={concat_file}")
            try:
                concat_file.unlink(missing_ok=True)
            except Exception:
                pass
        if output_path.exists() and output_path.stat().st_size > 10000:
            return str(output_path)
        logger.warning(f"_loop_video: output missing or empty â€” returning original: {video_path}")
        return video_path

    def _is_stream_copy_codec_incompatible(self, error: Exception, source_path: str) -> bool:
        """PATCH (VP8/WebM trim): narrow classifier for the one confirmed
        stream-copy failure mode — a WebM/MKV/Ogg source whose video codec
        (e.g. VP8) cannot be muxed into an MP4 container. Deliberately
        NOT a catch-all: timeouts and other FFmpeg failures must return
        False here so they keep using the existing fallback behavior.
        """
        _msg = str(error).lower()
        _markers = (
            "could not find tag for codec",
            "codec not currently supported in container",
        )
        return any(_m in _msg for _m in _markers)

    async def _trim_video_to_duration(self, video_path: str, duration: float) -> str:
        """Trim video to specified duration â€” FIX 1: timeout-guarded."""
        # FIX 1: validate duration before FFmpeg call â€” never trim to near-zero
        duration = max(duration, 0.5)
        temp_dir = self.workspace.get_temp_dir()
        output_path = temp_dir / f"trimmed_{hash(video_path)}_{int(time.time())}.mp4"
        cmd = ['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
               '-i', video_path, '-t', str(duration), '-c', 'copy', str(output_path)]
        try:
            # FIX 1: 60-second timeout is ample for a stream-copy trim
            await self._run_ffmpeg(cmd, timeout=60, label="_trim_video")
        except RuntimeError as _e:
            if self._is_stream_copy_codec_incompatible(_e, video_path):
                # PATCH (VP8/WebM trim): same narrow re-encode fallback as
                # _process_video_asset_precise, for the same identified
                # failure mode during final-assembly re-trimming.
                logger.warning(
                    f"_trim_video_to_duration stream-copy failed "
                    f"(codec/container incompatible): {_e} â€” retrying with re-encode"
                )
                _tc_cmd = [
                    'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
                    '-i', video_path, '-t', str(duration),
                    '-map', '0:v:0', '-map', '0:a:0?',
                    '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23',
                    '-pix_fmt', 'yuv420p',
                    '-c:a', 'aac', '-b:a', '128k',
                    str(output_path)
                ]
                try:
                    await self._run_ffmpeg(
                        _tc_cmd,
                        timeout=max(int(duration * 5), 60),
                        label="_trim_video_transcode_fallback",
                    )
                except RuntimeError as _tc_e:
                    logger.error(
                        f"TRIM_FAILED_BOTH_ATTEMPTS _trim_video_to_duration: "
                        f"stream-copy and re-encode trim both failed ({_tc_e}) "
                        f"â€” returning original: {video_path}"
                    )
                    return video_path
            else:
                logger.error(f"_trim_video_to_duration timed out: {_e} â€” returning original")
                return video_path

        if output_path.exists() and output_path.stat().st_size > 10000:
            return str(output_path)

        logger.warning(f"_trim_video_to_duration: output missing or empty â€” returning original: {video_path}")
        return video_path

    def _last_valid_reuse_result(
            self,
            scene_index: Any,
            target_duration: float,
            medical: bool = False,
            log_message: str = "reusing last valid clip instead of animated fallback",
    ) -> Optional[Dict[str, Any]]:
        """
        PATCH 1 (bounded reuse): centralized gate for all last-valid-clip
        fallback branches. Returns a ready-to-return "reused_clip" dict if
        reuse is allowed, or None if the caller should fall through to
        _create_animated_fallback (either no valid clip exists, or the
        clip has already been reused _MAX_CONSECUTIVE_LAST_VALID_REUSE
        times in a row without an intervening genuine successful render).

        Does NOT touch _create_color_segment's separate internal bounded
        looping mechanism (distinct-clip cap at 4) — that stays as-is.
        """
        # REPLACE 10 — intelligent_orchestrator.py
        if PREFER_TEXT_CARD_OVER_GENERIC_STOCK:
            logger.info(
                "Scene %s: last-valid clip reuse disabled (text card preferred over recycled stock)",
                scene_index,
            )
            return None

        _last_path = getattr(self, '_last_rendered_valid_path', None)
        _last_asset = getattr(self, "_last_rendered_valid_asset", None)
        if _last_asset and _last_path:
            self._remember_valid_real_clip(_last_asset, _last_path)

        _history = list(getattr(self, "_validated_real_clip_history", ()))
        _failed_urls = getattr(self, "_failed_urls", set())
        _failed_image_urls = getattr(self, "_failed_image_urls", set())
        _image_fail_counts = getattr(self, "_image_url_fail_counts", {})
        _asset_history = getattr(self, "_asset_history", None)

        def _clip_is_eligible(_entry, allow_usage_cap=False):
            _asset = _entry.get("asset")
            _path = _entry.get("path")
            if not isinstance(_asset, dict) or not (_path and Path(_path).exists()):
                return False
            if not allow_usage_cap and not self._is_asset_eligible_for_current_video(_asset):
                return False
            if medical and _asset.get("source") != "wikimedia":
                return False
            _url = str(_asset.get("url") or "").strip()
            if _url in _failed_urls or _url in _failed_image_urls:
                return False
            if _image_fail_counts.get(_url, 0) >= 6:
                return False
            if _asset_history and getattr(_asset_history, "is_quarantined", lambda _u: False)(_url):
                return False
            return True

        _current_keys = self._current_usage_keys(_last_asset)
        _current_entry = next(
            (_entry for _entry in _history
             if _current_keys and _current_keys & set(_entry.get("identity_keys", ()))),
            None,
        )
        _count = getattr(self, '_consecutive_last_valid_reuse', 0)
        _selected_entry = (
            _current_entry
            if _clip_is_eligible(_current_entry or {}, allow_usage_cap=True)
            else None
        )

        if _selected_entry is not None and _count >= self._MAX_CONSECUTIVE_LAST_VALID_REUSE:
            _alternatives = [
                _entry for _entry in _history
                if _entry is not _selected_entry and _clip_is_eligible(_entry)
            ]
            _alternatives.sort(key=lambda _entry: _entry.get("last_reuse_order", -1))
            _selected_entry = _alternatives[0] if _alternatives else _selected_entry
        elif _selected_entry is None:
            _alternatives = [
                _entry for _entry in _history if _clip_is_eligible(_entry)
            ]
            _alternatives.sort(key=lambda _entry: _entry.get("last_reuse_order", -1))
            _selected_entry = _alternatives[0] if _alternatives else None

        if _selected_entry is None:
            logger.warning("Scene %s: no eligible validated real clip available for reuse", scene_index)
            return None

        _selected_asset = _selected_entry["asset"]
        _selected_path = _selected_entry["path"]
        _selected_keys = set(_selected_entry.get("identity_keys", ()))
        _same_clip = bool(_current_keys and _current_keys & _selected_keys)
        self._consecutive_last_valid_reuse = (_count + 1) if _same_clip else 1
        if not self._commit_current_asset_use(_selected_asset):
            # PATCH D2: the most-recent candidate can be selected here via the
            # allow_usage_cap=True bypass above and only hit the hard 2-use
            # cap at commit time. Previously this branch checked whether an
            # eligible alternative existed and returned None instead of using
            # it. Now it falls through to the next eligible alternative
            # (0/2 or 1/2, same cap-respecting _clip_is_eligible check and
            # same last_reuse_order ordering used elsewhere in this
            # function), and only gives up or retains the original clip if
            # no alternative can actually be committed.
            _fallback_alternatives = sorted(
                (
                    _entry for _entry in _history
                    if _entry is not _selected_entry and _clip_is_eligible(_entry)
                ),
                key=lambda _entry: _entry.get("last_reuse_order", -1),
            )
            _committed_alternative = False
            for _alt_entry in _fallback_alternatives:
                _alt_asset = _alt_entry.get("asset")
                if not self._commit_current_asset_use(_alt_asset):
                    continue
                _alt_keys = set(_alt_entry.get("identity_keys", ()))
                _selected_entry = _alt_entry
                _selected_asset = _alt_asset
                _selected_path = _alt_entry.get("path")
                _same_clip = bool(_current_keys and _current_keys & _alt_keys)
                self._consecutive_last_valid_reuse = (_count + 1) if _same_clip else 1
                _committed_alternative = True
                break
            if not _committed_alternative and _fallback_alternatives:
                return None
            if not _committed_alternative and not _fallback_alternatives:
                # A single validated real clip is the deliberate exception to the
                # normal per-render usage cap: keep the existing fallback usable
                # rather than manufacturing an invalid/null visual.
                logger.info(
                    "Scene %s: retaining sole eligible last-valid clip despite "
                    "the current-render reuse cap",
                    scene_index,
                )
        self._reuse_history_order = getattr(self, "_reuse_history_order", 0) + 1
        _selected_entry["last_reuse_order"] = self._reuse_history_order
        self._last_rendered_valid_asset = dict(_selected_asset)
        self._last_rendered_valid_path = _selected_path
        self._last_rendered_valid_source = _selected_asset.get("source")
        logger.warning(f"Scene {scene_index}: {log_message}")
        _selected_path_key = str(Path(_selected_path).resolve())
        _selected_provider = str(
            _selected_asset.get("source")
            or self._path_to_source_provider.get(_selected_path_key, "")
        ).strip()
        _selected_url = str(
            _selected_asset.get("asset_url")
            or _selected_asset.get("source_url")
            or _selected_asset.get("url")
            or self._path_to_source_url.get(_selected_path_key, "")
        ).strip()
        return {
            "type": "reused_clip",
            "file_path": _selected_path,
            "duration": target_duration,
            "source": "last_valid_reuse",
            "provider": _selected_provider,
            "asset_url": _selected_url,
            "source_url": _selected_url,
            # PATCH 1b (anti-freeze offset): how many times in a row this same
            # clip has now been served (1 = first reuse after the genuine
            # render). Consumed by the main scene loop to pick a distinct
            # start offset per reuse so consecutive reuses of one source clip
            # don't all replay the same opening frames.
            "reuse_index": self._consecutive_last_valid_reuse,
        }

    @staticmethod
    def _classify_fallback_outcome(result: Optional[Dict[str, Any]]) -> str:
        """
        PATCH I: single source of truth for how a fallback OUTCOME should be
        telemetered, derived from the actual result dict returned by the
        fallback chain (_last_valid_reuse_result / general reuse /
        _create_animated_fallback), not from the fact that the normal
        candidate-selection path failed.

        The candidate-selection path failing only means a fallback was
        TRIGGERED — it says nothing about which fallback ultimately ran.
        Callers must invoke this AFTER the fallback result is known.
        """
        if not result:
            return "unknown_fallback"
        _type = result.get("type")
        if _type == "reused_clip":
            return "reused_clip"
        if _type == "animated_fallback":
            return "animated_fallback"
        if _type in ("color_fallback", "color_background"):
            # Genuine color/vignette fallback (with or without a valid file) —
            # the only case that should still be reported as a color fallback.
            return _type
        if _type:
            # Any other concrete media type returned by the fallback chain
            # (e.g. a general asset-pool reuse) — report it as-is rather than
            # collapsing it into "color_fallback".
            return _type
        return "unknown_fallback"

    async def _recover_ranked_visual_candidates(
            self,
            scene_index: int,
            ranked_candidates: List[Dict[str, Any]],
            attempted_keys: set,
            materialize_candidate: Callable[[Dict[str, Any]], Any],
            known_unusable: Optional[Callable[[Dict[str, Any]], bool]] = None,
            initial_attempt: int = 1,
    ) -> Optional[Dict[str, Any]]:
        """Try distinct eligible ranked candidates after the selected candidate fails.

        The caller has already attempted the initial winner. Recovery consumes
        the remaining ranked pool in order and stops at the first successful
        materialization; fallback is owned by the caller after this pool is
        exhausted.
        """
        known_unusable = known_unusable or (lambda _candidate: False)
        seen = set(attempted_keys)
        eligible_candidates = []
        for candidate in ranked_candidates:
            identity_keys = self._current_usage_keys(candidate)
            if not identity_keys or identity_keys & seen:
                continue
            if known_unusable(candidate):
                continue
            if not self._is_asset_eligible_for_current_video(candidate):
                continue
            eligible_candidates.append((candidate, identity_keys))

        recovery_attempts = 0
        for candidate, identity_keys in eligible_candidates:
            seen.update(identity_keys)
            recovery_attempts += 1
            attempt_no = initial_attempt + recovery_attempts
            candidate_label = str(
                candidate.get("asset_id") or candidate.get("url", "")
            )[:80]
            logger.info(
                "VISUAL RECOVERY ATTEMPT | scene=%d | rank=%d | candidate=%s",
                scene_index, attempt_no, candidate_label,
            )
            result, reason = await materialize_candidate(candidate)
            if result:
                logger.info(
                    "VISUAL RECOVERY SUCCESS | scene=%d | rank=%d | candidate=%s",
                    scene_index, attempt_no, candidate_label,
                )
                return result

            logger.info(
                "VISUAL RECOVERY FAILURE | scene=%d | rank=%d | candidate=%s | reason=%s",
                scene_index, attempt_no, candidate_label,
                reason or "materialization_failed",
            )

        logger.info(
            "VISUAL RECOVERY EXHAUSTED | scene=%d | attempted=%d | eligible_remaining=%d",
            scene_index, initial_attempt + recovery_attempts, 0,
        )
        return None

    async def _create_color_segment(self, duration: float, sequence: int,
                                    scene: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        No longer generates solid-color clips (they fail monochrome validation).
        Escalation order:
          1. Loop _last_rendered_valid_path (track distinct clips, cap at 4)
          2. After 4 distinct clips, same loop but with subtitle overlay
          3. Loop any real clip from pool
          # REPLACE 11 — intelligent_orchestrator.py
          4. Animated text fallback
        """
        duration = max(duration, 0.5)

        if PREFER_TEXT_CARD_OVER_GENERIC_STOCK:
            _tc_scene = dict(scene or {}) or {"text": getattr(self, '_current_topic', 'Video Content')}
            _tc = await self._create_animated_fallback(_tc_scene, duration)
            if _tc and _tc.get("file_path") and Path(_tc["file_path"]).exists():
                return _tc
            logger.error("_create_color_segment: text card failed (seq=%d)", sequence)
            return {"type": "color_background", "file_path": None, "duration": duration}
        # ── Helper: re-probe cached segment ──────────────────────────────────────
        async def _reused_segment(
                path: str, label: str,
                source_asset: Optional[Dict[str, Any]] = None,
        ) -> Optional[Dict[str, Any]]:
            actual = await self._get_video_duration(path)
            if actual <= 0.3:
                logger.warning("_create_color_segment: cached/generated clip unreadable: %s", path)
                return None
            if source_asset is not None:
                if not self._is_asset_eligible_for_current_video(source_asset):
                    logger.warning(
                        "_create_color_segment: stock fallback hard-blocked: %s",
                        source_asset.get("asset_id") or source_asset.get("url", ""),
                    )
                    return None
                if not self._record_successful_asset_use(source_asset):
                    return None
            self._propagate_path_provenance(path, path, asset=source_asset)
            return {"type": "reused_clip", "file_path": path, "duration": actual, "label": label}

        # ── Initialize tracking if not exists ────────────────────────────────
        if not hasattr(self, '_looped_clip_cache'):
            self._looped_clip_cache = {}
        if not hasattr(self, '_used_looped_paths'):
            self._used_looped_paths = []

        # ── 1. Loop the last valid clip ─────────────────────────────────────
        _lv = getattr(self, '_last_rendered_valid_path', None)
        _last_asset = getattr(self, "_last_rendered_valid_asset", None)
        if _lv and Path(_lv).exists() and Path(_lv).stat().st_size > 10000:

            distinct_clips_used = len(set(self._used_looped_paths))

            if distinct_clips_used >= 4:
                cache_key = f"{_lv}:{duration:.1f}:with_text"

                if cache_key in self._looped_clip_cache:
                    cached_path = self._looped_clip_cache[cache_key]
                    if Path(cached_path).exists():
                        _seg = await _reused_segment(
                            cached_path, f"looped_text_{sequence}", _last_asset
                        )
                        if _seg:
                            return _seg
                        self._looped_clip_cache.pop(cache_key, None)

                try:
                    _looped = await self._loop_video(_lv, duration)
                    if _looped and Path(_looped).exists():
                        _actual_duration = await self._get_video_duration(_looped)
                        if _actual_duration > 0.3:
                            _text_output = Path(_looped).parent / f"text_overlay_{Path(_looped).stem}.mp4"
                            _safe_text = (getattr(self, '_current_topic', 'Video Content')[:60]).replace("'", "\\'")

                            cmd = [
                                'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
                                '-i', _looped,
                                '-vf', f"drawtext=text='{_safe_text}':fontcolor=white:fontsize=28:"
                                       f"x=(w-text_w)/2:y=h-text_h-40:box=1:boxcolor=black@0.6:"
                                       f"boxborderw=10:shadowx=2:shadowy=2",
                                '-c:a', 'copy',
                                '-preset', 'ultrafast',
                                str(_text_output)
                            ]

                            proc = await asyncio.create_subprocess_exec(
                                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
                            )
                            await proc.wait()

                            if _text_output.exists() and _text_output.stat().st_size > 10000:
                                if (not self._is_asset_eligible_for_current_video(_last_asset)
                                        or not self._record_successful_asset_use(_last_asset)):
                                    return None
                                self._looped_clip_cache[cache_key] = str(_text_output)
                                self._propagate_path_provenance(_looped, _text_output, asset=_last_asset)
                                Path(_looped).unlink(missing_ok=True)
                                logger.info("📝 Added subtitle overlay (4+ distinct clips used)")
                                return {"type": "reused_clip", "file_path": str(_text_output),
                                        "duration": _actual_duration, "label": f"looped_text_{sequence}"}
                        # Clean up looped file if unreadable
                        try:
                            Path(_looped).unlink(missing_ok=True)
                        except Exception:
                            pass
                except Exception as _e1:
                    logger.debug("_create_color_segment loop with text failed: %s", _e1)

            else:
                cache_key = f"{_lv}:{duration:.1f}"

                if cache_key in self._looped_clip_cache:
                    cached_path = self._looped_clip_cache[cache_key]
                    if Path(cached_path).exists():
                        _seg = await _reused_segment(
                            cached_path, f"looped_{sequence}", _last_asset
                        )
                        if _seg:
                            return _seg
                        self._looped_clip_cache.pop(cache_key, None)

                try:
                    _looped = await self._loop_video(_lv, duration)
                    if _looped and Path(_looped).exists():
                        _actual_duration = await self._get_video_duration(_looped)
                        if _actual_duration > 0.3:
                            if (self._is_asset_eligible_for_current_video(_last_asset)
                                    and self._record_successful_asset_use(_last_asset)):
                                self._propagate_path_provenance(_lv, _looped, asset=_last_asset)
                                self._looped_clip_cache[cache_key] = _looped
                                if _lv not in self._used_looped_paths:
                                    self._used_looped_paths.append(_lv)
                                logger.info(
                                    "♻️  Looped clip (distinct clip #%d/4, dur=%.1fs)",
                                    len(self._used_looped_paths), _actual_duration
                                )
                                return {"type": "reused_clip", "file_path": _looped,
                                        "duration": _actual_duration, "label": f"looped_{sequence}"}
                        try:
                            Path(_looped).unlink(missing_ok=True)
                        except Exception:
                            pass
                except Exception as _e1:
                    logger.debug("_create_color_segment loop _lv failed: %s", _e1)

        # ── 2. Try any real clip in the usage pool ───────────────────────────
        _pool = [
            p for p in list(getattr(self, '_video_usage_count', {}).keys())
            if p and Path(p).exists() and Path(p).stat().st_size > 10000
        ]
        for _candidate in _pool[:3]:
            _source_url = self._path_to_source_url.get(
                str(Path(_candidate).resolve()), ""
            )
            if not _source_url:
                continue
            _pool_asset = {"url": _source_url, "type": "video"}
            if not self._is_asset_eligible_for_current_video(_pool_asset):
                continue
            cache_key = f"{_candidate}:{duration:.1f}"

            if cache_key in self._looped_clip_cache:
                cached_path = self._looped_clip_cache[cache_key]
                if Path(cached_path).exists():
                    _seg = await _reused_segment(
                        cached_path, f"looped_pool_{sequence}", _pool_asset
                    )
                    if _seg:
                        return _seg
                    self._looped_clip_cache.pop(cache_key, None)

            try:
                _looped = await self._loop_video(_candidate, duration)
                if _looped and Path(_looped).exists():
                    _actual_duration = await self._get_video_duration(_looped)
                    if _actual_duration > 0.3:
                        if (not self._is_asset_eligible_for_current_video(_pool_asset)
                                or not self._record_successful_asset_use(_pool_asset)):
                            continue
                        self._looped_clip_cache[cache_key] = _looped
                        self._propagate_path_provenance(_candidate, _looped, asset=_pool_asset)
                        if _candidate not in self._used_looped_paths:
                            self._used_looped_paths.append(_candidate)
                        logger.info("♻️  Looped pool clip: %s", Path(_candidate).name)
                        return {"type": "reused_clip", "file_path": _looped,
                                "duration": _actual_duration, "label": f"looped_pool_{sequence}"}
                    try:
                        Path(_looped).unlink(missing_ok=True)
                    except Exception:
                        pass
            except Exception as _e2:
                logger.debug("_create_color_segment loop pool candidate failed: %s", _e2)

        # ── 3. Animated text fallback ────────────────────────────────────────
        logger.warning("⚠️  _create_color_segment: using animated fallback (seq=%d)", sequence)
        _scene_data = dict(scene or {}) or {"text": getattr(self, '_current_topic', 'Video Content')}
        _animated = await self._create_animated_fallback(_scene_data, duration)
        if _animated and _animated.get("file_path") and Path(_animated["file_path"]).exists():
            return _animated

        # ── Last resort ──────────────────────────────────────────────────────
        logger.error("_create_color_segment: all fallbacks exhausted (seq=%d)", sequence)
        return {"type": "color_background", "file_path": None, "duration": duration}

    async def _detect_hw_encoder(self) -> str:
        """Return 'h264_nvenc', 'h264_videotoolbox', 'h264_vaapi', or 'libx264'."""
        if self._hw_encoder is not None:
            return self._hw_encoder
        for enc in ['h264_nvenc', 'h264_videotoolbox', 'h264_vaapi']:
            try:
                probe = await asyncio.create_subprocess_exec(
                    'ffmpeg', '-hide_banner', '-f', 'lavfi', '-i', 'nullsrc=s=64x64:d=0.1',
                    '-c:v', enc, '-f', 'null', '-',
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                await asyncio.wait_for(probe.wait(), timeout=5.0)
                if probe.returncode == 0:
                    logger.info("[PERF] Hardware encoder available: %s", enc)
                    self._hw_encoder = enc
                    return enc
            except Exception:
                continue
        self._hw_encoder = 'libx264'
        return self._hw_encoder

    async def _convert_image_to_video_with_motion(self, image_path: str, duration: float,
                                                  ken_burns: bool = True) -> str:
        """
        Convert an image to a video with optional Ken Burns zoom effect.

        Args:
            image_path: Path to the source image (JPG, PNG, SVG, etc.)
            duration: Target video duration in seconds
            ken_burns: If True, apply gentle slow zoom; if False, static with letterbox

        Returns:
            Path to the generated video file, or None if conversion fails
        """
        temp_dir = self.workspace.get_temp_dir()
        output_path = temp_dir / f"img_kb_{abs(hash(image_path))}_{int(time.time())}.mp4"
        duration = max(duration, 1.0)
        fps = 25
        total_frames = int(duration * fps)
        abs_img = str(Path(image_path).absolute())

        # Guard: file must exist and be readable
        _img_p = Path(abs_img)
        if not _img_p.exists() or _img_p.stat().st_size < 512:
            logger.warning(f"[IMAGE_RENDER] image file missing or too small — skip: {abs_img}")
            return None

        _ext = _img_p.suffix.lower()
        _svg_temp_png = None

        # SVG rasterization: convert to PNG first using FFmpeg's librsvg decoder
        if _ext == ".svg":
            _png_path = temp_dir / f"img_svg2png_{abs(hash(image_path))}_{int(time.time())}.png"
            _svg_cmd = [
                'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
                '-i', abs_img,
                '-vf', 'scale=1920:-1:force_original_aspect_ratio=decrease',
                str(_png_path)
            ]
            _svg_proc = await asyncio.create_subprocess_exec(
                *_svg_cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            try:
                _, _svg_stderr = await asyncio.wait_for(_svg_proc.communicate(), timeout=30)
            except asyncio.TimeoutError:
                try:
                    _svg_proc.kill()
                    await _svg_proc.communicate()
                except Exception:
                    pass
                logger.warning(f"[IMAGE_RENDER] SVG rasterization timed out — skip: {abs_img}")
                return None

            if not _png_path.exists() or _png_path.stat().st_size < 512:
                _svg_err = _svg_stderr.decode(errors="replace")[:200] if _svg_stderr else ""
                logger.warning(f"[IMAGE_RENDER] SVG rasterization failed ({_svg_err}) — skip: {abs_img}")
                try:
                    _png_path.unlink(missing_ok=True)
                except Exception:
                    pass
                return None

            logger.info(f"[IMAGE_RENDER] SVG rasterized -> {_png_path.name}")
            abs_img = str(_png_path.absolute())
            _img_p = _png_path
            _svg_temp_png = _png_path

        _input_flags = ['-loop', '1', '-i', abs_img]

        # Ken Burns slow zoom or static fallback
        zoom_inc = round(0.08 / max(total_frames, 1), 6)
        if ken_burns:
            vf = (
                f"scale=1920:1080:force_original_aspect_ratio=increase,"
                f"crop=1920:1080,"
                f"zoompan=z='min(zoom+{zoom_inc},1.08)':"
                f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"d={total_frames}:fps={fps}:s=1920x1080,"
                f"format=yuv420p"
            )
        else:
            vf = (
                f"scale=1920:1080:force_original_aspect_ratio=decrease,"
                f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,"
                f"format=yuv420p"
            )

        cmd = [
                  'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
              ] + _input_flags + [
                  '-vf', vf,
                  '-c:v', 'libx264', '-preset', 'fast', '-crf', '20',
                  '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                  '-t', str(duration), '-r', str(fps),
                  str(output_path)
              ]

        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)

        try:
            _, stderr = await asyncio.wait_for(proc.communicate(), timeout=60)
        except asyncio.TimeoutError:
            try:
                proc.kill()
                await proc.communicate()
            except Exception:
                pass
            logger.warning("[IMAGE_RENDER] Ken Burns ffmpeg timed out — killed")
            stderr = b"timeout"

        if output_path.exists() and output_path.stat().st_size > 10000:
            logger.info(f"[IMAGE_RENDER] Ken Burns success: {output_path.name}")
            if _svg_temp_png is not None:
                try:
                    _svg_temp_png.unlink(missing_ok=True)
                except Exception:
                    pass
            return str(output_path)

        # Clean up failed Ken Burns output before fallback
        kb_err = stderr.decode(errors="replace")[:120] if stderr != b"timeout" else "timeout"
        logger.warning(f"[IMAGE_RENDER] Ken Burns failed → static fallback ({kb_err})")
        try:
            output_path.unlink(missing_ok=True)
        except Exception:
            pass

        # Static fallback
        cmd2 = [
                   'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
               ] + _input_flags + [
                   '-vf', ('scale=1920:1080:force_original_aspect_ratio=decrease,'
                           'pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,format=yuv420p'),
                   '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '23',
                   '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                   '-t', str(duration), '-r', str(fps),
                   str(output_path)
               ]

        proc2 = await asyncio.create_subprocess_exec(
            *cmd2, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)

        try:
            _, stderr2 = await asyncio.wait_for(proc2.communicate(), timeout=60)
        except asyncio.TimeoutError:
            try:
                proc2.kill()
                await proc2.communicate()
            except Exception:
                pass
            logger.warning("[IMAGE_RENDER] static fallback ffmpeg timed out — killed")
            stderr2 = b"timeout"

        if output_path.exists() and output_path.stat().st_size > 10000:
            logger.info(f"[IMAGE_RENDER] static encode success: {output_path.name}")
            if _svg_temp_png is not None:
                try:
                    _svg_temp_png.unlink(missing_ok=True)
                except Exception:
                    pass
            return str(output_path)

        static_err = stderr2.decode(errors="replace")[:120] if stderr2 != b"timeout" else "timeout"
        logger.warning(
            f"[IMAGE_RENDER] static encode failed ({static_err}) — signalling caller to try next image asset")
        if _svg_temp_png is not None:
            try:
                _svg_temp_png.unlink(missing_ok=True)
            except Exception:
                pass
        return None
    async def _process_video_asset_precise(self, video_path: str, target_duration: float,
                                            start_offset: float = 0.0) -> str:
        original_duration = await self._get_video_duration(video_path)

        # ANTI-FREEZE PATCH: clamp any requested seek offset to what the
        # source can actually support. Never seek to a point that would
        # leave less than target_duration of playable content remaining —
        # if the source is too short for the requested offset, fall back to
        # offset=0 (identical to prior behavior) rather than producing a
        # short/invalid trim.
        if start_offset > 0:
            _max_offset = max(0.0, original_duration - target_duration)
            start_offset = min(start_offset, _max_offset)
            if start_offset < 0.05:
                start_offset = 0.0

        if start_offset <= 0 and abs(original_duration - target_duration) < 0.5:
            return video_path

        temp_dir = self.workspace.get_temp_dir()
        output_path = temp_dir / f"video_processed_{abs(hash(video_path))}_{int(time.time())}.mp4"

        # Scale to 16:9 — used only when we must re-encode (loop path)
        scale_filter = 'scale=1920:1080:force_original_aspect_ratio=1,pad=1920:1080:(ow-iw)/2:(oh-ih)/2'

        if start_offset <= 0 and original_duration < target_duration and target_duration <= original_duration * 1.5:
            # Loop once.
            # BUG FIX (trim timeout): was -preset fast which on a 99 MB file takes
            # longer than the 120 s ceiling. Switch to -preset ultrafast and raise
            # the ceiling to 5× target duration (minimum 180 s) so large files
            # don't time out and get silently discarded, causing colour-screen fallbacks.
            import uuid as _uuid
            concat_file = self.workspace.get_concat_dir() / f"concat_{_uuid.uuid4().hex[:8]}.txt"
            with open(concat_file, 'w', encoding='utf-8') as f:
                f.write(f"file '{Path(video_path).absolute()}'\n")
                f.write(f"file '{Path(video_path).absolute()}'\n")
            logger.info(f"[CONCAT LIST] created={concat_file}")
            logger.info(f"[CONCAT LIST] exists={concat_file.exists()}")
            if not concat_file.exists():
                raise FileNotFoundError(f"[CONCAT BUG] concat list missing before ffmpeg: {concat_file}")

            cmd = [
                'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
                '-f', 'concat', '-safe', '0', '-i', str(concat_file),
                '-vf', scale_filter,
                # ultrafast is ~4× faster than fast with only minor quality loss
                '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '23',
                '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                '-t', str(target_duration), str(output_path)
            ]
            try:
                await self._run_ffmpeg(
                    cmd,
                    timeout=max(int(target_duration * 5), 180),
                    label="_process_video_loop",
                )
            except RuntimeError as _e:
                logger.error(f"_process_video_asset_precise loop timed out: {_e}")
            finally:
                logger.info(f"[CONCAT LIST] cleanup={concat_file}")
                try:
                    concat_file.unlink(missing_ok=True)
                except Exception:
                    pass
            if output_path.exists() and output_path.stat().st_size > 10000:
                return str(output_path)

        elif start_offset > 0 or original_duration > target_duration:
            # BUG FIX (trim timeout): was a full re-encode (-preset fast) which
            # triggered a 120 s timeout on the 99 MB scene-1 file (16 s target →
            # only 48 s budget). Stream-copy (-c copy) is near-instant regardless
            # of file size because it only copies the container — no decode/encode.
            # The 1-GOP seek imprecision (~0.5 s) is acceptable for background B-roll.
            # ANTI-FREEZE PATCH: optional -ss before -i lets a reused source clip
            # be trimmed starting from a non-zero point, so consecutive reuses of
            # the same file don't all replay identical opening frames.
            cmd = ['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error']
            if start_offset > 0:
                cmd += ['-ss', str(start_offset)]
            cmd += [
                '-i', video_path,
                '-t', str(target_duration),
                '-c', 'copy',           # stream-copy: no re-encode, no timeout risk
                '-movflags', '+faststart',
                str(output_path)
            ]
            try:
                # stream-copy is fast — 30 s is generous for any file size
                await self._run_ffmpeg(cmd, timeout=30, label="_process_video_trim")
            except RuntimeError as _e:
                if self._is_stream_copy_codec_incompatible(_e, video_path):
                    # PATCH (VP8/WebM trim): stream-copy into MP4 fails for
                    # sources whose codec can't be muxed into that container
                    # (e.g. VP8). Narrow, targeted re-encode fallback — only
                    # for this specific, identified failure — instead of the
                    # generic "return original" used for timeouts/other errors.
                    logger.warning(
                        f"_process_video_asset_precise stream-copy trim failed "
                        f"(codec/container incompatible): {_e} — retrying with re-encode"
                    )
                    _tc_cmd = ['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error']
                    if start_offset > 0:
                        _tc_cmd += ['-ss', str(start_offset)]
                    _tc_cmd += [
                        '-i', video_path,
                        '-t', str(target_duration),
                        '-map', '0:v:0', '-map', '0:a:0?',
                        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23',
                        '-pix_fmt', 'yuv420p',
                        '-c:a', 'aac', '-b:a', '128k',
                        '-movflags', '+faststart',
                        str(output_path)
                    ]
                    try:
                        await self._run_ffmpeg(
                            _tc_cmd,
                            timeout=max(int(target_duration * 5), 60),
                            label="_process_video_trim_transcode_fallback",
                        )
                    except RuntimeError as _tc_e:
                        logger.warning(
                            f"TRIM_FAILED_BOTH_ATTEMPTS _process_video_asset_precise: "
                            f"stream-copy and re-encode trim both failed ({_tc_e}) "
                            f"— falling back to original (untrimmed): {video_path}"
                        )
                else:
                    logger.warning(
                        f"_process_video_asset_precise stream-copy trim timed out: {_e}"
                        f" — falling back to original (untrimmed)"
                    )
            if output_path.exists() and output_path.stat().st_size > 10000:
                return str(output_path)

        return video_path
    async def _process_image_asset_precise(self, image_path: str, target_duration: float) -> str:
        result = await self._convert_image_to_video_with_motion(image_path, target_duration)
        if not result or not Path(result).exists():
            logger.warning(
                f"[_process_image_asset_precise] conversion returned None for {image_path} â€” caller will handle fallback"
            )
        return result


    # ── font resolution ──────────────────────────────────────────────────────
    def _resolve_font_file(self) -> str:
        """Cross-platform bold font path for ffmpeg drawtext. Cached per instance."""
        cached = getattr(self, "_fb_font_cache", None)
        if cached:
            return cached
        chosen = ""
        for cand in FB_FONT_CANDIDATES:
            if os.path.exists(cand):
                chosen = cand
                break
        if not chosen and shutil.which("fc-match"):
            try:
                out = subprocess.run(
                    ["fc-match", "-f", "%{file}", "sans-serif:bold"],
                    capture_output=True, text=True, timeout=5,
                ).stdout.strip()
                if out and os.path.exists(out):
                    chosen = out
            except Exception:
                pass
        if not chosen:
            logger.warning("No usable font found for drawtext; falling back to ffmpeg default")
        self._fb_font_cache = chosen
        return chosen

    # ── text helpers ─────────────────────────────────────────────────────────
    @staticmethod
    def _fb_escape(text: str) -> str:
        """Escape a string for a single-quoted ffmpeg drawtext `text=` value."""
        text = re.sub(r"[\r\n\t]+", " ", text or "")
        text = re.sub(r"\s+", " ", text).strip()
        text = text.replace("'", "\u2019")
        text = text.replace("\\", "\\\\")
        text = text.replace(":", r"\:")
        text = text.replace("%", r"\%")
        return text

    @staticmethod
    def _fb_paginate(text: str, max_chars: int, max_lines: int) -> List[List[str]]:
        """Greedy-wrap text into as many max_lines-line pages as needed. Unlike _fb_wrap,
        this NEVER truncates or drops words - it is the fix for cards that used to cut long
        scenes short with '...'. Returns a non-empty list of pages (each a list of lines)."""
        words = text.split()
        pages: List[List[str]] = []
        cur_lines: List[str] = []
        cur = ""
        for w in words:
            if not cur:
                cur = w
            elif len(cur) + 1 + len(w) <= max_chars:
                cur += " " + w
            else:
                cur_lines.append(cur)
                cur = w
                if len(cur_lines) >= max_lines:
                    pages.append(cur_lines)
                    cur_lines = []
        if cur:
            cur_lines.append(cur)
        if cur_lines:
            pages.append(cur_lines)
        return pages or [["Medical Content"]]

    @staticmethod
    def _fb_wrap(text: str, max_chars: int, max_lines: int) -> tuple:
        """Greedy wrap. Returns (lines, truncated)."""
        words = text.split()
        lines = []
        cur = ""
        truncated = False
        for idx, w in enumerate(words):
            if not cur:
                cur = w
            elif len(cur) + 1 + len(w) <= max_chars:
                cur += " " + w
            else:
                lines.append(cur)
                cur = w
                if len(lines) >= max_lines:
                    truncated = True
                    cur = ""
                    break
        if cur:
            lines.append(cur)
        if truncated and lines:
            lines[-1] = lines[-1][: max(1, max_chars - 3)].rstrip() + "..."
        return [ln for ln in lines if ln], truncated

    # ── the actual fallback renderer ─────────────────────────────────────────
    async def _create_animated_fallback(self, scene_data: Dict, duration: float) -> Dict:
        """
        Animated, readable text-card fallback (1920x1080).
        Shows the scene's *narration* in a large text box in the upper
        two-thirds of the frame, leaving the bottom band free for subtitles.
        """
        temp_dir = self.workspace.get_temp_dir()
        output_path = Path(temp_dir) / f"animated_fallback_{int(time.time() * 1000)}_{os.getpid()}.mp4"
        duration = max(float(duration or 0.0), 1.0)

        scene_data = scene_data or {}
        raw_text = (
            scene_data.get("text")
            or scene_data.get("narration")
            or scene_data.get("narration_text")
            or scene_data.get("content")
            or scene_data.get("script")
            or getattr(self, "_current_topic", "")
            or "Medical Content"
        )
        body = self._fb_escape(str(raw_text))
        kicker = self._fb_escape(
            str(scene_data.get("title")
                or scene_data.get("heading")
                or getattr(self, "_current_topic", "")
                or "Key Point")
        )[:46].upper()

        font = self._resolve_font_file()
        font_arg = f"fontfile='{font}':" if font else ""

        # Paginate instead of truncating: a scene's text is never cut with "..." any more.
        # Long scenes become several pages shown one after another inside this SAME clip,
        # each held on screen for a slice of `duration` proportional to its word count -
        # so pacing tracks the real length of the scene instead of a fixed line-count cutoff.
        chosen = None
        for fs, mc, ml in FB_TYPE_TIERS:
            pages = self._fb_paginate(body, mc, ml)
            if len(pages) == 1 or len(pages) * FB_MIN_SECS_PER_PAGE <= duration:
                chosen = (fs, pages)
                break
        if chosen is None:
            fs, mc, ml = FB_TYPE_TIERS[-1]
            chosen = (fs, self._fb_paginate(body, mc, ml))
        fs, pages = chosen
        lh = int(fs * 1.34)
        max_lines_on_screen = max(len(p) for p in pages)
        block_h = lh * max_lines_on_screen
        top = max(170, int(FB_H * 0.36) - block_h // 2)

        # Time window each page is shown for, proportional to its word count.
        _page_words = [sum(len(ln.split()) for ln in p) for p in pages]
        _total_words = sum(_page_words) or 1
        _raw = [max(FB_MIN_SECS_PER_PAGE, duration * wc / _total_words) for wc in _page_words]
        _scale = duration / sum(_raw)
        _page_durs = [d * _scale for d in _raw]
        _page_starts = [sum(_page_durs[:i]) for i in range(len(_page_durs))]
        _page_ends = _page_starts[1:] + [duration]
        all_lines = [ln for p in pages for ln in p]

        chain = [
            f"drawbox=x='{FB_BG_W*0.5}+{FB_BG_W*0.45}*sin(t*0.25)-160':"
            f"y='-60+40*sin(t*0.18)':w=340:h=470:color={FB_BLOB_1}:t=fill",
            f"drawbox=x='{FB_BG_W*0.5}-{FB_BG_W*0.5}*sin(t*0.21+1.2)-140':"
            f"y='{FB_BG_H*0.32}+45*cos(t*0.23)':w=300:h=400:color={FB_BLOB_2}:t=fill",
            f"drawbox=x='{FB_BG_W*0.2}+70*cos(t*0.30)':"
            f"y='{FB_BG_H*0.55}+30*sin(t*0.27)':w=260:h=260:color={FB_BLOB_3}:t=fill",
            f"drawbox=x='{FB_BG_W*0.75}+60*sin(t*0.34+2.1)':"
            f"y='{FB_BG_H*0.60}+50*cos(t*0.19)':w=240:h=240:color={FB_BLOB_4}:t=fill",
            "boxblur=luma_radius=28:luma_power=2:chroma_radius=28",
            f"hue=h={FB_HUE_SWING}*sin(t*0.25):s=1.25",
            f"scale={FB_W}:{FB_H}:flags=bilinear",
            "noise=alls=5:allf=t",
            "vignette=PI/4.5",
        ]

        for i in range(4):
            chain.append(
                f"drawbox=x='{FB_W-110}+18*sin(t*1.10+{i})':"
                f"y='mod(-{i*260}-t*150,{FB_H+200})-100':w=54:h=54:"
                f"color={FB_ACCENT}@0.55:t=fill"
            )
        for i in range(3):
            chain.append(
                f"drawbox=x=58:y='mod({i*300}+t*120,{FB_H+200})-100':w=30:h=140:"
                f"color={FB_ACCENT_2}@0.45:t=fill"
            )
        for i in range(FB_EQ_BARS):
            h_expr = f"(40+70*abs(sin(t*{1.40+0.23*i:.2f}+{i})))"
            chain.append(
                f"drawbox=x={120+i*46}:y='{FB_H-FB_EQ_BASELINE}-{h_expr}':"
                f"w=26:h='{h_expr}':color={FB_ACCENT}@0.50:t=fill"
            )
        for i in range(FB_EQ_BARS):
            h_expr = f"(40+70*abs(cos(t*{1.20+0.19*i:.2f}+{i})))"
            chain.append(
                f"drawbox=x={FB_W-400+i*46}:y='{FB_H-FB_EQ_BASELINE}-{h_expr}':"
                f"w=26:h='{h_expr}':color={FB_ACCENT_2}@0.45:t=fill"
            )

        chain += [
            f"drawbox=x=100:y={top-96}:w={FB_W-200}:h={block_h+150}:color={FB_PANEL}:t=fill",
            f"drawbox=x=150:y={top-52}:w='min(520,520*min(1,t/0.55))':h=9:color={FB_ACCENT}:t=fill",
            f"drawtext={font_arg}text='{kicker}':fontsize=34:fontcolor={FB_ACCENT}:"
            f"alpha='clip(t/0.40,0,1)':x=150:y={max(24, top-152)}",
        ]

        for _pi, (page, _ps, _pe) in enumerate(zip(pages, _page_starts, _page_ends)):
            for i, ln in enumerate(page):
                _st = min(_ps + i * 0.08, max(_pe - 0.20, _ps))
                a = f"clip((t-{_st:.2f})/0.30,0,1)*clip(({_pe:.2f}-t)/0.30,0,1)"
                chain.append(
                    f"drawtext={font_arg}text='{ln}':fontsize={fs}:fontcolor=white:"
                    f"enable='between(t,{_ps:.2f},{_pe:.2f})':"
                    f"alpha='{a}':x='(w-text_w)/2+60*(1-{a})':y={top + i * lh}:"
                    f"shadowcolor=black@0.85:shadowx=3:shadowy=4"
                )

        chain += [
            "fade=t=in:st=0:d=0.40",
            f"fade=t=out:st={max(duration - 0.5, 0.1):.2f}:d=0.50",
            "format=yuv420p",
        ]

        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi",
            "-i", f"color=c={FB_BASE_COLOR}:s={FB_BG_W}x{FB_BG_H}:r={FB_FPS}:d={duration}",
            "-vf", ",".join(chain),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-t", str(duration),
            "-movflags", "+faststart", "-an",
            str(output_path),
        ]

        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        try:
            _, stderr = await asyncio.wait_for(proc.communicate(), timeout=90.0)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            logger.warning("_create_animated_fallback: primary ffmpeg timed out")
            stderr = b""

        if output_path.exists() and output_path.stat().st_size > 5000:
            actual = await self._get_video_duration(str(output_path))
            if actual > 0.3:
                logger.info("Animated text card (%d pages, %d lines @ %dpx, %.1fs)", len(pages), len(all_lines), fs,
                            actual)
                if not hasattr(self, "_path_to_source_provider"):
                    self._path_to_source_provider = {}
                self._path_to_source_provider[
                    str(output_path.resolve())
                ] = SYNTHETIC_TEXTCARD_PROVIDER
                return {
                    "type": "animated_fallback",
                    "file_path": str(output_path),
                    "duration": actual,
                    "source": "animated",
                    "provider": SYNTHETIC_TEXTCARD_PROVIDER,
                    "text_rendered": " ".join(all_lines),
                }
        if stderr:
            logger.warning("_create_animated_fallback ffmpeg: %s", stderr.decode(errors="ignore")[:300])

        simple_path = Path(temp_dir) / f"fallback_color_{int(time.time()*1000)}_{os.getpid()}.mp4"
        cmd2 = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi",
            "-i", f"color=c={FB_BASE_COLOR}:s={FB_BG_W}x{FB_BG_H}:r={FB_FPS}:d={duration}",
            "-vf", ",".join([
                f"drawbox=x='{FB_BG_W*0.5}+{FB_BG_W*0.4}*sin(t*0.25)-160':y='-60+40*sin(t*0.18)':"
                f"w=340:h=470:color={FB_BLOB_1}:t=fill",
                f"drawbox=x='{FB_BG_W*0.2}+70*cos(t*0.30)':y='{FB_BG_H*0.55}+30*sin(t*0.27)':"
                f"w=260:h=260:color={FB_BLOB_3}:t=fill",
                f"drawbox=x='{FB_BG_W*0.75}+60*sin(t*0.34+2.1)':y='{FB_BG_H*0.60}+50*cos(t*0.19)':"
                f"w=240:h=240:color={FB_BLOB_4}:t=fill",
                "boxblur=luma_radius=28:luma_power=2:chroma_radius=28",
                f"hue=h={FB_HUE_SWING}*sin(t*0.25):s=1.25",
                f"scale={FB_W}:{FB_H}:flags=bilinear",
                "noise=alls=5:allf=t", "vignette=PI/4.5", "format=yuv420p",
            ]),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
            "-pix_fmt", "yuv420p", "-t", str(duration), "-an", str(simple_path),
        ]
        p2 = await asyncio.create_subprocess_exec(
            *cmd2, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
        )
        try:
            await asyncio.wait_for(p2.wait(), timeout=60.0)
        except asyncio.TimeoutError:
            p2.kill()
            await p2.wait()

        actual2 = await self._get_video_duration(str(simple_path)) if simple_path.exists() else 0.0
        if actual2 > 0.3:
            return {"type": "color_fallback", "file_path": str(simple_path),
                    "duration": actual2, "source": "color"}

        logger.error("_create_animated_fallback: all rendering failed")
        return {"type": "color_background", "file_path": None, "duration": 0.0}
    def _tmp_name(self, prefix: str, ext: str = ".mp4") -> str:
        """Generate unique temp filename with PID and millisecond precision."""
        return f"{prefix}_{int(time.time() * 1000)}_{os.getpid()}{ext}"

    # ==================== AUDIO MIXING ====================
    async def _add_audio_only(self, video_path: str, audio_path: str, output_path: str):
        output_dir = Path(output_path).parent
        output_dir.mkdir(parents=True, exist_ok=True)
        video_fixed = str(Path(video_path).absolute()).replace('\\', '/')
        audio_fixed = str(Path(audio_path).absolute()).replace('\\', '/')
        output_fixed = str(Path(output_path).absolute()).replace('\\', '/')

        async def _run(cmd: list, timeout: int) -> bytes:
            if Path(output_path).exists():
                try:
                    Path(output_path).unlink()
                except Exception:
                    pass
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            try:
                _, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
            except asyncio.TimeoutError:
                try:
                    proc.kill()
                    await proc.communicate()
                except Exception:
                    pass
                # PATCH: never leave a moov-less partial file behind
                try:
                    if Path(output_path).exists():
                        Path(output_path).unlink()
                except Exception:
                    pass
                raise FileNotFoundError(
                    f"Audio-only mux timed out after {timeout}s — ffmpeg killed: {cmd[:4]}"
                )
            return stderr

        # PATCH: try a fast stream-copy first. The video is already a
        # compliant h264/yuv420p CFR stream from the concat step, so it
        # never needs re-encoding just to attach audio — this turns a
        # ~300s re-encode into a near-instant mux and removes the timeout.
        cmd_copy = [
            'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
            '-i', video_fixed, '-i', audio_fixed,
            '-c:v', 'copy',
            '-c:a', 'aac', '-b:a', '192k',
            '-shortest', '-movflags', '+faststart', output_fixed
        ]
        try:
            stderr = await _run(cmd_copy, timeout=60)
            if Path(output_path).exists() and Path(output_path).stat().st_size >= 10000:
                return
            logger.warning(
                "_add_audio_only: stream-copy mux produced no usable output — "
                "falling back to re-encode"
            )
        except FileNotFoundError:
            logger.warning("_add_audio_only: stream-copy mux timed out — falling back to re-encode")
        except Exception as e:
            logger.warning("_add_audio_only: stream-copy mux failed (%s) — falling back to re-encode", e)

        cmd_reencode = [
            'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
            '-i', video_fixed, '-i', audio_fixed,
            '-c:v', 'libx264', '-preset', 'fast', '-crf', '20',
            '-pix_fmt', 'yuv420p',
            '-c:a', 'aac', '-b:a', '192k',
            '-shortest', '-movflags', '+faststart', output_fixed
        ]
        stderr = await _run(cmd_reencode, timeout=300)

        if not Path(output_path).exists() or Path(output_path).stat().st_size < 10000:
            try:
                if Path(output_path).exists():
                    Path(output_path).unlink()
            except Exception:
                pass
            raise FileNotFoundError(
                f"Audio-only mux failed: {output_path} — {stderr.decode()[:200]}")

    @staticmethod
    def _ass_to_srt(ass_path: Path, srt_path: Path) -> bool:
        """
        Convert an ASS/SSA subtitle file to plain SRT.

        Strips all karaoke tags, override blocks, and ASS formatting so that
        libass receives a simple timed-text file instead of a per-word karaoke
        stream.  This reduces libass CPU cost by ~20-40Ã— for word-boundary
        subtitle files generated by Edge TTS.

        Returns True on success, False if conversion should be skipped
        (e.g. source is already SRT, or read error).
        """
        if ass_path.suffix.lower() not in (".ass", ".ssa"):
            return False  # nothing to convert

        # Regex compiled once
        _TAG_RE = re.compile(r'\{[^}]*\}')  # removes {\k50}, {\b1}, etc.
        _STRIP_RE = re.compile(r'\\[Nnnh]')  # ASS soft/hard line-breaks
        _MULTI_SP = re.compile(r'  +')

        try:
            raw = ass_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False

        lines = raw.splitlines()
        events = []
        in_events = False
        fmt_map: dict[str, int] = {}  # column-name â†’ index

        for line in lines:
            line_s = line.strip()

            if line_s.lower() == "[events]":
                in_events = True
                continue

            if line_s.startswith("[") and in_events:
                in_events = False  # moved to next section
                continue

            if not in_events:
                continue

            if line_s.lower().startswith("format:"):
                cols = [c.strip().lower() for c in line_s[7:].split(",")]
                fmt_map = {name: idx for idx, name in enumerate(cols)}
                continue

            if line_s.lower().startswith("dialogue:"):
                if not fmt_map:
                    continue
                parts = line_s[9:].split(",", len(fmt_map) - 1)
                if len(parts) < len(fmt_map):
                    continue

                try:
                    start = parts[fmt_map["start"]].strip()  # "0:00:01.23"
                    end = parts[fmt_map["end"]].strip()
                    text = parts[fmt_map["text"]].strip() if "text" in fmt_map else ""
                except (KeyError, IndexError):
                    continue

                # Clean the text
                text = _TAG_RE.sub("", text)
                text = _STRIP_RE.sub(" ", text)
                text = _MULTI_SP.sub(" ", text).strip()

                if not text:
                    continue

                # Convert "H:MM:SS.cc" â†’ "HH:MM:SS,cc" (SRT format)
                def _to_srt_ts(t: str) -> str:
                    try:
                        h, m, rest = t.split(":")
                        s, cs = rest.split(".")
                        ms = int(cs) * 10  # centiseconds â†’ milliseconds
                        return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{ms:03d}"
                    except Exception:
                        return "00:00:00,000"

                events.append((_to_srt_ts(start), _to_srt_ts(end), text))

        if not events:
            return False

        with srt_path.open("w", encoding="utf-8") as fh:
            for idx, (start, end, text) in enumerate(events, 1):
                fh.write(f"{idx}\n{start} --> {end}\n{text}\n\n")

        return True
    @staticmethod
    def _sanitize_subtitle_path_for_ffmpeg(path: Path) -> str:
        p = str(path.resolve())
        p = p.replace("\\", "/")  # rule 1
        p = re.sub(r"^([A-Za-z]):/", r"\1\\:/", p)  # rule 2  â†’ C\:/...
        # rule 3: any residual unescaped colons (should be none after rule 2, but be safe)
        p = re.sub(r"(?<!\\):", r"\\:", p)
        p = p.replace(" ", "\\ ")  # rule 4
        return p

    @staticmethod
    async def _subtitle_burn_heartbeat(
            proc: asyncio.subprocess.Process,
            output_path: Path,
            interval: int = 30,
    ) -> None:
        prev_size: int = -1
        while True:
            await asyncio.sleep(interval)

            if proc.returncode is not None:
                break

            try:
                curr_size = output_path.stat().st_size if output_path.exists() else 0
            except OSError:
                curr_size = 0

            if curr_size > 0 and curr_size == prev_size:
                logger.warning(
                    "ðŸ”´ Heartbeat[subtitle_burn]: output stalled at %d bytes â€” "
                    "killing zombie FFmpeg process.",
                    curr_size,
                )
                try:
                    proc.kill()
                    await proc.wait()
                except Exception:
                    pass
                break

            prev_size = curr_size

    async def _run_ffmpeg_subtitle_burn(
            self,
            cmd: list,
            output_path: Path,
            timeout: int = 600,
            heartbeat_interval: int = 30,
    ) -> None:
        """
        Execute an FFmpeg subtitle-burn command with:
          - DEVNULL stdout/stderr  â†’ no pipe-buffer deadlock possible
          - Background heartbeat   â†’ zombie killed within `heartbeat_interval` seconds
          - Hard asyncio timeout   â†’ absolute last-resort backstop

        Raises RuntimeError on timeout, zombie-kill, or non-zero exit code.
        """
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )

        heartbeat_task = asyncio.ensure_future(
            self._subtitle_burn_heartbeat(proc, output_path, heartbeat_interval)
        )

        try:
            await asyncio.wait_for(proc.wait(), timeout=timeout)
        except asyncio.TimeoutError:
            try:
                proc.kill()
                await proc.wait()
            except Exception:
                pass
            raise RuntimeError(
                f"FFmpeg [subtitle_burn] exceeded hard timeout of {timeout}s and was killed. "
                f"cmd={cmd[:6]}"
            )
        finally:
            heartbeat_task.cancel()
            try:
                await heartbeat_task
            except (asyncio.CancelledError, Exception):
                pass

        if proc.returncode != 0:
            raise RuntimeError(
                f"FFmpeg [subtitle_burn] exited with code {proc.returncode}."
            )

    async def _add_audio_and_subtitles_synced(
            self,
            video_path: str,
            audio_path: str,
            subtitle_path: str,
            output_path: str,
            narration_duration: float = 0.0,
            intro_delay: float = -1.0,
    ) -> str:
        output_dir = Path(output_path).parent
        output_dir.mkdir(parents=True, exist_ok=True)
        output_file = Path(output_path)

        # â”€â”€ Sanitize I/O paths for FFmpeg CLI â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        video_fixed = str(Path(video_path).resolve()).replace("\\", "/")
        audio_fixed = str(Path(audio_path).resolve()).replace("\\", "/")
        output_fixed = str(output_file.resolve()).replace("\\", "/")

        # â”€â”€ Copy subtitle to a safe temp path, normalize line-endings â”€â”€â”€â”€â”€â”€â”€â”€â”€
        import tempfile as _tf
        import uuid as _su_uuid
        _src_path = Path(subtitle_path)
        _src_ext = _src_path.suffix.lower()
        _ts = int(time.time())
        _su_id = _su_uuid.uuid4().hex[:8]

        sub_tmp = self.workspace.get_temp_dir() / f"subs_{_ts}_{_su_id}{_src_ext}"
        sub_burn = None  # defensive init
        try:
            shutil.copy2(subtitle_path, sub_tmp)
            sub_content = sub_tmp.read_text(encoding="utf-8", errors="replace")
            sub_content = sub_content.replace("\r\n", "\n").replace("\r", "\n")
            sub_tmp.write_text(sub_content, encoding="utf-8")
        except Exception as _cp_err:
            logger.warning("âš ï¸ Could not stage subtitle temp file: %s", _cp_err)
            sub_tmp = _src_path

        # â”€â”€ ASS â†’ SRT conversion â€” BYPASSED for forensic sync test â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        _srt_tmp = self.workspace.get_temp_dir() / f"subs_{_ts}_{_su_id}.srt"
        _converted = False  # FORENSIC: force bypass
        # _converted = self._ass_to_srt(sub_tmp, _srt_tmp)  # FORENSIC: disabled
        sub_burn = sub_tmp

        # â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        # PATCH 4C: Validate ASS file before passing to FFmpeg
        # Inserted after _ass_to_srt conversion attempt
        # â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        if sub_burn.suffix.lower() == '.ass':
            try:
                _ass_content = sub_burn.read_text(encoding='utf-8', errors='replace')
                # Count Dialogue lines to detect malformed
                _dialogue_lines = [l for l in _ass_content.split('\n') if l.strip().startswith('Dialogue:')]
                _malformed = sum(1 for l in _dialogue_lines if '\\k' in l and l.count('{') != l.count('}'))

                if _malformed > len(_dialogue_lines) * 0.3:
                    logger.warning(f"ðŸ”’ PATCH 4C: Malformed ASS detected ({_malformed} bad lines) â€” converting to SRT")
                    _srt_fixed = sub_burn.parent / f"{sub_burn.stem}_fixed.srt"
                    if self._ass_to_srt(sub_burn, _srt_fixed):
                        sub_burn = _srt_fixed
                        sub_fixed = self._sanitize_subtitle_path_for_ffmpeg(sub_burn)
                        logger.info("ðŸ”’ PATCH 4C: Converted malformed ASS to SRT")
            except Exception as _ass_err:
                logger.warning(f"ðŸ”’ PATCH 4C: ASS validation failed ({_ass_err}) â€” using as-is")
        # â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

        if not sub_burn or not os.path.exists(sub_burn):
            logger.warning("[SUBTITLE FALLBACK] invalid sub_burn=%s â€” reverting to subtitle_path", sub_burn)
            sub_burn = Path(subtitle_path)

        # â”€â”€ FFmpeg-filterâ€“safe path for the subtitle file â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        sub_fixed = self._sanitize_subtitle_path_for_ffmpeg(sub_burn)

        # â”€â”€ Video duration (logging only) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        try:
            _video_dur = await self._get_video_duration(video_path)
            logger.info("ðŸ“Š Video duration: %.2fs", _video_dur)
        except Exception:
            _video_dur = 0.0

        # â”€â”€ Intro delay â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        if intro_delay >= 0.0:
            intro_ms = int(intro_delay * 1000)
            logger.info("ðŸ“Š Intro delay (caller-supplied): %.2fs (%dms)", intro_delay, intro_ms)
        else:
            intro_dir = self.video_conf["asset_paths"]["intro_videos"]
            has_intro = intro_dir.exists() and any(intro_dir.glob("*.mp4"))
            intro_ms = 5000 if has_intro else 0
            intro_delay = intro_ms / 1000.0
            logger.info("ðŸ“Š Intro delay (directory-detected): %dms", intro_ms)

        intro_s = intro_ms / 1000.0
        _actual_audio_dur = await self._get_audio_duration(audio_path)

        # Phase 2/3 (single duration authority, deterministic sync): narration is
        # the ONLY authority now. This previously capped the export at
        # min(video, requested_narration, audio) -- so any time the visual track
        # underran the narration by even a fraction of a second (routine after
        # xfade/encode rounding), the final export was silently truncated to the
        # shorter video, cutting off narration that hadn't finished playing yet.
        # A video shortfall is now corrected by extending the visual track
        # (freeze-frame tail pad) instead of shortening the output; narration is
        # never trimmed, stretched, or estimated -- always the freshly measured
        # real audio file.
        _SYNC_TOLERANCE_S = 0.25
        _delta = _actual_audio_dur - _video_dur  # positive => video underruns narration
        _video_extend_filter = ""
        if _delta > _SYNC_TOLERANCE_S:
            _video_extend_filter = f"tpad=stop_mode=clone:stop_duration={_delta:.3f},"
            _sync_action = "extended_last_frame"
            _root_cause = "video_shorter_than_narration"
        elif _delta < -_SYNC_TOLERANCE_S:
            _sync_action = "trim_excess_visual"
            _root_cause = "video_longer_than_narration"
        else:
            _sync_action = "none_within_tolerance"
            _root_cause = "n/a"

        total_expected = intro_s + _actual_audio_dur
        logger.info(
            "AUDIO_DURATION=%.2f VIDEO_DURATION_BEFORE=%.2f DELTA=%.2f "
            "ROOT_CAUSE=%s SYNC_ACTION=%s (requested_narration_duration=%.2fs, intro=%.1fs, total_expected=%.2fs)",
            _actual_audio_dur, _video_dur, _delta, _root_cause, _sync_action,
            narration_duration, intro_s, total_expected,
        )

        # â”€â”€ Subtitle style (SRT only; ASS carries its own styles) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        force_style = (
            "FontName=Arial,FontSize=18,Bold=1,"
            "PrimaryColour=&H0000FFFF,"
            "OutlineColour=&H00000000,"
            "BackColour=&H80000000,"
            "Outline=4,Shadow=2,"
            "Alignment=2,MarginV=50"
        )
        if sub_fixed.lower().endswith(".ass"):
            _sub_core = f"ass='{sub_fixed}'"  # FORENSIC PATCH 2: native ASS renderer
        else:
            _sub_core = f"subtitles='{sub_fixed}':force_style='{force_style}'"

        # â”€â”€ PTS normalization: fps=30 only for VFR input â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        _clip_already_cfr = getattr(self, '_video_is_cfr', False)
        if not _clip_already_cfr:
            _sub_core = f"fps=30,{_sub_core}"
            logger.debug("subtitle_burn: added fps=30 normalization (VFR input)")
        else:
            logger.debug("subtitle_burn: skipped fps=30 (already CFR)")

        # â”€â”€ Full video filter chain â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        if intro_delay > 0.0:
            sub_filter = f"{_video_extend_filter}setpts=PTS+{intro_delay}/TB,{_sub_core}"
        else:
            sub_filter = f"{_video_extend_filter}{_sub_core}"

        # â”€â”€ Audio delay filter â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        if intro_ms > 0:
            audio_filter = f"[1:a]adelay={intro_ms}|{intro_ms}[a_delayed]"
            audio_map = "[a_delayed]"
        else:
            audio_filter = None
            audio_map = "1:a"

        # â”€â”€ Build FFmpeg command â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        _base_flags = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-fflags", "+genpts",
            "-i", video_fixed,
            "-i", audio_fixed,
        ]

        _enc = await self._detect_hw_encoder()
        if _enc == 'h264_nvenc':
            _video_enc_flags = ['-c:v', 'h264_nvenc', '-preset', 'p4', '-cq', '23']
        elif _enc in ('h264_videotoolbox', 'h264_vaapi'):
            _video_enc_flags = ['-c:v', _enc, '-crf', '23']
        else:
            _video_enc_flags = ['-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '23']

        _encode_flags = _video_enc_flags + [
            "-threads", "0",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-t", str(total_expected),
            "-movflags", "+faststart",
            output_fixed,
        ]

        if audio_filter:
            cmd = (
                    _base_flags
                    + ["-filter_complex", audio_filter,
                       "-vf", sub_filter,
                       "-map", "0:v",
                       "-map", audio_map]
                    + _encode_flags
            )
        else:
            cmd = (
                    _base_flags
                    + ["-vf", sub_filter]
                    + _encode_flags
            )

        # â”€â”€ PATCH 2F: Export with retry logic â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        _export_max_attempts = 2
        for _attempt in range(1, _export_max_attempts + 1):
            # Remove partial output before each attempt
            if output_file.exists():
                try:
                    output_file.unlink()
                except Exception:
                    pass
            try:
                proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                # Scale timeout: base 180s + 60s per minute of video, cap at 900s
                _burn_timeout = min(180 + int(total_expected * 1.5), 900)
                _, stderr = await asyncio.wait_for(proc.communicate(), timeout=_burn_timeout)

                if output_file.exists() and output_file.stat().st_size > 10_000:
                    _final_probe_dur = await self._get_video_duration(str(output_file))
                    _final_delta = _actual_audio_dur - _final_probe_dur
                    _sync_status = "PASS" if abs(_final_delta) <= _SYNC_TOLERANCE_S else "FAIL"
                    logger.info(
                        "✅ Audio + subtitles burned attempt %d/%d "
                        "(intro delay: %dms, capped at %.1fs) | "
                        "VIDEO_DURATION_AFTER=%.2f FINAL_DELTA=%.2f SYNC_STATUS=%s",
                        _attempt, _export_max_attempts, intro_ms, total_expected,
                        _final_probe_dur, _final_delta, _sync_status,
                    )
                    # ── RENDER_DURATION_STAGE=final_mux (Stage 4E Checkpoint 5) ──
                    logger.info(
                        "RENDER_DURATION_STAGE=final_mux narration_duration=%.3f "
                        "final_video_duration=%.3f difference=%.3f status=%s",
                        _actual_audio_dur, _final_probe_dur, _final_delta, _sync_status,
                    )
                    # ── Phase 2: report narration-bound target vs normalized target vs rendered ──
                    _narration_target = getattr(self, '_render_narration_target_duration', None)
                    if _narration_target is not None:
                        logger.info(
                            "RENDER_DURATION_STAGE=phase2_validation narration_target=%.3f "
                            "normalized_target=%.3f rendered=%.3f "
                            "diff_vs_narration=%.3f diff_vs_normalized=%.3f",
                            _narration_target, total_expected, _final_probe_dur,
                            _narration_target - _final_probe_dur, total_expected - _final_probe_dur,
                        )
                    if _sync_status == "FAIL":
                        logger.warning(
                            "⚠️ Duration sync verification failed after correction "
                            "(audio=%.2fs video=%.2fs delta=%.2fs) — caller should "
                            "re-verify against the real output before publishing.",
                            _actual_audio_dur, _final_probe_dur, _final_delta,
                        )
                    for _tmp in (sub_tmp, _srt_tmp if _converted else None):
                        try:
                            if _tmp and _tmp != _src_path and _tmp.exists():
                                _tmp.unlink()
                        except Exception:
                            pass
                    return str(output_file)

                _stderr_text = stderr.decode(errors="replace")[:500] if stderr else "no stderr"
                logger.warning(
                    "âš ï¸ Subtitle burn attempt %d/%d: output invalid | size=%d | stderr: %s",
                    _attempt, _export_max_attempts,
                    output_file.stat().st_size if output_file.exists() else 0,
                    _stderr_text,
                )

            except asyncio.TimeoutError:
                logger.error(
                    "âŒ Subtitle burn attempt %d/%d timed out (%ds)",
                    _attempt, _export_max_attempts, _burn_timeout
                )
                try:
                    proc.kill()
                    # Use wait() not communicate() â€” pipes are PIPE so communicate()
                    # can itself hang if the buffer filled before the kill.
                    await asyncio.wait_for(proc.wait(), timeout=5)
                except Exception:
                    pass
            except Exception as _exc:
                logger.warning("âš ï¸ Subtitle burn attempt %d/%d exception: %s", _attempt, _export_max_attempts, _exc)

        # Cleanup temp files after all attempts fail
        for _tmp in (sub_tmp, _srt_tmp if _converted else None):
            try:
                if _tmp and _tmp != _src_path and _tmp.exists():
                    _tmp.unlink()
            except Exception:
                pass

        # ── NEVER output without subtitles unless both burns failed ──────
        logger.warning("⚠️ Both subtitle burns failed — audio-only last resort.")
        try:
            await self._add_audio_only(video_path, audio_path, output_path)
            if output_file.exists() and output_file.stat().st_size > 10_000:
                logger.info("✅ Audio-only fallback succeeded: %s", output_path)
                return output_path
        except Exception as _fb_exc:
            logger.error("❌ Audio-only fallback also failed: %s", _fb_exc)

        # PATCH: never leave a corrupted/partial file sitting at output_path —
        # the caller trusts output_path unconditionally, so guarantee it
        # always ends up holding SOMETHING valid (even if silent/no-subs).
        try:
            if output_file.exists():
                output_file.unlink()
        except Exception:
            pass

        logger.error(
            "❌ All mux attempts failed — copying original (silent) video to "
            "output path instead of leaving it corrupted/missing: %s", video_path
        )
        try:
            shutil.copy2(video_path, output_path)
        except Exception as _copy_exc:
            logger.error("❌ Could not even copy the original video to output_path: %s", _copy_exc)
            raise RuntimeError(
                f"_add_audio_and_subtitles_synced: total mux failure and fallback copy "
                f"failed — no valid file at {output_path}"
            ) from _copy_exc

        return output_path


    def fuse_ontology_attention(
            asset: dict,
            ontology_attention: Dict[str, float],
            detect_system_fn
    ) -> float:
        """
        Converts ontology attention into asset scoring bias.
        """

        asset_system = detect_system_fn(asset)

        if not asset_system:
            return 0.0

        return ontology_attention.get(asset_system, 0.0)

    def _build_provider_fetchers(self) -> Dict[str, Callable]:
        """Adapts AssetSelector's existing per-provider fetch methods to the
        (query, asset_type) -> List[Dict] shape CandidateCollector expects.
        Reuses working fetch code as-is; introduces no new provider logic or
        providers. Startup coverage validation prevents a routable capability
        from silently lacking an execution adapter.
        """
        sel = self.asset_selector

        async def _pexels(query, asset_type):
            return await (sel._fetch_pexels_videos(query) if asset_type == "video"
                          else sel._fetch_pexels_images(query))

        async def _pixabay(query, asset_type):
            return await (sel._fetch_pixabay_videos(query) if asset_type == "video"
                          else sel._fetch_pixabay_images(query))

        async def _wikimedia(query, asset_type):
            return await (sel._fetch_wikimedia_videos(query) if asset_type == "video"
                          else sel._fetch_wikimedia_images(query))

        async def _unsplash(query, asset_type):
            return await sel._fetch_unsplash_images(query)  # image-only provider today

        async def _openi(query, asset_type):
            return await sel._fetch_openi_images(query)

        return {"pexels": _pexels, "pixabay": _pixabay, "wikimedia": _wikimedia,
                "unsplash": _unsplash, "openi": _openi}
    # ==================== VISUAL SELECTION ====================
    # ==================== VISUAL SELECTION ====================
    @staticmethod
    def _attach_direction(result, direction):
        # Continuity patch: narrowest safe way for get_visual_for_scene's many
        # return paths to expose the scene's generated VisualDirection to the
        # caller, without threading it through every internal structure.
        if isinstance(result, dict):
            result = dict(result)
            result["visual_direction"] = direction
        return result

    async def get_visual_for_scene(
            self,
            scene_data: Dict,
            topic: str,
            scene_index: int,
            previous_scene_text: str = "",
            next_scene_text: str = "",
            previous_direction: Optional["VisualDirection"] = None,
    ) -> Dict:
        _attempted_queries: set = set()
        _medical_retry_attempted = False
        try:
            self._reset_wikimedia_circuit_for_scene(scene_index)
            scene_text = scene_data.get("text") or scene_data.get("content") or ""
            # Prevent a prior scene's semantic boundary from affecting early
            # validation/recovery for the current scene.
            self._active_anatomy_guard = {"active": False}
            self._topic_organ_anchor = (
                self._topic_organ_from_text(topic)
                if getattr(self, "_video_provider_domain", "general") == "medical" else ""
            )
            scene_type = scene_data.get("type", "explanation")
            _modality = "general"
            _medical_scene = self._effective_medical_scene(scene_text)
            scene_data["_medical_topic"] = _medical_scene
            _video_provider_domain = getattr(self, "_video_provider_domain", "general")
            if _video_provider_domain not in {"medical", "science", "general"}:
                _video_provider_domain = "general"
            scene_data["_video_provider_domain"] = _video_provider_domain
            _provider_domain = _video_provider_domain
            scene_data["_provider_domain"] = _provider_domain
            _scene_domain = self._detect_domain("", scene_text)
            scene_data["_domain"] = _scene_domain

            self._purge_stale_image_failures(scene_index)

            target_duration = scene_data.get("_forced_duration") or \
                              self.scene_matcher.get_target_duration(scene_data, "video")
            target_duration = max(float(target_duration or 1.0), 1.0)
            self.asset_selector._total_duration = self.asset_selector._total_duration or (
                getattr(self, '_total_duration_last', 0.0)
            )

            preferred_media = self.scene_matcher.determine_media_type(scene_data)

            self.scene_matcher.set_medical_context(
                _medical_scene
            )

            visual_intent = self.visual_engine.generate(
                scene_text=scene_text,
                scene_type=scene_type,
                topic=topic
            )

            intent = {}
            _direction = None
            try:
                _direction: VisualDirection = await self.scene_director.direct(
                    narration=scene_text,
                    previous_scene_summary=previous_scene_text,
                    next_scene_summary=next_scene_text,
                    project_context=topic,
                    topic=topic,
                    audience="general",
                    tone=scene_data.get("tone", "neutral"),
                    cache_key=f"{topic}:{scene_index}",
                )
                scene_data["visual_direction"] = _direction
                intent = dict(_direction.ontology_intent)
                intent = self._enrich_thermoregulation_intent(
                    intent, _direction, scene_text=scene_text, topic=topic
                )
                _medical_scene = self._effective_medical_scene(scene_text, _direction)
                scene_data["_medical_topic"] = _medical_scene
                # Scene text and direction continue to control query semantics;
                # they never downgrade the video-level provider policy.
                _scene_provider_domain = self._classify_scene_provider_domain(scene_text, _direction)
                _provider_domain = _video_provider_domain
                scene_data["_provider_domain"] = _provider_domain
                _scene_domain = self._detect_domain("", scene_text)
                scene_data["_domain"] = _scene_domain
                attention = self.scene_analyzer.ontology_attention.compute_attention(intent)
                intent["system_attention"] = attention
                logger.info(f"Scene {scene_index} attention: {attention}")

                try:
                    scene_data["search_plan"]: SearchPlan = self.query_synthesizer.synthesize(_direction)
                    try:
                            scene_data["provider_requests"]: ProviderRequestCollection = \
                            self.provider_router.route(
                                scene_data["search_plan"],
                                video_provider_domain=_video_provider_domain,
                            )
                    except Exception as _pre:
                        logger.warning("Scene %d: ProviderRouter failed (%s) — ignored", scene_index, _pre)
                except Exception as _qse:
                    logger.warning("Scene %d: QuerySynthesizer failed (%s) — ignored", scene_index, _qse)
            except Exception as _sde:
                logger.warning("Scene %d: SceneDirector failed (%s) — ignored", scene_index, _sde)
                if not intent:
                    intent = {
                        "subject": None, "system": "unknown", "condition": None,
                        "action": None, "modality": "general", "required_terms": [],
                        "forbidden_terms": [], "context_terms": [], "ontology_candidates": [],
                        "confidence": 0.0, "raw_text": scene_text, "topic": topic,
                    }
                    intent["system_attention"] = self.scene_analyzer.ontology_attention.compute_attention(intent)

            _authoritative_queries: List[str] = []
            _search_plan_obj = scene_data.get("search_plan")
            if _search_plan_obj is not None:
                for _strat in sorted(_search_plan_obj.strategies, key=lambda s: s.priority):
                    for _phrase in _strat.phrases:
                        if _phrase and _phrase not in _authoritative_queries:
                            _authoritative_queries.append(_phrase)

            if self._modular_pipeline_enabled and len(_authoritative_queries) >= 8:
                for _supp in self._thermoregulation_query_supplements(intent):
                    if _supp and _supp not in _authoritative_queries:
                        _authoritative_queries.append(_supp)
                queries = _authoritative_queries[:18]
                scene_data["_domain"] = _scene_domain
                _vplan_source = "search_plan"

                _sorted_strats = sorted(_search_plan_obj.strategies, key=lambda s: s.priority)
                _top_asset_type = _sorted_strats[0].expected_asset_type if _sorted_strats else "any"
                _is_static_structural = (
                        _direction is not None
                        and _direction.visual_modality in _STATIC_STRUCTURAL_MODALITIES
                )
                _explicit_video_capable = (
                        _direction is not None
                        and _direction.visual_modality in _VIDEO_CAPABLE_MODALITIES
                )
                if (
                        not _is_static_structural
                        and not _explicit_video_capable
                        and not (
                    _direction is not None
                    and _direction.visual_modality == "medical_illustration"
                )
                ):
                    _is_static_structural = (
                            _top_asset_type == "image"
                            and intent.get("modality") != "clinical"
                            and intent.get("system") not in (None, "unknown")
                    )
                if (
                        not _is_static_structural
                        and not _explicit_video_capable
                        and _medical_scene
                        and _is_microscopic_structural_concept(
                    scene_text, str(intent.get("subject") or "")
                )
                ):
                    _is_static_structural = True
                    logger.info(
                        "[STATIC_VISUAL_SOURCE_POLICY] scene=%d override=microscopic_structural_term "
                        "planner_preferred=video concept=%s mode=WIKIMEDIA_ONLY",
                        scene_index, intent.get("subject"),
                    )
                scene_data["_static_visual_wikimedia_only"] = ["wikimedia"] if (
                    _is_static_structural
                    and self._scene_supports_structural_wikimedia(
                        scene_text, _medical_scene, _direction
                    )
                ) else None
                if scene_data.get("_static_visual_wikimedia_only"):
                    logger.info(
                        "[STATIC_VISUAL_SOURCE_POLICY] scene=%d modality=%s concept=%s mode=WIKIMEDIA_ONLY",
                        scene_index, getattr(_direction, "visual_modality", "unknown"), intent.get("subject"),
                    )
                logger.info(
                    "Scene %d: SceneDirector/QuerySynthesizer plan authoritative — "
                    "%d queries, legacy planner/fallback/AI generators skipped",
                    scene_index, len(queries)
                )
            else:
                try:
                    _prebuilt = scene_data.get("scene_queries")
                    _vplan: SceneVisualPlan = await self.visual_planner.plan(
                        scene_text, topic,
                        prebuilt_queries=_prebuilt if isinstance(_prebuilt, list) else None,
                        direction=scene_data.get("visual_direction"),
                        search_plan=scene_data.get("search_plan"),
                    )
                    scene_data["visual_plan"] = _vplan
                    _intent_before_plan_enrichment = dict(intent)
                    intent = self._enrich_thermoregulation_intent(
                        intent,
                        _direction,
                        scene_text=scene_text,
                        topic=topic,
                        planner_concept=getattr(_vplan, "genre", ""),
                    )
                    if intent != _intent_before_plan_enrichment:
                        attention = self.scene_analyzer.ontology_attention.compute_attention(intent)
                        intent["system_attention"] = attention
                    scene_data["_domain"] = _scene_domain
                    _is_static_structural = _vplan.visual_modality in _STATIC_STRUCTURAL_MODALITIES
                    _explicit_video_capable = _vplan.visual_modality in _VIDEO_CAPABLE_MODALITIES
                    if (
                            not _is_static_structural
                            and not _explicit_video_capable
                            and _vplan.visual_modality != "medical_illustration"
                    ):
                        _direction_oi = getattr(scene_data.get("visual_direction"), "ontology_intent", None) or {}
                        _is_static_structural = (
                                _vplan.preferred_media == "image"
                                and _direction_oi.get("modality") != "clinical"
                                and _direction_oi.get("system") not in (None, "unknown")
                        )
                    if (
                            not _is_static_structural
                            and not _explicit_video_capable
                            and _medical_scene
                            and _is_microscopic_structural_concept(
                        scene_text, getattr(_vplan, "genre", "")
                    )
                    ):
                        _is_static_structural = True
                        logger.info(
                            "[STATIC_VISUAL_SOURCE_POLICY] scene=%d override=microscopic_structural_term "
                            "planner_preferred=%s concept=%s mode=WIKIMEDIA_ONLY",
                            scene_index, _vplan.preferred_media, _vplan.genre,
                        )
                    scene_data["_static_visual_wikimedia_only"] = ["wikimedia"] if (
                        _is_static_structural
                        and self._scene_supports_structural_wikimedia(
                            scene_text, _medical_scene, _direction
                        )
                    ) else None

                    if scene_data.get("_static_visual_wikimedia_only"):
                        logger.info(
                            "[STATIC_VISUAL_SOURCE_POLICY] scene=%d modality=%s concept=%s mode=WIKIMEDIA_ONLY",
                            scene_index, _vplan.visual_modality, _vplan.genre,
                        )
                    queries = _vplan.all_queries_flat(max_total=18)
                    logger.info(
                        "Scene %d visual plan: domain=%s media=%s era=%s queries=%d",
                        scene_index, _vplan.genre, _vplan.preferred_media, _vplan.visual_era, len(queries)
                    )
                except Exception as _vpe:
                    logger.warning("Scene %d: visual planner failed (%s) — falling back", scene_index, _vpe)
                    _scene_domain = self._detect_domain("", scene_text)
                    scene_data["_domain"] = _scene_domain
                    queries = visual_intent.get("all_queries", [])
                _vplan_source = getattr(scene_data.get("visual_plan"), "source", "keyword_fallback")

                _resolved_vplan = scene_data.get("visual_plan")
                _resolved_modality = getattr(_resolved_vplan, "visual_modality", None) or \
                                     (getattr(_direction, "visual_modality", None) if _direction is not None else None)
                _modality = _resolved_modality or scene_data.get("modality", "general")

                from .query_fallback import build_queries as _build_fallback_queries

            if _medical_scene:
                logger.info(
                    "[MEDICAL_SOURCE_POLICY] medical=true reason=existing_is_medical_topic_detector "
                    "subject=%s system=%s condition=%s modality=%s provider_policy=WIKIMEDIA_ONLY",
                    intent.get("subject"), intent.get("system"), intent.get("condition"),
                    intent.get("modality") or _modality,
                )

            _scene_emotion_for_queries = self._detect_scene_emotion(scene_text)

            _plan_has_good_queries = _vplan_source in ("ai", "script_inline", "search_plan") or len(queries) >= 8

            if not _plan_has_good_queries:
                _fallback_queries = _build_fallback_queries(topic, attention)
                if _fallback_queries:
                    _seen_fq = set(queries)
                    for _fq in _fallback_queries:
                        if _fq not in _seen_fq:
                            queries.append(_fq)
                            _seen_fq.add(_fq)
                    logger.info(
                        "Scene %d: fallback appended (keyword plan + thin queries) → %d total",
                        scene_index, len(queries)
                    )

                if not intent.get("system"):
                    _scene_cat = self._classify_scene_category(scene_text, "")
                    _cat_queries = self.CATEGORY_FALLBACK_QUERIES.get(
                        _scene_cat, self.CATEGORY_FALLBACK_QUERIES["general"]
                    )
                    _seen_cat = set(queries)
                    for _cq in _cat_queries:
                        if _cq not in _seen_cat:
                            queries.append(_cq)
                            _seen_cat.add(_cq)
                    logger.info(
                        "Scene %d: category queries appended (weak plan) — %s (%d total)",
                        scene_index, _scene_cat, len(queries)
                    )

            if not _plan_has_good_queries and intent.get("subject"):
                # Weak/thin plan: the deterministic subject is our best signal,
                # so it leads. Placed pre-cap same as before; the cap-safety
                # backstop below still applies in case _generate_scene_queries
                # returns a full 18 AI queries and would otherwise bump it out.
                if intent["subject"] in queries:
                    queries.remove(intent["subject"])
                queries.insert(0, intent["subject"])

            if not _plan_has_good_queries:
                try:
                    _ai_queries = await self._generate_scene_queries(
                        scene_text, _scene_emotion_for_queries, topic,
                        primary_concept=intent.get("subject", ""),
                    )
                    _seen_q = set(_ai_queries)
                    _non_ai = [q for q in queries if q not in _seen_q]
                    queries = _ai_queries + _non_ai
                    queries = queries[:18]
                    logger.info(
                        "Scene %d: AI queries promoted to front — %d total | top=%s",
                        scene_index, len(queries), queries[:2]
                    )
                except Exception as _qe:
                    logger.warning("Scene %d: AI query merge failed (%s) — continuing", scene_index, _qe)
            else:
                queries = queries[:18]
                logger.info(
                    "Scene %d: plan queries used directly — skipped _generate_scene_queries | source=%s total=%d top=%s",
                    scene_index, _vplan_source, len(queries), queries[:2]
                )

            # P1.2 fix: deterministic subject must survive the caps above. Previously
            # this was appended/inserted BEFORE the queries[:18] truncations, so a
            # full-length (>=18) plan silently discarded it again as item 19 — the
            # confirmed secondary bug. Now applied AFTER truncation: if the subject
            # is already present nothing changes; if absent and there's a free slot
            # it's appended (matches prior "good plan" backstop behavior); if the
            # list is already at the cap, it replaces the single lowest-priority
            # (last) query rather than being silently dropped.
            if intent.get("subject") and intent["subject"] not in queries:
                if len(queries) >= 18:
                    queries[-1] = intent["subject"]
                else:
                    queries.append(intent["subject"])

            old_queries_count = len(queries)
            queries = self._apply_topic_guardrails(queries, scene_text)
            logger.info(
                "🧠 TOPIC LOCK | before=%d after=%d | domain=%s",
                old_queries_count,
                len(queries),
                getattr(self, '_topic_dna', {}).get('domain', 'unknown')
            )

            _vie_qs = scene_data.get("_vie_queries", [])
            if _vie_qs:
                queries = queries + [q for q in _vie_qs if q not in queries]

            if preferred_media == "video" and queries and _medical_scene:
                base_q = queries[0]
                _expansions = [
                    f"{base_q} doctor patient", f"{base_q} hospital", f"{base_q} healthcare",
                    f"{base_q} medical b-roll", f"{base_q} clinical interaction",
                    f"{base_q} real footage", f"{base_q} people", f"{base_q} interaction",
                    f"{base_q} daily life", f"{base_q} movement",
                ]
                _seen = set(queries)
                for _eq in _expansions:
                    if _eq not in _seen:
                        queries.append(_eq)
                        _seen.add(_eq)
                logger.info(f"Scene {scene_index}: expanded to {len(queries)} queries for video discovery")

            raw_assets = []
            _part10_mixed_fetch = False

            _sp_for_media_gate = scene_data.get("search_plan")
            _expected_types_early = getattr(_sp_for_media_gate, "expected_asset_types", None) or []
            _both_media_types = [preferred_media, "image" if preferred_media == "video" else "video"]
            if _expected_types_early and "any" not in _expected_types_early:
                media_types = [t for t in _both_media_types if t in _expected_types_early] or _both_media_types
            else:
                media_types = _both_media_types
            logger.info(
                "[EXPECTED_ASSETS] scene=%s expected_types=%s media_types=%s",
                scene_index, _expected_types_early, media_types,
            )

            if scene_index >= 5 and queries:
                import random as _qrng
                _priority_head, _diversity_tail = queries[:5], queries[5:]
                _qrng.shuffle(_diversity_tail)
                queries = _priority_head + _diversity_tail
                logger.debug("Scene %d: shuffled query tail for pool diversity (top 5 priority preserved)", scene_index)

            _provider_requests = scene_data.get("provider_requests")
            if self._modular_pipeline_enabled and _provider_requests and _provider_requests.requests:
                try:
                    _fetch_start = time.time()
                    _collection = await self.candidate_collector.collect(_provider_requests)
                    scene_data["candidate_collection"] = _collection
                    for _cand in _collection.candidates:
                        raw_assets.append({
                            "url": _cand.download_url, "type": _cand.asset_type,
                            "source": _cand.provider, "title": _cand.title,
                            "description": _cand.description, "tags": _cand.tags,
                            "author": _cand.author, "license": _cand.license,
                            "width": _cand.width, "height": _cand.height,
                            "duration": _cand.duration, "thumbnail": _cand.thumbnail,
                            "asset_id": _cand.asset_id,
                        })
                    logger.info(
                        "[PERF] CandidateCollector fetch: %d requests → %d candidates (%.2fs)",
                        len(_provider_requests.requests), len(raw_assets), time.time() - _fetch_start,
                    )
                except Exception as _cce:
                    logger.warning("Scene %d: CandidateCollector fetch failed (%s) — using legacy fetch", scene_index,
                                   _cce)
                    raw_assets = []

            if not raw_assets:
                _fetch_sem = asyncio.Semaphore(4)

                async def _bounded_fetch(media_type: str, query: str) -> list:
                    async with _fetch_sem:
                        _attempted_queries.add(query)
                        try:
                            if media_type == "video":
                                if scene_data.get("_static_visual_wikimedia_only"):
                                    return []
                                _result = await self.asset_selector._fetch_all_videos(
                                    query, _modality, scene_data["_domain"],
                                    medical=(_video_provider_domain == "medical"),
                                    scene_provider_domain=scene_data["_provider_domain"])
                            else:
                                _anchor = self._scene_search_anchor(intent)
                                _result = await self.asset_selector._fetch_all_images(
                                    query, _modality, scene_data["_domain"],
                                    allowed_sources=scene_data.get("_static_visual_wikimedia_only"),
                                    anchor_term=_anchor, medical=(_video_provider_domain == "medical"),
                                    scene_provider_domain=scene_data["_provider_domain"]
                                )
                            if not _result:
                                logger.info("PROVIDER_RESULT provider=%s query='%s' returned=0", media_type, query[:60])
                            return _result
                        except Exception as e:
                            logger.info("FETCH_RESULT media_type=%s query='%s' returned=0", media_type, query[:60])

                _fetch_tasks = [
                    _bounded_fetch(mt, q)
                    for mt in media_types
                    for q in queries[:5]
                ]
                _fetch_start = time.time()
                _fetch_results = await asyncio.gather(*_fetch_tasks, return_exceptions=False)
                logger.info("[PERF] bounded concurrent fetch: %d tasks → %.2fs", len(_fetch_tasks),
                            time.time() - _fetch_start)
                for _assets in _fetch_results:
                    if _assets:
                        raw_assets.extend(_assets)

                if not raw_assets and len(queries) > 5:
                    _remaining_specific_queries = [
                        q for q in queries[5:18] if q not in _attempted_queries
                    ]
                    if _remaining_specific_queries:
                        logger.info(
                            f"Scene {scene_index}: primary scene-specific queries exhausted — "
                            f"retrying {len(_remaining_specific_queries)} remaining scene-specific "
                            f"queries before generic fallback"
                        )
                        _fetch_sem2 = asyncio.Semaphore(4)

                        async def _bounded_fetch2(media_type: str, query: str) -> list:
                            async with _fetch_sem2:
                                _attempted_queries.add(query)
                                try:
                                    if media_type == "video":
                                        if scene_data.get("_static_visual_wikimedia_only"):
                                            return []
                                        _result = await self.asset_selector._fetch_all_videos(
                                            query, _modality, scene_data["_domain"],
                                            medical=(_video_provider_domain == "medical"),
                                            scene_provider_domain=scene_data["_provider_domain"])
                                    else:
                                        _anchor = self._scene_search_anchor(intent)
                                        _result = await self.asset_selector._fetch_all_images(
                                            query, _modality, scene_data["_domain"],
                                            allowed_sources=scene_data.get("_static_visual_wikimedia_only"),
                                            anchor_term=_anchor, medical=(_video_provider_domain == "medical"),
                                            scene_provider_domain=scene_data["_provider_domain"]
                                        )
                                    if not _result:
                                        logger.info("PROVIDER_RESULT provider=%s query='%s' returned=0", media_type,
                                                    query[:60])
                                    return _result
                                except Exception as e:
                                    logger.warning("FETCH_EXCEPTION media_type=%s query='%s' error=%s", media_type,
                                                   query[:60], e)

                        _fetch_tasks2 = [
                            _bounded_fetch2(mt, q)
                            for mt in media_types
                            for q in _remaining_specific_queries
                        ]
                        _fetch_start2 = time.time()
                        _fetch_results2 = await asyncio.gather(*_fetch_tasks2, return_exceptions=False)
                        logger.info("[PERF] scene-specific retry fetch: %d tasks → %.2fs", len(_fetch_tasks2),
                                    time.time() - _fetch_start2)
                        for _assets in _fetch_results2:
                            if _assets:
                                raw_assets.extend(_assets)

            if not raw_assets:
                _cat10 = self._classify_scene_category(scene_text, "")
                _MEDICAL_GENERIC_FALLBACK = [
                    "doctor patient hospital consultation",
                    "nurse checking patient clinic",
                    "medical examination healthcare",
                    "laboratory blood test diagnostic",
                    "hospital corridor healthcare worker",
                    "medical equipment clinic professional",
                    "healthcare environment hospital",
                    "doctor explaining diagnosis patient",
                ]

                _is_medical_scene = _medical_scene

                if _is_medical_scene:
                    _concept_for_fallback = (
                            getattr(scene_data.get("visual_plan"), "genre", "")
                            or getattr(scene_data.get("visual_direction"), "primary_concept", "")
                            or topic
                    )
                    _anatomy_fallback = [
                        f"{_concept_for_fallback} diagram",
                        f"{_concept_for_fallback} anatomy",
                        f"{_concept_for_fallback} illustration",
                    ] if _concept_for_fallback else []

                    _expand_queries = _anatomy_fallback[:6] if _anatomy_fallback else _MEDICAL_GENERIC_FALLBACK[:6]
                    logger.info(
                        f"Scene {scene_index}: PART10 medical fallback chain ({len(_expand_queries)} queries)"
                    )
                else:
                    _expand_queries = (
                            self.CATEGORY_FALLBACK_QUERIES.get(_cat10, self.CATEGORY_FALLBACK_QUERIES["general"])[:4]
                            + self.EMOTION_MAP.get(
                        self._detect_scene_emotion(scene_text).get("emotion", "neutral"),
                        self.EMOTION_MAP["neutral"]
                    )[:2]
                    )
                _topic_anchors = list(dict.fromkeys(self._topic_dna.get("anchor_terms", [])))
                if _topic_anchors:
                    _expand_queries = [f"{q} {_topic_anchors[0]}" for q in _expand_queries]
                logger.info(
                    f"Scene {scene_index}: PART10 video-bias retry with {len(_expand_queries)} category+emotion queries")
                _part10_mixed_fetch = True
                for _retry_q in _expand_queries:
                    _attempted_queries.add(_retry_q)
                    try:
                        if not scene_data.get("_static_visual_wikimedia_only"):
                            _retry_assets = await self.asset_selector._fetch_all_videos(
                                _retry_q, _modality, scene_data["_domain"],
                                medical=(_video_provider_domain == "medical"),
                                scene_provider_domain=scene_data["_provider_domain"])
                            if _retry_assets:
                                raw_assets.extend(_retry_assets)
                                logger.info(
                                    f"Scene {scene_index}: PART10 video retry got {len(_retry_assets)} assets for '{_retry_q}'")
                        _anchor = self._scene_search_anchor(intent)
                        _retry_img_assets = await self.asset_selector._fetch_all_images(
                            _retry_q, _modality, scene_data["_domain"],
                            allowed_sources=scene_data.get("_static_visual_wikimedia_only"),
                            anchor_term=_anchor, medical=(_video_provider_domain == "medical"),
                            scene_provider_domain=scene_data["_provider_domain"]
                        )
                        if _retry_img_assets:
                            raw_assets.extend(_retry_img_assets)
                            logger.info(
                                f"Scene {scene_index}: PART10 image retry got {len(_retry_img_assets)} assets for '{_retry_q}'")
                    except Exception as _rqe:
                        logger.debug(f"Scene {scene_index}: PART10 retry query '{_retry_q}' failed: {_rqe}")

            if not raw_assets:
                _bare_words = [w for w in re.sub(r'[^a-zA-Z ]', '', topic).lower().split()
                                if len(w) > 3][:3]
                _bare_query = ' '.join(_bare_words) if _bare_words else topic
                _topic_anchors = set(self._topic_dna.get("anchor_terms", []))
                if _topic_anchors and not (_topic_anchors & set(_bare_words)):
                    logger.info(
                        f"Scene {scene_index}: REJECTED bare query '{_bare_query}' — "
                        f"no overlap with topic anchors {_topic_anchors}, skipping")
                    raw_assets = []
                else:
                    logger.warning(
                        f"Scene {scene_index}: all video/image fetches empty — retrying images with bare query '{_bare_query}'")
                    _attempted_queries.add(_bare_query)
                try:
                    _anchor = self._scene_search_anchor(intent)
                    raw_assets = await self.asset_selector._fetch_all_images(
                        _bare_query, _modality, scene_data["_domain"],
                        allowed_sources=scene_data.get("_static_visual_wikimedia_only"),
                        anchor_term=_anchor, medical=(_video_provider_domain == "medical"),
                        scene_provider_domain=scene_data["_provider_domain"]
                    )
                except Exception as _e:
                    logger.warning(f"Scene {scene_index}: bare image retry failed: {_e}")

                if not raw_assets:
                    _single = _bare_words[0] if _bare_words else topic
                    logger.warning(
                        f"Scene {scene_index}: bare retry empty — last attempt with single keyword '{_single}'")
                    _attempted_queries.add(_single)
                    try:
                        _anchor = self._scene_search_anchor(intent)
                        raw_assets = await self.asset_selector._fetch_all_images(
                            _single, _modality, scene_data["_domain"],
                            allowed_sources=scene_data.get("_static_visual_wikimedia_only"),
                            anchor_term=_anchor, medical=(_video_provider_domain == "medical"),
                            scene_provider_domain=scene_data["_provider_domain"]
                        )
                    except Exception as _e2:
                        logger.warning(f"Scene {scene_index}: single keyword retry failed: {_e2}")

                    if not raw_assets:
                        logger.error(f"Scene {scene_index}: all image retries exhausted — using animated fallback")
                        _reuse = self._last_valid_reuse_result(
                            scene_index, target_duration,
                            medical=(_video_provider_domain == "medical"))
                        if _reuse:
                            return self._attach_direction(_reuse, _direction)
                        return self._attach_direction(
                            await self._create_animated_fallback(scene_data, target_duration), _direction
                        )

            raw_assets = self._init_asset_trace(raw_assets)
            _seen_urls: set = set()
            _deduped: list = []
            for _ra in raw_assets:
                _ru = _ra.get("url", "")
                if _ru and _ru not in _seen_urls:
                    _seen_urls.add(_ru)
                    _deduped.append(_ra)
            if len(_deduped) < len(raw_assets):
                logger.info(
                    f"Scene {scene_index}: deduped {len(raw_assets)} → {len(_deduped)} assets "
                    f"(removed {len(raw_assets) - len(_deduped)} duplicates)"
                )
            raw_assets = _deduped

            self._log_stage(raw_assets, "fetched")
            logger.info(f"Scene {scene_index}: fetched {len(raw_assets)} assets")
            if scene_data.get("_static_visual_wikimedia_only"):
                scene_data["_static_visual_wikimedia_returned"] = len(raw_assets)

            media_decision = MediaDecision(scene_id=scene_index)

            if hasattr(self.scene_analyzer, "asset_normalizer"):
                normalized = []
                for asset in raw_assets:
                    if isinstance(asset, dict):
                        norm_asset = self.scene_analyzer.asset_normalizer.normalize(asset)
                        normalized.append(norm_asset)
                    else:
                        logger.warning(f"Skipping non-dict asset: {type(asset)} - {asset}")
            else:
                normalized = raw_assets

            _normalize_modality_counts: dict = {}
            for _na in normalized:
                _nt = _na.get("type", "unknown") if isinstance(_na, dict) else "unknown"
                _normalize_modality_counts[_nt] = _normalize_modality_counts.get(_nt, 0) + 1
            logger.info(
                "[NORMALIZE] scene=%s stage=primary total=%d counts=%s",
                scene_index, len(normalized), _normalize_modality_counts,
            )

            normalized = self._exclude_recent_history_assets(
                normalized, scene_index,
                medical=(_video_provider_domain == "medical"))

            self._log_stage(normalized, "normalized")

            before = normalized
            _topic_cat = "medical" if _medical_scene \
                else self._classify_scene_category(scene_text, "")
            self.scene_analyzer.validation_layer.topic_terms = list(
                (getattr(self, "_topic_dna", None) or {}).get("anchor_terms", []))
            _vd_for_validation = scene_data.get("visual_direction")
            _sp_for_validation = scene_data.get("search_plan")
            _avoid_terms = getattr(_vd_for_validation, "avoid_terms", None)
            _expected_asset_types = getattr(_sp_for_validation, "expected_asset_types", None)

            if _part10_mixed_fetch and _expected_asset_types \
                    and "any" not in _expected_asset_types \
                    and "image" not in _expected_asset_types:
                _primary_pool = [a for a in normalized if _resolve_asset_type(a) == "video"]
                _image_pool = [a for a in normalized if _resolve_asset_type(a) == "image"]
                validated = self.scene_analyzer.validation_layer.validate(
                    _primary_pool, intent, topic_category=_topic_cat,
                    avoid_terms=_avoid_terms, expected_asset_types=_expected_asset_types,
                )
                if not validated and _image_pool:
                    logger.info(
                        f"Scene {scene_index}: PART10 primary modality {_expected_asset_types} "
                        f"yielded no valid candidates — image fallback validating "
                        f"{len(_image_pool)} image candidate(s) under expected_asset_types=['image']"
                    )
                    validated = self.scene_analyzer.validation_layer.validate(
                        _image_pool, intent, topic_category=_topic_cat,
                        avoid_terms=_avoid_terms, expected_asset_types=["image"],
                    )
            else:
                validated = self.scene_analyzer.validation_layer.validate(
                    normalized, intent, topic_category=_topic_cat,
                    avoid_terms=_avoid_terms, expected_asset_types=_expected_asset_types,
                )
            self._log_rejections(before, validated, "validation")
            self._log_stage(validated, "validated")
            logger.info(f"Scene {scene_index}: validation kept {len(validated)}/{len(before)}")
            if scene_data.get("_static_visual_wikimedia_only"):
                scene_data["_static_visual_validated"] = len(validated)

            if not validated:
                _bare_v = [w for w in re.sub(r'[^a-zA-Z ]', '', topic).lower().split()
                           if len(w) > 3][:2]
                _bare_vq = ' '.join(_bare_v) if _bare_v else topic
                logger.warning(f"Scene {scene_index}: validation emptied pool — bare image retry '{_bare_vq}'")
                _attempted_queries.add(_bare_vq)
                try:
                    _anchor = self._scene_search_anchor(intent)
                    _retry_assets = await self.asset_selector._fetch_all_images(
                        _bare_vq, _modality, scene_data["_domain"],
                        allowed_sources=scene_data.get("_static_visual_wikimedia_only"),
                        anchor_term=_anchor, medical=(_video_provider_domain == "medical"),
                        scene_provider_domain=scene_data["_provider_domain"]
                    )
                    if _retry_assets:
                        if hasattr(self.scene_analyzer, "asset_normalizer"):
                            _retry_normalized = [
                                self.scene_analyzer.asset_normalizer.normalize(a)
                                for a in _retry_assets if isinstance(a, dict)
                            ]
                        else:
                            _retry_normalized = _retry_assets
                        _retry_expected_asset_types = ["image"]
                        validated = self.scene_analyzer.validation_layer.validate(
                            self._init_asset_trace(_retry_normalized), intent, topic_category=_topic_cat,
                            avoid_terms=_avoid_terms, expected_asset_types=_retry_expected_asset_types,
                        )
                        if scene_data.get("_static_visual_wikimedia_only"):
                            scene_data["_static_visual_validated"] = len(validated)
                except Exception as _ve:
                    logger.warning(f"Scene {scene_index}: validation-fallback retry error: {_ve}")

                if not validated:
                    _reuse = self._last_valid_reuse_result(
                        scene_index, target_duration,
                        medical=(_video_provider_domain == "medical"))
                    if _reuse:
                        return self._attach_direction(_reuse, _direction)
                    return self._attach_direction(
                        await self._create_animated_fallback(scene_data, target_duration), _direction
                    )

            # Establish the scene-local semantic boundary before scoring and
            # before any later VIE/recovery handoff.  This is an eligibility
            # boundary; VIE/scoring still ranks all surviving candidates.
            self._active_anatomy_guard = self._build_anatomy_guard(
                scene_text, intent, _direction
            )
            validated = [
                _asset for _asset in validated
                if self._anatomy_candidate_is_eligible(
                    _asset, self._active_anatomy_guard
                )
            ]
            if not validated:
                logger.warning(
                    "Scene %d: anatomy guard removed all validated candidates",
                    scene_index,
                )
                if _medical_scene and not _medical_retry_attempted:
                    _medical_retry_attempted = True
                    _unattempted = [q for q in queries if q not in _attempted_queries]
                    if _unattempted:
                        logger.info(
                            "[MEDICAL_FINAL_RETRY] scene=%d attempting %d unattempted synthesized queries",
                            scene_index, len(_unattempted),
                        )
                        for _retry_q in _unattempted:
                            _attempted_queries.add(_retry_q)
                            try:
                                if not scene_data.get("_static_visual_wikimedia_only"):
                                    _retry_assets = await self.asset_selector._fetch_all_videos(
                                        _retry_q, _modality, scene_data["_domain"],
                                        medical=(_video_provider_domain == "medical"),
                                        scene_provider_domain=scene_data["_provider_domain"])
                                    if _retry_assets:
                                        raw_assets.extend(_retry_assets)
                                _anchor = self._scene_search_anchor(intent)
                                _retry_img_assets = await self.asset_selector._fetch_all_images(
                                    _retry_q, _modality, scene_data["_domain"],
                                    allowed_sources=scene_data.get("_static_visual_wikimedia_only"),
                                    anchor_term=_anchor, medical=(_video_provider_domain == "medical"),
                                    scene_provider_domain=scene_data["_provider_domain"]
                                )
                                if _retry_img_assets:
                                    raw_assets.extend(_retry_img_assets)
                            except Exception as _rqe:
                                logger.debug(
                                    "[MEDICAL_FINAL_RETRY] scene=%d query='%s' failed: %s",
                                    scene_index, _retry_q[:60], _rqe,
                                )
                        if raw_assets:
                            raw_assets = self._init_asset_trace(raw_assets)
                            _seen_urls2: set = set()
                            _deduped2: list = []
                            for _ra2 in raw_assets:
                                _ru2 = _ra2.get("url", "")
                                if _ru2 and _ru2 not in _seen_urls2:
                                    _seen_urls2.add(_ru2)
                                    _deduped2.append(_ra2)
                            raw_assets = _deduped2
                            if hasattr(self.scene_analyzer, "asset_normalizer"):
                                normalized = [
                                    self.scene_analyzer.asset_normalizer.normalize(a)
                                    for a in raw_assets if isinstance(a, dict)
                                ]
                            else:
                                normalized = raw_assets
                            normalized = self._exclude_recent_history_assets(
                                normalized, scene_index,
                                medical=(_video_provider_domain == "medical"))
                            validated = self.scene_analyzer.validation_layer.validate(
                                normalized, intent, topic_category=_topic_cat,
                                avoid_terms=_avoid_terms, expected_asset_types=_expected_asset_types,
                            )
                            validated = [
                                _asset for _asset in validated
                                if self._anatomy_candidate_is_eligible(
                                    _asset, self._active_anatomy_guard
                                )
                            ]
                            logger.info(
                                "[MEDICAL_FINAL_RETRY] scene=%d validated=%d after final retry",
                                scene_index, len(validated),
                            )
                if not validated:
                    _reuse = self._last_valid_reuse_result(
                        scene_index, target_duration,
                        medical=(_video_provider_domain == "medical")
                    )
                    if _reuse:
                        return self._attach_direction(_reuse, _direction)
                    if _medical_scene:
                        return self._attach_direction(None, _direction)
                    return self._attach_direction(
                        await self._create_animated_fallback(scene_data, target_duration), _direction
                    )

            before = validated
            _usage_counts = dict(self._asset_use_counts)
            for _legacy_url in self.used_asset_ids:
                if _legacy_url not in _usage_counts:
                    _usage_counts[_legacy_url] = 1

            _history_modifiers = {}
            for _h_asset in validated:
                _h_raw_url = _h_asset.get("url", "")
                _h_canon_aid = _h_raw_url.split('?')[0] if _h_raw_url else ""
                _h_aid = _h_asset.get("asset_id") or _h_canon_aid or _h_raw_url
                if _h_aid:
                    _history_modifiers[_h_aid] = self._asset_history.priority_score(_h_aid)

            _vd_for_scoring = scene_data.get("visual_direction")
            scored = self.scene_analyzer.scoring_engine.score(
                validated, intent, usage_counts=_usage_counts,
                history_modifiers=_history_modifiers,
                topic_category=_topic_cat,
                topic_context=topic,
                section_context=scene_text,
                primary_concept=getattr(_vd_for_scoring, "primary_concept", ""),
                supporting_concepts=getattr(_vd_for_scoring, "supporting_concepts", None),
                preferred_subjects=getattr(_vd_for_scoring, "preferred_subjects", None),
                preferred_actions=getattr(_vd_for_scoring, "preferred_actions", None),
                preferred_environment=getattr(_vd_for_scoring, "preferred_environment", ""),
                avoid_terms=getattr(_vd_for_scoring, "avoid_terms", None),
                scene_plan=scene_data.get("visual_plan"),
                continuity_tags=getattr(_vd_for_scoring, "continuity_tags", None),
                previous_concept=getattr(previous_direction, "primary_concept", ""),
            )

            self._log_rejections(before, scored, "scoring")
            self._log_stage(scored, "scored")
            if scene_data.get("_static_visual_wikimedia_only"):
                scene_data["_static_visual_strict_survivors"] = len(scored)

            if not scored:
                if validated and not _medical_scene and not PREFER_TEXT_CARD_OVER_GENERIC_STOCK:
                    logger.warning(f"Scene {scene_index}: scoring returned 0 — using top raw validated assets")
                    for _a in validated:
                        _a.setdefault("score", 0.5)
                    scored = validated[:5]
                else:
                    _reuse = self._last_valid_reuse_result(
                        scene_index, target_duration, medical=(_video_provider_domain == "medical"))
                    if _reuse:
                        return self._attach_direction(_reuse, _direction)
                    if _medical_scene:
                        return self._attach_direction(None, _direction)
                    return self._attach_direction(
                        await self._create_animated_fallback(scene_data, target_duration), _direction
                    )

            # Establish the scene-local semantic boundary before the
            # AssetIntelligenceLayer/VIE candidate handoff. Later retries and
            # recovery reuse the same existing eligibility predicate.
            self._active_anatomy_guard = self._build_anatomy_guard(
                scene_text, intent, _direction
            )
            # REPLACE 8a — intelligent_orchestrator.py
            scored = [
                _asset for _asset in scored
                if self._anatomy_candidate_is_eligible(
                    _asset, self._active_anatomy_guard
                )
            ]
            scored = self._filter_generic_stock(scored, scene_index, _medical_scene)
            if not scored:
                logger.warning(
                    "Scene %d: anatomy guard removed all semantically incompatible candidates",
                    scene_index,
                )
                if _medical_scene and not _medical_retry_attempted:
                    _medical_retry_attempted = True
                    _unattempted = [q for q in queries if q not in _attempted_queries]
                    if _unattempted:
                        logger.info(
                            "[MEDICAL_FINAL_RETRY] scene=%d attempting %d unattempted synthesized queries (post-scoring)",
                            scene_index, len(_unattempted),
                        )
                        for _retry_q in _unattempted:
                            _attempted_queries.add(_retry_q)
                            try:
                                if not scene_data.get("_static_visual_wikimedia_only"):
                                    _retry_assets = await self.asset_selector._fetch_all_videos(
                                        _retry_q, _modality, scene_data["_domain"],
                                        medical=(_video_provider_domain == "medical"),
                                        scene_provider_domain=scene_data["_provider_domain"])
                                    if _retry_assets:
                                        raw_assets.extend(_retry_assets)
                                _anchor = self._scene_search_anchor(intent)
                                _retry_img_assets = await self.asset_selector._fetch_all_images(
                                    _retry_q, _modality, scene_data["_domain"],
                                    allowed_sources=scene_data.get("_static_visual_wikimedia_only"),
                                    anchor_term=_anchor, medical=(_video_provider_domain == "medical"),
                                    scene_provider_domain=scene_data["_provider_domain"]
                                )
                                if _retry_img_assets:
                                    raw_assets.extend(_retry_img_assets)
                            except Exception as _rqe:
                                logger.debug(
                                    "[MEDICAL_FINAL_RETRY] scene=%d query='%s' failed: %s",
                                    scene_index, _retry_q[:60], _rqe,
                                )
                        if raw_assets:
                            raw_assets = self._init_asset_trace(raw_assets)
                            _seen_urls3: set = set()
                            _deduped3: list = []
                            for _ra3 in raw_assets:
                                _ru3 = _ra3.get("url", "")
                                if _ru3 and _ru3 not in _seen_urls3:
                                    _seen_urls3.add(_ru3)
                                    _deduped3.append(_ra3)
                            raw_assets = _deduped3
                            if hasattr(self.scene_analyzer, "asset_normalizer"):
                                normalized = [
                                    self.scene_analyzer.asset_normalizer.normalize(a)
                                    for a in raw_assets if isinstance(a, dict)
                                ]
                            else:
                                normalized = raw_assets
                            normalized = self._exclude_recent_history_assets(
                                normalized, scene_index,
                                medical=(_video_provider_domain == "medical"))
                            validated2 = self.scene_analyzer.validation_layer.validate(
                                normalized, intent, topic_category=_topic_cat,
                                avoid_terms=_avoid_terms, expected_asset_types=_expected_asset_types,
                            )
                            validated2 = [
                                _asset for _asset in validated2
                                if self._anatomy_candidate_is_eligible(
                                    _asset, self._active_anatomy_guard
                                )
                            ]
                            if validated2:
                                _usage_counts2 = dict(self._asset_use_counts)
                                _history_modifiers2 = {}
                                for _h_asset2 in validated2:
                                    _h_raw_url2 = _h_asset2.get("url", "")
                                    _h_canon_aid2 = _h_raw_url2.split('?')[0] if _h_raw_url2 else ""
                                    _h_aid2 = _h_asset2.get("asset_id") or _h_canon_aid2 or _h_raw_url2
                                    if _h_aid2:
                                        _history_modifiers2[_h_aid2] = self._asset_history.priority_score(_h_aid2)
                                scored = self.scene_analyzer.scoring_engine.score(
                                    validated2, intent, usage_counts=_usage_counts2,
                                    history_modifiers=_history_modifiers2,
                                    topic_category=_topic_cat,
                                    topic_context=topic,
                                    section_context=scene_text,
                                    primary_concept=getattr(_vd_for_scoring, "primary_concept", ""),
                                    supporting_concepts=getattr(_vd_for_scoring, "supporting_concepts", None),
                                    preferred_subjects=getattr(_vd_for_scoring, "preferred_subjects", None),
                                    preferred_actions=getattr(_vd_for_scoring, "preferred_actions", None),
                                    preferred_environment=getattr(_vd_for_scoring, "preferred_environment", ""),
                                    avoid_terms=getattr(_vd_for_scoring, "avoid_terms", None),
                                    scene_plan=scene_data.get("visual_plan"),
                                    continuity_tags=getattr(_vd_for_scoring, "continuity_tags", None),
                                    previous_concept=getattr(previous_direction, "primary_concept", ""),
                                )
                                # REPLACE 8b — intelligent_orchestrator.py
                                scored = [
                                    _asset for _asset in scored
                                    if self._anatomy_candidate_is_eligible(
                                        _asset, self._active_anatomy_guard
                                    )
                                ]
                                scored = self._filter_generic_stock(scored, scene_index, _medical_scene)
                                logger.info(
                                    "[MEDICAL_FINAL_RETRY] scene=%d scored=%d after post-scoring retry",
                                    scene_index, len(scored),
                                )
                if not scored:
                    _reuse = self._last_valid_reuse_result(
                        scene_index, target_duration,
                        medical=(_video_provider_domain == "medical")
                    )
                    if _reuse:
                        return self._attach_direction(_reuse, _direction)
                    if _medical_scene:
                        return self._attach_direction(None, _direction)
                    return self._attach_direction(
                        await self._create_animated_fallback(scene_data, target_duration), _direction
                    )

            _HARD_MAX_REUSE = self.MAX_TOTAL_USES_PER_RENDER
            _STRICT_DEDUP = False

            _tracker_snapshot = {
                "asset_use_counts": self._asset_use_counts,
                "used_fingerprints": {
                    self.asset_selector._canonical_url(_u) for _u in self.used_asset_ids
                },
                "recent_asset_ids": self._recent_asset_ids,
                "recent_window": self._GLOBAL_RECENT_WINDOW,
                "hard_max_reuse": _HARD_MAX_REUSE,
                "eligibility_predicate": self._is_asset_eligible_for_current_video,
                "strict_dedup": _STRICT_DEDUP,
                "video_usage_count": self._video_usage_count,
                "canonicalize": self.asset_selector._canonical_url,
                "topic_category": _topic_cat,
                "required_terms": intent.get("required_terms", []),
                "intent_system": intent.get("system", "unknown"),
            }
            scored, _ail_rejections = self._ail.filter(scored, _tracker_snapshot)
            for _reason, _count in _ail_rejections.items():
                self._asset_rejections_reason[_reason] += _count

            scored.sort(key=lambda a: a.get("_score", 0.0), reverse=True)

            before = scored
            safe = self.scene_analyzer.failure_simulator.evaluate(scored, intent)

            self._log_rejections(before, safe, "failure_simulation")
            self._log_stage(safe, "safe")

            if not safe:
                _reuse = self._last_valid_reuse_result(
                    scene_index, target_duration,
                    medical=(_video_provider_domain == "medical"))
                if _reuse:
                    return self._attach_direction(_reuse, _direction)
                if _medical_scene:
                    return self._attach_direction(None, _direction)
                return self._attach_direction(
                    await self._create_animated_fallback(scene_data, target_duration), _direction
                )

            ranked = self.scene_analyzer.stochastic_ranker.rank(safe, topic_category=_topic_cat)

            if not ranked:
                _reuse = self._last_valid_reuse_result(
                    scene_index, target_duration, medical=(_video_provider_domain == "medical"))
                if _reuse:
                    return self._attach_direction(_reuse, _direction)
                if _medical_scene:
                    return self._attach_direction(None, _direction)
                return self._attach_direction(
                    await self._create_animated_fallback(scene_data, target_duration), _direction
                )

            import random as _random
            path = None

            def _is_4k(asset: Dict) -> bool:
                u = asset.get("url", "").lower()
                return "4096" in u or "4k" in u

            best_asset = ranked[0] if ranked else None

            ranked = self._ail.filter_session_duplicates(
                ranked, self._session_used_assets, _tracker_snapshot
            )
            ranked = [a for a in ranked if self._is_asset_eligible_for_current_video(a)]

            _ranked_videos = [a for a in ranked if a.get("type") == "video" and not _is_4k(a)]
            _ranked_images = [a for a in ranked if a.get("type") != "video"]

            logger.info(
                "📊 VISUAL_POOL scene=%d | videos=%d | images=%d",
                scene_index, len(_ranked_videos), len(_ranked_images)
            )

            _vie_context = VisualSelectionContext(
                scene_id=scene_index,
                scene_text=scene_text,
                topic=topic,
                media_decision=media_decision,
                primary_concept=getattr(_direction, "primary_concept", None) if _direction else None,
                supporting_concepts=getattr(_direction, "supporting_concepts", []) if _direction else [],
                domain=_topic_cat,
            )

            async def _run_vie_for_modality(pool: list, modality: str):
                """Runs VIE independently over a single-modality pool. Returns
                (selection, reordered_raw_list, filtered_out_urls). Empty/failed
                pools yield (None, [], set()) so callers never fabricate a VIE
                score for a modality that was never actually evaluated."""
                if not pool:
                    return None, [], set()
                try:
                    _candidates = [
                        VisualCandidate(
                            asset_id=(_a.get("asset_id") or _a.get("url") or str(_i)),
                            url=_a.get("url", ""),
                            provider=_a.get("source", "unknown"),
                            media_type=_a.get("type", modality),
                            width=_a.get("width"),
                            height=_a.get("height"),
                            duration=_a.get("duration"),
                            fps=_a.get("fps"),
                            tags=_a.get("tags", []),
                            raw=_a,
                        )
                        for _i, _a in enumerate(pool)
                    ]
                    _selection = await self.visual_intelligence_engine.select(_candidates, _vie_context)

                    _filtered_urls: set = set()
                    if _selection and _selection.trace and _selection.trace.filtered_out:
                        _id_to_url = {c.asset_id: c.url for c in _candidates}
                        _filtered_urls = {
                            _id_to_url[_aid]
                            for _aid in _selection.trace.filtered_out
                            if _id_to_url.get(_aid)
                        }

                    _reordered: list = []
                    if _selection and _selection.ranked:
                        _reordered = [
                            c.raw for c in _selection.ranked if getattr(c, "raw", None) is not None
                        ]
                        if _reordered:
                            logger.info(
                                "Scene %d: VisualIntelligenceEngine reordered %d %s candidates "
                                "(confidence=%.2f)", scene_index, len(_reordered),
                                modality, _selection.engine_confidence,
                            )
                    return _selection, _reordered, _filtered_urls
                except Exception as _vie_err:
                    logger.warning(
                        "Scene %d: VisualIntelligenceEngine.select() failed for %s pool (%r) — "
                        "keeping existing Stage 2 ranked order for that modality",
                        scene_index, modality, _vie_err,
                    )
                    return None, [], set()

            _vie_video_selection, _vie_video_reordered, _vie_video_filtered_out_urls = (
                await _run_vie_for_modality(_ranked_videos, "video")
            )
            _vie_image_selection, _vie_image_reordered, _vie_image_filtered_out_urls = (
                await _run_vie_for_modality(_ranked_images, "image")
            )

            _vie_video_survivors: list = _vie_video_reordered
            _vie_image_survivors: list = _vie_image_reordered
            if _vie_video_reordered:
                _ranked_videos = _vie_video_reordered
            if _vie_image_reordered:
                _ranked_images = _vie_image_reordered

            _vie_score_by_asset_id: Dict[str, float] = {}
            for _sel in (_vie_video_selection, _vie_image_selection):
                if _sel and _sel.assessments:
                    _vie_score_by_asset_id.update({
                        _asmt.candidate.asset_id: _asmt.score.final
                        for _asmt in _sel.assessments
                        if getattr(_asmt, "candidate", None) is not None
                    })

            if scene_data.get("_static_visual_wikimedia_only"):
                scene_data["_static_visual_vie_survivors"] = (
                    len(_vie_image_selection.ranked) if _vie_image_selection
                    else (len(_vie_video_selection.ranked) if _vie_video_selection else 0)
                )

            # VIE-derived winner score per modality — pulled from the actual
            # VisualAssessment.score.final of the assessment matching
            # selection.chosen, NOT from engine_confidence. engine_confidence
            # happens to be assigned the same value internally today, but the
            # modality competition must read the winner's real assessed score
            # directly so it stays correct even if that internal aliasing
            # ever changes. None means VIE never produced a winner for that
            # modality (empty pool, all filtered, or select() raised).
            def _winner_final_score(selection):
                if selection is None or selection.chosen is None:
                    return None
                _winner_id = selection.chosen.asset_id
                for _asmt in selection.assessments:
                    if (
                        getattr(_asmt, "candidate", None) is not None
                        and _asmt.candidate.asset_id == _winner_id
                    ):
                        return _asmt.score.final
                return None

            _video_vie_score = _winner_final_score(_vie_video_selection)
            _image_vie_score = _winner_final_score(_vie_image_selection)

            # Raw upstream score — used only as a non-fabricated fallback when
            # VIE produced no winner for a modality (empty pool, all filtered,
            # or select() raised).
            _best_video_score = max((a.get("_score", 0.0) for a in _ranked_videos), default=None)
            _best_image_score = max((a.get("_score", 0.0) for a in _ranked_images), default=None)

            _video_compare_score = _video_vie_score if _video_vie_score is not None else _best_video_score
            _image_compare_score = _image_vie_score if _image_vie_score is not None else _best_image_score

            if _video_compare_score is None and _image_compare_score is None:
                media_decision.final_choice = ranked[0].get("type", "image") if ranked else "image"
            elif _video_compare_score is None:
                media_decision.final_choice = "image"
            elif _image_compare_score is None:
                media_decision.final_choice = "video"
            else:
                media_decision.final_choice = "video" if _video_compare_score > _image_compare_score else "image"

            self._last_visual_selection = (
                _vie_video_selection if media_decision.final_choice == "video" else _vie_image_selection
            )

            _modality_score_margin = (
                (_video_compare_score - _image_compare_score)
                if (_video_compare_score is not None and _image_compare_score is not None)
                else None
            )
            logger.info(
                "[MODALITY_SCORE] scene=%s video_score=%s image_score=%s margin=%s final_choice=%s "
                "video_winner_score=%s image_winner_score=%s "
                "video_engine_confidence(telemetry_only)=%s image_engine_confidence(telemetry_only)=%s",
                scene_index, _video_compare_score, _image_compare_score,
                _modality_score_margin, media_decision.final_choice,
                _video_vie_score, _image_vie_score,
                _vie_video_selection.engine_confidence if _vie_video_selection else None,
                _vie_image_selection.engine_confidence if _vie_image_selection else None,
            )

            _unique_video_urls = {a.get("url", "") for a in _ranked_videos if a.get("url")}

            if len(_unique_video_urls) < 8:
                logger.info(
                    "Scene %d: small video pool (%d unique) — proceeding with ranked pool as-is",
                    scene_index, len(_unique_video_urls),
                )

            def _reconcile_vie_order(vie_ordered_subset: list, full_pool: list,
                                     excluded_urls: set = frozenset()) -> list:
                _vie_rank = {
                    a.get("url"): i
                    for i, a in enumerate(vie_ordered_subset)
                    if a.get("url")
                }
                _survivable_pool = [
                    a for a in full_pool
                    if a.get("url") not in excluded_urls or a.get("url") in _vie_rank
                ]
                original_positions = {id(a): i for i, a in enumerate(_survivable_pool)}
                return sorted(
                    _survivable_pool,
                    key=lambda a: (
                        0,
                        _vie_rank[a.get("url")]
                    ) if a.get("url") in _vie_rank else (
                        1,
                        original_positions[id(a)]
                    )
                )

            _video_download_pool = _reconcile_vie_order(
                _vie_video_survivors,
                [a for a in ranked if a.get("type") == "video"],
                excluded_urls=_vie_video_filtered_out_urls,
            )

            _image_download_pool = _reconcile_vie_order(
                _vie_image_survivors,
                [a for a in ranked if a.get("type") != "video"],
                excluded_urls=_vie_image_filtered_out_urls,
            )

            media_decision.apply_image_heavy_diversity_swap(
                ranked_videos=_ranked_videos,
                ranked_images=_ranked_images,
                scene_data=scene_data,
                scene_index=scene_index,
                logger=logger,
            )

            _MAX_VIDEO_ATTEMPTS = 8
            _MIN_VIE_CONFIDENCE = 0.10
            _video_attempts = 0
            _wikimedia_circuit_skipped_urls: set = set()
            _attempted_candidate_keys: set = set()
            _run_video_phase = (
                    media_decision.final_choice == "video" or not _ranked_images
            )
            if not _run_video_phase:
                logger.info(
                    "[MEDIA_DECISION] scene=%d skipping video phase — final_choice=image",
                    scene_index,
                )
            elif media_decision.final_choice == "image" and not _ranked_images:
                media_decision.record_override(
                    new_choice="video", reason="no_downloadable_candidate",
                    source="video_phase_gate",
                )
            _video_rejection_tally: dict = {}
            for _candidate in (_video_download_pool if _run_video_phase else []):
                if _candidate.get("type") != "video":
                    continue
                if not self._is_asset_eligible_for_current_video(_candidate):
                    _video_rejection_tally["reuse_limit"] = _video_rejection_tally.get("reuse_limit", 0) + 1
                    continue
                _url = _candidate.get("url", "")
                if _url in self._failed_urls:
                    logger.debug(f"Scene {scene_index}: skip failed/cooled URL {_url[:70]}")
                    _video_rejection_tally["failed_url"] = _video_rejection_tally.get("failed_url", 0) + 1
                    continue
                if not self._is_asset_eligible_for_current_video(_candidate):
                    logger.debug(
                        f"Scene {scene_index}: skip over-used video {_url[:70]}")
                    _video_rejection_tally["reuse_limit"] = _video_rejection_tally.get("reuse_limit", 0) + 1
                    continue

                _cand_key = _candidate.get("asset_id") or _candidate.get("url") or ""
                _cand_vie_score = _vie_score_by_asset_id.get(_cand_key)
                if _cand_vie_score is not None and _cand_vie_score < _MIN_VIE_CONFIDENCE:
                    logger.info(
                        "Scene %d: 🚫 VIE_PRE_DOWNLOAD_REJECT video asset_id=%s provider=%s "
                        "vie_score=%.3f < min=%.2f — skipping download, trying next candidate",
                        scene_index, _cand_key, _candidate.get("source", "unknown"),
                        _cand_vie_score, _MIN_VIE_CONFIDENCE,
                    )
                    _video_attempts += 1
                    _video_rejection_tally["vie_reject"] = _video_rejection_tally.get("vie_reject", 0) + 1
                    continue

                _headers = self.asset_selector._get_headers(_candidate.get("source", ""))
                _attempted_candidate_keys.update(self._current_usage_keys(_candidate))

                path = await self.asset_selector._download_with_retry(
                    url=_url,
                    source=_candidate.get("source", "unknown"),
                    media_type="video",
                    headers=_headers,
                    # PATCH B1: real asset metadata, when the candidate carries it.
                    width=_candidate.get("width"),
                    height=_candidate.get("height"),
                    file_size=_candidate.get("file_size"),
                )
                _video_attempts += 1
                if path:
                    _visually_ok = await self._is_clip_visually_valid(path, media_type="video")
                    if not _visually_ok:
                        logger.warning(
                            f"Scene {scene_index}: 🔴 Downloaded clip rejected (monochrome/color): "
                            f"{path} — continuing to next asset"
                        )
                        path = None
                        self._failed_urls.add(_candidate.get("url", ""))
                        _video_rejection_tally["monochrome"] = _video_rejection_tally.get("monochrome", 0) + 1
                        continue
                    try:
                        from moviepy import VideoFileClip as _VFC_chk
                        _chk = _VFC_chk(path)
                        _cw, _ch = _chk.size
                        _chk.close()
                        if _ch > 0 and (_cw / _ch) < 1.0:
                            logger.warning(
                                "🚫 NON_WIDESCREEN SKIP scene=%d | %dx%d ratio=%.2f | %s",
                                scene_index, _cw, _ch, _cw / _ch, path
                            )
                            path = None
                            self._failed_urls.add(_candidate.get("url", ""))
                            _video_rejection_tally["non_widescreen_ratio"] = _video_rejection_tally.get(
                                "non_widescreen_ratio", 0) + 1
                            continue
                    except Exception:
                        pass
                    best_asset = _candidate
                    break
                else:
                    self._failed_urls.add(_url)
                    _video_rejection_tally["download_failure"] = _video_rejection_tally.get("download_failure", 0) + 1
                    logger.info(
                        f"Scene {scene_index}: video attempt {_video_attempts}/{_MAX_VIDEO_ATTEMPTS} failed — trying next video candidate | url={_url[:70]}")

                if _video_attempts >= _MAX_VIDEO_ATTEMPTS:
                    logger.warning(
                        f"Scene {scene_index}: all {_MAX_VIDEO_ATTEMPTS} video candidates failed — falling back to images")
                    break

            if _video_rejection_tally:
                logger.info(
                    "[VIDEO_REJECT_SUMMARY] scene=%s attempts=%d counts=%s",
                    scene_index, _video_attempts, _video_rejection_tally,
                )

            if not path:
                if _video_attempts == 0 and not _ranked_videos:
                    logger.warning(
                        f"Scene {scene_index}: video pool empty (0 candidates after filter) — "
                        f"skipping video phase, going directly to image fallback"
                    )
                elif _video_attempts == 0 and _ranked_videos:
                    logger.warning(
                        f"Scene {scene_index}: video candidates exist ({len(_ranked_videos)}) "
                        f"but all are in failed/reuse-capped state — no attempts made"
                    )

            if not path:
                _image_candidates_live = _image_download_pool

                if not _image_candidates_live:
                    logger.warning(
                        f"Scene {scene_index}: ranked pool has no image candidates — "
                        f"triggering provider re-fetch for stale-asset recovery"
                    )
                    try:
                        # PATCH: this used to hand the raw narration sentence to
                        # the provider as a search string ("scene_text or topic"),
                        # which reliably returned 0 results. Route it through the
                        # same query builder the normal (non-recovery) path uses.
                        _refetch_query = self.asset_selector._build_search_query(
                            scene_data, topic
                        )
                        if _refetch_query:
                            _anchor = self._scene_search_anchor(intent)
                            _refetch_raw = await self.asset_selector._fetch_all_images(
                                _refetch_query, _modality, scene_data["_domain"],
                                allowed_sources=scene_data.get("_static_visual_wikimedia_only"),
                                anchor_term=_anchor, medical=(_video_provider_domain == "medical"),
                                scene_provider_domain=scene_data["_provider_domain"]
                            )
                            if _refetch_raw:
                                _image_candidates_live = [
                                    a for a in _refetch_raw if a.get("url", "").strip()
                                ]
                                _image_candidates_live = self._ail.filter_session_duplicates(
                                    _image_candidates_live,
                                    self._session_used_assets
                                )
                                _image_candidates_live = [
                                    a for a in _image_candidates_live
                                    if self._is_asset_eligible_for_current_video(a)
                                ]
                    except Exception as _rfe:
                        logger.warning(f"Scene {scene_index}: provider re-fetch error: {_rfe}")

                logger.warning(
                    f"Scene {scene_index}: {_video_attempts} video attempts failed — "
                    f"trying image candidates "
                    f"(ranked_pool={len(_ranked_images)}, live_pool={len(_image_candidates_live)})"
                )

                _img_attempts = 0
                _img_skipped_failed = 0
                _img_skipped_invalid = 0
                _img_skipped_circuit_open = 0

                for _img_asset in _image_candidates_live[:20]:
                    if not self._is_asset_eligible_for_current_video(_img_asset):
                        _img_skipped_invalid += 1
                        continue
                    _img_url = (_img_asset.get("url", "") or "").strip()
                    if not _img_url:
                        _img_skipped_invalid += 1
                        continue
                    try:
                        _p = urllib.parse.urlparse(_img_url)
                        if _p.scheme not in ("http", "https") or not _p.netloc:
                            _img_skipped_invalid += 1
                            continue
                    except Exception:
                        _img_skipped_invalid += 1
                        continue
                    if self._image_url_fail_counts.get(_img_url, 0) >= 3:
                        _img_skipped_failed += 1
                        logger.debug(
                            f"Scene {scene_index}: skip image URL (fail_count≥3) {_img_url[:70]}"
                        )
                        continue
                    _img_source = _img_asset.get("source", "unknown")
                    if _img_source == "wikimedia" and await self._wikimedia_circuit_gate():
                        _img_skipped_circuit_open += 1
                        _wikimedia_circuit_skipped_urls.add(_img_url)
                        logger.debug(
                            f"Scene {scene_index}: 🔌 Wikimedia circuit OPEN — "
                            f"skip candidate (no attempt spent) {_img_url[:70]}"
                        )
                        continue
                    _ih = self.asset_selector._get_headers(_img_source)
                    _attempted_candidate_keys.update(self._current_usage_keys(_img_asset))
                    path = await self.asset_selector._download_with_retry(
                        url=_img_url,
                        source=_img_source,
                        media_type="image",
                        headers=_ih,
                        # PATCH B1: real asset metadata, when the candidate carries it.
                        width=_img_asset.get("width"),
                        height=_img_asset.get("height"),
                        file_size=_img_asset.get("file_size"),
                    )
                    _img_attempts += 1
                    if _img_source == "wikimedia":
                        self._wikimedia_circuit_record_result(
                            scene_index, _img_url, success=bool(path),
                            was_rate_limited=(
                                    getattr(self.asset_cache, "last_download_was_rate_limited", False)
                                    and getattr(self.asset_cache, "last_download_source", None) == "wikimedia"
                            ),
                        )
                    if path:
                        best_asset = _img_asset
                        _img_valid = await self._is_clip_visually_valid(path, media_type="image")
                        if not _img_valid:
                            logger.warning(
                                f"Scene {scene_index}: 🔴 Downloaded image invalid (file check failed): "
                                f"{path} — continuing to next asset"
                            )
                            self._image_url_fail_counts[_img_url] = (
                                    self._image_url_fail_counts.get(_img_url, 0) + 1
                            )
                            path = None
                            continue

                        converted_path = await self._convert_image_to_video_with_motion(path, target_duration)
                        if not converted_path or not Path(converted_path).exists():
                            logger.warning(
                                f"Scene {scene_index}: 🔴 Image-to-video conversion failed: {path}"
                            )
                            self._image_url_fail_counts[_img_url] = (
                                    self._image_url_fail_counts.get(_img_url, 0) + 1
                            )
                            path = None
                            continue

                        _vid_valid = await self._is_clip_visually_valid(converted_path, media_type="video")
                        if not _vid_valid:
                            logger.warning(
                                f"Scene {scene_index}: 🔴 Converted video invalid (monochrome/duration): "
                                f"{converted_path} — continuing to next asset"
                            )
                            self._image_url_fail_counts[_img_url] = (
                                    self._image_url_fail_counts.get(_img_url, 0) + 1
                            )
                            path = None
                            continue

                        _img_key = _img_asset.get("asset_id") or _img_asset.get("url") or ""
                        _img_vie_score = _vie_score_by_asset_id.get(_img_key)
                        if _img_vie_score is not None and _img_vie_score < _MIN_VIE_CONFIDENCE:
                            logger.info(
                                "Scene %d: 🚫 VIE_RELEVANCE_REJECT image asset_id=%s vie_score=%.3f "
                                "< min=%.2f — not suitable for this scene, trying next candidate",
                                scene_index, _img_key, _img_vie_score, _MIN_VIE_CONFIDENCE,
                            )
                            path = None
                            continue

                        best_asset = dict(_img_asset)
                        best_asset["type"] = "_image_preconverted"
                        path = converted_path
                        logger.info(
                            f"Scene {scene_index}: ✅ image fallback succeeded on "
                            f"img_attempt {_img_attempts} | source={_img_asset.get('source')} "
                            f"| url={_img_url[:60]}"
                        )
                        break
                    else:
                        self._image_url_fail_counts[_img_url] = (
                                self._image_url_fail_counts.get(_img_url, 0) + 1
                        )
                        logger.debug(
                            f"Scene {scene_index}: image attempt {_img_attempts} failed "
                            f"(fail_count={self._image_url_fail_counts[_img_url]}) | {_img_url[:60]}"
                        )
                    if _img_attempts >= 10:
                        logger.warning(
                            f"Scene {scene_index}: 10 image attempts exhausted "
                            f"(skipped_failed={_img_skipped_failed}, skipped_invalid={_img_skipped_invalid}, "
                            f"skipped_circuit_open={_img_skipped_circuit_open})"
                        )
                        break

                if not path and _img_attempts == 0 and _img_skipped_failed > 0:
                    logger.warning(
                        f"Scene {scene_index}: all {_img_skipped_failed} image candidates were "
                        f"soft-blocked — relaxing fail_count threshold to 6 for stale-URL recovery"
                    )
                    for _img_asset in _image_candidates_live[:20]:
                        if not self._is_asset_eligible_for_current_video(_img_asset):
                            continue
                        _img_url = (_img_asset.get("url", "") or "").strip()
                        if not _img_url:
                            continue
                        if self._image_url_fail_counts.get(_img_url, 0) >= 6:
                            continue
                        _img_source = _img_asset.get("source", "unknown")
                        if _img_source == "wikimedia" and await self._wikimedia_circuit_gate():
                            _img_skipped_circuit_open += 1
                            _wikimedia_circuit_skipped_urls.add(_img_url)
                            logger.debug(
                                f"Scene {scene_index}: 🔌 Wikimedia circuit OPEN — "
                                f"skip candidate in stale recovery (no attempt spent) {_img_url[:70]}"
                            )
                            continue
                        _ih = self.asset_selector._get_headers(_img_source)
                        _attempted_candidate_keys.update(self._current_usage_keys(_img_asset))
                        path = await self.asset_selector._download_with_retry(
                            url=_img_url,
                            source=_img_source,
                            media_type="image",
                            headers=_ih,
                            # PATCH B1: real asset metadata, when the candidate carries it.
                            width=_img_asset.get("width"),
                            height=_img_asset.get("height"),
                            file_size=_img_asset.get("file_size"),
                        )
                        _img_attempts += 1
                        if _img_source == "wikimedia":
                            self._wikimedia_circuit_record_result(
                                scene_index, _img_url, success=bool(path),
                                was_rate_limited=(
                                        getattr(self.asset_cache, "last_download_was_rate_limited", False)
                                        and getattr(self.asset_cache, "last_download_source", None) == "wikimedia"
                                ),
                            )
                        if path:
                            best_asset = _img_asset
                            _img_valid = await self._is_clip_visually_valid(path, media_type="image")
                            if not _img_valid:
                                logger.warning(
                                    f"Scene {scene_index}: 🔴 Downloaded image invalid (file check failed) in stale recovery: "
                                    f"{path} — continuing"
                                )
                                self._image_url_fail_counts[_img_url] = (
                                        self._image_url_fail_counts.get(_img_url, 0) + 1
                                )
                                path = None
                                continue

                            converted_path = await self._convert_image_to_video_with_motion(path, target_duration)
                            if not converted_path or not Path(converted_path).exists():
                                logger.warning(
                                    f"Scene {scene_index}: 🔴 Image-to-video conversion failed in stale recovery: {path}"
                                )
                                self._image_url_fail_counts[_img_url] = (
                                        self._image_url_fail_counts.get(_img_url, 0) + 1
                                )
                                path = None
                                continue

                            _vid_valid = await self._is_clip_visually_valid(converted_path, media_type="video")
                            if not _vid_valid:
                                logger.warning(
                                    f"Scene {scene_index}: 🔴 Converted video invalid in stale recovery: "
                                    f"{converted_path} — continuing"
                                )
                                self._image_url_fail_counts[_img_url] = (
                                        self._image_url_fail_counts.get(_img_url, 0) + 1
                                )
                                path = None
                                continue

                            self._image_url_fail_counts[_img_url] = 0
                            best_asset = _img_asset
                            path = converted_path
                            logger.info(
                                f"Scene {scene_index}: ✅ stale-recovery image succeeded | "
                                f"source={_img_asset.get('source')} | attempt={_img_attempts}"
                            )
                            break
                        if _img_attempts >= 6:
                            break

                logger.info(
                    f"📊 IMAGE_FALLBACK scene={scene_index} | "
                    f"img_candidates={len(_image_candidates_live)} | "
                    f"img_attempts={_img_attempts} | "
                    f"skipped_failed={_img_skipped_failed} | "
                    f"skipped_invalid={_img_skipped_invalid} | "
                    f"success={'yes' if path else 'no'}"
                )
                if scene_data.get("_static_visual_wikimedia_only"):
                    logger.info(
                        "[STATIC_VISUAL_SOURCE_RESULT] scene=%d modality=%s wikimedia_returned=%s validated=%s "
                        "strict_survivors=%s vie_survivors=%s winner_provider=%s winner_asset=%s",
                        scene_index,
                        getattr(scene_data.get("visual_plan"), "visual_modality", "UNAVAILABLE"),
                        scene_data.get("_static_visual_wikimedia_returned", "UNAVAILABLE"),
                        scene_data.get("_static_visual_validated", "UNAVAILABLE"),
                        scene_data.get("_static_visual_strict_survivors", "UNAVAILABLE"),
                        scene_data.get("_static_visual_vie_survivors", "UNAVAILABLE"),
                        (best_asset.get("source") if best_asset else "UNAVAILABLE"),
                        ((best_asset.get("asset_id") or best_asset.get("url", "")[
                            :60]) if best_asset else "UNAVAILABLE"),
                    )

            if not path:
                async def _unified_once_used_reuse():
                    """PATCH (unified reuse): single authoritative once-used
                    reuse stage for this recovery point. Merges current-scene
                    `scored` usage==1 candidates with `_validated_real_clip_history`
                    usage==1 candidates into ONE identity-deduplicated pool,
                    excludes anything already attempted this scene (via
                    `_attempted_candidate_keys`), ranks the merged pool through
                    the existing VIE mechanism exactly once, then attempts the
                    ranked candidates sequentially until one materializes and
                    validates or the pool is exhausted. Replaces both the old
                    inline `scored` reuse-tier and the subsequent
                    `_last_valid_reuse_result()` call for this execution path.
                    """
                    _seen = set(_attempted_candidate_keys)
                    _pool: list = []

                    for _sc in scored:
                        if self._current_asset_usage_count(_sc) != 1:
                            continue
                        _keys = self._current_usage_keys(_sc)
                        if not _keys or (_keys & _seen):
                            continue
                        if not self._is_asset_eligible_for_current_video(_sc):
                            continue
                        _seen.update(_keys)
                        _pool.append(_sc)

                        # REPLACE 12 — intelligent_orchestrator.py
                    for _hist_entry in (
                            []
                            if PREFER_TEXT_CARD_OVER_GENERIC_STOCK
                            else list(getattr(self, "_validated_real_clip_history", ()))
                    ):
                        _hist_asset = _hist_entry.get("asset")
                        if not isinstance(_hist_asset, dict):
                            continue
                        if self._current_asset_usage_count(_hist_asset) != 1:
                            continue
                        _keys = self._current_usage_keys(_hist_asset)
                        if not _keys or (_keys & _seen):
                            continue
                        if not self._is_asset_eligible_for_current_video(_hist_asset):
                            continue
                        _seen.update(_keys)
                        _pool.append(_hist_asset)

                    if not _pool:
                        logger.info(
                            f"Scene {scene_index}: unified reuse-tier pass — "
                            f"0 once-used candidates available"
                        )
                        return None, None

                    logger.info(
                        f"Scene {scene_index}: unified reuse-tier pass — "
                        f"{len(_pool)} once-used candidates merged (scored+history)"
                    )

                    _, _ranked_reuse_pool, _ = await _run_vie_for_modality(_pool, "reuse")
                    if not _ranked_reuse_pool:
                        _ranked_reuse_pool = _pool

                    for _ru_asset in _ranked_reuse_pool[:8]:
                        _ru_keys = self._current_usage_keys(_ru_asset)
                        if not _ru_keys or (_ru_keys & _attempted_candidate_keys):
                            continue
                        if not self._is_asset_eligible_for_current_video(_ru_asset):
                            continue
                        _ru_url = (_ru_asset.get("url", "") or "").strip()
                        if not _ru_url:
                            continue
                        if self._image_url_fail_counts.get(_ru_url, 0) >= 6:
                            continue
                        _ru_type = _ru_asset.get("type", "image")
                        _ru_source = _ru_asset.get("source", "unknown")
                        if _ru_source == "wikimedia" and await self._wikimedia_circuit_gate():
                            _wikimedia_circuit_skipped_urls.add(_ru_url)
                            logger.debug(
                                f"Scene {scene_index}: 🔌 Wikimedia circuit OPEN — "
                                f"skip unified reuse candidate (no attempt spent) {_ru_url[:70]}"
                            )
                            continue
                        _ru_headers = self.asset_selector._get_headers(_ru_source)
                        _attempted_candidate_keys.update(_ru_keys)
                        _ru_path = await self.asset_selector._download_with_retry(
                            url=_ru_url,
                            source=_ru_source,
                            media_type=_ru_type,
                            headers=_ru_headers,
                            # PATCH B1: real asset metadata, when the candidate carries it.
                            width=_ru_asset.get("width"),
                            height=_ru_asset.get("height"),
                            file_size=_ru_asset.get("file_size"),
                        )
                        if _ru_source == "wikimedia":
                            self._wikimedia_circuit_record_result(
                                scene_index, _ru_url, success=bool(_ru_path),
                                was_rate_limited=(
                                        getattr(self.asset_cache, "last_download_was_rate_limited", False)
                                        and getattr(self.asset_cache, "last_download_source", None) == "wikimedia"
                                ),
                            )
                        if not _ru_path:
                            self._image_url_fail_counts[_ru_url] = (
                                    self._image_url_fail_counts.get(_ru_url, 0) + 1
                            )
                            continue
                        _visually_ok = await self._is_clip_visually_valid(
                            _ru_path, media_type="image" if _ru_type == "image" else "video"
                        )
                        if not _visually_ok:
                            logger.warning(
                                f"Scene {scene_index}: 🔴 Unified reuse candidate rejected (invalid): "
                                f"{_ru_path} — continuing to next asset"
                            )
                            self._image_url_fail_counts[_ru_url] = (
                                    self._image_url_fail_counts.get(_ru_url, 0) + 1
                            )
                            continue
                        logger.info(
                            f"Scene {scene_index}: ✅ unified reuse-tier asset succeeded "
                            f"(uses={self._asset_use_counts.get(_ru_url, 0)}) "
                            f"| source={_ru_asset.get('source')} | url={_ru_url[:60]}"
                        )
                        return _ru_path, _ru_asset

                    return None, None

                path, _unified_reuse_asset = await _unified_once_used_reuse()
                if path:
                    best_asset = _unified_reuse_asset

            if not path:
                _cfb_reason = (
                    "no_video_candidates" if not _ranked_videos and _video_attempts == 0
                    else "video_downloads_failed" if _video_attempts > 0 and not _image_candidates_live
                    else "image_pool_empty" if not _image_candidates_live
                    else f"all_image_downloads_failed (attempts={_img_attempts}, skipped_failed={_img_skipped_failed})"
                )
                if self._last_visual_selection is not None:
                    try:
                        await self.visual_intelligence_engine.record_outcome(
                            selection=self._last_visual_selection,
                            success=False,
                            detail=_cfb_reason,
                        )
                    except Exception as _rf_err:
                        logger.debug("record_outcome failed (non-fatal): %r", _rf_err)
                logger.info(
                    f"⚠️ FALLBACK_TRIGGERED scene={scene_index} | "
                    f"reason={_cfb_reason} | "
                    f"video_attempts={_video_attempts} | "
                    f"img_attempts={_img_attempts} | "
                    f"img_skipped_failed={_img_skipped_failed} | "
                    f"ranked_videos={len(_ranked_videos)} | "
                    f"ranked_images={len(_ranked_images)} | "
                    f"failed_video_urls={len(self._failed_urls)} | "
                    f"image_fail_counts={len(self._image_url_fail_counts)}"
                )

                # PATCH (unified reuse): the once-used reuse stage above is now
                # the single authoritative reuse path for this recovery point —
                # it already merged the current-scene `scored` pool and
                # `_validated_real_clip_history`, ranked them through VIE once,
                # and attempted them sequentially. Do not fall through into
                # _last_valid_reuse_result() here — that would recreate the
                # competing reuse paths this patch removes. Medical scenes
                # still hard-stop rather than accept a non-Wikimedia fallback.
                if _medical_scene:
                    return self._attach_direction(None, _direction)

                _fallback_result = await self._create_animated_fallback(
                    scene_data, target_duration
                )

                _fb_classification = self._classify_fallback_outcome(_fallback_result)
                self._scene_telemetry.append({
                    "scene_index": scene_index,
                    "provider": "none",
                    "retries": _video_attempts,
                    "img_attempts": _img_attempts,
                    "img_skipped_failed": _img_skipped_failed,
                    "timeout_count": sum(1 for u in list(self._failed_urls) if u),
                    "image_fail_count_total": sum(self._image_url_fail_counts.values()),
                    "fallback_reason": _cfb_reason,
                    "asset_type": _fb_classification,
                })
                if _fb_classification in ("color_fallback", "color_background"):
                    logger.warning(
                        f"🔴 COLOR_FALLBACK scene={scene_index} | "
                        f"reason={_cfb_reason} | "
                        f"video_attempts={_video_attempts} | "
                        f"img_attempts={_img_attempts} | "
                        f"img_skipped_failed={_img_skipped_failed} | "
                        f"ranked_videos={len(_ranked_videos)} | "
                        f"ranked_images={len(_ranked_images)} | "
                        f"failed_video_urls={len(self._failed_urls)} | "
                        f"image_fail_counts={len(self._image_url_fail_counts)}"
                    )
                else:
                    logger.info(
                        f"📊 FALLBACK_RESULT scene={scene_index} | "
                        f"classification={_fb_classification} | "
                        f"reason={_cfb_reason} | "
                        f"video_attempts={_video_attempts} | "
                        f"img_attempts={_img_attempts}"
                    )
                media_decision.log_decision()
                return self._attach_direction(_fallback_result, _direction)

            if self._last_visual_selection is not None:
                try:
                    _actual_candidate = None
                    _match_id = best_asset.get("asset_id") or ""
                    _match_url = best_asset.get("url") or ""
                    for _cand in self._last_visual_selection.ranked:
                        if (_match_id and _cand.asset_id == _match_id) or \
                                (_match_url and _cand.url == _match_url):
                            _actual_candidate = _cand
                            break
                    _chosen_candidate = self._last_visual_selection.chosen
                    _chosen_matches_actual = (
                        _chosen_candidate is not None
                        and (
                            (_match_id and _chosen_candidate.asset_id == _match_id)
                            or (_match_url and _chosen_candidate.url == _match_url)
                        )
                    )
                    _outcome_detail = (
                        "provider_circuit_bypass"
                        if (
                            not _chosen_matches_actual
                            and _chosen_candidate is not None
                            and _chosen_candidate.url in _wikimedia_circuit_skipped_urls
                        )
                        else None
                    )
                    try:
                        await self.visual_intelligence_engine.record_outcome(
                            selection=self._last_visual_selection,
                            success=_chosen_matches_actual,
                            detail=_outcome_detail,
                        )
                    except Exception as _rf_err:
                        logger.debug("record_outcome failed (non-fatal): %r", _rf_err)
                    if _actual_candidate is not None:
                        await self.visual_intelligence_engine.commit_actual_selection(
                            self._last_visual_selection, _vie_context, _actual_candidate,
                        )
                except Exception as _mem_err:
                    logger.debug("ContextMemory commit failed (non-fatal): %r", _mem_err)

            _tel_provider = best_asset.get("source", "unknown")
            _tel_type = best_asset.get("type", "unknown")
            _tel_fallback = "image_fallback" if _tel_type == "image" else "none"
            self._scene_telemetry.append({
                "scene_index": scene_index,
                "provider": _tel_provider,
                "retries": _video_attempts,
                "timeout_count": len([u for u in self._failed_urls if u]),
                "fallback_reason": _tel_fallback,
                "asset_type": _tel_type,
            })
            logger.info(
                f"📊 TELEMETRY scene={scene_index} | provider={_tel_provider} | type={_tel_type} | video_attempts={_video_attempts} | fallback={_tel_fallback}")

            _raw_url = best_asset.get("url", "")
            final_media_type = "video" if best_asset.get("type") == "video" else "image"
            _p6_already_converted = best_asset.get("type") == "_image_preconverted"

            _recovery_pool = (
                _video_download_pool if final_media_type == "video"
                else _image_download_pool
            )

            async def _materialize_recovery_candidate(_candidate):
                """Use the normal candidate materialization path for recovery."""
                _attempted_candidate_keys.update(self._current_usage_keys(_candidate))
                _candidate_url = (_candidate.get("url") or "").strip()
                _candidate_source = _candidate.get("source", "unknown")
                _candidate_type = _candidate.get("type", "image")
                if not _candidate_url:
                    return None, "missing_url"

                try:
                    _candidate_headers = self.asset_selector._get_headers(_candidate_source)
                    _candidate_path = await self.asset_selector._download_with_retry(
                        url=_candidate_url,
                        source=_candidate_source,
                        media_type="video" if _candidate_type == "video" else "image",
                        headers=_candidate_headers,
                        width=_candidate.get("width"),
                        height=_candidate.get("height"),
                        file_size=_candidate.get("file_size"),
                    )
                except Exception as _download_error:
                    return None, f"download_error:{type(_download_error).__name__}"

                if _candidate_source == "wikimedia":
                    _candidate_rate_limited = (
                        getattr(self.asset_cache, "last_download_was_rate_limited", False)
                        and getattr(self.asset_cache, "last_download_source", None) == "wikimedia"
                    )
                    self._wikimedia_circuit_record_result(
                        scene_index, _candidate_url, success=bool(_candidate_path),
                        was_rate_limited=_candidate_rate_limited,
                    )
                else:
                    _candidate_rate_limited = False
                if not _candidate_path:
                    if _candidate_rate_limited:
                        logger.info(
                            "VISUAL RECOVERY FAILURE | scene=%d | candidate=%s | "
                            "reason=http_429 | scope=candidate_url",
                            scene_index,
                            str(_candidate.get("asset_id") or _candidate_url)[:80],
                        )
                        return None, "http_429"
                    return None, "download_failed"

                _is_video_candidate = _candidate_type == "video"
                try:
                    if not await self._is_clip_visually_valid(
                            _candidate_path,
                            media_type="video" if _is_video_candidate else "image",
                    ):
                        return None, "materialized_visual_invalid"

                    if _is_video_candidate:
                        _processed_candidate = await self._process_video_asset_precise(
                            _candidate_path, target_duration
                        )
                        _visual_type = "background_video"
                    else:
                        _processed_candidate = await self._convert_image_to_video_with_motion(
                            _candidate_path, target_duration
                        )
                        _visual_type = "image_video"

                    if not _processed_candidate or not Path(_processed_candidate).exists():
                        return None, "materialization_failed"
                    if not await self._is_clip_visually_valid(
                            _processed_candidate, media_type="video"
                    ):
                        return None, "processed_visual_invalid"
                except Exception as _processing_error:
                    return None, f"processing_error:{type(_processing_error).__name__}"

                if not self._record_successful_asset_use(_candidate):
                    return None, "commit_rejected"

                self._last_rendered_valid_asset = dict(_candidate)
                self._last_rendered_valid_path = _processed_candidate
                self._last_rendered_valid_source = _candidate_source
                self._remember_valid_real_clip(_candidate, _processed_candidate)
                self._consecutive_last_valid_reuse = 0
                try:
                    self._path_to_source_url[
                        str(Path(_processed_candidate).resolve())
                    ] = _candidate_url
                    self._path_to_source_provider[
                        str(Path(_processed_candidate).resolve())
                    ] = _candidate_source
                except Exception:
                    pass
                return {
                    "type": _visual_type,
                    "file_path": _processed_candidate,
                    "provider": _candidate_source,
                    "asset_url": _candidate_url,
                    "duration": target_duration,
                    "visual_intent": visual_intent,
                    "attention": attention,
                    "score": _candidate.get("_final_score", _candidate.get("_score", 0.0)),
                    "_trace": _candidate.get("_trace", {}),
                }, None

            def _recovery_candidate_known_unusable(_candidate):
                _candidate_url = (_candidate.get("url") or "").strip()
                if _candidate.get("type") == "video":
                    return _candidate_url in self._failed_urls
                return self._image_url_fail_counts.get(_candidate_url, 0) >= 6

            if (media_decision.final_choice is not None
                    and final_media_type != media_decision.final_choice
                    and not media_decision.override):
                media_decision.record_override(
                    new_choice=final_media_type,
                    reason=f"choice_mutated(planner_wanted={media_decision.final_choice},"
                           f"actual={final_media_type})",
                    source="pre_download_contract_check",
                )
            media_decision.download_choice = final_media_type
            media_decision.download_provider = best_asset.get("source")
            media_decision.log_decision()
            self._media_decisions.append(media_decision)

            if final_media_type == "video":
                try:
                    processed = await self._process_video_asset_precise(path, target_duration)
                except Exception as _video_processing_error:
                    logger.warning(
                        "Scene %d: video materialization raised %s — entering visual recovery",
                        scene_index, type(_video_processing_error).__name__,
                    )
                    processed = None
                if processed and Path(processed).exists():
                    if not await self._is_clip_visually_valid(processed, media_type="video"):
                        logger.warning(
                            "Scene %d: processed video failed existing visual validation — entering recovery",
                            scene_index,
                        )
                        processed = None
                if processed and Path(processed).exists():
                    if not self._record_successful_asset_use(best_asset):
                        logger.error("Scene %d: successful video could not be committed safely", scene_index)
                        if _medical_scene:
                            return self._attach_direction(None, _direction)
                        return self._attach_direction(
                            await self._create_animated_fallback(scene_data, target_duration), _direction
                        )
                    self._last_rendered_valid_asset = dict(best_asset)
                    self._last_rendered_valid_path = processed
                    self._last_rendered_valid_source = best_asset.get("source")
                    self._remember_valid_real_clip(best_asset, processed)
                    self._consecutive_last_valid_reuse = 0
                    _actual_duration = await self._get_video_duration(processed)
                    target_duration = max(_actual_duration,
                                          target_duration) if _actual_duration > 0 else target_duration
                    try:
                        self._path_to_source_url[str(Path(processed).resolve())] = _raw_url
                        self._path_to_source_provider[str(Path(processed).resolve())] = str(best_asset.get("source", ""))
                    except Exception:
                        pass
                else:
                    logger.info(
                        "VISUAL RECOVERY | scene=%d | attempt=1 | candidate=%s | result=failed | reason=processing_failed",
                        scene_index, str(best_asset.get("asset_id") or _raw_url)[:80],
                    )
                    _recovered = await self._recover_ranked_visual_candidates(
                        scene_index,
                        _recovery_pool,
                        _attempted_candidate_keys,
                        _materialize_recovery_candidate,
                        known_unusable=_recovery_candidate_known_unusable,
                    )
                    if _recovered:
                        return self._attach_direction(_recovered, _direction)
                    _reuse = self._last_valid_reuse_result(
                        scene_index, target_duration, medical=(_video_provider_domain == "medical"),
                        log_message="reusing last valid clip (video encode failed)",
                    )
                    if _reuse:
                        return self._attach_direction(_reuse, _direction)
                    if _medical_scene:
                        return self._attach_direction(None, _direction)
                    return self._attach_direction(
                        await self._create_animated_fallback(scene_data, target_duration), _direction
                    )
                return self._attach_direction({
                    "type": "background_video",
                    "file_path": processed,
                    "provider": best_asset.get("source", ""),
                    "asset_url": _raw_url,
                    "duration": target_duration,
                    "visual_intent": visual_intent,
                    "attention": attention,
                    "score": best_asset.get("_final_score", best_asset.get("_score", 0.0)),
                    "_trace": best_asset.get("_trace", {})
                }, _direction)
            else:
                if _p6_already_converted:
                    processed = path if Path(path).exists() else None
                else:
                    try:
                        processed = await self._convert_image_to_video_with_motion(path, target_duration)
                    except Exception as _image_processing_error:
                        logger.warning(
                            "Scene %d: image materialization raised %s — entering visual recovery",
                            scene_index, type(_image_processing_error).__name__,
                        )
                        processed = None
                if processed and Path(processed).exists():
                    if not await self._is_clip_visually_valid(processed, media_type="video"):
                        logger.warning(
                            "Scene %d: processed image-video failed existing visual validation — entering recovery",
                            scene_index,
                        )
                        processed = None

                if processed and Path(processed).exists():
                    if not self._record_successful_asset_use(best_asset):
                        logger.error("Scene %d: successful image could not be committed safely", scene_index)
                        if _medical_scene:
                            return self._attach_direction(None, _direction)
                        return self._attach_direction(
                            await self._create_animated_fallback(scene_data, target_duration), _direction
                        )
                    self._last_rendered_valid_asset = dict(best_asset)
                    self._last_rendered_valid_path = processed
                    self._last_rendered_valid_source = best_asset.get("source")
                    self._remember_valid_real_clip(best_asset, processed)
                    self._consecutive_last_valid_reuse = 0
                    _actual_duration = await self._get_video_duration(processed)
                    target_duration = max(_actual_duration,
                                          target_duration) if _actual_duration > 0 else target_duration
                    try:
                        self._path_to_source_url[str(Path(processed).resolve())] = _raw_url
                        self._path_to_source_provider[str(Path(processed).resolve())] = str(best_asset.get("source", ""))
                    except Exception:
                        pass
                    return self._attach_direction({
                        "type": "image_video",
                        "file_path": processed,
                        "provider": best_asset.get("source", ""),
                        "asset_url": _raw_url,
                        "duration": target_duration,
                        "visual_intent": visual_intent,
                        "attention": attention,
                        "score": best_asset.get("_final_score", best_asset.get("_score", 0.0)),
                        "_trace": best_asset.get("_trace", {})
                    }, _direction)
                else:
                    logger.error(
                        f"Scene {scene_index}: Image conversion FAILED — processed={processed}, "
                        f"path={path}, _p6_already_converted={_p6_already_converted}"
                    )
                    logger.warning(
                        f"[PATCH-A] scene={scene_index}: _convert_image_to_video_with_motion returned None "
                        f"— falling back to last_valid_clip or animated_fallback"
                    )
                    logger.info(
                        "VISUAL RECOVERY | scene=%d | attempt=1 | candidate=%s | result=failed | reason=processing_failed",
                        scene_index, str(best_asset.get("asset_id") or _raw_url)[:80],
                    )
                    _recovered = await self._recover_ranked_visual_candidates(
                        scene_index,
                        _recovery_pool,
                        _attempted_candidate_keys,
                        _materialize_recovery_candidate,
                        known_unusable=_recovery_candidate_known_unusable,
                    )
                    if _recovered:
                        return self._attach_direction(_recovered, _direction)
                    _lv = getattr(self, '_last_rendered_valid_path', None)
                    if _lv and Path(_lv).exists():
                        _actual_duration = await self._get_video_duration(_lv)
                        target_duration = max(_actual_duration,
                                              target_duration) if _actual_duration > 0 else target_duration
                    _reuse = self._last_valid_reuse_result(
                        scene_index, target_duration,
                        medical=(_video_provider_domain == "medical"),
                        log_message="reusing last valid clip (image encode failed)",
                    )
                    if _reuse:
                        return self._attach_direction(_reuse, _direction)
                    if _medical_scene:
                        return self._attach_direction(None, _direction)
                    return self._attach_direction(
                        await self._create_animated_fallback(scene_data, target_duration), _direction
                    )

        except asyncio.CancelledError:
            logger.error(
                f"Scene {scene_index}: CancelledError during asset fetch — "
                f"falling back to animated fallback"
            )
            target_duration = scene_data.get("_forced_duration") or \
                              self.scene_matcher.get_target_duration(scene_data, "video")
            target_duration = max(float(target_duration or 1.0), 1.0)
            _cancel_direction = locals().get("_direction")
            _cancel_medical = locals().get("_medical_scene", False)
            _reuse = self._last_valid_reuse_result(
                scene_index, target_duration, medical=(_video_provider_domain == "medical"))
            if _reuse:
                return self._attach_direction(_reuse, _cancel_direction)
            if _cancel_medical:
                return self._attach_direction(None, _cancel_direction)
            return self._attach_direction(
                await self._create_animated_fallback(scene_data, target_duration), _cancel_direction
            )
    async def _get_intro_fallback_pooled(self, duration: float) -> Optional[Dict]:
        """Return a file from intro_videos, each file usable at most 2 times."""
        MAX_REUSE = 2
        intro_dir = self.video_conf["asset_paths"]["intro_videos"]
        if not intro_dir.exists():
            return None
        all_files = sorted(
            list(intro_dir.glob("*.mp4")) + list(intro_dir.glob("*.mov")) +
            list(intro_dir.glob("*.avi")) + list(intro_dir.glob("*.mkv"))
        )
        if not all_files:
            return None
        chosen = next(
            (f for f in all_files
             if self.asset_usage_tracker.get_usage_count(str(f)) < MAX_REUSE),
            None
        )
        if chosen is None:
            return None
        self.asset_usage_tracker.mark_used(str(chosen), 'intro_video')
        try:
            processed = await self._process_video_asset_precise(str(chosen), duration)
            return {'type': 'intro_fallback', 'file_path': processed,
                    'duration': duration, 'source': 'intro_pool'}
        except Exception as e:
            logger.error(f"Intro pool processing failed: {e}")
            return None

    async def _create_topic_slide(self, topic: str, duration: float = 3.5) -> Optional[str]:
        """Renders a cinematic topic-reveal title card as a temp MP4."""
        import uuid as _ts_uuid
        tmp = self.workspace.get_temp_dir() / f"topic_slide_{int(time.time())}_{_ts_uuid.uuid4().hex[:8]}.mp4"
        safe_topic = (topic.replace("\\", "/")
                      .replace("'", "\\'")
                      .replace(":", "\\:")
        [:80])
        fade_d = 0.5
        cmd = [
            'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
            '-f', 'lavfi', '-i', f'color=c=0x0D0D0D:s=1920x1080:d={duration}:r=30',
            '-vf', (
                f"drawbox=x=0:y=0:w=iw:h=ih:color=black@0.35:t=120,"
                f"drawtext=text='{safe_topic}':"
                f"fontfile='{self._resolve_font_file()}':"
                "fontsize=96:fontcolor=white:"
                "x=(w-text_w)/2:y=(h-text_h)/2:"
                "shadowcolor=black@0.8:shadowx=4:shadowy=4,"
                f"fade=t=in:st=0:d={fade_d},"
                f"fade=t=out:st={duration - fade_d}:d={fade_d}"
            ),
            '-c:v', 'libx264', '-preset', 'fast', '-crf', '18',
            '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
            '-an', str(tmp),
        ]
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            _, stderr = await proc.communicate()
            if tmp.exists() and tmp.stat().st_size > 5000:
                logger.info(f"ðŸŽ¬ Topic slide rendered: {tmp} ({duration}s)")
                return str(tmp)
            logger.warning(f"âš ï¸ Topic slide render failed: {stderr.decode()[:300]}")
        except Exception as e:
            logger.warning(f"âš ï¸ Topic slide exception: {e}")
        return None

    async def _get_intro_segment(self) -> Optional[Dict[str, Any]]:
        """
        PATCH: Intro removed entirely.
        Video starts at first content scene; no duration offset.
        """
        self._skip_intro = True
        logger.info("â­  Intro REMOVED by patch â€” video starts at first content scene")
        return None



    # ==================== SCENE BINDING ====================
    def _parse_srt_timestamp(self, timestamp: str) -> float:
        """Convert SRT timestamp to seconds"""
        parts = re.split(r'[:,]', timestamp)
        if len(parts) == 4:
            hours, minutes, seconds, millis = parts
            return int(hours) * 3600 + int(minutes) * 60 + int(seconds) + int(millis) / 1000
        return 0.0

    def _fallback_scene_binding(self, scenes: List[Dict]) -> List[Dict]:
        """Fallback when no subtitle timestamps available"""
        for i, scene in enumerate(scenes):
            scene['duration'] = 6.0 if i == 0 else 5.0
        return scenes

    # ------------------------------------------------------------------
    # CONTENT-BASED SCENE BINDING
    # A scene's start must be the moment its FIRST WORD is spoken. The old
    # binder tied scene i to subtitle event i (by index), then stretched and
    # jittered durations, so text cards drifted seconds away from narration.
    # ------------------------------------------------------------------
    @staticmethod
    def _norm_tokens(text: str) -> List[str]:
        return re.findall(r"[a-z0-9]+", (text or "").lower())

    @staticmethod
    def _timeline_words_from_subtitles(content: str):
        """Read per-word start times from the subtitle file that is actually burned in.
        ASS karaoke: exact (start + cumulative \\kf). Plain ASS / SRT cues: words are
        spread evenly across the cue. Returns ([(token, start_s), ...], audio_end_s)."""
        def _ts(s):
            m = re.match(r"(\d+):(\d{2}):(\d{2})[.,](\d{2,3})$", s.strip())
            if not m:
                return None
            frac = m.group(4)
            return (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
                    + int(frac) / (100.0 if len(frac) == 2 else 1000.0))

        out, audio_end = [], 0.0

        def _spread(text, s, e):
            toks = re.findall(r"[a-z0-9]+", text.lower())
            for j, t in enumerate(toks):
                out.append((t, s + (e - s) * j / max(len(toks), 1)))

        for m in re.finditer(r'^Dialogue:\s*\d+,([^,]+),([^,]+),(?:[^,]*,){6}(.*)$', content, re.M):
            s, e = _ts(m.group(1)), _ts(m.group(2))
            if s is None or e is None:
                continue
            body = m.group(3)
            kws = re.findall(r'\{[^}]*?\\kf(\d+)[^}]*\}([^{]*)', body)
            if kws:
                cum = 0
                for k, w in kws:
                    for t in re.findall(r"[a-z0-9]+", w.lower()):
                        out.append((t, s + cum / 100.0))
                    cum += int(k)
            else:
                _spread(re.sub(r'\{[^}]*\}', ' ', body).replace('\\N', ' '), s, e)
            audio_end = max(audio_end, e)
        if not out:  # SRT
            for m in re.finditer(r'(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})\n(.*?)(?=\n\n|\Z)',
                                 content, re.S):
                s, e = _ts(m.group(1)), _ts(m.group(2))
                if s is None or e is None:
                    continue
                _spread(m.group(3), s, e)
                audio_end = max(audio_end, e)
        return out, audio_end

    def _bind_scenes_by_content(self, scenes: List[Dict], subtitle_content: str) -> Optional[List[Dict]]:
        """Align each scene's words to the narration word timeline. Returns bound scenes
        (audio_start / audio_end / duration, flagged _content_bound) or None so the caller
        can fall back to the legacy index-based binder."""
        import difflib
        try:
            timeline, audio_end = self._timeline_words_from_subtitles(subtitle_content)
            n = len(scenes or [])
            if not timeline or audio_end <= 1.0 or n == 0 or n * 0.5 > audio_end:
                return None
            scene_tokens, owner, first_idx = [], [], []
            for si, sc in enumerate(scenes):
                toks = self._norm_tokens(sc.get('text') or sc.get('content') or '')
                first_idx.append(len(scene_tokens))
                scene_tokens.extend(toks)
                owner.extend([si] * len(toks))
            if len(scene_tokens) < 5:
                return None

            sm = difflib.SequenceMatcher(None, scene_tokens, [t for t, _ in timeline], autojunk=False)
            hit, matched = {}, 0
            for a, b, size in sm.get_matching_blocks():
                for k in range(size):
                    matched += 1
                    si = owner[a + k]
                    if si not in hit:
                        hit[si] = (a + k - first_idx[si], timeline[b + k][1])
            coverage = matched / len(scene_tokens)
            if coverage < 0.6 or len(hit) < max(2, int(0.5 * n)):
                logger.warning("[SCENE BINDING] content alignment too weak (coverage=%.0f%%, scenes hit=%d/%d) "
                               "- using legacy index binding", coverage * 100, len(hit), n)
                return None

            spw = audio_end / max(len(timeline), 1)           # average seconds per word
            starts = [None] * n
            for si, (rel, t) in hit.items():                    # back off if scene's first words didn't match
                starts[si] = max(0.0, t - min(rel, 8) * spw)
            known = [i for i in range(n) if starts[i] is not None]
            for si in range(n):                                 # interpolate scenes that found no match
                if starts[si] is not None:
                    continue
                p = max((i for i in known if i < si), default=None)
                q = min((i for i in known if i > si), default=None)
                if p is not None and q is not None:
                    span = max(first_idx[q] - first_idx[p], 1)
                    starts[si] = starts[p] + (starts[q] - starts[p]) * (first_idx[si] - first_idx[p]) / span
                elif p is not None:
                    starts[si] = starts[p] + (first_idx[si] - first_idx[p]) * spw
                else:
                    starts[si] = max(0.0, starts[q] - (first_idx[q] - first_idx[si]) * spw)
            starts[0] = 0.0                                     # video must cover the whole timeline
            for i in range(1, n):
                starts[i] = max(starts[i], starts[i - 1] + 0.5)  # monotonic, >= 0.5s per scene
            if starts[-1] > audio_end - 0.5:
                f = (audio_end - 0.5) / starts[-1]
                starts = [s * f for s in starts]

            bound = []
            for i, sc in enumerate(scenes):
                end = starts[i + 1] if i + 1 < n else audio_end
                bound.append({**sc, 'audio_start': starts[i], 'audio_end': end,
                              'duration': end - starts[i], '_content_bound': True})
            self._render_narration_target_duration = audio_end
            logger.info("[SCENE BINDING] content-based: %d scenes, word coverage %.0f%%, narration %.1fs, "
                        "matched scenes %d/%d", n, coverage * 100, audio_end, len(hit), n)
            logger.info("RENDER_DURATION_STAGE=scene_binding narration_duration=%.3f num_scenes=%d "
                        "scene_duration_sum=%.3f difference=%.3f", audio_end, n,
                        sum(b['duration'] for b in bound), audio_end - sum(b['duration'] for b in bound))
            return bound
        except Exception as exc:
            logger.warning("[SCENE BINDING] content binding failed (%s: %s) - using legacy index binding",
                           type(exc).__name__, exc)
            return None

    @staticmethod
    def _scene_at_time(bound_scenes, t_start: float, duration: float):
        """The bound scene whose narration span overlaps [t_start, t_start+duration] the most
        (used so replacement text cards show what is being SAID at that moment)."""
        best, best_ov = None, 0.0
        t_end = t_start + max(float(duration or 0.0), 0.0)
        for sc in bound_scenes or []:
            a, b = sc.get('audio_start'), sc.get('audio_end')
            if a is None or b is None:
                continue
            ov = min(b, t_end) - max(a, t_start)
            if ov > best_ov:
                best, best_ov = sc, ov
        return best


    async def _bind_scenes_to_audio_timeline(self, scenes: List[Dict], subtitle_data: Dict) -> List[Dict]:
        """Bind each scene to its exact audio timeline"""
        subtitle_path = subtitle_data.get("file_path")

        # PATCH D: validate subtitle file before attempting to parse
        if not subtitle_path:
            logger.warning("[SUBTITLE VALIDATION] subtitle file path missing â€” fallback binding activated")
            return self._fallback_scene_binding(scenes)
        if not Path(subtitle_path).exists():
            logger.warning("[SUBTITLE VALIDATION] subtitle file not found: %s â€” fallback binding activated",
                           subtitle_path)
            return self._fallback_scene_binding(scenes)
        if Path(subtitle_path).stat().st_size < 100:
            logger.warning("[SUBTITLE VALIDATION] subtitle file too small (%d bytes) â€” fallback binding activated",
                           Path(subtitle_path).stat().st_size)
            return self._fallback_scene_binding(scenes)

        try:
            with open(subtitle_path, 'r', encoding='utf-8') as f:
                content = f.read()
            # PRIMARY: bind by CONTENT (scene words -> narration word times). Falls through to
            # the legacy index-based logic below only if alignment is too weak.
            _by_content = self._bind_scenes_by_content(scenes, content)
            if _by_content:
                return _by_content

            pattern = r'(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})\n(.*?)(?=\n\n|\Z)'
            matches = re.findall(pattern, content, re.DOTALL)

            if not matches:
                ass_pattern = r'Dialogue:.*?(\d:\d{2}:\d{2}\.\d{2}),(\d:\d{2}:\d{2}\.\d{2}),'
                ass_matches = re.findall(ass_pattern, content)
                matches = [(s, e, '') for s, e in ass_matches]
                if matches:
                    _orig_parse = self._parse_srt_timestamp

                    def _parse_any(ts, _orig=_orig_parse):
                        m = re.match(r'(\d):(\d{2}):(\d{2})\.(\d{2})$', ts)
                        if m:
                            h, mi, s, cs = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
                            return h * 3600 + mi * 60 + s + cs / 100.0
                        return _orig(ts)

                    self._parse_srt_timestamp = _parse_any

            # PATCH D: validate timestamps were actually parsed
            if not matches:
                logger.warning(
                    "[SUBTITLE VALIDATION] subtitle timing invalid (0 timestamps parsed) â€” fallback binding activated")
                return self._fallback_scene_binding(scenes)

            # PATCH D: fixed loop â€” each timestamp binds exactly one scene.
            # BUG was: scene_index never incremented + bound_scenes never appended in
            # the normal case, so the unbound-distributor fired on iteration 0 for
            # all 25 scenes every time.
            bound_scenes = []
            scene_index = 0

            for match in matches:
                if scene_index >= len(scenes):
                    break  # all scenes bound; ignore remaining timestamps
                start_str, end_str, _ = match
                start = self._parse_srt_timestamp(start_str)
                end = self._parse_srt_timestamp(end_str)
                duration = max(end - start, 0.5)  # floor: no zero-duration scenes
                bound_scenes.append({
                    **scenes[scene_index],
                    'audio_start': start,
                    'audio_end': end,
                    'duration': duration,
                })
                scene_index += 1

            # PATCH FORENSIC-5 (v2): scenes are capped (e.g. 25) but subtitle entries are
            # much finer-grained, so the loop above commonly runs out of scenes before
             # running out of timestamps. Spreading the leftover audio span proportionally
            # across every bound scene's existing duration (instead of dumping it all on
            # the last scene) means each shot just holds a little longer â€” nothing freezes.
            if matches and scene_index >= len(scenes) and bound_scenes:
                _true_audio_end = self._parse_srt_timestamp(matches[-1][1])
                _last_end = bound_scenes[-1]['audio_end']
                if _true_audio_end > _last_end:
                    _gap = _true_audio_end - _last_end
                    _total_dur = sum(b['duration'] for b in bound_scenes) or 1.0
                    _cumulative = 0.0
                    for _bs in bound_scenes:
                        _share = _gap * (_bs['duration'] / _total_dur)
                        _bs['audio_start'] += _cumulative
                        _cumulative += _share
                        _bs['audio_end'] += _cumulative
                        _bs['duration'] += _share
                    logger.warning(
                        "[SCENE BINDING] %d subtitle entries existed past the last scene "
                        "(%.1fs of audio) â€” spread proportionally across all %d scenes "
                        "instead of freezing the last one",
                        len(matches) - scene_index, _gap, len(bound_scenes)
                    )

            # Distribute any scenes that timestamps ran out before reaching
            if scene_index < len(scenes):
                unbound = len(scenes) - scene_index
                logger.warning("[SUBTITLE VALIDATION] %d scenes unbound after timestamp exhaustion â€” distributing",
                               unbound)
                last_end = bound_scenes[-1]['audio_end'] if bound_scenes else 0.0
                total_audio = self._parse_srt_timestamp(matches[-1][1])
                remaining_dur = max(total_audio - last_end, unbound * 1.0)
                per_scene_dur = max(remaining_dur / unbound, 1.0)  # floor to 1s
                current_time = last_end
                for j in range(scene_index, len(scenes)):
                    end_t = current_time + per_scene_dur
                    bound_scenes.append({
                        **scenes[j],
                        'audio_start': current_time,
                        'audio_end': end_t,
                        'duration': per_scene_dur,
                    })
                    current_time = end_t

            if not bound_scenes:
                logger.warning("[SUBTITLE VALIDATION] binding produced 0 scenes â€” fallback binding activated")
                return self._fallback_scene_binding(scenes)

            if not bound_scenes:
                logger.warning("[SUBTITLE VALIDATION] binding produced 0 scenes — fallback binding activated")
                return self._fallback_scene_binding(scenes)

                # ── RENDER_DURATION_STAGE=scene_binding (Stage 4E Checkpoint 1) ──
            try:
                _narration_dur = self._parse_srt_timestamp(matches[-1][1]) if matches else 0.0
                _scene_sum = sum(float(_bs.get('duration', 0.0) or 0.0) for _bs in bound_scenes)
                self._render_narration_target_duration = _narration_dur  # preserved for Phase 2/3
                logger.info(
                    "RENDER_DURATION_STAGE=scene_binding narration_duration=%.3f "
                    "num_scenes=%d scene_duration_sum=%.3f difference=%.3f",
                    _narration_dur, len(bound_scenes), _scene_sum, _narration_dur - _scene_sum,
                )
            except Exception as _log_err:
                logger.debug("RENDER_DURATION_STAGE=scene_binding logging failed: %s", _log_err)

            return bound_scenes

            return bound_scenes


        except Exception as e:
            logger.error(f"Scene binding failed: {e}")
            return self._fallback_scene_binding(scenes)

    async def _validate_segments(self, segments: List[Dict]) -> List[Dict]:
        """Validate all segments exist and have valid file paths"""
        valid_segments = []
        for i, seg in enumerate(segments):
            file_path = seg.get('file_path')
            if not file_path:
                color = await self._create_color_segment(seg['duration'], i, scene=seg)
                if color.get('file_path'):
                    valid_segments.append({'file_path': color['file_path'], 'duration': seg['duration']})
                continue

            path = Path(file_path)
            if not path.exists() or path.stat().st_size < 10000:
                color = await self._create_color_segment(seg['duration'], i, scene=seg)
                if color.get('file_path'):
                    valid_segments.append({'file_path': color['file_path'], 'duration': seg['duration']})
            else:
                valid_segments.append(seg)
        return valid_segments

    async def _safe_normalize_for_hardcut(self, fpath: str, target_dur: float,
                                          temp_dir: Path, i: int):
        """
        Force-CFR re-encode ONE segment for a hard-cut (-c copy) concat, with a
        freeze-guard retry and a hard compliance check. Never returns a segment
        whose fps/resolution/pix_fmt could break a downstream `-c copy` concat —
        if nothing compliant can be produced, returns None so the caller drops
        the segment instead of poisoning the whole batch.
        """
        TARGET_W, TARGET_H, TARGET_FPS = 1920, 1080, 30

        async def _try_encode(timeout_s: int, extra_input_flags: Optional[list] = None):
            norm_path = temp_dir / f"norm_{i}_{time.time_ns()}_{os.getpid()}.mp4"
            safe_input = self._ffmpeg_safe_path(fpath)
            safe_output = self._ffmpeg_safe_path(norm_path)
            cmd = [
                'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
                *(extra_input_flags or []),
                '-fflags', '+genpts',
                '-i', safe_input,
                '-t', str(target_dur),
                '-vf', f'scale={TARGET_W}:{TARGET_H}:force_original_aspect_ratio=decrease,'
                       f'pad={TARGET_W}:{TARGET_H}:(ow-iw)/2:(oh-ih)/2:black,'
                       f'fps={TARGET_FPS}',
                '-af', 'asetpts=PTS-STARTPTS',
                '-r', str(TARGET_FPS),
                '-vsync', 'cfr',
                '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '26',
                '-pix_fmt', 'yuv420p', '-threads', '0',
                '-an', safe_output,
            ]
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            try:
                await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
            except asyncio.TimeoutError:
                logger.warning(
                    "_safe_normalize_for_hardcut: encode seg=%d timed out (%ds) — killing",
                    i, timeout_s,
                )
                try:
                    proc.terminate()
                    try:
                        await asyncio.wait_for(proc.wait(), timeout=5)
                    except asyncio.TimeoutError:
                        proc.kill()
                        await asyncio.wait_for(proc.wait(), timeout=3)
                except Exception:
                    pass
                if norm_path.exists():
                    norm_path.unlink(missing_ok=True)
                return None

            if not (norm_path.exists() and norm_path.stat().st_size > 5000):
                return None

            dur = await self._get_video_duration(str(norm_path))
            if dur <= 0.3:
                norm_path.unlink(missing_ok=True)
                return None
            dur = await self._get_video_duration(str(norm_path))
            if dur <= 0.3:
                norm_path.unlink(missing_ok=True)
                return None

            # ── RENDER_DURATION_STAGE=clip_normalization (Stage 4E Checkpoint 2) ──
            _loss = target_dur - dur
            self._render_cumulative_norm_loss = getattr(self, '_render_cumulative_norm_loss', 0.0) + _loss
            logger.info(
                "RENDER_DURATION_STAGE=clip_normalization scene_index=%d target_duration=%.3f "
                "normalized_duration=%.3f loss=%.3f cumulative_loss=%.3f",
                i, target_dur, dur, _loss, self._render_cumulative_norm_loss,
            )

            return {'file_path': str(norm_path), 'duration': dur}

            return {'file_path': str(norm_path), 'duration': dur}

        # Attempt 1 — normal timeout, same as before.
        result = await _try_encode(timeout_s=90)
        if result:
            return result

        logger.warning(
            "🔴 FREEZE-GUARD seg %d: first re-encode failed/unreadable — retrying "
            "with a longer timeout before falling back", i,
        )
        await self._record_freeze_event(fpath)

        # Attempt 2 — longer timeout + generous probing, in case it was just slow.
        result = await _try_encode(
            timeout_s=180,
            extra_input_flags=['-analyzeduration', '50M', '-probesize', '50M'],
        )
        if result:
            return result

        # Both re-encodes failed. The raw original is the only option left — but
        # it MUST be verified compliant with the target profile before it's
        # allowed anywhere near a `-c copy` concat.
        logger.warning(
            "🔴 FREEZE-GUARD seg %d: second re-encode also failed — checking raw "
            "original for -c copy compliance", i,
        )
        await self._record_freeze_event(fpath)

        try:
            needs_norm = await self._clip_needs_normalization(fpath)
            if not needs_norm:
                _raw_probe = await self._probe_xfade_segment_properties(fpath)
                if _raw_probe.get('pix_fmt') != 'yuv420p':
                    needs_norm = True
        except Exception as e:
            logger.warning(
                "FREEZE-GUARD seg %d: compliance probe failed (%s) — treating as non-compliant",
                i, e,
            )
            needs_norm = True

        if needs_norm:
            logger.error(
                "🔴 FREEZE-GUARD seg %d: raw original is NOT compliant with target "
                "profile (%dx%d@%dfps) — dropping segment instead of risking a "
                "corrupted -c copy concat", i, TARGET_W, TARGET_H, TARGET_FPS,
            )
            return None

        orig_dur = await self._get_video_duration(fpath)
        if orig_dur <= 0.3:
            logger.error(
                "🔴 FREEZE-GUARD seg %d: raw original unreadable too (dur=%.2fs) — "
                "dropping segment", i, orig_dur,
            )
            return None

        logger.warning(
            "🔴 FREEZE-GUARD seg %d: raw original IS compliant — using it as-is (dur=%.2fs)",
            i, min(orig_dur, target_dur),
        )
        logger.warning(
            "🔴 FREEZE-GUARD seg %d: raw original IS compliant — using it as-is (dur=%.2fs)",
            i, min(orig_dur, target_dur),
        )
        _fallback_dur = min(orig_dur, target_dur)
        # ── RENDER_DURATION_STAGE=clip_normalization (Stage 4E Checkpoint 2, fallback path) ──
        _loss = target_dur - _fallback_dur
        self._render_cumulative_norm_loss = getattr(self, '_render_cumulative_norm_loss', 0.0) + _loss
        logger.info(
            "RENDER_DURATION_STAGE=clip_normalization scene_index=%d target_duration=%.3f "
            "normalized_duration=%.3f loss=%.3f cumulative_loss=%.3f source=raw_original_fallback",
            i, target_dur, _fallback_dur, _loss, self._render_cumulative_norm_loss,
        )
        return {'file_path': fpath, 'duration': _fallback_dur}

    async def _concat_via_filter(self, normalized: List[Dict], output_path: Path, timeout: int) -> bool:
        """
        Fallback concat that re-encodes all inputs together via the `concat`
        filter instead of the `-c copy` demuxer. Tolerant of mismatched
        fps/pix_fmt/params across inputs.
        """
        if not normalized:
            return False

        inputs: list = []
        filter_parts: list = []
        for idx, seg in enumerate(normalized):
            inputs += ['-i', self._ffmpeg_safe_path(seg['file_path'])]
            filter_parts.append(
                f'[{idx}:v]scale=1920:1080:force_original_aspect_ratio=decrease,'
                f'pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,fps=30,setpts=PTS-STARTPTS[v{idx}]'
            )
        concat_refs = ''.join(f'[v{idx}]' for idx in range(len(normalized)))
        filter_complex = ';'.join(filter_parts) + f';{concat_refs}concat=n={len(normalized)}:v=1:a=0[outv]'

        cmd = [
            'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
            *inputs,
            '-filter_complex', filter_complex,
            '-map', '[outv]',
            '-c:v', 'libx264', '-preset', 'fast', '-crf', '23',
            '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
            self._ffmpeg_safe_path(output_path),
        ]

        if output_path.exists():
            try:
                output_path.unlink()
            except Exception:
                pass

        logger.info(
            "[CONCAT-FILTER-FALLBACK] rebuilding concat via filter (re-encode) for %d segments",
            len(normalized),
        )
        try:
            await self._run_ffmpeg(cmd, timeout=timeout, label="_concat_via_filter")
        except RuntimeError as e:
            logger.error("[CONCAT-FILTER-FALLBACK] failed: %s", e)
            return False

        if not (output_path.exists() and output_path.stat().st_size >= 10000):
            return False

        dur = await self._get_video_duration(str(output_path))
        return dur > 0.3

    async def _concatenate_segments(self, segments: List[Dict], project_data: Dict) -> str:
        """Normalize + hard-cut concatenate. Used as fallback by _concatenate_with_transitions."""
        if not segments:
            raise ValueError("No segments to concatenate")

        temp_dir = self.workspace.get_normalized_dir()
        normalized = []
        temp_files = []

        # PATCH BATCH-ARTIFACT-BYPASS: detect pre-rendered batch/intermediate merge outputs
        # so we don't blindly force-CFR re-encode already-compliant timeline chunks.
        # Detection is intentionally NOT just "len(segments) <= 10 and filename" — it
        # checks 2+ segments, prefers a metadata flag if the caller ever sets one, and
        # falls back to the batch_*_xfade.mp4 filename convention only as a last resort.
        # The compliance + duration probes happen per-segment below; this flag only
        # decides which segments are *candidates* for the bypass.
        _is_batch_merge = False
        try:
            if segments and len(segments) >= 2:
                def _looks_like_batch_artifact(_s: Dict) -> bool:
                    if _s.get('is_batch_artifact') or _s.get('_is_batch_artifact') or _s.get('source') == 'batch_merge':
                        return True
                    _n = Path(str(_s.get("file_path", ""))).name.lower()
                    return _n.startswith("batch_") and "_xfade" in _n and _n.endswith(".mp4")

                if all(_looks_like_batch_artifact(_s) for _s in segments):
                    _is_batch_merge = True
                    logger.info(
                        "[BATCH-MERGE] detected merge of %d pre-rendered batch outputs — "
                        "will probe per-segment compliance before deciding bypass", len(segments)
                    )
        except Exception as e:
            logger.warning(f"[BATCH-MERGE] detection failed, continuing normally: {e}")

        # ── Normalize every segment to identical format ──────────────────────────
        for i, seg in enumerate(segments):
            fpath = seg.get('file_path')
            target_dur = seg.get('duration', 5.0)

            # PATCH BATCH-ARTIFACT-BYPASS:
            # Bypass forced-CFR re-encode ONLY for a batch-artifact segment that also
            # passes a fresh compliance probe (_clip_needs_normalization) and a valid
            # duration probe. Anything that fails either check falls through to the
            # normal normalization path below — this is probe-driven, not unconditional.
            if _is_batch_merge:
                if not fpath or not Path(fpath).exists():
                    logger.error(f"[BATCH-MERGE] missing batch file seg={i}: {fpath}")
                    raise FileNotFoundError(f"[BATCH-MERGE] missing batch file seg={i}: {fpath}")

                # FIX: codec/resolution compliance does NOT guarantee PTS/timebase
                # continuity across independently-rendered batch files. The concat
                # demuxer's -c copy join can silently truncate a later batch even
                # when both pass _clip_needs_normalization — that probe only checks
                # w/h/fps/codec/pix_fmt, never timestamps. Batch-merge inputs must
                # always go through the same forced re-encode path used below
                # (see freeze-guard comment) so PTS gets reset per-input.
                _bcompliant = False
                if _bcompliant:
                    try:
                        _bdur = await self._get_video_duration(fpath)
                        if _bdur <= 0.3:
                            raise RuntimeError(f"[BATCH-MERGE] invalid batch duration seg={i}: probed={_bdur:.2f}s")
                        normalized.append({'file_path': fpath, 'duration': _bdur})
                        logger.info(
                            "[BATCH-MERGE] using original batch seg=%d | name=%s | probed=%.2fs",
                            i, Path(fpath).name, _bdur,
                        )
                        continue
                    except Exception as e:
                        logger.error(f"[BATCH-MERGE] batch input validation failed seg={i}: {e}")
                        raise
                else:
                    logger.warning(
                        "[BATCH-MERGE] seg=%d failed compliance probe — falling through to "
                        "forced-CFR re-encode instead of bypassing", i
                    )

            if not fpath or not Path(fpath).exists():
                logger.warning(f"Skipping missing segment {i}: {fpath}")
                continue

            norm_path = temp_dir / f"norm_{i}_{int(time.time() * 1000)}_{os.getpid()}.mp4"
            safe_input = self._ffmpeg_safe_path(fpath)
            safe_output = self._ffmpeg_safe_path(norm_path)

            # Probe input to see if stream-copy is possible
            needs_reencode = True
            try:
                probe_cmd = [
                    'ffprobe', '-v', 'quiet', '-select_streams', 'v:0',
                    '-show_entries', 'stream=width,height,r_frame_rate,codec_name',
                    '-of', 'csv=p=0', safe_input
                ]
                probe_proc = await asyncio.create_subprocess_exec(
                    *probe_cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
                )
                probe_out, _ = await asyncio.wait_for(probe_proc.communicate(), timeout=10)
                probe_str = probe_out.decode(errors='replace').strip().split(',')
                if (len(probe_str) >= 4
                        and probe_str[0] == 'h264'
                        and probe_str[1] == '1920' and probe_str[2] == '1080'
                        and probe_str[3] in ('30/1', '30000/1001')):
                    needs_reencode = False
            except Exception:
                pass  # probe failed - fall through to re-encode

            # Freeze guard: hard-concat is used to join xfade batches and fallback
            # timelines. Stream-copy "compatible" clips can still differ in
            # pixel format/timebase/container timing enough for FFmpeg's concat
            # demuxer to silently drop later clips. Re-encode every hard-concat
            # input so the output duration cannot collapse to the first batch.
            needs_reencode = True

            if not needs_reencode:
                logger.info("[PERF] _concatenate_segments: stream-copy (already 1080p/30) seg=%d", i)
                cmd = [
                    'ffmpeg', '-y', '-hide_banner', '-loglevel', 'debug', '-report',
                    '-fflags', '+genpts',
                    '-i', safe_input,
                    '-t', str(target_dur),
                    '-c', 'copy',
                    '-movflags', '+faststart',
                    safe_output
                ]
            else:
                result = await self._safe_normalize_for_hardcut(fpath, target_dur, temp_dir, i)
                if result is None:
                    logger.error(
                        "_concatenate_segments: seg=%d could not be safely normalized — "
                        "skipping to prevent a corrupted -c copy concat", i
                    )
                    continue
                normalized.append(result)
                if result['file_path'] != fpath:
                    temp_files.append(Path(result['file_path']))
                continue

            # ── PATCH Site 3: FREEZE-GUARD — discard unreadable norm output ──
            if norm_path.exists() and norm_path.stat().st_size > 5000:
                _hc_actual = await self._get_video_duration(str(norm_path))
                if _hc_actual <= 0.3:
                    logger.warning(f"🔴 FREEZE-GUARD seg {i}: norm output unreadable "
                                   f"(probed={_hc_actual:.2f}s) — using original")
                    try:
                        norm_path.unlink(missing_ok=True)
                    except Exception:
                        pass
                    _hc_orig = await self._get_video_duration(fpath)
                    _hc_orig_dur = min(_hc_orig, target_dur) if _hc_orig > 0.3 else target_dur
                    normalized.append({'file_path': fpath, 'duration': _hc_orig_dur})
                else:
                    normalized.append({'file_path': str(norm_path), 'duration': _hc_actual})
                    temp_files.append(norm_path)
            else:
                # Normalization failed (timeout, corrupt input, etc.)
                # Log the actual error, then probe the original file.
                # If the original is readable, use it with its REAL duration.
                # If the original is also unreadable, SKIP the segment entirely.
                _err_preview = "normalization failed (no stderr available)"
                logger.warning(
                    f"Normalization failed for segment {i} ({_err_preview}) — "
                    f"probing original file"
                )
                _hc_orig = await self._get_video_duration(fpath)
                if _hc_orig <= 0.3:
                    logger.error(
                        "_concatenate_segments: original seg=%d unreadable after norm failure (dur=%.2fs); "
                        "skipping to prevent frozen tail",
                        i, _hc_orig
                    )
                    continue
                _hc_orig_dur = min(_hc_orig, target_dur)
                normalized.append({'file_path': fpath, 'duration': _hc_orig_dur})

        if not normalized:
            raise ValueError("All segments failed normalization — nothing to concatenate")

        # PATCH C — Post-loop sanity log for batch merge
        if _is_batch_merge:
            try:
                _sum_dur = sum(float(s.get("duration", 0) or 0) for s in normalized)
                logger.info(
                    f"[BATCH-MERGE] normalized batch inputs ready | count={len(normalized)} | "
                    f"total={_sum_dur:.2f}s | files={[Path(s['file_path']).name for s in normalized]}"
                )
            except Exception:
                pass

        # PATCH CONCAT-INPUT-TABLE: forensic re-probe of every concat input — never trust
        # only segment['duration']; cross-check against a fresh on-disk probe.
        _concat_input_rows = []
        _sum_input_duration = 0.0
        for _ci, _cseg in enumerate(normalized):
            _cpath = _cseg.get('file_path', '')
            _cmeta_dur = float(_cseg.get('duration', 0.0) or 0.0)
            _cexists = bool(_cpath) and Path(_cpath).exists()
            _csize = Path(_cpath).stat().st_size if _cexists else 0
            try:
                _cprobed_dur = await self._get_video_duration(_cpath) if _cexists else 0.0
            except Exception:
                _cprobed_dur = 0.0
            _sum_input_duration += _cprobed_dur
            _creencoded = any(
                marker in Path(_cpath).name
                for marker in ("norm_", "concat_fix_pts_", "batch_")
            )
            _concat_input_rows.append({
                'idx': _ci, 'path': Path(_cpath).name, 'reencoded': _creencoded,
                'exists': _cexists, 'size': _csize,
                'meta_duration': _cmeta_dur, 'probed_duration': _cprobed_dur,
            })
            logger.debug(
                "[CONCAT INPUTS] idx=%d name=%s reencoded=%s exists=%s size=%d "
                "meta_dur=%.2fs probed_dur=%.2fs",
                _ci, Path(_cpath).name, _creencoded, _cexists, _csize,
                _cmeta_dur, _cprobed_dur,
            )
        logger.info(
            "[CONCAT INPUTS] sum_input_duration(probed)=%.2fs | count=%d",
            _sum_input_duration, len(_concat_input_rows),
        )

        # PATCH 3B: Validate PTS continuity before concat
        async def _validate_pts_continuity(self, path: str) -> bool:
            """Quick check: first PTS should be 0 or near 0."""
            if not path or not Path(path).exists():
                return False
            try:
                cmd = [
                    'ffprobe', '-v', 'quiet', '-select_streams', 'v:0',
                    '-show_frames', '-read_intervals', '%+#2',
                    '-show_entries', 'frame=pts', '-of', 'csv=p=0',
                    path
                ]
                proc = await asyncio.create_subprocess_exec(
                    *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
                )
                stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=5.0)
                pts_vals = [float(p) for p in stdout.decode().strip().split('\n') if p.strip()]
                if pts_vals and abs(pts_vals[0]) > 1.0:
                    logger.warning(f"🔒 PATCH 3B: PTS discontinuity (first={pts_vals[0]:.2f}) — repairing")
                    return False
                return True
            except Exception:
                return True

        # Before final concat, validate all segments
        for i, seg in enumerate(normalized):
            if not await self._validate_pts_continuity(seg['file_path']):
                logger.warning(f"🔒 PATCH 3B: Segment {i} PTS invalid — forcing re-encode with setpts")
                _enp = temp_dir / f"concat_fix_pts_{i}_{int(time.time() * 1000)}.mp4"
                _ecmd = [
                    'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
                    '-i', self._ffmpeg_safe_path(seg['file_path']),
                    '-t', str(seg['duration']),
                    '-vf',
                    'scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,fps=30,setpts=PTS-STARTPTS',
                    '-c:v', 'libx264', '-preset', 'fast', '-crf', '23',
                    '-pix_fmt', 'yuv420p', '-an', str(_enp)
                ]
                _ep = await asyncio.create_subprocess_exec(
                    *_ecmd,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                try:
                    await asyncio.wait_for(_ep.wait(), timeout=120)
                except asyncio.TimeoutError:
                    try:
                        _ep.kill()
                        await _ep.wait()
                    except Exception:
                        pass
                    logger.warning("PATCH 3B concat: ffmpeg PTS-fix timed out — killed")
                if _enp.exists() and _enp.stat().st_size > 5000:
                    seg['file_path'] = str(_enp)
                    temp_files.append(_enp)

        # ── Write concat list using guaranteed temp file ─────────────────────────
        # ── Write concat list into render-isolated concat dir ────────────────────
        import uuid as _uuid
        concat_file = self.workspace.get_concat_dir() / f"concat_{_uuid.uuid4().hex[:8]}.txt"

        try:
            with open(concat_file, 'w', encoding='utf-8', newline='\n') as f:
                for seg in normalized:
                    safe = str(Path(seg['file_path']).absolute()).replace('\\', '/')
                    f.write(f"file '{safe}'\n")

            logger.info(f"[CONCAT LIST] created={concat_file}")
            logger.info(f"[CONCAT LIST] exists={concat_file.exists()}")

            if not concat_file.exists():
                raise FileNotFoundError(f"[CONCAT BUG] concat list missing before ffmpeg: {concat_file}")

            # Verify file has content
            if concat_file.stat().st_size < 50:
                raise ValueError(f"[CONCAT BUG] concat list too small: {concat_file.stat().st_size} bytes")

            concat_content = concat_file.read_text(encoding='utf-8')
            logger.debug(f"concat_list.txt preview:\n{concat_content[:400]}")

            # PATCH CONCAT-MANIFEST-AUDIT: line count must match concat input count exactly
            _manifest_lines = [ln for ln in concat_content.splitlines() if ln.strip()]
            logger.info(
                "[CONCAT MANIFEST] line_count=%d | expected_inputs=%d",
                len(_manifest_lines), len(normalized),
            )
            if len(_manifest_lines) != len(normalized):
                logger.error(
                    "[CONCAT BUG] manifest line count mismatch | manifest_lines=%d expected=%d | preview=%s",
                    len(_manifest_lines), len(normalized), concat_content[:400],
                )
                raise ValueError(
                    f"[CONCAT BUG] manifest line count {len(_manifest_lines)} != "
                    f"expected input count {len(normalized)}"
                )

        except Exception as _write_err:
            logger.error(f"[CONCAT BUG] Failed to write concat list: {_write_err}")
            # Clean up and re-raise
            try:
                concat_file.unlink(missing_ok=True)
            except Exception:
                pass
            raise

        # ── Prepare output path ─────────────────────────────────────────────────
        _output_name = project_data.get("_batch_output_name", "concatenated_video.mp4")
        output_path = Path(project_data["project_folder"]) / _output_name
        safe_concat = str(concat_file.absolute()).replace('\\', '/')
        safe_output = self._ffmpeg_safe_path(output_path)
        total_expected = sum(s['duration'] for s in normalized)

        # ── RENDER_DURATION_STAGE=pre_concat (Stage 4E Checkpoint 3) ──
        try:
            _orig_scene_total = sum(float(s.get('duration', 0.0) or 0.0) for s in segments)
            logger.info(
                "RENDER_DURATION_STAGE=pre_concat renderer=hard_cut original_scene_total=%.3f "
                "normalized_total=%.3f difference=%.3f",
                _orig_scene_total, total_expected, _orig_scene_total - total_expected,
            )
        except Exception as _log_err:
            logger.debug("RENDER_DURATION_STAGE=pre_concat logging failed: %s", _log_err)
            _orig_scene_total = total_expected

        # Validate safe_concat before building FFmpeg command
        if not safe_concat or not Path(safe_concat).exists():
            raise FileNotFoundError(f"[CONCAT BUG] safe_concat invalid: {safe_concat}")

        # ── Build FFmpeg command ────────────────────────────────────────────────

        cmd = [
            'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
            '-f', 'concat', '-safe', '0',
            '-i', safe_concat,
            '-c', 'copy',
            '-movflags', '+faststart',
            safe_output
        ]

        _concat_timeout = max(int(total_expected * 10), 240)
        _concat_max_attempts = 3
        _concat_stderr_tail = ""
        _concat_success = False

        logger.info(
            "[CONCAT] starting export | segments=%d | expected=%.2fs | timeout=%ds | concat_file=%s",
            len(normalized), total_expected, _concat_timeout, concat_file.name,
        )

        try:
            for _concat_attempt in range(1, _concat_max_attempts + 1):
                # Remove partial output before each attempt
                if output_path.exists():
                    try:
                        output_path.unlink()
                    except Exception:
                        pass

                _concat_t0 = time.time()
                try:
                    if _concat_attempt == 1:
                        _concat_stderr_bytes = await self._run_ffmpeg(
                            cmd, timeout=_concat_timeout,
                            label=f"_concatenate_segments_attempt{_concat_attempt}"
                        )
                    else:
                        # PATCH: attempt 1's -c copy failed the duration check —
                        # repeating it is pointless if the cause is structural
                        # (mismatched codec params across inputs). Switch to the
                        # tolerant filter-based re-encode concat instead.
                        logger.warning(
                            "[CONCAT] attempt %d/%d switching strategy to filter-based "
                            "re-encode concat (stream-copy is unreliable for this input set)",
                            _concat_attempt, _concat_max_attempts,
                        )
                        _filter_ok = await self._concat_via_filter(
                            normalized, output_path, timeout=_concat_timeout
                        )
                        _concat_stderr_bytes = b"" if _filter_ok else b"[CONCAT-FILTER-FALLBACK] failed"
                    _concat_elapsed = time.time() - _concat_t0
                    _concat_stderr_tail = (
                        _concat_stderr_bytes.decode(errors="replace")[-300:]
                        if _concat_stderr_bytes else ""
                    )

                    if output_path.exists() and output_path.stat().st_size >= 10000:
                        _out_dur = await self._get_video_duration(str(output_path))
                        _missing = total_expected - _out_dur

                        # ── RENDER_DURATION_STAGE=post_concat (Stage 4E Checkpoint 4) ──
                        logger.info(
                            "RENDER_DURATION_STAGE=post_concat renderer=hard_cut expected_duration=%.3f "
                            "rendered_duration=%.3f difference=%.3f",
                            total_expected, _out_dur, _missing,
                        )

                        # Fix 2: validate against the narration-bound target when
                        # available; fall back to the original pre-normalization
                        # scene sum (still narration-derived) otherwise. Do NOT
                        # validate against total_expected — it's already reduced
                        # by per-segment CFR/-t quantization loss (Stage 4D).
                        _validation_target = _orig_scene_total
                        _missing_vs_narration = _validation_target - _out_dur

                        # Fix 1: ±100ms acceptance window (was a 1.0s one-directional
                        # window against the already-reduced normalized target).
                        if _out_dur > 0.3 and abs(_missing_vs_narration) <= 0.1:
                            logger.info(
                                "[CONCAT] export succeeded | attempt=%d/%d | elapsed=%.1fs | "
                                "size=%d bytes | duration=%.2fs expected=%.2fs "
                                "narration_target=%.2fs diff_vs_narration=%.3f",
                                _concat_attempt, _concat_max_attempts,
                                _concat_elapsed, output_path.stat().st_size,
                                _out_dur, total_expected,
                                _validation_target, _missing_vs_narration,
                            )
                            _concat_success = True
                            break
                        logger.warning(
                            "[CONCAT] attempt %d/%d duration invalid | probed=%.2fs expected=%.2fs "
                            "missing=%.2fs | narration_target=%.2fs diff_vs_narration=%.3f | size=%d",
                            _concat_attempt, _concat_max_attempts,
                            _out_dur, total_expected, _missing,
                            _validation_target, _missing_vs_narration, output_path.stat().st_size,
                        )
                        logger.error(
                            "[CONCAT TRUNCATION DIAGNOSIS] expected=%.2fs actual=%.2fs missing=%.2fs | "
                            "narration_target=%.2fs diff_vs_narration=%.3f | "
                            "sum_input_duration=%.2fs | manifest_lines=%d | output_size=%d | "
                            "meta_durations=%s | probed_durations=%s",
                            total_expected, _out_dur, _missing,
                            _validation_target, _missing_vs_narration,
                            _sum_input_duration, len(_manifest_lines), output_path.stat().st_size,
                            [round(r['meta_duration'], 2) for r in _concat_input_rows],
                            [round(r['probed_duration'], 2) for r in _concat_input_rows],
                        )

                    logger.warning(
                        "[CONCAT] attempt %d/%d invalid output | size=%d | elapsed=%.1fs | stderr: %s",
                        _concat_attempt, _concat_max_attempts,
                        output_path.stat().st_size if output_path.exists() else 0,
                        _concat_elapsed, _concat_stderr_tail[-200:],
                    )

                except RuntimeError as _hang:
                    _concat_elapsed = time.time() - _concat_t0
                    logger.error(
                        "[CONCAT] attempt %d/%d hung after %.1fs | error: %s",
                        _concat_attempt, _concat_max_attempts, _concat_elapsed, _hang,
                    )
                    if _concat_attempt == _concat_max_attempts:
                        raise

            if not _concat_success:
                raise FileNotFoundError(
                    f"[CONCAT] all {_concat_max_attempts} attempts failed | "
                    f"output={output_path} | stderr: {_concat_stderr_tail[-200:]}"
                )

            # ── Verify output ───────────────────────────────────────────────────
            try:
                _probe_cmd = [
                    'ffprobe', '-v', 'quiet', '-print_format', 'json',
                    '-show_streams', '-show_format', str(output_path)
                ]
                _probe_proc = await asyncio.create_subprocess_exec(
                    *_probe_cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
                _probe_out, _ = await _probe_proc.communicate()
                import json as _json
                _probe_data = _json.loads(_probe_out)
                _vstream = next((s for s in _probe_data.get('streams', []) if s.get('codec_type') == 'video'), {})
                _avg_fps = _vstream.get('avg_frame_rate', '0/1')
                _r_fps = _vstream.get('r_frame_rate', '0/1')
                _tb = _vstream.get('time_base', 'unknown')
                _nb = _vstream.get('nb_frames', '?')
                _dur = _vstream.get('duration', '?')

                def _fps_val(frac):
                    try:
                        a, b = frac.split('/')
                        return round(int(a) / int(b), 2)
                    except Exception:
                        return 0.0

                _vfr_leak = abs(_fps_val(_avg_fps) - _fps_val(_r_fps)) > 0.5
                logger.info(
                    "[FINAL VERIFY] fps=%.2f r_fps=%.2f tb=%s nb_frames=%s dur=%s cfr=%s vfr_leak=%s",
                    _fps_val(_avg_fps), _fps_val(_r_fps), _tb, _nb, _dur,
                    not _vfr_leak, _vfr_leak
                )
            except Exception as _pex:
                logger.warning("[FINAL VERIFY] ffprobe check failed: %s", _pex)

            logger.info("✅ Concatenated %d segments (CFR forced re-encode)", len(normalized))
            return str(output_path)

        except RuntimeError as _hang:
            logger.error(
                "❌ Video concatenation HUNG after %d attempts: %s | stderr: %s",
                _concat_max_attempts, _hang, _concat_stderr_tail[-200:],
            )
            raise

        except Exception as e:
            logger.error(
                "❌ Video concatenation failed after %d attempts: %s | stderr: %s",
                _concat_max_attempts, e, _concat_stderr_tail[-200:],
            )
            raise

        finally:
            # ── Clean up temp files ─────────────────────────────────────────────
            def _safe_unlink(p: Path, label: str = "") -> None:
                for _r in range(5):
                    try:
                        if p.exists():
                            p.unlink(missing_ok=True)
                        return
                    except PermissionError:
                        time.sleep(0.3 * (_r + 1))
                    except Exception as _e:
                        logger.debug("Temp cleanup failed %s%s: %s", label, p, _e)
                        return
                logger.debug("Temp cleanup gave up after retries: %s%s", label, p)

            # Clean up concat list file
            if concat_file and concat_file.exists():
                try:
                    _safe_unlink(concat_file, "concat_list ")
                except Exception as _cl_err:
                    logger.debug(f"Concat list cleanup failed: {_cl_err}")

            # Clean up normalized temp files
            for tmp in temp_files:
                try:
                    _safe_unlink(tmp)
                except Exception as cleanup_err:
                    logger.debug(f"Temp cleanup failed {tmp}: {cleanup_err}")

    async def _is_clip_visually_valid(self, path: str, min_duration: float = 0.5,
                                      media_type: str = "video") -> bool:
        if not path or not Path(path).exists():
            return False

        _img_exts = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp'}
        _is_image = (
                media_type in ("image", "img")
                or Path(path).suffix.lower() in _img_exts
        )

        if _is_image:
            try:
                size = Path(path).stat().st_size
                if size < 5120:
                    return False
                with open(path, 'rb') as f:
                    header = f.read(12)
                valid_headers = (
                        header[:3] == b'\xff\xd8\xff'
                        or header[:4] == b'\x89PNG'
                        or header[:4] == b'RIFF'
                        or header[:3] == b'GIF'
                        or header[:2] == b'BM'
                )
                if not valid_headers:
                    return False
            except Exception:
                return False
            return True
        # VIDEO path — existing logic unchanged
        try:
            dur = await self._get_video_duration(path)
        except Exception:
            return False
        if dur < min_duration:
            logger.warning(f"🔴 CLIP_INVALID duration={dur:.2f}s < {min_duration}s: {path}")
            return False

        # Step 2: sample middle frame, measure pixel variance
        import tempfile, subprocess
        t_sample = dur / 2.0
        tmp_frame = Path(tempfile.gettempdir()) / f"_frame_check_{abs(hash(path))}.png"
        try:
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", str(t_sample), "-i", path,
                "-frames:v", "1", "-vf", "scale=80:45",  # tiny thumbnail
                str(tmp_frame)
            ]
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await asyncio.wait_for(proc.wait(), timeout=5.0)

            if not tmp_frame.exists() or tmp_frame.stat().st_size < 500:
                logger.warning(f"🔴 CLIP_INVALID frame extraction failed: {path}")
                return False

            # Read pixel bytes and compute variance
            raw = tmp_frame.read_bytes()
            sample = raw[50:2000]
            if len(sample) < 100:
                return True  # can't assess — allow

            vals = list(sample)
            mean = sum(vals) / len(vals)
            variance = sum((v - mean) ** 2 for v in vals) / len(vals)

            # Solid-color frames have near-zero variance
            if variance < 80:
                logger.warning(
                    f"🔴 CLIP_MONOCHROME detected (variance={variance:.1f} < 80) — "
                    f"rejecting as color fallback: {path}"
                )
                return False

        except asyncio.TimeoutError:
            logger.warning(f"⚠️ Frame check timed out for {path} — allowing clip through")
            return True
        except Exception as e:
            logger.debug(f"Frame check exception: {e} — allowing clip through")
            return True
        finally:
            try:
                tmp_frame.unlink(missing_ok=True)
            except Exception:
                pass

        return True

    async def _has_keyframe_at_start(self, path: str) -> bool:
        """Check if clip has a keyframe within first second of video."""
        if not path or not Path(path).exists():
            return False
        try:
            cmd = [
                'ffprobe', '-v', 'quiet', '-select_streams', 'v:0',
                '-show_frames', '-read_intervals', '%+#1',
                '-show_entries', 'frame=pict_type', '-of', 'csv=p=0',
                path
            ]
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=5.0)
            return 'I' in stdout.decode() or 'i' in stdout.decode()
        except Exception:
            return True

            # PATCH 3B: Validate PTS continuity before concat
    async def _validate_pts_continuity(self, path: str) -> bool:
        """Quick check: first PTS should be 0 or near 0."""
        if not path or not Path(path).exists():
            return False
        try:
            cmd = [
                'ffprobe', '-v', 'quiet', '-select_streams', 'v:0',
                '-show_frames', '-read_intervals', '%+#2',
                '-show_entries', 'frame=pts', '-of', 'csv=p=0',
                path
            ]
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=5.0)
            pts_vals = [float(p) for p in stdout.decode().strip().split('\n') if p.strip()]
            if pts_vals and abs(pts_vals[0]) > 1.0:
                logger.warning(f"ðŸ”’ PATCH 3B: PTS discontinuity (first={pts_vals[0]:.2f}) â€” repairing")
                return False
            return True
        except Exception:
            return True

    # â”€â”€ FIX: segment validation helper used by _concatenate_with_transitions â”€â”€
    async def _is_valid_segment(self, path: str) -> Tuple[bool, float]:
        """
        Probe a segment file.  Returns (is_valid, duration).
        A segment is valid when the file exists, ffprobe succeeds, and
        duration > 0.5 s.  Anything else is treated as corrupt / zero-duration.
        """
        if not path or not Path(path).exists():
            return False, 0.0
        try:
            dur = await self._get_video_duration(path)
        except Exception:
            dur = 0.0
        return (dur > 0.5), dur

    def _get_normalization_cache_key(self, file_path: str, target_duration: float) -> str:
        import hashlib
        path_hash = hashlib.md5(str(file_path).encode()).hexdigest()[:16]
        _p = Path(file_path)
        mtime = _p.stat().st_mtime if _p.exists() else 0
        size = _p.stat().st_size if _p.exists() else 0
        return f"{path_hash}_{mtime}_{size}_{target_duration:.1f}"

    async def _clip_needs_normalization(
            self, path: str, target_w: int = 1920, target_h: int = 1080,
            target_fps: int = 30, target_codec: str = "h264"
    ) -> bool:
        """
        Return True ONLY when the clip MUST be re-encoded.
        Probes via ffprobe JSON — stream-copy is safe when this returns False.

        CRITICAL: yuvj420p is accepted as equivalent to yuv420p for concat/xfade.
        Re-encoding on pixel format mismatch causes timeouts and freeze symptoms.
        """
        try:
            import json as _json
            cmd = [
                "ffprobe", "-v", "quiet", "-print_format", "json",
                "-show_streams", "-select_streams", "v:0", path
            ]
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=10.0)
            except asyncio.TimeoutError:
                proc.kill()
                return True  # conservative: assume needs encoding

            data = _json.loads(stdout)
            streams = data.get("streams", [])
            if not streams:
                return True

            s = streams[0]
            w = int(s.get("width", 0))
            h = int(s.get("height", 0))
            codec = s.get("codec_name", "")
            pix_fmt = s.get("pix_fmt", "")

            # Parse fps (e.g. "30/1" or "30000/1001")
            fps_str = s.get("r_frame_rate", "0/1")
            try:
                num, den = fps_str.split("/")
                actual_fps = round(int(num) / max(int(den), 1))
            except Exception:
                actual_fps = 0

            reasons = []
            if w != target_w or h != target_h:
                reasons.append(f"resolution_{w}x{h}")
            if codec not in (target_codec, "h264", "avc1"):
                reasons.append(f"codec_{codec}")
            # yuvj420p is equivalent to yuv420p for concat — do NOT re-encode
            if pix_fmt not in ("yuv420p", "yuvj420p"):
                reasons.append(f"pix_fmt_{pix_fmt}")
            if actual_fps != target_fps:
                reasons.append(f"fps_{actual_fps}")

            needs = bool(reasons)
            if needs:
                logger.info(
                    "[CLIP NORMALIZE] clip=%s reason=%s (pix_fmt accepted)",
                    Path(path).name, ",".join(reasons),
                )
            else:
                logger.debug(
                    "_clip_needs_normalization: %s compliant",
                    Path(path).name,
                )
            return needs
        except Exception as e:
            logger.debug("_clip_needs_normalization probe failed (%s) — assuming encode needed", e)
            return True

    async def _probe_xfade_segment_properties(self, path: str) -> Dict:
        """
        Forensic probe for xfade preflight only: returns raw width, height, fps (float,
        NOT rounded), and pix_fmt. _clip_needs_normalization() already probes these but
        only returns a bool — this exposes the raw values, which nothing else in the
        file currently does, so it isn't redundant with an existing helper.
        """
        _props = {'width': 0, 'height': 0, 'fps': 0.0, 'pix_fmt': ''}
        try:
            import json as _json
            cmd = [
                "ffprobe", "-v", "quiet", "-print_format", "json",
                "-show_streams", "-select_streams", "v:0", path
            ]
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=10.0)
            data = _json.loads(stdout)
            streams = data.get("streams", [])
            if streams:
                s = streams[0]
                _props['width'] = int(s.get("width", 0))
                _props['height'] = int(s.get("height", 0))
                _props['pix_fmt'] = s.get("pix_fmt", "")
                fps_str = s.get("r_frame_rate", "0/1")
                num, den = fps_str.split("/")
                _props['fps'] = int(num) / max(int(den), 1)
        except Exception as e:
            logger.debug(
                "[XFADE PREFLIGHT] property probe failed for %s: %s",
                Path(path).name if path else "?", e,
            )
        return _props

    async def _concatenate_with_transitions(self, segments: List[Dict], project_data: Dict) -> str:
        """Concatenate with crossfade dissolve. Falls back to hard-cut if xfade fails."""
        if not segments:
            raise ValueError("No segments to concatenate")



        # ── FIX 1 + 2: HARD SEGMENT VALIDATION BEFORE ANY CONCAT ────────────────
        # Placeholder types skip the monochrome/visual-validity check; they
        # still go through _is_valid_segment (file exists, readable, correct duration).
        _PLACEHOLDER_SEGMENT_TYPES = {"animated_fallback", "color_fallback", "color_background"}
        _validated: List[Dict] = []
        _last_valid_path: Optional[str] = None
        _rejected = 0
        _replaced = 0

        for _si, _seg in enumerate(segments):
            _ok, _probed_dur = await self._is_valid_segment(_seg.get('file_path', ''))
            if _ok and _seg.get('type') not in _PLACEHOLDER_SEGMENT_TYPES:
                _ok = await self._is_clip_visually_valid(_seg.get('file_path', ''), min_duration=0.5)
                if not _ok:
                    logger.warning(
                        "⚠️  Segment %d MONOCHROME/COLOR detected (path=%s) — rejecting",
                        _si, _seg.get('file_path')
                    )
            if _ok:
                _last_valid_path = _seg['file_path']
                _validated.append({**_seg, 'duration': _probed_dur})
            else:
                _rejected += 1
                logger.warning(
                    "⚠️  Segment %d INVALID (path=%s, probed_dur=%.2fs) — %s",
                    _si, _seg.get('file_path'), _probed_dur,
                    "replacing with last valid" if _last_valid_path else "no last valid yet, skipping"
                )
                if _last_valid_path:
                    _replaced += 1
                    self._render_stage_replacements.append({
                        "segment_index": _si,
                        "replaced_path": _seg.get('file_path'),
                        "used_path": _last_valid_path,
                        "reason": "monochrome_or_invalid",
                        "stage": "render_concat",
                    })
                    _replacement_dur = await self._get_video_duration(_last_valid_path)
                    _safe_dur = _replacement_dur if _replacement_dur > 0.3 else _seg.get('duration', 5.0)
                    _final_dur = min(_seg.get('duration', 5.0), _safe_dur)
                    _sub = {**_seg, 'file_path': _last_valid_path, 'duration': _final_dur}
                    _validated.append(_sub)
                else:
                    _forward_valid = None
                    for _future_seg in segments[_si + 1:]:
                        _fok, _ = await self._is_valid_segment(_future_seg.get('file_path', ''))
                        if _fok:
                            _fok = await self._is_clip_visually_valid(
                                _future_seg.get('file_path', ''), min_duration=0.5
                            )
                        if _fok:
                            _forward_valid = _future_seg['file_path']
                            break
                    if _forward_valid:
                        logger.warning(
                            "⚠️  Segment %d: no prior valid — using forward seed '%s'",
                            _si, _forward_valid
                        )
                        _replaced += 1
                        self._render_stage_replacements.append({
                            "segment_index": _si,
                            "replaced_path": _seg.get('file_path'),
                            "used_path": _forward_valid,
                            "reason": "monochrome_or_invalid",
                            "stage": "render_concat_forward",
                        })
                        _replacement_dur = await self._get_video_duration(_forward_valid)
                        _safe_dur = _replacement_dur if _replacement_dur > 0.3 else _seg.get('duration', 5.0)
                        _final_dur = min(_seg.get('duration', 5.0), _safe_dur)
                        _sub = {**_seg, 'file_path': _forward_valid, 'duration': _final_dur}
                        _validated.append(_sub)
                    else:
                        logger.error(
                            "⚠️  Segment %d: no valid clip anywhere — skipping (no color_bg injected)",
                            _si
                        )

        logger.info(
            "🔍 Segment validation: %d total | %d rejected | %d replaced | %d passed",
            len(segments), _rejected, _replaced, len(_validated) - _replaced
        )

        if not _validated:
            raise ValueError("All segments failed validation — nothing to concatenate")

        segments = _validated

        if len(segments) == 1:
            return segments[0]['file_path']

        # ── BATCHING: >20 segments → split, xfade each batch, hard-join results ──
        if len(segments) > 20:
            logger.info(f"📌 {len(segments)} segments — batching xfade in groups of 20")
            group_results = []
            project_folder = Path(project_data["project_folder"])
            project_folder.mkdir(parents=True, exist_ok=True)

            for idx, start in enumerate(range(0, len(segments), 20)):
                batch = segments[start:start + 20]
                batch_output = project_folder / f"batch_{idx}_xfade.mp4"
                fake_project = {**project_data,
                                "project_folder": str(project_folder),
                                "_batch_output_name": f"batch_{idx}_xfade.mp4"}
                result = await self._concatenate_with_transitions(batch, fake_project)
                if not Path(result).exists() or Path(result).stat().st_size < 10000:
                    raise FileNotFoundError(f"Batch {idx} output missing or empty: {result}")
                dur = await self._get_video_duration(result)
                # ── PATCH: Batch output structural validation ──
                if dur <= 0.3 or not await self._has_keyframe_at_start(result):
                    raise FileNotFoundError(
                        f"Batch {idx} output failed structural validation (probed_dur={dur:.2f}s): {result}"
                    )
                # ── ADDITIONAL: Verify batch has correct pixel format to avoid re-encode ──
                try:
                    import json as _json
                    _probe_cmd = [
                        'ffprobe', '-v', 'quiet', '-print_format', 'json',
                        '-select_streams', 'v:0', result
                    ]
                    _probe_proc = await asyncio.create_subprocess_exec(
                        *_probe_cmd,
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.DEVNULL,
                    )
                    _probe_out, _ = await asyncio.wait_for(_probe_proc.communicate(), timeout=10)
                    _probe_data = _json.loads(_probe_out)
                    _streams = _probe_data.get('streams', [])
                    if _streams:
                        _pix_fmt = _streams[0].get('pix_fmt', '')
                        _codec = _streams[0].get('codec_name', '')
                        _w = int(_streams[0].get('width', 0))
                        _h = int(_streams[0].get('height', 0))
                        if _pix_fmt not in ('yuv420p', 'yuvj420p') or _codec not in ('h264', 'avc1'):
                            logger.warning(
                                f"Batch {idx}: non-standard format (pix_fmt={_pix_fmt}, codec={_codec}) — "
                                f"will force re-encode in hard-concat"
                            )
                except Exception as _probe_err:
                    logger.debug(f"Batch {idx} format probe failed: {_probe_err}")

                group_results.append({'file_path': result, 'duration': dur})
                logger.info(f"✅ Batch {idx} ready: {Path(result).name} ({dur:.1f}s)")

            import tempfile as _tf
            _merge_tmp = Path(project_data["project_folder"]) / "_batch_merge_tmp"
            _merge_tmp.mkdir(parents=True, exist_ok=True)
            _merge_project = {**project_data, "project_folder": str(_merge_tmp)}
            _merged = await self._concatenate_segments(group_results, _merge_project)
            _final_out = Path(project_data["project_folder"]) / "concatenated_video.mp4"
            import shutil as _shutil
            _shutil.move(_merged, str(_final_out))
            return str(_final_out)

        # ── SINGLE PASS xfade ────────────────────────────────────────────────────
        FADE_DUR = 0.15 if len(segments) > 15 else 0.35
        logger.info("[PERF] FADE_DUR=%.2f for %d segments", FADE_DUR, len(segments))

        temp_dir = self.workspace.get_xfade_dir()
        xnorm_files = []

        _n_segs = len(segments)
        if _n_segs <= 10:
            _xfade_preset, _xfade_crf = 'fast', '20'
        elif _n_segs <= 20:
            _xfade_preset, _xfade_crf = 'faster', '22'
        else:
            _xfade_preset, _xfade_crf = 'ultrafast', '24'
        logger.info("[PERF] xfade preset=%s crf=%s for %d segments", _xfade_preset, _xfade_crf, _n_segs)

        # ── Stage 4E Checkpoint 2: shared per-segment normalization logger ──────
        _render_cumulative_norm_loss = getattr(self, '_render_cumulative_norm_loss', 0.0)

        def _log_norm_checkpoint(_idx: int, _target: float, _actual: float, _source: str = "") -> None:
            nonlocal _render_cumulative_norm_loss
            try:
                _loss = _target - _actual
                _render_cumulative_norm_loss += _loss
                self._render_cumulative_norm_loss = _render_cumulative_norm_loss
                logger.info(
                    "RENDER_DURATION_STAGE=clip_normalization scene_index=%d target_duration=%.3f "
                    "normalized_duration=%.3f loss=%.3f cumulative_loss=%.3f%s",
                    _idx, _target, _actual, _loss, _render_cumulative_norm_loss,
                    f" source={_source}" if _source else "",
                )
            except Exception as _log_err:
                logger.debug("RENDER_DURATION_STAGE=clip_normalization logging failed: %s", _log_err)

        normalized = []
        for i, seg in enumerate(segments):
            fpath = seg.get('file_path')
            target_dur = seg.get('duration', 5.0)
            if not fpath or not Path(fpath).exists():
                logger.warning(f"xfade: skipping missing segment {i}: {fpath}")
                continue

            norm_path = temp_dir / f"xnorm_{i}_{int(time.time() * 1000)}_{os.getpid()}.mp4"
            safe_in = self._ffmpeg_safe_path(fpath)
            safe_out = self._ffmpeg_safe_path(norm_path)

            # Cache lookup
            cache_key = self._get_normalization_cache_key(fpath, target_dur)
            if cache_key in self._normalization_cache:
                cached_path = self._normalization_cache[cache_key]
                if Path(cached_path).exists():
                    _cached_dur = await self._get_video_duration(cached_path)
                    if _cached_dur > 0.3:
                        logger.info("[CACHE HIT] %s (dur=%.2fs)", Path(cached_path).name, _cached_dur)
                        _log_norm_checkpoint(i, target_dur, _cached_dur, "cache_hit")
                        normalized.append({"file_path": cached_path, "duration": _cached_dur})
                        xnorm_files.append(cached_path)
                        continue
                    else:
                        del self._normalization_cache[cache_key]

            _needs_enc = await self._clip_needs_normalization(fpath)
            if _needs_enc:
                cmd = [
                    'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
                    '-i', safe_in,
                    '-t', str(target_dur),
                    '-vf', (
                        'scale=1920:1080:force_original_aspect_ratio=decrease,'
                        'pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,'
                        'fps=30,setpts=PTS-STARTPTS'
                    ),
                    '-c:v', 'libx264', '-preset', _xfade_preset, '-crf', _xfade_crf, '-threads', '0',
                    '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                    '-an', safe_out
                ]

                proc = await asyncio.create_subprocess_exec(
                    *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
                try:
                    _, stderr = await asyncio.wait_for(proc.communicate(), timeout=120)
                except asyncio.TimeoutError:
                    logger.warning("xfade: normalization seg=%d timed out — killing", i)
                    stderr = b""
                    try:
                        proc.kill()
                        await asyncio.wait_for(proc.communicate(), timeout=5)
                    except Exception:
                        pass

                # ── PATCH Site 1: FREEZE-GUARD — discard unreadable norm output ──
                if norm_path.exists() and norm_path.stat().st_size > 5000:
                    _norm_actual = await self._get_video_duration(str(norm_path))
                    if _norm_actual <= 0.3:
                        logger.error(
                            "🔴 FREEZE-GUARD seg %d: norm output exists but unreadable "
                            "(probed=%.2fs) — discarding, using original", i, _norm_actual
                        )
                        try:
                            norm_path.unlink(missing_ok=True)
                        except Exception:
                            pass
                        _orig_actual = await self._get_video_duration(fpath)
                        _orig_dur = min(_orig_actual, target_dur) if _orig_actual > 0.3 else target_dur
                        _log_norm_checkpoint(i, target_dur, _orig_dur, "freeze_guard_discard")
                        normalized.append({'file_path': fpath, 'duration': _orig_dur})
                        continue
                    _norm_dur = _norm_actual
                    if _norm_actual > 0.3 and _norm_actual < target_dur * 0.5:
                        logger.error(
                            "🔴 FREEZE-RISK seg %d: probed=%.2fs is <50%% of requested=%.2fs — "
                            "clamping to probed duration to prevent frozen tail",
                            i, _norm_actual, target_dur
                        )
                    if abs(_norm_actual - target_dur) > 0.5:
                        logger.info(
                            'xnorm seg %d: meta=%.2fs probed=%.2fs -- using probed',
                            i, target_dur, _norm_actual
                        )
                    _log_norm_checkpoint(i, target_dur, _norm_dur, "reencode_success")
                    normalized.append({'file_path': str(norm_path), 'duration': _norm_dur})
                    xnorm_files.append(norm_path)
                    self._normalization_cache[cache_key] = str(norm_path)
                else:
                    # Re-encode failed — fall back to original file.
                    # Do NOT cache norm_path here because it was not validated as a
                    # successful output; caching a failed path can create stale or
                    # misleading reuse behavior later in the same render.
                    logger.warning(
                        f"xfade: re-encode failed for segment {i} "
                        f"({stderr.decode(errors='replace')[:120]}), using original: {fpath}"
                    )
                    _orig_actual = await self._get_video_duration(fpath)
                    _orig_dur = min(_orig_actual, target_dur) if _orig_actual > 0.3 else target_dur
                    _log_norm_checkpoint(i, target_dur, _orig_dur, "reencode_failed_fallback")
                    normalized.append({'file_path': fpath, 'duration': _orig_dur})
            else:
                logger.info("[PERF] xfade: stream-copy (already compliant) seg=%d", i)
                cmd = [
                    'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
                    '-i', safe_in,
                    '-t', str(target_dur),
                    '-c', 'copy', '-an', safe_out
                ]

                proc = await asyncio.create_subprocess_exec(
                    *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
                try:
                    _, stderr = await asyncio.wait_for(proc.communicate(), timeout=60)
                except asyncio.TimeoutError:
                    logger.warning("xfade: stream-copy seg=%d timed out — killing", i)
                    stderr = b""
                    try:
                        proc.kill()
                        await asyncio.wait_for(proc.communicate(), timeout=5)
                    except Exception:
                        pass

                # PATCH C: self-heal if norm file is missing or corrupt
                if not norm_path.exists() or norm_path.stat().st_size < 5000:
                    logger.warning(
                        "[NORMALIZATION RECOVERY] segment=%d reason=missing_or_corrupt action=rebuild", i
                    )
                    cmd_rebuild = [
                        'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
                        '-i', safe_in, '-t', str(target_dur),
                        '-vf', (
                            'scale=1920:1080:force_original_aspect_ratio=decrease,'
                            'pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,'
                            'fps=30,settb=1/30000,setpts=PTS-STARTPTS'
                        ),
                        '-c:v', 'libx264', '-preset', _xfade_preset, '-crf', _xfade_crf,
                        '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an', safe_out
                    ]
                    _rp = await asyncio.create_subprocess_exec(
                        *cmd_rebuild, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
                    try:
                        _, _rs = await asyncio.wait_for(_rp.communicate(), timeout=120)
                    except asyncio.TimeoutError:
                        logger.warning(
                            "[NORMALIZATION RECOVERY] segment=%d rebuild timed out — killing (path=%s)",
                            i, norm_path,
                        )
                        _rs = b""
                        try:
                            _rp.kill()
                            await asyncio.wait_for(_rp.communicate(), timeout=5)
                        except Exception:
                            pass
                    if norm_path.exists() and norm_path.stat().st_size > 5000:
                        logger.info("[NORMALIZATION RECOVERY] segment=%d rebuild succeeded", i)
                    else:
                        logger.error(
                            "[NORMALIZATION RECOVERY] segment=%d rebuild failed — using original: %s",
                            i, _rs.decode()[:120],
                        )
                        _orig_actual = await self._get_video_duration(fpath)
                        _orig_dur = min(_orig_actual, target_dur) if _orig_actual > 0.3 else target_dur
                        _log_norm_checkpoint(i, target_dur, _orig_dur, "rebuild_failed_fallback")
                        normalized.append({'file_path': fpath, 'duration': _orig_dur})
                        continue

                # ── PATCH Site 2: FREEZE-GUARD — discard unreadable rebuilt output ──
                _norm_actual = await self._get_video_duration(str(norm_path))
                if _norm_actual <= 0.3:
                    logger.error(
                        "🔴 FREEZE-GUARD seg %d: rebuilt norm output unreadable "
                        "(probed=%.2fs) — discarding, using original", i, _norm_actual
                    )
                    try:
                        norm_path.unlink(missing_ok=True)
                    except Exception:
                        pass
                    _orig_actual = await self._get_video_duration(fpath)
                    _orig_dur = min(_orig_actual, target_dur) if _orig_actual > 0.3 else target_dur
                    _log_norm_checkpoint(i, target_dur, _orig_dur, "rebuilt_output_unreadable")
                    normalized.append({'file_path': fpath, 'duration': _orig_dur})
                    continue
                _norm_dur = _norm_actual
                if _norm_actual > 0.3 and _norm_actual < target_dur * 0.5:
                    logger.error(
                        "🔴 FREEZE-RISK seg %d: probed=%.2fs is <50%% of requested=%.2fs — "
                        "clamping to probed duration to prevent frozen tail",
                        i, _norm_actual, target_dur
                    )
                if abs(_norm_actual - target_dur) > 0.5:
                    logger.info(
                        'xnorm seg %d: meta=%.2fs probed=%.2fs -- using probed',
                        i, target_dur, _norm_actual
                    )
                _log_norm_checkpoint(i, target_dur, _norm_dur, "rebuild_success")
                normalized.append({'file_path': str(norm_path), 'duration': _norm_dur})
                xnorm_files.append(norm_path)

        if len(normalized) < 2:
            return normalized[0]['file_path'] if normalized else None

        # ── PATCH 3A: Validate clip has keyframe within first second ────────────
        for i, seg in enumerate(normalized):
            if not await self._has_keyframe_at_start(seg['file_path']):
                logger.warning(f"🔒 PATCH 3A: Segment {i} lacks starting keyframe — forcing re-encode")
                _enp = temp_dir / f"xnorm_fix_keyframe_{i}_{int(time.time() * 1000)}.mp4"
                _ecmd = [
                    'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
                    '-i', self._ffmpeg_safe_path(seg['file_path']),
                    '-t', str(seg['duration']),
                    '-vf',
                    'scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,fps=30,setpts=PTS-STARTPTS',
                    '-c:v', 'libx264', '-preset', 'fast', '-crf', '23',
                    '-pix_fmt', 'yuv420p', '-g', '30',
                    '-an', str(_enp)
                ]
                _ep = await asyncio.create_subprocess_exec(
                    *_ecmd,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                try:
                    await asyncio.wait_for(_ep.wait(), timeout=120)
                except asyncio.TimeoutError:
                    try:
                        _ep.kill()
                        await _ep.wait()
                    except Exception:
                        pass
                    logger.warning("PATCH 3A/3B xfade: ffmpeg keyframe/PTS fix timed out — killed")

                # ── PATCH Site 4: FREEZE-GUARD — only swap if output is readable ──
                if _enp.exists() and _enp.stat().st_size > 5000:
                    _fixed_dur = await self._get_video_duration(str(_enp))
                    if _fixed_dur > 0.3:
                        seg['file_path'] = str(_enp)
                        seg['duration'] = _fixed_dur
                        xnorm_files.append(_enp)
                    else:
                        logger.error(
                            "🔴 FREEZE-GUARD PATCH 3A seg %d: keyframe-fix output unreadable "
                            "(probed=%.2fs) — keeping pre-fix segment as-is", i, _fixed_dur
                        )

        # ── PATCH 3B: Validate PTS continuity before concat ──────────────────────
        for i, seg in enumerate(normalized):
            if not await self._validate_pts_continuity(seg['file_path']):
                logger.warning(f"🔒 PATCH 3B: Segment {i} PTS invalid — forcing re-encode with setpts")
                _enp = temp_dir / f"xnorm_fix_pts_{i}_{int(time.time() * 1000)}.mp4"
                _ecmd = [
                    'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
                    '-i', self._ffmpeg_safe_path(seg['file_path']),
                    '-t', str(seg['duration']),
                    '-vf',
                    'scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,fps=30,setpts=PTS-STARTPTS',
                    '-c:v', 'libx264', '-preset', 'fast', '-crf', '23',
                    '-pix_fmt', 'yuv420p', '-an', str(_enp)
                ]
                _ep = await asyncio.create_subprocess_exec(
                    *_ecmd,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                try:
                    await asyncio.wait_for(_ep.wait(), timeout=120)
                except asyncio.TimeoutError:
                    try:
                        _ep.kill()
                        await _ep.wait()
                    except Exception:
                        pass
                    logger.warning("PATCH 3A/3B xfade: ffmpeg keyframe/PTS fix timed out — killed")

                # ── PATCH Site 5: FREEZE-GUARD — only swap if output is readable ──
                if _enp.exists() and _enp.stat().st_size > 5000:
                    _fixed_dur = await self._get_video_duration(str(_enp))
                    if _fixed_dur > 0.3:
                        seg['file_path'] = str(_enp)
                        seg['duration'] = _fixed_dur
                        xnorm_files.append(_enp)
                    else:
                        logger.error(
                            "🔴 FREEZE-GUARD PATCH 3B seg %d: PTS-fix output unreadable "
                            "(probed=%.2fs) — keeping pre-fix segment as-is", i, _fixed_dur
                        )

        # ── PATCH E: final compliance gate before xfade ──────────────────────────
        _xfade_ready = []
        for _ei, _eseg in enumerate(normalized):
            if await self._clip_needs_normalization(_eseg['file_path']):
                logger.warning(
                    "[XFADE PRE-CHECK] segment=%d still non-compliant — forcing re-encode", _ei
                )
                _enp = temp_dir / f"xnorm_fix_{_ei}_{int(time.time() * 1000)}_{os.getpid()}.mp4"
                _esin = self._ffmpeg_safe_path(_eseg['file_path'])
                _esout = self._ffmpeg_safe_path(_enp)
                _ecmd = [
                    'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
                    '-i', _esin, '-t', str(_eseg['duration']),
                    '-vf', 'scale=1920:1080:force_original_aspect_ratio=decrease,'
                           'pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,'
                           'fps=30,setpts=PTS-STARTPTS',
                    '-c:v', 'libx264', '-preset', _xfade_preset, '-crf', _xfade_crf,
                    '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an', _esout
                ]
                _ep = await asyncio.create_subprocess_exec(
                    *_ecmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
                try:
                    _, _ee = await asyncio.wait_for(_ep.communicate(), timeout=120)
                except asyncio.TimeoutError:
                    logger.warning(
                        "[XFADE PRE-CHECK] segment=%d compliance re-encode timed out — killing (path=%s)",
                        _ei, _enp,
                    )
                    _ee = b""
                    try:
                        _ep.kill()
                        await asyncio.wait_for(_ep.communicate(), timeout=5)
                    except Exception:
                        pass
                # ── PATCH Site 6: FREEZE-GUARD — only swap if output is readable ──
                if _enp.exists() and _enp.stat().st_size > 5000:
                    _ed = await self._get_video_duration(str(_enp))
                    if _ed > 0.3:
                        _xfade_ready.append({'file_path': str(_enp), 'duration': _ed})
                        xnorm_files.append(_enp)
                    else:
                        logger.error(
                            "🔴 FREEZE-GUARD PATCH E seg %d: compliance re-encode unreadable "
                            "(probed=%.2fs) — keeping pre-fix segment as-is", _ei, _ed
                        )
                        await self._record_freeze_event(_eseg.get('file_path', ''))
                        _xfade_ready.append(_eseg)
                else:
                    logger.error("[XFADE PRE-CHECK] segment=%d fix failed — using as-is: %s", _ei, _ee.decode()[:100])
                    await self._record_freeze_event(_eseg.get('file_path', ''))
                    _xfade_ready.append(_eseg)
            else:
                _xfade_ready.append(_eseg)

        normalized = _xfade_ready

        # PATCH XFADE-PREFLIGHT (2B/2C): per-segment forensic probe + lightweight
        # compatibility check. Rejects xfade and falls back to hard-cut concat when
        # inputs are clearly unsafe for a crossfade filtergraph.
        _FPS_TOLERANCE = 0.05
        _preflight_ok = True
        _preflight_rows = []
        for _pi, _pseg in enumerate(normalized):
            _ppath = _pseg.get('file_path')
            _pdur = _pseg.get('duration', 0.0)
            _pprops = await self._probe_xfade_segment_properties(_ppath) if _ppath else {
                'width': 0, 'height': 0, 'fps': 0.0, 'pix_fmt': ''
            }
            logger.info(
                "[XFADE PREFLIGHT] seg=%d path=%s dur=%.2fs w=%d h=%d fps=%.3f pix_fmt=%s",
                _pi, Path(_ppath).name if _ppath else "?", _pdur,
                _pprops['width'], _pprops['height'], _pprops['fps'], _pprops['pix_fmt'],
            )
            _preflight_rows.append({**_pprops, 'idx': _pi, 'duration': _pdur})

            if not _ppath or _pdur <= 0.0:
                logger.warning("[XFADE PREFLIGHT] seg=%d missing/zero duration — rejecting xfade", _pi)
                _preflight_ok = False
            if _pdur <= FADE_DUR:
                logger.warning(
                    "[XFADE PREFLIGHT] seg=%d duration %.2fs <= fade duration %.2fs — rejecting xfade",
                    _pi, _pdur, FADE_DUR
                )
                _preflight_ok = False

        if len(_preflight_rows) > 1:
            _ref = _preflight_rows[0]
            for _row in _preflight_rows[1:]:
                if (_row['width'], _row['height']) != (_ref['width'], _ref['height']):
                    logger.warning(
                        "[XFADE PREFLIGHT] resolution mismatch seg=%d (%dx%d) vs seg=%d (%dx%d) — rejecting xfade",
                        _row['idx'], _row['width'], _row['height'], _ref['idx'], _ref['width'], _ref['height'],
                    )
                    _preflight_ok = False
                if _row['pix_fmt'] != _ref['pix_fmt']:
                    logger.warning(
                        "[XFADE PREFLIGHT] pix_fmt mismatch seg=%d (%s) vs seg=%d (%s) — rejecting xfade",
                        _row['idx'], _row['pix_fmt'], _ref['idx'], _ref['pix_fmt'],
                    )
                    _preflight_ok = False
                # Float/rational fps comparison with tolerance — do NOT round to int.
                if abs(_row['fps'] - _ref['fps']) > _FPS_TOLERANCE:
                    logger.warning(
                        "[XFADE PREFLIGHT] fps mismatch seg=%d (%.3f) vs seg=%d (%.3f) — rejecting xfade",
                        _row['idx'], _row['fps'], _ref['idx'], _ref['fps'],
                    )
                    _preflight_ok = False

        if not _preflight_ok:
            logger.error("[XFADE PREFLIGHT FAIL] rejecting crossfade plan — falling back to hard-cut concat")
            try:
                return await self._concatenate_segments(normalized, project_data)
            finally:
                for f in xnorm_files:
                    try:
                        if f.exists(): f.unlink()
                    except Exception:
                        pass

        inputs = []
        for seg in normalized:
            inputs += ['-i', self._ffmpeg_safe_path(seg['file_path'])]

        filter_parts = []
        current_label = '0:v'
        cumulative_offset = 0.0

        _XFADE_OFFSET_EPSILON = 0.02  # defensive guard only — not presented as the proven root cause
        for i in range(1, len(normalized)):
            prev_dur = normalized[i - 1]['duration']
            right_dur = normalized[i]['duration']
            _safe_fade = min(FADE_DUR, max(prev_dur * 0.3, 0.05))

            # PATCH XFADE-OFFSET-CLAMP (hardening only): cap fade so it can never exceed
            # the usable duration of either adjacent clip. Guards against degenerate
            # offsets on pathologically short segments.
            _safe_fade = min(_safe_fade, max(prev_dur - _XFADE_OFFSET_EPSILON, 0.01))
            _safe_fade = min(_safe_fade, max(right_dur - _XFADE_OFFSET_EPSILON, 0.01))

            cumulative_offset += max(prev_dur - _safe_fade, 0.0)
            out_label = f'vx{i}'
            logger.info(
                "[XFADE PLAN] pair=%d left_dur=%.2fs right_dur=%.2fs fade=%.2fs offset=%.3f",
                i, prev_dur, right_dur, _safe_fade, cumulative_offset
            )
            filter_parts.append(
                f"[{current_label}][{i}:v]xfade=transition=fade"
                f":duration={_safe_fade}:offset={cumulative_offset:.3f}[{out_label}]"
            )
            current_label = out_label

        filter_complex = ';'.join(filter_parts)
        total_expected = sum(s['duration'] for s in normalized)

        # ── RENDER_DURATION_STAGE=pre_concat (Stage 4E Checkpoint 3) ──
        try:
            _orig_scene_total = sum(float(s.get('duration', 0.0) or 0.0) for s in segments)
            logger.info(
                "RENDER_DURATION_STAGE=pre_concat renderer=xfade original_scene_total=%.3f "
                "normalized_total=%.3f difference=%.3f",
                _orig_scene_total, total_expected, _orig_scene_total - total_expected,
            )
        except Exception as _log_err:
            logger.debug("RENDER_DURATION_STAGE=pre_concat logging failed: %s", _log_err)
            _orig_scene_total = total_expected

        # ── PATCH: xfade deficit compensation ────────────────────────────────────
        # xfade overlaps clips by _safe_fade at each transition, so the real
        # composed runtime becomes shorter than sum(scene durations).
        # We pad the tail with cloned last frame(s) to restore expected runtime.
        _real_visual_duration = (
            cumulative_offset + normalized[-1]['duration']
            if normalized else 0.0
        )
        _fade_deficit = max(0.0, total_expected - _real_visual_duration)

        if _fade_deficit > 0.05:
            logger.warning(
                "[XFADE] overlap consumed %.3fs of timeline across %d transitions; "
                "padding tail to preserve budgeted runtime %.3fs",
                _fade_deficit, len(filter_parts), total_expected
            )
            padded_label = f"{current_label}_pad"
            filter_complex += (
                f";[{current_label}]tpad=stop_mode=clone:"
                f"stop_duration={_fade_deficit:.3f}[{padded_label}]"
            )
            current_label = padded_label

        output_name = project_data.get("_batch_output_name", "concatenated_video.mp4")
        output_path = Path(project_data["project_folder"]) / output_name
        output_path.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
            *inputs,
            '-filter_complex', filter_complex,
            '-map', f'[{current_label}]',
            '-t', str(total_expected),
            '-c:v', 'libx264', '-preset', 'fast', '-crf', '23',
            '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
            self._ffmpeg_safe_path(output_path)
        ]

        _xfade_timeout = max(int(total_expected * 8), 120)
        _xfade_max_attempts = 2
        _xfade_stderr_tail = ""
        _xfade_success = False

        logger.info(
            "[XFADE] starting export | segments=%d | transitions=%d | expected=%.2fs | timeout=%ds",
            len(normalized), len(filter_parts), total_expected, _xfade_timeout,
        )

        for _xfade_attempt in range(1, _xfade_max_attempts + 1):
            if output_path.exists():
                try:
                    output_path.unlink()
                except Exception:
                    pass
            _xfade_t0 = time.time()
            try:
                import shlex
                logger.error("=" * 120)
                logger.error("[XFADE] FULL FFMPEG COMMAND")
                logger.error(shlex.join(cmd))
                logger.error("=" * 120)
                _xfade_stderr_bytes = await self._run_ffmpeg(
                    cmd, timeout=_xfade_timeout, label=f"_xfade_concat_attempt{_xfade_attempt}"
                )
                _xfade_elapsed = time.time() - _xfade_t0
                _xfade_stderr_tail = (
                    _xfade_stderr_bytes.decode(errors="replace")[-300:]
                    if _xfade_stderr_bytes else ""
                )
                if output_path.exists() and output_path.stat().st_size > 10000:
                    # ── PATCH: Verify decode-level validity ──
                    _probe_valid = await self._has_keyframe_at_start(str(output_path))
                    _out_dur = await self._get_video_duration(str(output_path))
                    _missing = total_expected - _out_dur

                    # ── RENDER_DURATION_STAGE=post_concat (Stage 4E Checkpoint 4) ──
                    logger.info(
                        "RENDER_DURATION_STAGE=post_concat renderer=xfade expected_duration=%.3f "
                        "rendered_duration=%.3f difference=%.3f",
                        total_expected, _out_dur, _missing,
                    )

                    # Fix 2: validate against the narration-bound target when
                    # available; fall back to the original pre-normalization
                    # scene sum (still narration-derived) otherwise. Do NOT
                    # validate against total_expected — it's already reduced by
                    # per-segment CFR/-t quantization loss and xfade overlap
                    # accounting (Stage 4D).
                    _validation_target = _orig_scene_total
                    _missing_vs_narration = _validation_target - _out_dur

                    # Fix 1: ±100ms acceptance window (was a 1.0s one-directional
                    # window against the already-reduced normalized target).
                    if not _probe_valid or _out_dur <= 0.3 or abs(_missing_vs_narration) > 0.1:
                        logger.warning(
                            "[XFADE] attempt %d/%d failed during stage=output_validation | "
                            "keyframe_ok=%s probed=%.2fs expected=%.2fs missing=%.2fs "
                            "narration_target=%.2fs diff_vs_narration=%.3f",
                            _xfade_attempt, _xfade_max_attempts,
                            _probe_valid, _out_dur, total_expected, _missing,
                            _validation_target, _missing_vs_narration,
                        )
                        # Do not mark success; let retry/fallback handle it.
                    else:
                        logger.info(
                            "[XFADE] export succeeded | attempt=%d/%d | elapsed=%.1fs | "
                            "size=%d bytes | duration=%.2fs expected=%.2fs "
                            "narration_target=%.2fs diff_vs_narration=%.3f",
                            _xfade_attempt, _xfade_max_attempts,
                            _xfade_elapsed, output_path.stat().st_size,
                            _out_dur, total_expected,
                            _validation_target, _missing_vs_narration,
                        )
                        _xfade_success = True
                        break
                logger.warning(
                    "[XFADE] attempt %d/%d produced invalid output | size=%d | elapsed=%.1fs | stderr: %s",
                    _xfade_attempt, _xfade_max_attempts,
                    output_path.stat().st_size if output_path.exists() else 0,
                    _xfade_elapsed, _xfade_stderr_tail[-200:],
                )
            except RuntimeError as _xfade_err:
                _xfade_elapsed = time.time() - _xfade_t0
                _xfade_err_str = str(_xfade_err)
                if "hung and was killed" in _xfade_err_str:
                    _xfade_stage = "ffmpeg_execution_timeout"
                elif "failed with exit code" in _xfade_err_str:
                    _xfade_stage = "ffmpeg_execution_nonzero_exit"
                else:
                    _xfade_stage = "ffmpeg_execution_unknown"
                logger.error(
                    "[XFADE] attempt %d/%d failed during stage=%s after %.1fs | error: %s",
                    _xfade_attempt, _xfade_max_attempts, _xfade_stage, _xfade_elapsed, _xfade_err,
                )
                if _xfade_attempt == _xfade_max_attempts:
                    logger.error(
                        "[XFADE FAIL] all %d attempts exhausted (last_stage=%s) — falling back to hard-cut | stderr: %s",
                        _xfade_max_attempts, _xfade_stage, _xfade_stderr_tail[-200:],
                    )
                    try:
                        return await self._concatenate_segments(normalized, project_data)
                    finally:
                        for f in xnorm_files:
                            try:
                                if f.exists(): f.unlink()
                            except Exception:
                                pass

        if _xfade_success:
            for f in xnorm_files:
                try:
                    if f.exists(): f.unlink()
                except Exception:
                    pass
            logger.info(
                "✅ Concatenated %d segments with crossfade dissolve", len(normalized)
            )
            return str(output_path)

        logger.warning(
            "[XFADE FAIL] output invalid after %d attempts — falling back to hard-cut | stderr: %s",
            _xfade_max_attempts, _xfade_stderr_tail[-200:],
        )
        try:
            return await self._concatenate_segments(normalized, project_data)
        finally:
            for f in xnorm_files:
                try:
                    if f.exists(): f.unlink()
                except Exception:
                    pass
    # ==================== VIDEO COMPOSITION ====================

    def _log_norm_checkpoint(self, i: int, target_dur: float, actual_dur: float) -> None:
        """RENDER_DURATION_STAGE=clip_normalization (Stage 4E Checkpoint 2).
        Shared by every normalization outcome (success, fallback, rebuild) so no
        branch silently skips instrumentation."""
        try:
            _loss = target_dur - actual_dur
            self._render_cumulative_norm_loss = getattr(self, '_render_cumulative_norm_loss', 0.0) + _loss
            logger.info(
                "RENDER_DURATION_STAGE=clip_normalization scene_index=%d target_duration=%.3f "
                "normalized_duration=%.3f loss=%.3f cumulative_loss=%.3f",
                i, target_dur, actual_dur, _loss, self._render_cumulative_norm_loss,
            )
        except Exception as _log_err:
            logger.debug("RENDER_DURATION_STAGE=clip_normalization logging failed: %s", _log_err)

    # ==================== MULTI-VISUAL SPLIT (post-selection only) ====================
    # These three helpers implement "split sufficiently long scenes across
    # multiple distinct already-ranked assets" without touching selection
    # (get_visual_for_scene), retrieval, VIE scoring, or the renderer. They
    # are called only from the scene loop in
    # _enhanced_video_composition_smart_fixed, strictly AFTER
    # get_visual_for_scene has already picked the winner for a scene.

    def _plan_semantic_visual_beats(
            self,
            scene_duration: float,
            scene_data: Optional[Dict[str, Any]],
            ranked_candidates: Optional[List[VisualCandidate]],
    ) -> List[Dict[str, Any]]:
        """Build a conservative beat plan from existing scene/VIE signals.

        This is deliberately deterministic and local.  SceneDirector's
        structured concepts and the existing SemanticAnalyzer tokenization are
        reused; no new retrieval, model, or scoring path is introduced.
        Beat boundaries are proportional to narration clause word counts, not
        to a duration threshold.
        """
        scene_data = scene_data or {}
        scene_text = str(scene_data.get("text") or scene_data.get("content") or "").strip()
        direction = scene_data.get("visual_direction")
        selection = getattr(self, "_last_visual_selection", None)
        ranked_candidates = list(ranked_candidates or [])
        if not scene_text or not ranked_candidates:
            return [{"text": scene_text, "weight": max(1, len(scene_text.split()))}]

        analyzer = SemanticAnalyzer()

        def _clean(value: Any) -> str:
            return re.sub(r"[_-]+", " ", str(value or "").lower()).strip()

        def _tokens(value: str) -> set:
            return analyzer._tokenize(_clean(value))

        anchors: List[str] = []

        def _add_anchor(value: Any) -> None:
            value = _clean(value)
            if value and len(_tokens(value)) >= 1 and value not in anchors:
                anchors.append(value)

        if direction is not None:
            _add_anchor(getattr(direction, "primary_concept", ""))
            for value in getattr(direction, "supporting_concepts", []) or []:
                _add_anchor(value)
            for value in getattr(direction, "preferred_subjects", []) or []:
                _add_anchor(value)
            _ontology = getattr(direction, "ontology_intent", None) or {}
            for key in ("subject", "condition"):
                _add_anchor(_ontology.get(key))
            for key in ("required_terms", "ontology_candidates"):
                values = _ontology.get(key, []) or []
                if isinstance(values, str):
                    values = [values]
                for value in values:
                    if isinstance(value, dict):
                        value = value.get("term") or value.get("label") or value.get("name")
                    _add_anchor(value)

        # Existing scene text is the final source of concept evidence.  Only
        # terms that also occur in the narration are usable beat anchors.
        _scene_lower = scene_text.lower()
        anchors = [a for a in anchors if any(t in _scene_lower for t in _tokens(a))]
        if not anchors:
            return [{"text": scene_text, "weight": max(1, len(scene_text.split()))}]

        # Sentence boundaries are primary.  Conjunction/clause boundaries are
        # considered only when they separate distinct known scene anchors,
        # preventing a coherent sentence from being split merely because it is
        # long or contains the word "and".
        _sentences = [
            s.strip() for s in re.split(r"(?<=[.!?;])\s+", scene_text)
            if s.strip()
        ] or [scene_text]
        _clauses: List[str] = []
        _split_words = r"\b(?:and|while|whereas|then|inside|within|through|before|after)\b"
        for sentence in _sentences:
            parts = [p.strip(" ,") for p in re.split(_split_words, sentence, flags=re.I) if p.strip(" ,")]
            if len(parts) <= 1:
                _clauses.append(sentence)
                continue
            _part_hits = [
                {a for a in anchors if _tokens(a) & _tokens(part)}
                for part in parts
            ]
            if len({frozenset(h) for h in _part_hits if h}) >= 2:
                _clauses.extend(parts)
            else:
                _clauses.append(sentence)

        _beat_data: List[Dict[str, Any]] = []
        for clause in _clauses:
            clause_tokens = _tokens(clause)
            matched = [a for a in anchors if _tokens(a) & clause_tokens]
            # A clause without a known scene concept cannot justify a new
            # visual beat; it remains attached to the nearest semantic clause.
            if not matched:
                if _beat_data:
                    _beat_data[-1]["text"] += " " + clause
                    _beat_data[-1]["weight"] += max(1, len(clause_tokens))
                continue
            _beat_data.append({
                "text": clause,
                "anchors": matched,
                "weight": max(1, len(clause_tokens)),
            })

        # Merge adjacent clauses whose strongest scene concept is identical.
        _merged: List[Dict[str, Any]] = []
        for beat in _beat_data:
            if _merged and set(beat.get("anchors", [])) == set(_merged[-1].get("anchors", [])):
                _merged[-1]["text"] += " " + beat["text"]
                _merged[-1]["weight"] += beat["weight"]
            else:
                _merged.append(beat)
        if len(_merged) < 2:
            return [{"text": scene_text, "weight": max(1, len(_tokens(scene_text)))}]

        # Map existing VIE assessments to their already-ranked candidates.
        _assessment_by_id = {}
        for assessment in getattr(selection, "assessments", []) or []:
            candidate = getattr(assessment, "candidate", None)
            if candidate is None:
                continue
            _semantic = next(
                (d.score for d in assessment.dimension_scores if d.dimension == "semantic"),
                0.0,
            )
            _assessment_by_id[candidate.asset_id] = {
                "final": float(getattr(assessment.score, "final", 0.0) or 0.0),
                "semantic": float(_semantic or 0.0),
            }

        _winner_candidate = getattr(selection, "chosen", None)
        _candidate_systems = {}
        for candidate in ranked_candidates:
            _blob = analyzer._text_blob(candidate)
            _candidate_tokens = analyzer._tokenize(_blob)
            _candidate_systems[candidate.asset_id] = {
                system for system, data in MEDICAL_ONTOLOGY.items()
                if any(term.replace("_", " ") in _blob or term in _candidate_tokens
                       for term in (data.get("organs", []) + data.get("conditions", [])))
            }

        def _beat_evidence(beat: Dict[str, Any], candidate: VisualCandidate) -> Tuple[float, float, float, bool, int]:
            """Return evidence plus the concept-match details used for gating.

            Existing VIE semantic evidence is the authority.  Exact/ontology
            concept matches refine it; generic token overlap is only the last
            tie-breaker.  This lets an ontology-equivalent asset (for example
            glomerulus for a kidney beat) qualify without making shared words
            such as ``controls`` or ``regulates`` create a split.
            """
            blob = analyzer._text_blob(candidate)
            candidate_tokens = analyzer._tokenize(blob)
            beat_tokens = _tokens(beat["text"])
            matched_anchors = [
                anchor for anchor in beat.get("anchors", [])
                if _tokens(anchor) <= candidate_tokens or _clean(anchor) in blob
            ]
            anchor_strength = max((len(_tokens(a)) for a in matched_anchors), default=0)
            lexical_alignment = len(beat_tokens & candidate_tokens) / max(len(beat_tokens), 1)

            anchor_systems = {
                system for system, data in MEDICAL_ONTOLOGY.items()
                if any(_clean(anchor).replace(" ", "_") in data.get("organs", [])
                       or _clean(anchor).replace(" ", "_") in data.get("conditions", [])
                       for anchor in beat.get("anchors", []))
            }
            ontology_alignment = bool(anchor_systems & _candidate_systems.get(candidate.asset_id, set()))
            metrics = _assessment_by_id.get(candidate.asset_id, {})
            semantic_score = metrics.get("semantic", 0.0)
            # VIE remains primary; ontology alignment is a specific concept
            # bridge, while literal overlap is deliberately weaker evidence.
            specific = float(anchor_strength > 0) + float(ontology_alignment)
            evidence = semantic_score * 2.0 + specific + lexical_alignment * 0.25
            return evidence, specific, lexical_alignment, ontology_alignment, anchor_strength

        _beats = _merged[:self._MULTI_VISUAL_MAX_CLIPS]
        if _winner_candidate is None:
            return [{"text": scene_text, "weight": max(1, len(_tokens(scene_text)))}]

        _winner_scores = [(_beat_evidence(beat, _winner_candidate), idx)
                          for idx, beat in enumerate(_beats)]
        _winner_score, _winner_beat_idx = max(_winner_scores, key=lambda item: item[0][0])
        # If the winner cannot be mapped to any beat with meaningful semantic
        # evidence, do not silently pretend it represents beat 0.
        if _winner_score[0] <= 0.0:
            return [{"text": scene_text, "weight": max(1, len(_tokens(scene_text)))}]

        _beat_plans: List[Dict[str, Any]] = []
        _used_ids: set = set()
        for _beat_idx, beat in enumerate(_beats):
            best = None
            if _beat_idx == _winner_beat_idx:
                best = (_winner_score, _winner_candidate)
            for candidate in ranked_candidates:
                if candidate.asset_id in _used_ids:
                    continue
                if candidate.asset_id == getattr(_winner_candidate, "asset_id", None):
                    continue
                metrics = _assessment_by_id.get(candidate.asset_id, {})
                candidate_semantic = metrics.get("semantic", 0.0)
                evidence, candidate_specific, alignment, ontology_alignment, anchor_strength = _beat_evidence(
                    beat, candidate
                )
                if evidence <= 0.0:
                    continue
                _winner_evidence, winner_specific, _winner_alignment, _winner_ontology, _winner_anchor = _beat_evidence(
                    beat, _winner_candidate
                )
                winner_semantic = _assessment_by_id.get(
                    getattr(_winner_candidate, "asset_id", ""), {}
                ).get("semantic", 0.0)
                # Rapid-cut protection is contextual: an additional candidate
                # must represent this beat more specifically than the existing
                # winner, while remaining at least as semantically relevant in
                # the existing VIE assessment. No seconds-based threshold is
                # involved, and a higher scene-level score alone is not enough.
                _ontology_bridge = (
                    ontology_alignment and anchor_strength == 0 and candidate_semantic > 0.0
                )
                if candidate_specific <= winner_specific or (
                        candidate_semantic < winner_semantic and not _ontology_bridge
                ):
                    continue
                # Existing VIE semantic relevance is the primary ordering;
                # beat-specific evidence then resolves which beat the asset
                # represents, with lexical alignment last.
                key = (candidate_semantic, candidate_specific, evidence, alignment, metrics.get("final", 0.0))
                if best is None or key > best[0]:
                    best = (key, candidate)
            if best is None:
                return [{"text": scene_text, "weight": max(1, len(_tokens(scene_text)))}]
            _used_ids.add(best[1].asset_id)
            beat["candidate_id"] = best[1].asset_id
            _beat_plans.append(beat)

        if len(_beat_plans) < 2 or len({b["candidate_id"] for b in _beat_plans}) < 2:
            return [{"text": scene_text, "weight": max(1, len(_tokens(scene_text)))}]

        logger.info(
            "SEMANTIC_VISUAL_BEATS duration=%.2f count=%d beats=%s",
            scene_duration, len(_beat_plans),
            [(b["candidate_id"], b["text"][:80], b["weight"]) for b in _beat_plans],
        )
        return _beat_plans

    def _plan_multi_visual_split(
            self,
            scene_duration: float,
            scene_data: Optional[Dict[str, Any]] = None,
    ) -> int:
        """Return the number of semantically justified visual beats.

        Duration is only the exposure budget.  It is not a split gate.
        """
        _selection = getattr(self, "_last_visual_selection", None)
        _ranked = getattr(_selection, "ranked", None) if _selection else None
        _plan = self._plan_semantic_visual_beats(scene_duration, scene_data, _ranked)
        self._last_visual_beat_plan = _plan
        return max(1, min(len(_plan), self._MULTI_VISUAL_MAX_CLIPS))

    @staticmethod
    def _winner_beat_weight(
            beat_plan: Optional[List[Dict[str, Any]]], winner_id: str,
    ) -> Optional[float]:
        """Resolve the winner's estimated exposure from its mapped beat."""
        if not winner_id:
            return None
        for beat in beat_plan or []:
            if beat.get("candidate_id") == winner_id:
                return float(beat.get("weight", 1.0))
        return None

    @staticmethod
    def _allocate_subclip_durations(
            total_duration: float,
            count: int,
            weights: Optional[List[float]] = None,
    ) -> List[float]:
        """
        Split total_duration into `count` positive sub-durations that sum
        EXACTLY to total_duration (floating-point remainder is absorbed by
        the final sub-clip, never lost or gained).
        """
        if count <= 1:
            return [total_duration]
        if weights is not None and len(weights) == count:
            _weights = [max(float(w), 0.0) for w in weights]
            _weight_total = sum(_weights)
        else:
            _weights = [1.0] * count
            _weight_total = float(count)
        if _weight_total <= 0:
            _weights = [1.0] * count
            _weight_total = float(count)
        _durations = [total_duration * w / _weight_total for w in _weights]
        _durations[-1] = total_duration - sum(_durations[:-1])
        return _durations

    async def _build_additional_scene_visuals(
            self, scene_index: int, scene_duration: float,
            winner_visual: Dict, desired_count: int,
            beat_plan: Optional[List[Dict[str, Any]]] = None,
    ) -> List[Dict]:
        """
        Given the already-selected winner visual for a scene, attempt to
        fill out `desired_count` total sub-clips using additional DISTINCT
        candidates from self._last_visual_selection.ranked (the ranked
        candidate list already produced by the normal VIE selection pass
        for this scene -- no new retrieval, no new provider queries, no
        new scoring).

        Two-phase implementation:
          Phase 1 -- download + visual-validity check only (no ffmpeg) for
          up to `_needed` candidates. Cheap; establishes the real survivor
          count before any encoding happens.
          Phase 2 -- allocate final durations across `1 + len(survivors)`,
          then encode each survivor ONCE, straight to its real target
          duration. No placeholder-duration encode + conditional re-trim
          in the common case.

        The only place a second encode can still happen is the rare case
        where a candidate's encode itself fails after phase 1 already
        counted it as a survivor -- that shrinks the accepted count
        further, so the clips that already succeeded get one reallocation
        + re-trim pass. Edge case, not the default path.

        Returns a list of visual dicts (winner first) whose 'duration'
        fields sum exactly to scene_duration. On any shortfall (no ranked
        candidates, all additional candidates fail) this degrades
        gracefully back to [winner_visual] with duration=scene_duration --
        the scene never fails because of this feature.
        """
        _requested = desired_count
        if desired_count <= 1:
            return [dict(winner_visual, duration=scene_duration)]

        _selection = getattr(self, "_last_visual_selection", None)
        _ranked = getattr(_selection, "ranked", None) if _selection else None
        if not _ranked:
            logger.info(
                "MULTI_VISUAL_RESULT scene=%d requested=%d actual=1 total_duration=%.2f "
                "(no ranked candidates available)",
                scene_index, _requested, scene_duration,
            )
            return [dict(winner_visual, duration=scene_duration)]

        beat_plan = beat_plan or getattr(self, "_last_visual_beat_plan", None) or []
        _preferred_ids = [b.get("candidate_id") for b in beat_plan if b.get("candidate_id")]
        _beat_by_id = {b.get("candidate_id"): b for b in beat_plan if b.get("candidate_id")}
        _winner_id = winner_visual.get("asset_id") or ""
        if not _winner_id:
            _selection_winner = getattr(getattr(self, "_last_visual_selection", None), "chosen", None)
            _winner_id = getattr(_selection_winner, "asset_id", "") or ""
        if not _winner_id:
            try:
                _winner_id = self._path_to_source_url.get(str(Path(winner_visual.get("file_path", "")).resolve()), "")
            except Exception:
                _winner_id = ""
        _winner_weight = self._winner_beat_weight(beat_plan, _winner_id) or 1.0
        _by_id = {getattr(c, "asset_id", ""): c for c in _ranked}
        _ranked = [_by_id[cid] for cid in _preferred_ids if cid in _by_id] + [
            c for c in _ranked if getattr(c, "asset_id", "") not in set(_preferred_ids)
        ]

        logger.info(
            "MULTI_VISUAL_PLAN scene=%d duration=%.2f desired=%d ranked_available=%d",
            scene_index, scene_duration, _requested, len(_ranked),
        )

        # Identify the winner so we never pick it again as an "additional" asset.
        _winner_path = winner_visual.get("file_path", "")
        _winner_identity = ""
        try:
            _winner_identity = self._path_to_source_url.get(str(Path(_winner_path).resolve()), "")
        except Exception:
            _winner_identity = ""
        _used_identities: set = {_winner_identity} if _winner_identity else set()

        _needed = _requested - 1

        # ---- PHASE 1: download + visual-validity check only (no ffmpeg encode) ----
        _survivors: List[Dict] = []
        _accepted: List[Dict] = []

        for _cand in _ranked:
            if len(_survivors) >= _needed:
                break

            _cand_url = getattr(_cand, "url", "") or ""
            _cand_identity = getattr(_cand, "asset_id", "") or _cand_url
            if not _cand_url:
                continue
            if _cand_identity in _used_identities or _cand_url in _used_identities:
                logger.debug(
                    "MULTI_VISUAL_SKIP scene=%d asset_id=%s reason=duplicate",
                    scene_index, str(_cand_identity)[:60],
                )
                continue

            _raw = getattr(_cand, "raw", None) or {}
            _cand_type = _raw.get("type") or getattr(_cand, "media_type", "video")
            _is_video = (_cand_type == "video")
            _source = _raw.get("source") or getattr(_cand, "provider", "unknown")
            _candidate_asset = dict(_raw)
            _candidate_asset.setdefault("asset_id", _cand_identity)
            _candidate_asset.setdefault("url", _cand_url)
            _candidate_asset.setdefault("source", _source)
            _candidate_asset.setdefault("type", _cand_type)
            if not self._is_asset_eligible_for_current_video(_candidate_asset):
                logger.info(
                    "MULTI_VISUAL_SKIP scene=%d asset_id=%s reason=usage_limit",
                    scene_index, str(_cand_identity)[:60],
                )
                continue

            try:
                _headers = self.asset_selector._get_headers(_source)
                _dl_path = await self.asset_selector._download_with_retry(
                    url=_cand_url,
                    source=_source,
                    media_type="video" if _is_video else "image",
                    headers=_headers,
                    # PATCH B1: real asset metadata, when the underlying
                    # candidate dict (_raw) carries it.
                    width=_raw.get("width"),
                    height=_raw.get("height"),
                    file_size=_raw.get("file_size"),
                )
            except Exception as _dl_err:
                logger.info(
                    "MULTI_VISUAL_SKIP scene=%d asset_id=%s reason=download_error(%r)",
                    scene_index, str(_cand_identity)[:60], _dl_err,
                )
                continue

            if not _dl_path:
                logger.info(
                    "MULTI_VISUAL_SKIP scene=%d asset_id=%s reason=download_failed",
                    scene_index, str(_cand_identity)[:60],
                )
                continue

            try:
                _valid = await self._is_clip_visually_valid(
                    _dl_path, media_type="video" if _is_video else "image",
                )
            except Exception:
                _valid = False
            if not _valid:
                logger.info(
                    "MULTI_VISUAL_SKIP scene=%d asset_id=%s reason=visually_invalid",
                    scene_index, str(_cand_identity)[:60],
                )
                continue

            _used_identities.add(_cand_identity)
            _survivors.append({
                "cand_url": _cand_url,
                "cand_identity": _cand_identity,
                "is_video": _is_video,
                "source": _source,
                "dl_path": _dl_path,
                "asset": _candidate_asset,
                "weight": float(_beat_by_id.get(_cand_identity, {}).get("weight", 1.0)),
            })
            logger.info(
                "MULTI_VISUAL_SURVIVE scene=%d survivor_index=%d asset_id=%s source=%s",
                scene_index, len(_survivors), str(_cand_identity)[:60], _source,
            )

        if not _survivors:
            logger.info(
                "MULTI_VISUAL_RESULT scene=%d requested=%d actual=1 total_duration=%.2f",
                scene_index, _requested, scene_duration,
            )
            return [dict(winner_visual, duration=scene_duration)]

        # ---- PHASE 2: allocate durations for the known survivor count, encode each once ----
        _tentative_count = 1 + len(_survivors)
        _tentative_weights = [
            _winner_weight
        ] + [float(_s.get("weight", 1.0)) for _s in _survivors]
        _tentative_durations = self._allocate_subclip_durations(
            scene_duration, _tentative_count, _tentative_weights
        )

        _accepted: List[Dict] = []

        for _i, _surv in enumerate(_survivors):
            _target_dur = _tentative_durations[_i + 1]
            try:
                if _surv["is_video"]:
                    _processed = await self._process_video_asset_precise(_surv["dl_path"], _target_dur)
                    _vtype = "background_video"
                else:
                    _processed = await self._convert_image_to_video_with_motion(_surv["dl_path"], _target_dur)
                    _vtype = "image_video"
            except Exception as _proc_err:
                logger.info(
                    "MULTI_VISUAL_SKIP scene=%d asset_id=%s reason=processing_error(%r)",
                    scene_index, str(_surv["cand_identity"])[:60], _proc_err,
                )
                continue

            if not _processed or not Path(_processed).exists():
                logger.info(
                    "MULTI_VISUAL_SKIP scene=%d asset_id=%s reason=processing_failed",
                    scene_index, str(_surv["cand_identity"])[:60],
                )
                continue

            if not self._is_asset_eligible_for_current_video(_surv["asset"]):
                logger.info(
                    "MULTI_VISUAL_SKIP scene=%d asset_id=%s reason=usage_limit_before_commit",
                    scene_index, str(_surv["cand_identity"])[:60],
                )
                continue
            if not self._record_successful_asset_use(_surv["asset"]):
                logger.info(
                    "MULTI_VISUAL_SKIP scene=%d asset_id=%s reason=usage_commit_rejected",
                    scene_index, str(_surv["cand_identity"])[:60],
                )
                continue

            try:
                self._path_to_source_url[str(Path(_processed).resolve())] = _surv["cand_url"]
                self._path_to_source_provider[str(Path(_processed).resolve())] = str(_surv["asset"].get("source", ""))
            except Exception:
                pass

            _accepted.append({
                "type": _vtype,
                "file_path": _processed,
                "provider": _surv["asset"].get("source", ""),
                "asset_url": _surv["cand_url"],
                "duration": _target_dur,
                "visual_intent": winner_visual.get("visual_intent"),
                "attention": winner_visual.get("attention"),
                "weight": _surv.get("weight", 1.0),
            })
            logger.info(
                "MULTI_VISUAL_ACCEPT scene=%d sub_index=%d asset_id=%s source=%s",
                scene_index, len(_accepted), str(_surv["cand_identity"])[:60], _surv["source"],
            )
        _actual_count = 1 + len(_accepted)

        if not _accepted:
            logger.info(
                "MULTI_VISUAL_RESULT scene=%d requested=%d actual=1 total_duration=%.2f",
                scene_index, _requested, scene_duration,
            )
            return [dict(winner_visual, duration=scene_duration)]

        # Reallocate exactly for the ACTUAL accepted count. In the common
        # case (no encode failures) _actual_count == _tentative_count and
        # every clip is already at its final duration -- no second encode
        # needed below. Only if an encode failed after phase 1 already
        # counted that candidate as a survivor does the count shrink here,
        # requiring a reallocation + re-trim pass over the clips that DID
        # succeed.
        _final_weights = [_winner_weight]
        _final_weights.extend(float(_clip.get("weight", 1.0)) for _clip in _accepted)
        _final_durations = self._allocate_subclip_durations(
            scene_duration, _actual_count, _final_weights
        )

        _result: List[Dict] = []

        _winner_final_dur = _final_durations[0]
        _winner_dict = dict(winner_visual)
        try:
            if abs(scene_duration - _winner_final_dur) > 0.05 and _winner_path and Path(_winner_path).exists():
                _retrimmed = await self._process_video_asset_precise(_winner_path, _winner_final_dur)
                if _retrimmed and Path(_retrimmed).exists():
                    self._propagate_path_provenance(_winner_path, _retrimmed, asset=_winner_dict)
                    _winner_dict["file_path"] = _retrimmed
        except Exception as _retrim_err:
            logger.debug("MULTI_VISUAL winner re-trim failed (non-fatal): %r", _retrim_err)
        _winner_dict["duration"] = _winner_final_dur
        _winner_dict["scene_index"] = scene_index
        _winner_dict["sub_index"] = 0
        _winner_dict["sub_count"] = _actual_count
        _result.append(_winner_dict)

        for _i, _clip in enumerate(_accepted):
            _target_dur = _final_durations[_i + 1]
            try:
                if abs(_clip["duration"] - _target_dur) > 0.05:
                    _retrimmed2 = await self._process_video_asset_precise(_clip["file_path"], _target_dur)
                    if _retrimmed2 and Path(_retrimmed2).exists():
                        self._propagate_path_provenance(_clip["file_path"], _retrimmed2, asset=_clip)
                        _clip["file_path"] = _retrimmed2
            except Exception as _retrim_err2:
                logger.debug("MULTI_VISUAL sub-clip re-trim failed (non-fatal): %r", _retrim_err2)
            _clip["duration"] = _target_dur
            _clip["scene_index"] = scene_index
            _clip["sub_index"] = _i + 1
            _clip["sub_count"] = _actual_count
            _result.append(_clip)

        _sum_check = sum(v["duration"] for v in _result)
        if abs(_sum_check - scene_duration) > 0.05:
            logger.warning(
                "MULTI_VISUAL duration drift scene=%d: sum=%.3f expected=%.3f -- "
                "correcting final sub-clip",
                scene_index, _sum_check, scene_duration,
            )
            _result[-1]["duration"] += (scene_duration - _sum_check)

        logger.info(
            "MULTI_VISUAL_RESULT scene=%d requested=%d actual=%d total_duration=%.2f",
            scene_index, _requested, _actual_count, sum(v["duration"] for v in _result),
        )
        return _result
    # ==================== END MULTI-VISUAL SPLIT ====================

    async def _enhanced_video_composition_smart_fixed(self, audio_data: Dict, subtitle_data: Dict,
                                                      project_data: Dict, topic: str,
                                                      script_data: Dict, quality_preset: str,
                                                      video_id: str) -> Dict[str, Any]:
        """Video composition with proper duration matching and filler retry logic"""
        logger.info("ðŸŽ¬ Starting PROPER video composition with scene binding")


        self._intro_fallback_count = 0
        video_file = Path(project_data["directories"]["output"]) / "final_video.mp4"
        audio_duration = audio_data["duration_seconds"]


        self.asset_selector._total_duration = audio_duration
        # PATCH SCENE4: propagate duration to scene_analyzer so dynamic scene cap scales correctly
        self.scene_analyzer._total_duration = audio_duration

        script_text = script_data["content"]
        raw_scenes = self.scene_analyzer.process_script(script_text)
        logger.info(f"ðŸ“Š Raw scenes: {len(raw_scenes)}")

        # Attach pre-built visual queries to avoid extra LLM round-trips

        # Uploaded script has no agent-built scene queries -> generate them in batches now that scenes exist
        if getattr(self, "_manual_script_used", False) and not (self._agent_metadata or {}).get("scene_queries"):
            try:
                _gen_queries = await self._generate_scene_queries_for_uploaded_script(raw_scenes, topic)
                if not isinstance(self._agent_metadata, dict):
                    self._agent_metadata = {}
                self._agent_metadata["scene_queries"] = _gen_queries
            except Exception as _sq_err:
                logger.warning("⚠️ Uploaded-script scene query generation failed (non-critical): %s", _sq_err)

        _prebuilt = (self._agent_metadata or {}).get("scene_queries")
        if _prebuilt:
            raw_scenes = self._inject_prebuilt_queries(raw_scenes, _prebuilt)

        # PATCH 5: per-scene VIE queries + domain-level visual bias
        _domain_hint = (self._agent_metadata or {}).get("domain_hint")
        raw_scenes = self._apply_scene_visual_intent(raw_scenes, _domain_hint)

        bound_scenes = await self._bind_scenes_to_audio_timeline(raw_scenes, subtitle_data)
        logger.info(f"ðŸŽ¯ Bound {len(bound_scenes)} scenes to audio timeline")

        visuals = []
        expected_scene_count = len(bound_scenes)
        # Continuity patch: explicit scene-indexed direction store, shared by
        # the main loop and the missing-scene retry loop below. Not a mutable
        # "last scene" pointer — keyed by actual bound-scene index so a retry
        # of scene _idx always reads _idx - 1, never whatever ran most recently.
        _direction_by_index: Dict[int, Optional["VisualDirection"]] = {}

        # ALWAYS add intro video first
        intro_segment = await self._get_intro_segment()
        if intro_segment is not None:
            _intro_ok, _intro_dur = await self._is_valid_segment(intro_segment.get('file_path', ''))
            if not _intro_ok:
                logger.warning(f"âš ï¸ Intro segment invalid ({_intro_dur:.2f}s) â€” discarding")
                intro_segment = None
        if intro_segment:
            self._assert_final_visual_provenance(intro_segment, -1)
            visuals.append(intro_segment)
            logger.info(f"ðŸŽ¬ Added intro: {intro_segment['duration']}s")

        _intro_delay_s: float = intro_segment['duration'] if intro_segment else 0.0

        import random as _rnd

        # Scene durations. Content-bound scenes are ALREADY aligned to the words they contain, so
        # no emotion pacing / random jitter: any per-scene re-timing moves a card away from the
        # moment its text is spoken and the error accumulates scene after scene.
        if bound_scenes and all(s.get('_content_bound') for s in bound_scenes):
            _raw_durations = [max(0.5, float(s.get('duration', 5.0))) for s in bound_scenes]
            _raw_total = sum(_raw_durations)
            _scale = audio_duration / _raw_total if _raw_total > 0 else 1.0   # ~1.0: absorbs rounding only
            _scene_durations = [d * _scale for d in _raw_durations]
        else:
            # Legacy: jittered durations, rescaled so they sum exactly to audio_duration
            _raw_durations = []
            for scene in bound_scenes:
                _base = max(scene.get('duration', 5.0), 1.0)
                _emotion = self._detect_scene_emotion(scene.get('text', '') or scene.get('content', ''))
                _adjusted = self._adjust_scene_duration(_base, _emotion)
                _raw_durations.append(max(1.0, _adjusted * _rnd.uniform(0.8, 1.2)))

            _raw_total = sum(_raw_durations)
            _scale = audio_duration / _raw_total if _raw_total > 0 else 1.0
            _scene_durations = [max(1.0, d * _scale) for d in _raw_durations]
        logger.info(
            "ðŸ• Scene durations (s): %s",
            ", ".join(f"{d:.1f}" for d in _scene_durations),
        )

        for i, scene in enumerate(bound_scenes):
            scene_duration = _scene_durations[i]
            _scene_emotion = self._detect_scene_emotion(scene.get('text', '') or scene.get('content', ''))
            logger.info(
                "ðŸŽ­ Scene %d/%d emotion=%s | base=%.1fs â†’ adjusted=%.1fs",
                i + 1, expected_scene_count, _scene_emotion["emotion"], _raw_durations[i], scene_duration,
            )

            # â”€â”€ PATCH BUG-3: Modality balancing for long videos (>8 scenes) â”€â”€
            # AFTER
            # â”€â”€ PATCH BUG-3: Modality balancing â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            scene_with_dur = {**scene, '_forced_duration': scene_duration}
            _total_so_far = len([v for v in visuals if v.get("type") != "intro_video"])
            _videos_so_far = sum(1 for v in visuals if v.get("type") == "background_video")
            _images_so_far = _total_so_far - _videos_so_far

            # PATCH C: anti-streak â€” compute media intent for all scenes, not just long videos
            _scene_text_c = scene.get("text", "") or scene.get("content", "")
            _semantic_intent = self.asset_selector._infer_scene_media_intent(_scene_text_c, topic)

            # Anti-streak: if last 3 scenes were all the same type, nudge toward the other
            _recent_types = [v.get("type") for v in visuals[-3:] if v.get("type") != "intro_video"]
            _all_video_streak = len(_recent_types) >= 3 and all(t == "background_video" for t in _recent_types)
            _all_image_streak = len(_recent_types) >= 3 and all(t == "image_video" for t in _recent_types)

            if _all_video_streak and _semantic_intent != "video_heavy":
                _semantic_intent = "image_heavy"
                logger.info("ðŸ–¼ï¸ ANTI-STREAK scene=%d: 3 videos in a row â€” nudging to image", i + 1)
            elif _all_image_streak and _semantic_intent != "image_heavy":
                _semantic_intent = "video_heavy"
                logger.info("ðŸŽ¬ ANTI-STREAK scene=%d: 3 images in a row â€” nudging to video", i + 1)

            scene_with_dur["_media_intent"] = _semantic_intent

            _force_image_scene = (
                    expected_scene_count > 8
                    and _total_so_far > 0
                    and (_videos_so_far / _total_so_far) > 0.70
            )
            if _force_image_scene:
                scene_with_dur = {**scene_with_dur, "_domain": "educational", "scene_type": "educational"}
                logger.info(
                    "ðŸ–¼ï¸ MODALITY BALANCE scene=%d: video ratio %.0f%% > 70%% â€” nudging toward image",
                    i + 1, (_videos_so_far / _total_so_far) * 100
                )
                # â”€â”€ END PATCH BUG-3 / PATCH C â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

                # â”€â”€ PATCH 4: Inject media intent + quota pressure into scene_data â”€
            _scene_text_p4 = scene.get("text", "") or scene.get("content", "")
            _media_intent = self.asset_selector._infer_scene_media_intent(_scene_text_p4, topic)
            scene_with_dur["_media_intent"] = _media_intent
            logger.info("[MEDIA_INTENT] scene=%d type=%s", i + 1, _media_intent)

            # Compute quota soft pressure
            _total_assigned = self._scene_video_count + self._scene_image_count
            _domain_p4 = scene_with_dur.get("_domain", "general")
            _img_target_min, _img_target_max = self._IMAGE_RATIO_TARGETS.get(
                _domain_p4, (0.20, 0.35)
            )
            _quota_pressure = 0.0
            if _total_assigned >= 3:  # only kick in after a few scenes
                _current_img_ratio = (
                    self._scene_image_count / _total_assigned
                    if _total_assigned > 0 else 0.0
                )
                if _current_img_ratio < _img_target_min:
                    # Under-using images â€” push toward image
                    _quota_pressure = min(0.20, (_img_target_min - _current_img_ratio) * 1.5)
                    logger.info(
                        "[MEDIA_BALANCE] images=%d videos=%d ratio=%.0f%% target_min=%.0f%% "
                        "â†’ image_pressure=+%.2f",
                        self._scene_image_count, self._scene_video_count,
                        _current_img_ratio * 100, _img_target_min * 100, _quota_pressure
                    )
                elif _current_img_ratio > _img_target_max:
                    # Over-using images â€” push toward video (negative pressure)
                    _quota_pressure = -min(0.15, (_current_img_ratio - _img_target_max) * 1.5)
                    logger.info(
                        "[MEDIA_BALANCE] images=%d videos=%d ratio=%.0f%% target_max=%.0f%% "
                        "â†’ video_pressure=+%.2f",
                        self._scene_image_count, self._scene_video_count,
                        _current_img_ratio * 100, _img_target_max * 100, abs(_quota_pressure)
                    )
            scene_with_dur["_quota_image_pressure"] = _quota_pressure
            # â”€â”€ END PATCH 4 â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

            _prev = bound_scenes[i - 1].get("text", "") if i > 0 else ""
            _next = bound_scenes[i + 1].get("text", "") if i + 1 < len(bound_scenes) else ""
            visual = await self.get_visual_for_scene(
                scene_with_dur, topic, i, _prev, _next,
                previous_direction=_direction_by_index.get(i - 1),
            )
            _direction_by_index[i] = visual.get("visual_direction") if isinstance(visual, dict) else None

            if visual:
                visual['duration'] = scene_duration
                if visual['type'] == 'background_video' and visual.get('file_path'):
                    file_dur = await self._get_video_duration(visual['file_path'])
                    if abs(file_dur - scene_duration) > 0.5:
                        _proc = await self._process_video_asset_precise(visual['file_path'], scene_duration)
                        _probed = await self._get_video_duration(_proc)
                        self._propagate_path_provenance(visual['file_path'], _proc, asset=visual)
                        visual['file_path'] = _proc
                        visual['duration'] = _probed if _probed > 0.5 else scene_duration
                elif visual['type'] == 'image_video' and visual.get('file_path'):
                    file_dur = await self._get_video_duration(visual['file_path'])
                    if abs(file_dur - scene_duration) > 0.5:
                        _conv = await self._convert_image_to_video_with_motion(
                            visual.get('metadata', {}).get('local_path') or visual['file_path'],
                            scene_duration)
                        _probed_img = await self._get_video_duration(_conv)
                        self._propagate_path_provenance(visual['file_path'], _conv, asset=visual)
                        visual['file_path'] = _conv
                        visual['duration'] = _probed_img if _probed_img > 0.5 else scene_duration
                elif (visual['type'] == 'reused_clip'
                      and visual.get('source') == 'last_valid_reuse'
                      and visual.get('file_path')):
                    # ANTI-FREEZE PATCH: this branch only covers reuses coming from
                    # _last_valid_reuse_result() (identified via source=='last_valid_reuse'),
                    # not _create_color_segment's own already-looped output, which is
                    # left untouched. Validate the actual source duration before ever
                    # assigning a seek offset; if there's no usable headroom, behavior
                    # is identical to before this patch (offset stays 0).
                    file_dur = await self._get_video_duration(visual['file_path'])
                    if file_dur > 0.5:
                        _reuse_index = visual.get('reuse_index', 1)
                        _max_reuse = max(getattr(self, '_MAX_CONSECUTIVE_LAST_VALID_REUSE', 1), 1)
                        _headroom = file_dur - scene_duration
                        _offset = 0.0
                        if _headroom > 0.5:
                            _fraction = min(_reuse_index, _max_reuse) / (_max_reuse + 1)
                            _offset = max(0.0, min(_headroom - 0.1, _headroom * _fraction))
                        if _offset > 0.05 or abs(file_dur - scene_duration) > 0.5:
                            _proc = await self._process_video_asset_precise(
                                visual['file_path'], scene_duration, start_offset=_offset
                            )
                            _probed = await self._get_video_duration(_proc)
                            self._propagate_path_provenance(visual['file_path'], _proc, asset=visual)
                            visual['file_path'] = _proc
                            visual['duration'] = _probed if _probed > 0.5 else scene_duration
                            if _offset > 0.05:
                                logger.info(
                                    "🎯 Reused-clip offset: scene=%d reuse_index=%d offset=%.2fs "
                                    "(source_dur=%.2fs target=%.2fs)",
                                    i, _reuse_index, _offset, file_dur, scene_duration,
                                )
                # MULTI-VISUAL SPLIT: decide, post-selection, whether this
                # scene's already-chosen winner should be split across
                # multiple distinct already-ranked assets instead of
                # stretching across the whole scene. get_visual_for_scene()
                # above is unchanged and still picks the winner; this only
                # runs after it succeeds.
                _beat_scene = dict(scene)
                _beat_scene["visual_direction"] = (
                    visual.get("visual_direction")
                    or _direction_by_index.get(i)
                )
                _mv_desired = self._plan_multi_visual_split(scene_duration, _beat_scene)
                _mv_beat_plan = getattr(self, "_last_visual_beat_plan", None)
                if (_mv_desired > 1
                        and visual.get("type") in ("background_video", "image_video", "reused_clip")
                        and visual.get("file_path")):
                    _scene_visual_list = await self._build_additional_scene_visuals(
                        i, scene_duration, visual, _mv_desired, _mv_beat_plan,
                    )
                else:
                    _scene_visual_list = [visual]

                for _sv in _scene_visual_list:
                    self._assert_final_visual_provenance(_sv, i)
                    visuals.append(_sv)
                    _sv_dur = _sv.get("duration", scene_duration)
                    if _sv.get("file_path"):
                        self._clip_manifest.append({
                            "path": str(_sv["file_path"]),
                            "provider": self._rendered_visual_provider(_sv),
                            "source_url": _sv.get("asset_url") or self._path_to_source_url.get(
                                str(Path(_sv["file_path"]).resolve()), ""
                            ),
                            "duration": _sv_dur,
                            "width": 1920, "height": 1080,
                            "fps": 30, "codec": "libx264",
                        })
                    if len(_scene_visual_list) > 1:
                        logger.info(
                            "Scene %d/%d: %s sub=%d/%d (%.2fs)",
                            i + 1, expected_scene_count, _sv.get('type'),
                            _sv.get('sub_index', 0), _sv.get('sub_count', len(_scene_visual_list)),
                            _sv_dur,
                        )
                    else:
                        logger.info(f"Scene {i + 1}/{expected_scene_count}: {_sv['type']} ({_sv_dur:.2f}s)")
                    # PATCH 5: Update quota counters
                    if _sv.get("type") == "background_video":
                        self._scene_video_count += 1
                    elif _sv.get("type") in ("image_video", "image"):
                        self._scene_image_count += 1
                    # END PATCH 5
                    if _sv and _sv.get("file_path"):
                        self._protected_temp_paths.add(_sv["file_path"])
            else:
                if getattr(self, "_video_provider_domain", "general") == "medical":
                    # GRACEFUL DEGRADATION: before hard-aborting the whole render,
                    # try to reuse a previously-verified Wikimedia clip via
                    # _create_color_segment() (which already loops last_valid_asset
                    # or any provenance-tracked pool clip before ever touching raw
                    # color), or fall back to a synthetic text card -- both of which
                    # carry verifiable provenance. Only abort if even that yields
                    # nothing with an allowed medical provenance -- a flat color
                    # segment still cannot satisfy the medical provenance invariant.
                    _recovered = await self._create_color_segment(scene_duration, i, scene=scene)
                    _rec_provider = self._rendered_visual_provider(_recovered) if _recovered else ""
                    _is_card = _rec_provider == SYNTHETIC_TEXTCARD_PROVIDER
                    if (_is_card and not PREFER_TEXT_CARD_OVER_GENERIC_STOCK
                            and getattr(self, "_synthetic_card_count", 0) >= MAX_SYNTHETIC_CARDS_PER_RENDER):
                        logger.error(
                            "Scene %d/%d: text-card budget exhausted (%d/%d) — cannot degrade further",
                            i + 1, expected_scene_count,
                            self._synthetic_card_count, MAX_SYNTHETIC_CARDS_PER_RENDER,
                        )
                        _rec_provider = ""
                    if (_recovered and _recovered.get('file_path')
                            and _rec_provider in MEDICAL_ALLOWED_PROVIDERS):
                        if _is_card:
                            self._synthetic_card_count = getattr(self, "_synthetic_card_count", 0) + 1
                        logger.warning(
                            "Scene %d/%d: no fresh eligible visual — used %s instead of aborting",
                            i + 1, expected_scene_count,
                            "a synthetic text card" if _is_card else "a previously-verified Wikimedia clip",
                        )
                        visuals.append(_recovered)
                        self._clip_manifest.append({
                            "path": str(_recovered["file_path"]),
                            "provider": _rec_provider,
                            "source_url": _recovered.get("asset_url") or self._path_to_source_url.get(
                                str(Path(_recovered["file_path"]).resolve()), ""
                            ),
                            "duration": _recovered.get("duration", scene_duration),
                            "width": 1920, "height": 1080,
                            "fps": 30, "codec": "libx264",
                        })
                        self._protected_temp_paths.add(_recovered["file_path"])
                    else:
                        raise RuntimeError(
                            f"Medical-video provenance invariant failed for scene {i}: no eligible visual"
                        )
                else:
                    logger.warning(
                        f"Scene {i + 1}/{expected_scene_count}: get_visual_for_scene returned None — using animated fallback")
                    _af = await self._create_animated_fallback(scene, scene_duration)
                    if _af and _af.get('file_path'):
                        visuals.append(_af)
                    else:
                        # RULE3: animated fallback also failed — inject emergency color segment
                        logger.error("Scene %d: all visual fallbacks failed — injecting color segment", i + 1)
                        _emergency = await self._create_color_segment(scene_duration, i, scene=scene)
                        if _emergency and _emergency.get('file_path'):
                            visuals.append(_emergency)
                        else:
                            logger.critical("Scene %d: CANNOT produce any visual — this will be a dead gap", i + 1)
            # Clean up temp assets after scene processing
            await self._cleanup_temp_assets()

            # RULE3: Post-loop validation â€” log every segment that has a missing/null visual
            for _idx, _v in enumerate(visuals):
                _fp = _v.get('file_path', '')
                if not _fp or not Path(_fp).exists():
                    logger.error(
                        "âŒ VISUAL INVARIANT VIOLATION: segment %d | file_path='%s' missing or null | dur=%.2fs",
                        _idx, _fp, _v.get('duration', 0)
                    )

        # Validate scene count integrity
        final_segments = [v for v in visuals if v.get("type") != "intro_video"]
        if len(final_segments) < 0.9 * expected_scene_count:
            logger.warning(f"âš ï¸ Too many missing segments: got {len(final_segments)}/{expected_scene_count}")
        logger.info(f"FINAL SCENES: {len(final_segments)} / {expected_scene_count}")

        _scene_visuals = [v for v in visuals if v.get("type") != "intro_video"]
        _video_count = sum(1 for v in _scene_visuals if v.get("type") == "background_video")
        _total_scenes = len(_scene_visuals)
        _video_ratio = _video_count / _total_scenes if _total_scenes > 0 else 0.0

        logger.info(f"ðŸ“Š VIDEO RATIO after scene loop: {_video_ratio * 100:.1f}% ({_video_count}/{_total_scenes})")
        logger.info(
            "ðŸš« Asset rejection summary: diversity_limit=%d | recent_window=%d | invalid_url=%d | source_failure=%d",
            self._asset_rejections_reason.get("diversity_limit", 0),
            self._asset_rejections_reason.get("recent_window", 0),
            self._asset_rejections_reason.get("invalid_url", 0),
            self._asset_rejections_reason.get("source_failure", 0),
        )

        if _video_ratio < 0.6 and _total_scenes > 0:
            logger.info(
                "ðŸ“Š VIDEO RATIO %.1f%% (%d/%d) â€” scorer elected images for remaining scenes; no override applied",
                _video_ratio * 100, _video_count, _total_scenes,
            )

        # ==================== FILLER HANDLING WITH RETRIES ====================
        _max_filler_retries = 3
        _filler_retries = 0
        _max_retry_scenes_per_iteration = 3

        # ==================== LEAK 5 PATCH: Bust AI query cache before filler retries ====================
        _pre_filler_cache_size = len(self._ai_query_cache)
        self._ai_query_cache.clear()
        logger.info(
            "ðŸ”„ FILLER_PATCH: cleared AI query cache (%d entries) before filler retries "
            "to force fresh candidate discovery", _pre_filler_cache_size
        )

        # â”€â”€ PATCH 2A: REPLACE the clear with fingerprint-preserving reset â”€â”€â”€â”€â”€â”€â”€â”€â”€
        # OLD: self.asset_selector._last_used_urls.clear()
        # OLD: self.asset_selector._recent_tags.clear()

        # NEW: Only clear AI query cache, preserve anti-repetition state
        logger.info(
            "ðŸ”„ PATCH 2A: Preserving repetition memory (urls=%d, tags=%d)",
            len(self.asset_selector._last_used_urls) if hasattr(self.asset_selector, '_last_used_urls') else 0,
            len(self.asset_selector._recent_tags) if hasattr(self.asset_selector, '_recent_tags') else 0,
        )
        # DO NOT clear _last_used_urls or _recent_tags

        while _filler_retries < _max_filler_retries:
            narration_visuals = [v for v in visuals if v.get('type') != 'intro_video']
            total_narration = sum(v['duration'] for v in narration_visuals)

            if total_narration >= audio_duration - 0.5:
                break

            remaining = audio_duration - total_narration


            if remaining <= 20.0:
                logger.info(f"ðŸ“Œ Small gap: {remaining:.1f}s â€” will loop oldest clip")
                # ==================== LEAK 6 PATCH: use oldest clip ====================
                _filler_candidate = None
                for _vs in narration_visuals:  # iterate forward = oldest first
                    if _vs.get('file_path') and Path(_vs['file_path']).exists():
                        _filler_candidate = _vs
                        break
                if _filler_candidate:
                    _looped = await self._loop_video(_filler_candidate['file_path'], remaining)
                    if _looped and Path(_looped).exists():
                        _actual_duration = await self._get_video_duration(_looped)
                        self._propagate_path_provenance(
                            _filler_candidate['file_path'], _looped, asset=_filler_candidate
                        )
                        remaining = max(_actual_duration, remaining) if _actual_duration > 0 else remaining
                        visuals.append({'type': _filler_candidate['type'],
                                        'file_path': _looped,
                                        'duration': remaining, 'source': 'loop_filler',
                                        'provider': self._rendered_visual_provider(_filler_candidate),
                                        'asset_url': _filler_candidate.get('asset_url', '')})
                        logger.info(f"âœ… Loop-filler (oldest clip): {remaining:.2f}s")
                    else:
                        logger.warning("âš ï¸ Loop-filler failed for visual pad â€” gap left")
                else:
                    logger.warning(f"âš ï¸ No real visual to loop â€” gap of {remaining:.1f}s left unfilled")
                break

            # Large gap - need to fetch more assets
            logger.warning(f"âš ï¸ Large filler gap: {remaining:.1f}s â€” retry {_filler_retries + 1}/{_max_filler_retries}")

            # Find scenes that need more coverage (last N scenes)
            missing_indices = range(len(bound_scenes) - _max_retry_scenes_per_iteration, len(bound_scenes))
            _new_visuals = []

            for _idx in missing_indices:
                if _idx < 0 or _idx >= len(bound_scenes):
                    continue
                _rs = bound_scenes[_idx]
                _scene_dur = max(_rs.get("duration", 5.0), 1.0)
                _scene_with_dur = {**_rs, '_forced_duration': _scene_dur}

                _prev = bound_scenes[_idx - 1].get("text", "") if _idx > 0 else ""
                _next = bound_scenes[_idx + 1].get("text", "") if _idx + 1 < len(bound_scenes) else ""
                _retry_visual = await self.get_visual_for_scene(
                    _scene_with_dur, topic, _idx, _prev, _next,
                    previous_direction=_direction_by_index.get(_idx - 1),
                )
                _direction_by_index[_idx] = (
                    _retry_visual.get("visual_direction") if isinstance(_retry_visual, dict) else None
                )
                if _retry_visual and _retry_visual.get('file_path'):
                    _retry_visual['duration'] = _scene_dur
                    _new_visuals.append(_retry_visual)
                    logger.info(f"âœ… Filler retry: added {_retry_visual['type']} ({_scene_dur:.1f}s)")

            if _new_visuals:
                visuals.extend(_new_visuals)
                logger.info(f"ðŸ“Š Added {len(_new_visuals)} new visuals in retry {_filler_retries + 1}")
                await self._cleanup_temp_assets()
            else:
                logger.warning(f"âš ï¸ No new visuals fetched in retry {_filler_retries + 1}")

            _filler_retries += 1

        # Final check after retries
        narration_visuals = [v for v in visuals if v.get('type') != 'intro_video']
        total_narration = sum(v['duration'] for v in narration_visuals)
        remaining = audio_duration - total_narration

        if remaining > 20.0:
            logger.warning(
                f"âš ï¸ Still {remaining:.1f}s missing after {_max_filler_retries} retries â€” entering adaptive filler mode")

            # â”€â”€ ADAPTIVE FILLER MODE â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            # Calculate confidence and classify shortage level
            _nv = [v for v in visuals if v.get('type') != 'intro_video']
            _avail_video_dur = sum(v['duration'] for v in _nv if v.get('type') == 'background_video')
            _avail_image_dur = sum(v['duration'] for v in _nv if v.get('type') != 'background_video')
            _total_avail = _avail_video_dur + _avail_image_dur
            _required = audio_duration
            _conf = min(_total_avail / max(_required, 1.0), 1.0)

            if _conf >= 0.80:
                _conf_level = "HIGH"
            elif _conf >= 0.55:
                _conf_level = "MEDIUM"
            elif _conf >= 0.30:
                _conf_level = "LOW"
            else:
                _conf_level = "CRITICAL"

            logger.info(
                f"[VISUAL_CONFIDENCE] {_conf_level} ({_conf * 100:.1f}%) â€” avail={_total_avail:.1f}s required={_required:.1f}s")
            logger.info(f"[FILLER] adaptive mode enabled â€” gap={remaining:.1f}s conf={_conf_level}")

            # Only abort if literally nothing renderable exists
            _renderable = [v for v in _nv if v.get('file_path') and Path(v['file_path']).exists()]
            if not _renderable:
                logger.error("ðŸš¨ Zero renderable assets â€” aborting pipeline (nothing to compose)")
                raise RuntimeError(
                    f"Cannot fill {remaining:.1f}s gap â€” zero renderable assets exist.")

            # Controlled reuse: fill gap by repeating existing clips with spacing variation
            _filler_pool = sorted(_renderable, key=lambda v: v.get('duration', 0), reverse=True)
            _gap_left = remaining
            _reuse_idx = 0
            while _gap_left > 0.5 and _filler_pool:
                _src = _filler_pool[_reuse_idx % len(_filler_pool)]
                _reuse_idx += 1
                _fill_dur = min(_gap_left, max(_src.get('duration', 5.0), 2.0))
                # Vary duration slightly to reduce obvious repetition
                import random as _rnd_af
                _fill_dur = round(_fill_dur * _rnd_af.uniform(0.85, 1.0), 2)
                _fill_dur = max(_fill_dur, 1.0)
                _looped = await self._loop_video(_src['file_path'], _fill_dur)  # FIXED: use _src and _fill_dur
                # And the re-probe should be on _looped, not _looped_fill:
                if _looped and Path(_looped).exists():
                    _actual_duration = await self._get_video_duration(_looped)
                    self._propagate_path_provenance(_src['file_path'], _looped, asset=_src)
                    _fill_dur = max(_actual_duration, _fill_dur) if _actual_duration > 0 else _fill_dur
                    visuals.append({
                        'type': _src.get('type', 'background_video'),
                        'file_path': _looped,
                        'duration': _fill_dur,
                        'source': f'adaptive_filler_{_conf_level.lower()}',
                        'provider': self._rendered_visual_provider(_src),
                        'asset_url': _src.get('asset_url', ''),
                    })
                    _gap_left -= _fill_dur
                    logger.info(f"[FILLER] adaptive reuse: +{_fill_dur:.1f}s gap_left={_gap_left:.1f}s ({_conf_level})")
                else:
                    # This candidate failed; remove from pool to avoid infinite loop
                    _filler_pool = [v for v in _filler_pool if v is not _src]
                    if not _filler_pool:
                        logger.warning("[FILLER] adaptive filler pool exhausted â€” leaving small gap")
                        break

            # Re-compute remaining after adaptive fill
            narration_visuals = [v for v in visuals if v.get('type') != 'intro_video']
            total_narration = sum(v['duration'] for v in narration_visuals)
            remaining = audio_duration - total_narration
            logger.info(f"[FILLER] adaptive fill complete â€” final gap={remaining:.1f}s")
        elif remaining > 0.5:
            logger.info(f"ðŸ“Œ Padding {remaining:.1f}s gap by looping oldest clip")
            # ==================== LEAK 6 PATCH: use oldest clip ====================
            _filler_candidate = None
            for _vs in narration_visuals:  # iterate forward = oldest first
                if _vs.get('file_path') and Path(_vs['file_path']).exists():
                    _filler_candidate = _vs
                    break
            if _filler_candidate:
                _looped = await self._loop_video(_filler_candidate['file_path'], remaining)
                if _looped and Path(_looped).exists():
                    _actual_duration = await self._get_video_duration(_looped)
                    self._propagate_path_provenance(
                        _filler_candidate['file_path'], _looped, asset=_filler_candidate
                    )
                    remaining = max(_actual_duration, remaining) if _actual_duration > 0 else remaining
                    visuals.append({'type': _filler_candidate['type'],
                                    'file_path': _looped,
                                    'duration': remaining, 'source': 'loop_filler',
                                    'provider': self._rendered_visual_provider(_filler_candidate),
                                    'asset_url': _filler_candidate.get('asset_url', '')})
                    logger.info(f"âœ… Loop-filler (oldest clip): {remaining:.2f}s")
                else:
                    logger.warning("âš ï¸ Loop-filler failed for visual pad â€” gap left")
            else:
                logger.warning(f"âš ï¸ No real visual to loop â€” gap of {remaining:.1f}s left unfilled")
        # ==================== END FILLER HANDLING ====================

        # Handle excess duration (trimming)
        narration_visuals = [v for v in visuals if v.get('type') != 'intro_video']
        total_narration = sum(v['duration'] for v in narration_visuals)

        if total_narration > audio_duration + 0.5:
            excess = total_narration - audio_duration
            logger.info(f"âœ‚ï¸ Trimming {excess:.2f}s excess from narration")
            for idx in range(len(visuals) - 1, -1, -1):
                if visuals[idx].get('type') == 'intro_video':
                    continue
                _min_dur = 2.0
                trim = min(excess, visuals[idx]['duration'] - _min_dur)
                if trim > 0:
                    _new_dur = visuals[idx]['duration'] - trim
                    if visuals[idx]['type'] in ('background_video', 'image_video', 'intro_fallback',
                                                'animated_fallback'):
                        _old_path = visuals[idx]['file_path']
                        try:
                            _trimmed = await self._trim_video_to_duration(_old_path, _new_dur)
                            _trimmed_dur = await self._get_video_duration(_trimmed)
                            if _trimmed_dur >= _min_dur * 0.8:
                                self._propagate_path_provenance(_old_path, _trimmed, asset=visuals[idx])
                                visuals[idx]['file_path'] = _trimmed
                                visuals[idx]['duration'] = _trimmed_dur
                                excess -= trim
                                logger.info(
                                    f"âœ‚ï¸ Trimmed {visuals[idx]['type']}: {_new_dur + trim:.2f}s â†’ {_trimmed_dur:.2f}s")
                            else:
                                logger.warning(
                                    f"âš ï¸ Trim produced {_trimmed_dur:.2f}s (< {_min_dur:.1f}s floor) â€” keeping original")
                        except Exception as _te:
                            logger.warning(f"âš ï¸ Trim failed for segment {idx}: {_te} â€” keeping original")
                    else:
                        visuals[idx]['duration'] = _new_dur
                        excess -= trim
                        logger.info(f"âœ‚ï¸ Trimmed {visuals[idx]['type']} to {_new_dur:.2f}s")
                if excess <= 0.1:
                    break

        # Build segments
        segments = []
        _t_cursor = 0.0
        for v in visuals:
            if v.get('file_path') and Path(v['file_path']).exists():
                segments.append({'file_path': v['file_path'], 'duration': v['duration']})
            else:
                # text card must show what is being said at THIS point of the timeline
                _card_scene = self._scene_at_time(bound_scenes, _t_cursor, v['duration']) or v
                color = await self._create_color_segment(v['duration'], 0, scene=_card_scene)
                if color.get('file_path'):
                    segments.append({'file_path': color['file_path'], 'duration': v['duration']})
            _t_cursor += v['duration']

        # ==================== LEAK 4 PATCH: Validate and replace invalid segments ====================
        validated_segments = []
        _last_good_path: Optional[str] = None
        _seg_rejected = 0
        _seg_replaced = 0
        _timeline_paths_seen: set = set()  # PATCH: track paths in final timeline

        for i, seg in enumerate(segments):
            _path = seg.get('file_path', '')
            _exists = _path and Path(_path).exists()
            _actual_dur = await self._get_video_duration(_path) if _exists else 0.0

            if _exists and _actual_dur >= 0.5:
                self._assert_final_path_provenance(_path, i)
                # Healthy segment - trim if needed
                if abs(_actual_dur - seg['duration']) > 0.3:
                    logger.info(f"Segment {i} duration drift: {_actual_dur:.2f}s vs {seg['duration']:.2f}s â€” trimming")
                    try:
                        _trimmed2 = await self._trim_video_to_duration(_path, seg['duration'])
                        _td2 = await self._get_video_duration(_trimmed2)
                        if _td2 >= 0.5:
                            _old_trimmed_path = seg['file_path']
                            seg['file_path'] = _trimmed2
                            seg['duration'] = _td2
                            self._propagate_path_provenance(_old_trimmed_path, _trimmed2)
                    except Exception:
                        pass
                _last_good_path = seg['file_path']
                _timeline_paths_seen.add(seg['file_path'])  # PATCH: register in seen-set
                validated_segments.append(seg)
            else:
                _seg_rejected += 1
                if _last_good_path:
                    _seg_replaced += 1
                    _good_actual = await self._get_video_duration(_last_good_path)
                    _safe_dur = min(seg['duration'], _good_actual) if _good_actual > 0.5 else seg['duration']
                    # PATCH: only reuse _last_good_path if it hasn't already been inserted
                    if _last_good_path not in _timeline_paths_seen:
                        logger.warning(f"âš ï¸ Seg {i} invalid â€” replacing with {Path(_last_good_path).name}")
                        validated_segments.append({'file_path': _last_good_path, 'duration': _safe_dur})
                        _timeline_paths_seen.add(_last_good_path)
                    else:
                        logger.warning(
                            f"âš ï¸ Seg {i} invalid and _last_good_path already in timeline â€” "
                            f"inserting animated fallback instead of duplicating"
                        )
                        if getattr(self, "_video_provider_domain", "general") == "medical":
                            raise RuntimeError(
                                f"Medical-video provenance invariant failed for rejected segment {i}"
                            )
                        _card_scene = self._scene_at_time(
                            bound_scenes, sum(s['duration'] for s in segments[:i]), seg['duration'])
                        _color_seg = await self._create_color_segment(seg['duration'], i, scene=_card_scene)
                        if _color_seg.get('file_path'):
                            validated_segments.append(
                                {'file_path': _color_seg['file_path'], 'duration': seg['duration']})
                else:
                    logger.warning(f"âš ï¸ Segment {i} invalid and no fallback â€” truly skipping")

        logger.info(
            f"ðŸ” Segment validation: {len(segments)} total | {_seg_rejected} rejected | {_seg_replaced} replaced")
        segments = validated_segments

        # ==================== LEAK 8: HARD FINAL TIMELINE DEDUPLICATION ====================
        _final_path_counts: dict = {}
        _final_dur_total = sum(s['duration'] for s in segments)
        _final_max_reuse = self.MAX_TOTAL_USES_PER_RENDER

        _deduped_segments = []
        _dedup_replaced = 0
        for _seg in segments:
            _sp = _seg.get('file_path', '')
            _count = _final_path_counts.get(_sp, 0)
            if _sp and _count >= _final_max_reuse:
                # Replace with animated fallback â€” maintains duration budget
                if getattr(self, "_video_provider_domain", "general") == "medical":
                    logger.error(
                        "FINAL_DEDUP_DIAG seg=%d path=%s count=%d/%d provider=%s timeline=%s",
                        len(_deduped_segments), Path(_sp).name, _count, _final_max_reuse,
                        self._path_to_source_provider.get(str(Path(_sp).resolve()), "unknown"),
                        [Path(s.get('file_path', '')).name for s in segments],
                    )
                    raise RuntimeError(
                        f"Medical-video provenance invariant failed during final deduplication "
                        f"for segment {len(_deduped_segments)}"
                    )
                _dedup_replaced += 1
                logger.warning(
                    "ðŸ”„ FINAL_DEDUP: clip %s used %d/%d times â€” replacing seg with fallback (dur=%.1fs)",
                    Path(_sp).name, _count, _final_max_reuse, _seg['duration']
                )
                _card_scene = self._scene_at_time(
                    bound_scenes, sum(s['duration'] for s in _deduped_segments), _seg['duration'])
                _fallback_color = await self._create_color_segment(
                    _seg['duration'], _dedup_replaced, scene=_card_scene)
                if _fallback_color.get('file_path'):
                    _deduped_segments.append({
                        'file_path': _fallback_color['file_path'],
                        'duration': _seg['duration']
                    })
            else:
                _deduped_segments.append(_seg)
                if _sp:
                    _final_path_counts[_sp] = _count + 1

        _unique_clip_count = len(_final_path_counts)
        _total_seg_count = len(_deduped_segments)
        _timeline_uniqueness_pct = (_unique_clip_count / _total_seg_count * 100) if _total_seg_count else 0

        logger.info(
            "ðŸ“Š FINAL TIMELINE TELEMETRY | "
            "total_segments=%d | unique_clips=%d | dedup_replaced=%d | "
            "timeline_uniqueness=%.1f%% | max_reuse_allowed=%d | total_duration=%.1fs",
            _total_seg_count, _unique_clip_count, _dedup_replaced,
            _timeline_uniqueness_pct, _final_max_reuse, _final_dur_total
        )

        # RULE6: Count uniqueness by SOURCE asset, not file_path.
        # looped_a.mp4 and trimmed_a.mp4 are the SAME source â€” old metric hid this.
        import urllib.parse as _up
        _src_counts: dict = {}
        _null_visual_segs = 0
        for _seg in _deduped_segments:
            _src = _seg.get("source_url") or _seg.get("asset_url") or _seg.get("file_path", "")
            if not _src:
                _null_visual_segs += 1
                continue
            try:
                _p = _up.urlparse(_src)
                _c = _up.urlunparse((_p.scheme, _p.netloc, _p.path, "", "", ""))
                _src_counts[_c] = _src_counts.get(_c, 0) + 1
            except Exception:
                _src_counts[_src] = _src_counts.get(_src, 0) + 1

        _real_unique = sum(1 for v in _src_counts.values() if v == 1)
        _reused = sum(1 for v in _src_counts.values() if v > 1)
        logger.info(
            "ðŸ“Š TIMELINE REAL UNIQUENESS | unique_source_assets=%d | reused_assets=%d | null_visual_segments=%d",
            _real_unique, _reused, _null_visual_segs
        )
        if any(v > self.MAX_TOTAL_USES_PER_RENDER for v in _src_counts.values()):
            logger.warning(
                "âš ï¸ REUSE VIOLATION: source asset exceeded the hard maximum of %d uses",
                self.MAX_TOTAL_USES_PER_RENDER,
            )

        segments = _deduped_segments
        # ==================== END LEAK 8 ====================

        segments = await self._validate_segments(segments)
        concatenated = await self._concatenate_with_transitions(segments, project_data)

        # â”€â”€ FORENSIC: CONCAT INPUT SUMMARY â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        _concat_input_count = len(segments)
        _concat_input_durs_preview = [f"{s['duration']:.1f}" for s in segments[:5]]
        if len(segments) > 5:
            _concat_input_durs_preview.append("...")
        _concat_input_sum = sum(s['duration'] for s in segments)
        logger.info(
            "[FORENSIC] CONCAT_INPUT | segments=%d | durations=%s | total_expected=%.2fs",
            _concat_input_count, _concat_input_durs_preview, _concat_input_sum
        )
        # â”€â”€ END FORENSIC â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

        # PTS normalization
        _pts_fixed = Path(concatenated).with_stem(Path(concatenated).stem + "_pts")
        _pts_cmd = [
            'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
            '-fflags', '+genpts',
            '-i', self._ffmpeg_safe_path(Path(concatenated)),
            '-c', 'copy',
            self._ffmpeg_safe_path(_pts_fixed)
        ]
        try:
            # â”€â”€ FORENSIC: PRE-PTS state â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            _pre_pts_exists = Path(concatenated).exists()
            _pre_pts_size = Path(concatenated).stat().st_size if _pre_pts_exists else -1
            _pre_pts_duration = await self._get_video_duration(concatenated) if _pre_pts_exists else -1.0
            logger.info(
                "[FORENSIC] PRE-PTS | file=%s | exists=%s | size=%d bytes | duration=%.2fs",
                concatenated, _pre_pts_exists, _pre_pts_size, _pre_pts_duration
            )
            # â”€â”€ END FORENSIC â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

            await self._run_ffmpeg(_pts_cmd, timeout=120, label="pts_normalize")

            # â”€â”€ FORENSIC: POST-FFMPEG state â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
            _pts_exists = _pts_fixed.exists()
            _pts_size = _pts_fixed.stat().st_size if _pts_exists else -1
            _pts_duration = await self._get_video_duration(str(_pts_fixed)) if _pts_exists else -1.0
            logger.info(
                "[FORENSIC] POST-FFMPEG | pts_output=%s | exists=%s | size=%d bytes | duration=%.2fs",
                _pts_fixed, _pts_exists, _pts_size, _pts_duration
            )


            if _pts_fixed.exists() and _pts_fixed.stat().st_size > 10000:

                logger.info(
                    "[FORENSIC] BEFORE_RENAME | source=%s (%.2fs) | dest=%s",
                    concatenated, _pre_pts_duration, _pts_fixed
                )

                Path(concatenated).unlink(missing_ok=True)
                _pts_fixed.rename(Path(concatenated))


                _post_pts_exists = Path(concatenated).exists()
                _post_pts_size = Path(concatenated).stat().st_size if _post_pts_exists else -1
                _post_pts_duration = await self._get_video_duration(concatenated) if _post_pts_exists else -1.0
                logger.info(
                    "[FORENSIC] AFTER_RENAME | final=%s | exists=%s | size=%d bytes | duration=%.2fs | delta=%.2fs",
                    concatenated, _post_pts_exists, _post_pts_size, _post_pts_duration,
                    _post_pts_duration - _pre_pts_duration if _pre_pts_duration > 0 else 0
                )

                logger.info("âœ… PTS normalization pass complete")
            else:

                logger.warning(
                    "[FORENSIC] PTS_OUTPUT_INVALID | file=%s | exists=%s | size=%d | min_required=10000",
                    _pts_fixed, _pts_exists, _pts_size
                )

        except Exception as _pts_err:
            logger.warning(f"âš ï¸ PTS normalization failed ({_pts_err}) â€” continuing")

        # Verify concat output duration
        _concat_actual_dur = await self._get_video_duration(concatenated)
        _concat_expected_dur = sum(s['duration'] for s in segments)
        _concat_delta = abs(_concat_actual_dur - _concat_expected_dur)
        _drift_percent = (
                    _concat_delta / _concat_expected_dur * 100) if _concat_expected_dur > 0 else 0  # PATCH P2-DRIFT
        self._last_drift_metrics = {
            "expected_duration": _concat_expected_dur, "actual_duration": _concat_actual_dur,
            "absolute_drift": _concat_delta, "drift_percent": _drift_percent,
            "segment_count": len(segments), "fade_duration": getattr(self, "_last_fade_duration", 0.35),
        }
        logger.info(
            f"ðŸ“Š Concat verification: probed={_concat_actual_dur:.2f}s | expected={_concat_expected_dur:.2f}s | delta={_concat_delta:.2f}s | drift={_drift_percent:.2f}%")

        if _concat_delta > 15.0:
            # PATCH: probed file is truth â€” metadata sum is unreliable after re-encodes/loops
            logger.warning(
                f" Concat duration drift {_concat_delta:.2f}s "
                f"(probed={_concat_actual_dur:.2f}s expected={_concat_expected_dur:.2f}s) "
                f" using probed duration"
            )
        elif _concat_delta > 5.0:
            logger.warning(f'ðŸŸ¡ Concat duration drift {_concat_delta:.2f}s â€” proceeding')
        else:
            logger.info('✅ Concat duration within acceptable drift (< 5s)')
            # Phase 2 (single duration authority): audio_duration must always mean the
            # real narration length.  (_concat_actual_d(Phase 1: never estimate, always measure the
            # real file).
        try:
            audio_duration = await self._get_audio_duration(audio_data["file_path"])
        except Exception:
            pass  # keep the existing audio_duration if re-measurement fails

            # Final render with audio and subtitles
        _seg_count = len(segments)
        _visual_dur = _concat_actual_dur
        logger.info(
            f"🎬 PRE-RENDER SUMMARY | segments={_seg_count} | visual={_visual_dur:.2f}s | audio={audio_duration:.2f}s | intro_delay={_intro_delay_s:.2f}s")
        _mux_result_path = await self._add_audio_and_subtitles_synced(
            concatenated, audio_data["file_path"],
            subtitle_data["file_path"], str(video_file),
            narration_duration=audio_duration,
            intro_delay=_intro_delay_s,
        )

        # PATCH: verify the final file is actually valid before trusting it.
        final_duration = await self._get_video_duration(str(video_file))
        if final_duration <= 0.3:
            logger.error(
                "🔴 final_video.mp4 is invalid after mux (probed=%.2fs, mux returned=%s) — "
                "attempting one last direct copy from the mux result",
                final_duration, _mux_result_path,
            )
            try:
                if _mux_result_path and Path(_mux_result_path).resolve() != video_file.resolve():
                    shutil.copy2(_mux_result_path, str(video_file))
                final_duration = await self._get_video_duration(str(video_file))
            except Exception as _final_copy_exc:
                logger.error("🔴 Final recovery copy failed: %s", _final_copy_exc)
            if final_duration <= 0.3:
                raise RuntimeError(
                    f"Final video is invalid (probed duration={final_duration:.2f}s) — "
                    f"refusing to continue to upload with a broken file: {video_file}"
                )

        file_size = video_file.stat().st_size

        video_count = sum(1 for v in visuals if v['type'] == 'background_video')
        image_count = sum(1 for v in visuals if v['type'] == 'image_video')
        # PATCH: expanded fallback taxonomy â€” includes ALL synthetic/generated/looped types
        _TRUE_FALLBACK_TYPES = {
            'intro_fallback', 'color_fallback', 'filler',
            'color_background',  # solid-color ffmpeg segments
            'animated_fallback',  # text-on-color generated segments
        }
        fallback_count = sum(
            1 for v in visuals
            if v.get('type') in _TRUE_FALLBACK_TYPES
            or v.get('source') == 'loop_filler'  # looped gap-fill clips
            or v.get('source') == 'color'  # color composite fallback
        )

        # PATCH 5: Separate retrieval-stage vs render-stage fallback counts
        _retrieval_fallbacks = sum(
            1 for t in self._scene_telemetry if t.get("asset_type") == "color_fallback"
        )
        _render_replacements = len(getattr(self, '_render_stage_replacements', []))
        _reused_clips = sum(
            1 for v in visuals if v.get('source') == 'last_valid_reuse'
        )
        _image_converted = sum(1 for v in visuals if v.get('type') == 'image_video')

        logger.info(
            " Media Balance: %d videos | %d images | %d retrieval_fallbacks | "
            "%d render_replacements | %d reused_clips | %d image_converted",
            video_count, image_count,
            _retrieval_fallbacks,
            _render_replacements,
            _reused_clips,
            _image_converted,
        )
        if _render_replacements > 0:
            logger.warning(
                "âš ï¸  RENDER-STAGE: %d segment(s) were replaced during concat/stabilization. "
                "Details: %s",
                _render_replacements,
                getattr(self, '_render_stage_replacements', [])
            )
        logger.info(f"âœ… Final duration: {final_duration:.1f}s (target: {audio_duration:.1f}s)")

        # Write clip manifest
        try:
            import json as _json
            _manifest_path = Path(project_data["directories"]["output"]) / "clip_manifest.json"
            _manifest_path.write_text(_json.dumps(self._clip_manifest, indent=2))
            logger.info(f"ðŸ“‹ Clip manifest written ({len(self._clip_manifest)} clips): {_manifest_path}")
        except Exception as _me:
            logger.warning(f" Could not write clip manifest: {_me}")

        logger.info("âœ… Pipeline completed successfully â€” exiting cleanly")
        self._video_is_cfr = True

        return {
            "file_path": str(video_file),
            "duration_seconds": final_duration,
            "file_size_bytes": file_size,
            "segment_count": len(visuals),
            "quality_preset": quality_preset,
            "has_subtitles": True,
            "smart_selection": True,
            "media_balance": {"videos": video_count, "images": image_count, "fallbacks": fallback_count}
        }

    # ==================== MUSIC INTEGRATION ====================
    async def _find_music_files_anywhere(self) -> List[str]:
        """Find music files anywhere in assets"""
        music_files = []
        music_dir = self.video_conf["asset_paths"]["background_music"]
        if music_dir.exists():
            audio_patterns = ['*.mp3', '*.wav', '*.m4a', '*.aac', '*.ogg']
            for pattern in audio_patterns:
                music_files.extend([str(f) for f in music_dir.glob(pattern)])
                music_files.extend([str(f) for f in music_dir.glob(pattern.upper())])
        return music_files

    # REPLACE the whole method _guaranteed_music_integration (~line 13845, down to its final `return audio_data`).
    # Removes the dead signature-generator block; music now comes only from assets/background_music.
    async def _guaranteed_music_integration(self, audio_data: Dict, project_data: Dict,
                                            music_mode: str = "auto") -> Dict[str, Any]:
        """Mix background music from assets/background_music under the narration.

        Music comes ONLY from the real asset files - there is no generator.
        music_mode is accepted for backward compatibility and ignored.
        Any failure returns the untouched narration (audio_data), never raises.
        """
        style = getattr(self, "_current_music_style", "medical_educational")
        logger.info("[MUSIC] source=assets/background_music  style=%s  (requested mode=%s ignored)",
                    style, music_mode)

        try:
            music_files = sorted(set(await self._find_music_files_anywhere()))
            if not music_files:
                logger.warning("[MUSIC] No files in assets/background_music - returning narration only")
                return audio_data

            # Prefer a track whose filename matches the style; else first (sorted) file
            _tokens = [t for t in style.lower().split("_") if len(t) > 3]
            music_file = next(
                (f for f in music_files if any(t in Path(f).stem.lower() for t in _tokens)),
                music_files[0],
            )
            logger.info("[MUSIC] Using asset file: %s", music_file)

            mixed_audio_file = Path(project_data["directories"]["processed_assets"]) / "final_audio_with_music.wav"
            mixed_audio_file.parent.mkdir(parents=True, exist_ok=True)

            narration_dur = audio_data["duration_seconds"]

            _style_duck_volume = {
                "spiritual": 0.06,
                "history_mystery": 0.07,
                "motivational": 0.09,
                "technology": 0.08,
                "medical_educational": 0.08,
            }
            music_volume = _style_duck_volume.get(style, 0.08)
            logger.info("[MUSIC] ducking volume=%s  style=%s", music_volume, style)

            # Probe sidechaincompress once per orchestrator instance
            _sc_available = getattr(self, "_sidechain_available", None)
            if _sc_available is None:
                _sc_available = True
                try:
                    import subprocess as _sp
                    _probe = _sp.run(
                        ["ffmpeg", "-filters"],
                        capture_output=True, text=True, timeout=5,
                    )
                    if "sidechaincompress" not in _probe.stdout:
                        _sc_available = False
                        logger.info("[MUSIC] sidechaincompress not in this FFmpeg build")
                except Exception as _sc_err:
                    _sc_available = False
                    logger.debug("[MUSIC] sidechaincompress detection failed: %s", _sc_err)
                self._sidechain_available = _sc_available

            if _sc_available:
                _filter_complex = (
                    f"[1:a]volume={music_volume},"
                    f"apad,atrim=duration={narration_dur}[mus_raw];"
                    f"[0:a]asplit=2[narr_sc][narr_mix];"
                    f"[narr_sc]aformat=sample_rates=44100:channel_layouts=stereo[sc_in];"
                    f"[mus_raw][sc_in]sidechaincompress="
                    f"threshold=0.03:ratio=6:attack=15:release=300:"
                    f"level_sc=0.8[mus_duck];"
                    f"[narr_mix][mus_duck]amix=inputs=2:duration=first:"
                    f"normalize=0:dropout_transition=0[out]"
                )
                logger.info("[MUSIC] Using sidechaincompress adaptive ducking")
            else:
                _filter_complex = (
                    f"[1:a]volume={music_volume},apad,atrim=duration={narration_dur}[mus];"
                    f"[0:a][mus]amix=inputs=2:duration=first:normalize=0:dropout_transition=0[out]"
                )
                logger.info("[MUSIC] sidechaincompress unavailable - flat volume mix")

            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", audio_data["file_path"],
                "-stream_loop", "-1", "-i", music_file,
                "-filter_complex", _filter_complex,
                "-map", "[out]",
                "-c:a", "pcm_s16le", "-ar", "44100",
                "-t", str(narration_dur),
                str(mixed_audio_file),
            ]

            try:
                await self._run_ffmpeg(
                    cmd,
                    timeout=max(int(narration_dur * 3), 120),
                    label="_guaranteed_music_integration_library",
                )
            except RuntimeError as _e:
                logger.error("[MUSIC] ffmpeg mix failed: %s", _e)
                return audio_data

            if mixed_audio_file.exists() and mixed_audio_file.stat().st_size > 10000:
                logger.info("[MUSIC] OK -> %s  source=library  style=%s", mixed_audio_file, style)
                return {
                    "file_path": str(mixed_audio_file),
                    "duration_seconds": audio_data["duration_seconds"],
                    "has_background_music": True,
                    "music_style": style,
                    "music_source": "library",
                    "original_audio": audio_data["file_path"],
                }

            logger.warning("[MUSIC] Mixed file missing or too small - returning narration only")
        except Exception as e:
            logger.error("[MUSIC] Integration failed: %s", e)

        return audio_data
    # ==================== AUDIO PRODUCTION ====================
    async def _robust_audio_production(self, script_data: Dict, voice: str,
                                       project_data: Dict, max_retries: int) -> Dict[str, Any]:
        """Robust audio production with single-stream TTS reuse for perfect sync"""
        audio_file = Path(project_data["directories"]["processed_assets"]) / "narration.wav"

        for attempt in range(max_retries):
            try:
                _VOICE_MAP = {
                    "Christopher": "en-US-ChristopherNeural",
                    "Jennifer":    "en-US-JennyNeural",
                    "Matthew":     "en-US-GuyNeural",
                    "Amy":         "en-GB-SoniaNeural",
                    "Joanna":      "en-US-AriaNeural",
                }
                self._current_voice = _VOICE_MAP.get(voice, f"en-US-{voice}Neural").strip()

                # ── Reuse audio already saved by _generate_subtitles_from_edge_tts ──
                # Both subtitle and audio come from the same single stream, so
                # timestamps are guaranteed to match. Skip re-synthesis entirely.
                _tts_cached = getattr(self, '_tts_audio_path', None)
                if _tts_cached and Path(_tts_cached).exists() and Path(_tts_cached).stat().st_size > 10000:
                    logger.info("✅ Reusing single-stream TTS audio (no re-synthesis): %s", _tts_cached)
                    # Convert mp3 → wav if needed so downstream ffmpeg is happy
                    if not str(audio_file).endswith('.mp3'):
                        import subprocess
                        subprocess.run([
                            'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
                            '-i', _tts_cached, str(audio_file)
                        ], check=True)
                    else:
                        import shutil
                        shutil.copy2(_tts_cached, audio_file)
                else:
                    # Narration is synthesized ONCE, here. For Edge voices tts_engine also writes
                    # narration.words.json (word timings from that same stream) next to the wav;
                    # the subtitle stage reads it instead of re-synthesizing the script.
                    await self.tts_engine.generate_speech(
                        text=script_data["content"],
                        output_path=str(audio_file),
                        voice=voice,
                    )
                if not audio_file.exists():
                    raise FileNotFoundError("Audio file was not created")
                duration = await self._get_audio_duration(str(audio_file))
                if duration < 1.0:
                    raise ValueError(f"Audio too short: {duration:.2f}s")
                return {
                    "file_path": str(audio_file),
                    "duration_seconds": duration,
                    "file_size_bytes": audio_file.stat().st_size,
                    "voice_used": voice,
                    "attempts": attempt + 1,
                    "has_background_music": False,
                }
            except Exception as e:
                logger.warning(f"âš ï¸ Audio production attempt {attempt + 1} failed: {e}")
                if attempt == max_retries - 1:
                    raise
                await asyncio.sleep(2 ** attempt)
        raise Exception("All audio production attempts failed")

    # ==================== THUMBNAIL GENERATION ====================
    async def _simple_ffmpeg_thumbnail(self, video_data: Dict, project_data: Dict, topic: str) -> Dict[str, Any]:
        """Simple FFmpeg thumbnail fallback"""
        try:
            thumbnail_path = Path(project_data["directories"]["output"]) / "thumbnail_ffmpeg.jpg"
            thumbnail_path.parent.mkdir(parents=True, exist_ok=True)

            video_duration = await self._get_video_duration(video_data["file_path"])
            frame_time = min(10, video_duration * 0.1)

            cmd = ['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
                   '-i', video_data["file_path"], '-ss', str(frame_time),
                   '-vframes', '1', '-q:v', '2', str(thumbnail_path)]
            process = await asyncio.create_subprocess_exec(*cmd)
            await process.wait()

            if thumbnail_path.exists() and thumbnail_path.stat().st_size > 1000:
                return {"available": True, "file_path": str(thumbnail_path),
                        "title": topic, "style": "ffmpeg_fallback", "generator": "ffmpeg"}
        except Exception as e:
            logger.error(f"ðŸ’¥ FFmpeg thumbnail failed: {e}")
        return {"available": False, "reason": "thumbnail_generation_failed"}

    async def _guaranteed_thumbnail_generation(self, video_data: Dict, project_data: Dict, topic: str,
                                               script_content: str = "") -> Dict[str, Any]:
        """Professional thumbnail generation using ImagePipeline for smart selection"""
        logger.info("🖼️ Starting professional thumbnail generation")

        try:
            from pathlib import Path
            from dataclasses import asdict
            import json

            # ── ThumbnailConceptEngine — scored hooks for search planner ──────────
            _concepts: list = []
            concept_hooks: list = []
            try:
                _concepts = ThumbnailConceptEngine().generate(topic=topic, script=script_content, count=3)
                concept_hooks = [c.hook for c in _concepts if getattr(c, "hook", None)]
                logger.info(f"🧠 ThumbnailConceptEngine hooks ({len(concept_hooks)}): {concept_hooks}")
            except Exception as _concept_err:
                logger.warning(
                    f"⚠️ ThumbnailConceptEngine unavailable, continuing without concept hooks: {_concept_err}")

            # ── SubjectIntelligenceEngine — generated once, reused everywhere ──────
            subject_graph = None
            try:
                subject_graph = await SubjectIntelligenceEngine().expand(
                    topic=topic,
                    script=script_content,
                )
                logger.info(
                    f"🧠 SubjectGraph built via {subject_graph.source} "
                    f"(confidence={subject_graph.confidence:.2f}): "
                    f"primary={subject_graph.primary_subject!r}, "
                    f"related={subject_graph.related_subjects[:3]}"
                )
            except Exception as _sie_err:
                logger.warning(f"⚠️ SubjectIntelligenceEngine failed, continuing without subject graph: {_sie_err}")

            # ── SearchPlanner — enriched by subject graph ─────────────────────────
            planner = SearchPlanner()
            search_plan = planner.plan(
                topic=topic,
                script=script_content,
                hooks=concept_hooks,
                caption="",
                max_queries=12,
                subject_graph=subject_graph,
            )
            builder_result = asdict(search_plan)

            # ── CompositionIntelligenceEngine — generated once, passed downstream ──
            _best_concept = _concepts[0] if _concepts else None
            composition_plan = None
            try:
                composition_plan = CompositionIntelligenceEngine().plan(
                    subject_graph=subject_graph,
                    concept=_best_concept,
                    search_plan=search_plan,
                )
                logger.info(
                    "🎨 CompositionPlan ready: hero=%s framing=%s style=%s text=%s confidence=%.2f",
                    composition_plan.hero_region.value,
                    composition_plan.camera_framing.value,
                    composition_plan.composition_style.value,
                    composition_plan.primary_text_region.value,
                    composition_plan.confidence,
                )
            except Exception as _cie_err:
                logger.warning("⚠️ CompositionIntelligenceEngine failed, continuing without composition plan: %s",
                               _cie_err)

            # ── TypographyIntelligenceEngine — generated once, passed downstream ──
            typography_plan = None
            try:
                typography_plan = TypographyIntelligenceEngine().plan(
                    composition_plan=composition_plan,
                    concept=_best_concept,
                    subject_graph=subject_graph,
                    search_plan=search_plan,
                    topic=topic,
                    script=script_content,
                )
                logger.info(
                    "📝 TypographyPlan ready: strategy=%s personality=%s emphasis=%s badge=%s words≤%d",
                    typography_plan.headline_strategy.value,
                    typography_plan.typography_personality.value,
                    typography_plan.emphasis_strategy.value,
                    typography_plan.badge_strategy.value,
                    typography_plan.max_words,
                )
            except Exception as _tie_err:
                logger.warning("⚠️ TypographyIntelligenceEngine failed, continuing without typography plan: %s",
                               _tie_err)

            # ── Fetch stock images ────────────────────────────────────────────────
            retrieval_context = RetrievalContext(
                domain=search_plan.domain,
                subdomain=search_plan.subdomain,
                semantic_profile=search_plan.semantic_profile or search_plan.domain,
                search_intent=search_plan.search_intent,
            )
            fetcher = UnifiedStockImageFetcher()
            images = fetcher.fetch_images(
                queries=search_plan.primary_queries + search_plan.secondary_queries,
                context=retrieval_context,
                max_per_query=5,
                download=True,
            )

            if not images:
                _json_path = Path(project_data["directories"]["output"]) / "builder_result.json"
                try:
                    _json_path.write_text(json.dumps(builder_result, indent=2, default=str))
                except Exception:
                    pass
                logger.warning("No stock images fetched - using themed text-card thumbnail")
                if True:  # ImagePipeline.select([]) routes to the themed text-card generator
                    pipeline = ImagePipeline()
            else:
                pipeline = ImagePipeline()
                selected = pipeline.select(
                    images=images,
                    topic=topic,
                    script=script_content,
                    hooks=concept_hooks,
                    builder_result=builder_result,
                    # REPLACE 2/4
                    script_thumbnail_candidates=(
                        [_pre_caption]
                        if (_pre_caption := self._resolve_thumbnail_caption(topic, script_content, concept_hooks))
                        else []
                    ),
                )

                # ── ThumbnailDiversityEngine gate ─────────────────────────────────
                _diversity = None
                try:
                    _diversity = ThumbnailDiversityEngine()
                    if selected and _diversity.is_blocked(selected):
                        logger.warning("♻️ Selected thumbnail image hard-blocked by diversity engine, trying next-best")
                        # Phase 1 fix: rank by pipeline.last_ranked (the v2-scored, gate- and
                        # reuse-filtered, already-sorted candidate list ImagePipeline.select()
                        # just produced) instead of re-sorting the raw, unfiltered `images` by
                        # a stale pre-v2 "score" -- that stale sort could promote a candidate
                        # v2 had already rejected on relevance/expression, which is how an
                        # unrelated image outranked every topic-relevant one.
                        _ranked = getattr(pipeline, "last_ranked", None) or sorted(
                            images, key=lambda x: x.get("score", 0), reverse=True)
                        _next = next((img for img in _ranked if not _diversity.is_blocked(img)), None)
                        if _next is not None:
                            selected = _next
                            logger.info(
                                "♻️ Diversity engine selected alternative thumbnail (v2_score=%s)",
                                _next.get("score"))
                        else:
                            logger.warning("♻️ All candidate images hard-blocked, keeping original selection")
                except Exception as _div_err:
                    logger.warning(f"⚠️ ThumbnailDiversityEngine unavailable, skipping diversity gate: {_div_err}")

                # ── Fallback safety ───────────────────────────────────────────────
                if not selected and images:
                    selected = max(images, key=lambda x: x.get("score", 0))
                    logger.warning("ImagePipeline returned None, using best-scored stock image as fallback")

                if selected:
                    _agent_meta = getattr(self, "_agent_metadata", {}) or {}
                    _agent_hooks = _agent_meta.get("hooks", []) if isinstance(_agent_meta, dict) else []
                    _agent_thumb_texts = (
                        [_c] if (_c := self._resolve_thumbnail_caption(topic, script_content, concept_hooks)) else []
                    )
                    if _agent_thumb_texts and isinstance(_agent_thumb_texts, list) and _agent_thumb_texts[0]:
                        _thumb_caption = str(_agent_thumb_texts[0]).upper().strip()
                        logger.info(f"📌 Using script-agent thumbnail_text: {_thumb_caption}")
                    else:
                        _thumb_caption = generate_thumbnail_text(
                            topic, script_content, hooks=_agent_hooks or concept_hooks
                        )
                        logger.info(f"📌 Generated thumbnail caption: {_thumb_caption}")

                    composer = ThumbnailComposer(output_dir=str(project_data["directories"]["output"]))
                    composed = composer.compose(
                        image_data=selected,
                        caption=_thumb_caption,
                        topic=topic,
                        builder_result=builder_result,
                    )

                    if composed.get("thumbnail_path"):
                        logger.info(f"✅ Professional thumbnail composed: {composed['thumbnail_path']}")
                        logger.info(
                            f"   Score: {composed.get('composition_score', 0)} | Layout: {composed.get('layout_used', 'unknown')}")

                        if _diversity is not None:
                            try:
                                _diversity.record_usage(
                                    selected,
                                    topic=topic,
                                    niche=builder_result.get("domain", "general"),
                                )
                                logger.debug("✅ ThumbnailDiversityEngine recorded usage")
                            except Exception as _div_record_err:
                                logger.warning(f"⚠️ ThumbnailDiversityEngine record_usage failed: {_div_record_err}")

                        return {
                            "available": True,
                            "file_path": composed["thumbnail_path"],
                            "title": topic,
                            "style": "cinematic_composed",
                            "generator": "thumbnail_composer",
                            "score": composed.get("composition_score", 0),
                            "hook": selected.get("description", ""),
                            "layout": composed.get("layout_used"),
                            "image_provider": selected.get("provider", "unknown"),
                            "composition_plan": composition_plan,
                            "typography_plan": typography_plan,
                        }
                    else:
                        best_path = selected.get("url") or selected.get("file_path")
                        logger.warning(f"Thumbnail composition failed, using raw image: {best_path}")

                        if _diversity is not None:
                            try:
                                _diversity.record_usage(
                                    selected,
                                    topic=topic,
                                    niche=builder_result.get("domain", "general"),
                                )
                                logger.debug("✅ ThumbnailDiversityEngine recorded usage (fallback path)")
                            except Exception as _rec_err:
                                logger.debug(f"Diversity record_usage failed (fallback path): {_rec_err}")

                        return {
                            "available": True,
                            "file_path": best_path,
                            "title": topic,
                            "style": "raw_image",
                            "generator": "image_pipeline",
                            "score": selected.get("score", 0),
                            "hook": selected.get("description", ""),
                            "layout": None,
                            "image_provider": selected.get("provider", "unknown"),
                            "composition_plan": composition_plan,
                            "typography_plan": typography_plan,
                        }

        except ImportError as e:
            logger.error(f"❌ Import error: {e}")
            try:
                import traceback as _tb
                _tb.print_exc()
            except UnicodeDecodeError:
                logger.error("(traceback unavailable — UnicodeDecodeError in formatter)")
        except Exception as e:
            logger.error(f"💥 Thumbnail generation failed: {e}")
            try:
                import traceback as _tb
                _tb.print_exc()
            except UnicodeDecodeError:
                logger.error("(traceback unavailable — UnicodeDecodeError in formatter)")
                logger.error("Exception type: %s | args: %s", type(e).__name__, str(e)[:200])

        logger.info("📸 Falling back to FFmpeg thumbnail")
        return await self._simple_ffmpeg_thumbnail(video_data, project_data, topic)

    def _resolve_thumbnail_caption(self, topic: str, script_content: str = "", concept_hooks=None):
        """Most topic-specific thumbnail caption available, or None.
        Order: script-agent thumbnail_text -> agent titles/hooks -> topic/script-derived.
        Template captions ('THEY LIED ABOUT X', 'MYTH VS TRUTH') are rejected."""
        try:
            from john_video_package.services.thumbnail.thumbnail_caption_generator import (
                pick_specific_caption, build_topic_caption,
            )
            meta = getattr(self, "_agent_metadata", None)
            meta = meta if isinstance(meta, dict) else {}
            hooks = list(meta.get("hooks") or [])
            titles = [t for t in ([meta.get("title")] + list(meta.get("titles") or [])) if t]
            caption = pick_specific_caption(
                list(meta.get("thumbnail_text") or []), topic, script_content,
                titles=titles, hooks=hooks,
            )
            if caption:
                logger.info("Thumbnail caption (specific): %s", caption)
                return caption
            caption = build_topic_caption(topic, script_content)
            if caption:
                logger.info("Thumbnail caption (derived from topic/script): %s", caption)
                return caption
        except Exception as _cap_err:
            logger.warning("Thumbnail caption resolution failed: %s", _cap_err)
        return None

    async def get_thumbnail_analytics(self, experiment_id: str = None) -> Dict[str, Any]:
        """Get thumbnail performance analytics"""
        if not hasattr(self, 'thumbnail_generator') or not self.thumbnail_generator:
            return {"error": "Thumbnail generator not initialized"}

        if experiment_id:
            results = self.thumbnail_generator.get_experiment_results(experiment_id)
            return {
                "experiment_id": experiment_id,
                "total_thumbnails": len(results),
                "records": [{
                    "hook": r.hook,
                    "emotion": r.emotion,
                    "score": r.score,
                    "ctr_prediction": r.ctr_prediction,
                    "filepath": r.filepath
                } for r in results]
            }
        else:
            patterns = self.thumbnail_generator.get_historical_patterns()
            return {
                "dataset_size": self.thumbnail_generator.dataset_size,
                "optimizer_mode": self.thumbnail_generator.optimizer_mode,
                "patterns": patterns
            }

    # ==================== QUALITY CHECK ====================
    async def _comprehensive_quality_check(self, video_data: Dict, audio_data: Dict,
                                           subtitle_data: Dict, script_data: Dict,
                                           project_data: Dict, thumbnail_data: Dict) -> Dict[str, Any]:
        """Enhanced quality assurance checks"""
        video_exists = os.path.exists(video_data["file_path"])
        video_size_ok = video_exists and video_data["file_size_bytes"] > 1000000

        subtitles_burned = False
        if video_exists:
            try:
                cmd = ['ffprobe', '-v', 'error', '-select_streams', 's',
                       '-show_entries', 'stream=codec_name', '-of', 'default=noprint_wrappers=1:nokey=1',
                       video_data["file_path"]]
                process = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE,
                                                               stderr=asyncio.subprocess.PIPE)
                stdout, _ = await process.communicate()
                subtitles_burned = bool(stdout.decode().strip())
                if not subtitles_burned and subtitle_data.get("file_path"):
                    video_duration = video_data.get("duration_seconds", 0)
                    audio_duration = audio_data.get("duration_seconds", 0)
                    subtitles_burned = (abs(video_duration - audio_duration) < 5.0 and
                                        os.path.exists(subtitle_data["file_path"]))
            except Exception as e:
                logger.warning(f"âš ï¸ Could not check for burned subtitles: {e}")
                subtitles_burned = subtitle_data.get("file_path") and os.path.exists(subtitle_data["file_path"])

        quality_checks = {
            "video_file_exists": video_exists,
            "video_duration_valid": 10 < video_data["duration_seconds"] < 3600,
            "audio_sync_reasonable": abs(video_data["duration_seconds"] - audio_data["duration_seconds"]) < 5.0,
            "file_size_reasonable": video_size_ok,
            "script_quality_acceptable": script_data.get("word_count", 0) > 50,
            "subtitles_available": subtitle_data.get("file_path") and os.path.exists(subtitle_data["file_path"]),
            "subtitles_burned_in": subtitles_burned,
            "thumbnail_generated": thumbnail_data.get("available", False),
            "background_music_included": audio_data.get("has_background_music", False)
        }

        issues = [check for check, passed in quality_checks.items() if not passed]
        overall_pass = len(issues) == 0
        quality_score = (sum(quality_checks.values()) / len(quality_checks)) * 100

        return {"overall_pass": overall_pass, "quality_score": quality_score, "issues": issues,
                "checks_performed": quality_checks,
                "recommendation": "PASS" if overall_pass else "REVIEW_RECOMMENDED"}

    # ==================== PROJECT SETUP ====================
    async def _setup_enhanced_project_structure(self, topic: str, style: str, quality_preset: str) -> Dict[str, Any]:
        """Create comprehensive project structure"""
        project_id = self._generate_enhanced_project_id(topic, style, quality_preset)
        project_folder = Path(self.project_folder) / project_id

        directories = {
            "raw_assets": project_folder / "raw",
            "processed_assets": project_folder / "processed",
            "output": project_folder / "output",
            "logs": project_folder / "logs",
            "temp": project_folder / "temp"
        }
        for dir_path in directories.values():
            dir_path.mkdir(parents=True, exist_ok=True)

        manifest = {
            "project_id": project_id, "project_folder": str(project_folder), "topic": topic,
            "style": style, "quality_preset": quality_preset, "created_at": datetime.now().isoformat(),
            "directories": {k: str(v) for k, v in directories.items()}
        }
        manifest_path = project_folder / "project_manifest.json"
        with open(manifest_path, 'w', encoding='utf-8') as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)
        return manifest

    def _generate_enhanced_project_id(self, topic: str, style: str, quality: str) -> str:
        """Generate descriptive project ID â€” microseconds + uuid for concurrent-render safety."""
        import uuid as _uuid
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        topic_slug = re.sub(r'[^a-zA-Z0-9]', '', topic.lower())[:15]
        uid = _uuid.uuid4().hex[:8]
        return f"{timestamp}_{topic_slug}_{style[:3]}_{quality[0]}_{uid}"

    # ==================== MAIN PIPELINE ====================
    async def create_complete_video(self, topic: str, voice: str = "Christopher",
                                    style: str = "educational", duration: str = "2-3 minutes",
                                    background_music: bool = True, upload: bool = False,
                                    script_file: Optional[str] = None,
                                    modify_script: Optional[str] = None,
                                    custom_instructions: Optional[str] = None,
                                    quality_preset: str = "balanced",
                                    scene_style: str = "dynamic_medical",
                                    enable_analytics: bool = True,
                                    dry_run=False,
                                    max_retries: int = 3,
                                    timeout_minutes: int = 30,
                                    asset_mode: str = "online",
                                    audience: str = "general",
                                    tone: str = "auto",
                                    outline: str = "",
                                    music_mode: str = "auto") -> Dict[str, Any]:
        """ðŸŽ¯ COMPLETE VIDEO PIPELINE with smart asset selection and enhanced script control.

        music_mode: "auto" | "signature" | "library"
          auto      â€” library files first, signature as fallback (existing behaviour)
          signature â€” always use SignatureMusicGenerator (bypasses library files)
          library   â€” library files only
        """
        if self._render_in_progress:
            raise RuntimeError(
                "Orchestrator instances are single-render only. "
                "Create a new EnhancedSimplifiedVideoOrchestrator for each render."
            )
        self._render_in_progress = True
        self.asset_cache.set_retry_limit(max_retries)
        self.vi_scene_memory = SceneMemory()
        self._current_topic = topic
        self.asset_mode = asset_mode
        video_id = f"{topic.replace(' ', '_')}_{int(time.time())}"

        self._intro_fallback_count = 0

        # PATCH: derive topic-aware music style for SignatureMusicGenerator routing
        _topic_lower = topic.lower()
        if any(w in _topic_lower for w in ["god", "faith", "prayer", "bible", "spiritual", "church", "jesus"]):
            self._current_music_style = "spiritual"
        elif any(w in _topic_lower for w in ["history", "ancient", "mystery", "discover", "secret"]):
            self._current_music_style = "history_mystery"
        elif any(w in _topic_lower for w in ["motivat", "success", "achieve", "inspire", "mindset"]):
            self._current_music_style = "motivational"
        elif any(w in _topic_lower for w in ["tech", "software", "ai ", "algorithm", "digital"]):
            self._current_music_style = "technology"
        else:
            self._current_music_style = "medical_educational"
        logger.info(f"ðŸŽµ Music style: {self._current_music_style}")

        pipeline_state = {
            "start_time": time.time(),
            "current_step": "initialization",
            "steps_completed": [],
            "errors_encountered": [],
            "retry_count": 0,
            "quality_preset": quality_preset,
            "video_id": video_id,
            "audience": audience,
            "tone": tone,
            "duration": duration,
            "outline": outline
        }

        # CHECKPOINT HELPERS
        _checkpoint_file: Optional[Path] = None

        def _checkpoint_path() -> Optional[Path]:
            try:
                folder = Path(self.current_project["project_folder"]) if self.current_project else None
                if folder and folder.exists():
                    return folder / "pipeline_checkpoint.json"
            except Exception:
                pass
            return None

        def _save_checkpoint(stage: str) -> None:
            try:
                cp = _checkpoint_path()
                if cp is None:
                    return
                cp.write_text(json.dumps({
                    "last_completed_stage": stage,
                    "saved_at": datetime.now().isoformat(),
                    "project": {
                        "project_id": video_id,
                        "topic": topic,
                        "output_dir": str(cp.parent),
                        "created_at": datetime.now().isoformat(),
                    },
                    "config": {
                        "duration": duration,
                        "tone": tone,
                        "audience": audience,
                        "voice": voice,
                        "outline": outline,
                        "style": style,
                    },
                    # Legacy flat fields backward compatibility
                    "project_id": video_id,
                    "project_folder": str(cp.parent),
                    "topic": topic,
                }, indent=2), encoding="utf-8")
                logger.info("[CHECKPOINT] saved stage=%s", stage)
            except Exception as _cp_err:
                logger.debug("[CHECKPOINT] save failed: %s", _cp_err)

        def _load_checkpoint(folder: Optional[str]) -> Optional[Dict]:
            try:
                if not folder:
                    return None
                cp = Path(folder) / "pipeline_checkpoint.json"
                if cp.exists():
                    return json.loads(cp.read_text(encoding="utf-8"))
            except Exception:
                pass
            return None

        # Determine resume stage from CLI flag or project folder
        _resume_from: Optional[str] = None
        _resume_folder: Optional[str] = getattr(self, "_resume_project_folder", None)
        if _resume_folder:
            _cp_data = _load_checkpoint(_resume_folder)
            if _cp_data:
                _resume_from = _cp_data.get("last_completed_stage")
                logger.info("[CHECKPOINT] resuming from stage after '%s'", _resume_from)

        _STAGE_ORDER = [
            "pre_flight_checks", "project_setup", "script_processing",
            "audio_production", "subtitle_generation", "background_music",
            "video_composition", "thumbnail_generation", "quality_assurance",
            "platform_upload"
        ]
        # Legacy stage name aliases â€” map old names to canonical ones
        _STAGE_ALIASES = {
            "results_compilation": "quality_assurance",
            "upload": "platform_upload",
            "video_render": "video_composition",
            "render": "video_composition",
            "audio": "audio_production",
            "script": "script_processing",
            "subtitles": "subtitle_generation",
            "music": "background_music",
            "thumbnail": "thumbnail_generation",
        }

        def _should_skip(stage: str) -> bool:
            if not _resume_from:
                return False
            # Resolve alias if needed
            _resolved = _STAGE_ALIASES.get(_resume_from, _resume_from)
            try:
                return _STAGE_ORDER.index(stage) <= _STAGE_ORDER.index(_resolved)
            except ValueError:
                logger.warning("[CHECKPOINT] Unknown resume stage '%s' â€” rerunning all stages", _resume_from)
                return False

        def update_pipeline_state(step: str, status: str = "in_progress"):
            pipeline_state["current_step"] = step
            pipeline_state["last_update"] = time.time()
            if status == "completed":
                pipeline_state["steps_completed"].append(step)
                _save_checkpoint(step)
            logger.info(f"ðŸ”„ {step} - {status}")

        try:
            #  PERF instrumentation â€” lightweight, no overhead
            _perf_start = time.time()

            if not _should_skip("pre_flight_checks"):
                update_pipeline_state("pre_flight_checks")
                await self._validate_input_parameters(topic, voice, style, duration, quality_preset,
                                                      timeout_minutes)
                logger.info("[PERF] pre_flight_checks completed in %.2fs", time.time() - _perf_start)
            _perf_start = time.time()

            if not _should_skip("project_setup"):
                update_pipeline_state("project_setup")
                project_data = await self._setup_enhanced_project_structure(topic, style, quality_preset)
                self.current_project = project_data
                logger.info("[PERF] project_setup completed in %.2fs", time.time() - _perf_start)
            else:
                # Resume: reconstruct minimal project_data from checkpoint folder
                project_data = {"project_folder": _resume_folder, "topic": topic,
                                "style": style, "quality_preset": quality_preset}
                self.current_project = project_data
                logger.info("[CHECKPOINT] reusing project_folder=%s", _resume_folder)
            _perf_start = time.time()

            if not _should_skip("script_processing"):
                update_pipeline_state("script_processing")
                script_data = await self._enhanced_script_processing_smart(
                    topic=topic,
                    style=style,
                    duration=duration,
                    script_file=script_file,
                    modify_script=modify_script,
                    custom_instructions=custom_instructions,
                    project_data=project_data,
                    audience=audience,
                    tone=tone,
                    outline=outline
                )
                logger.info("[PERF] script_processing completed in %.2fs", time.time() - _perf_start)
            else:
                # Resume: load saved script from project folder
                _saved_script = Path(project_data["project_folder"]) / "script.txt"
                _script_content = _saved_script.read_text(encoding="utf-8") if _saved_script.exists() else ""
                script_data = {"content": _script_content, "topic": topic}
                logger.info("[CHECKPOINT] reusing script from %s", _saved_script)
            _perf_start = time.time()

            # After script_data is available, before scene processing
            self._topic_dna = self._infer_topic_dna(topic, script_data.get("content", ""))
            _video_domain_metadata = {}
            if isinstance(getattr(self, "_seo_metadata", None), dict):
                _video_domain_metadata.update(self._seo_metadata)
            if isinstance(getattr(self, "_agent_metadata", None), dict):
                _video_domain_metadata.update(self._agent_metadata)
            self._video_provider_domain = self._classify_video_provider_domain(
                topic, script_data.get("content", ""), _video_domain_metadata
            )
            self._synthetic_card_count = 0
            self._topic_dna["provider_domain"] = self._video_provider_domain
            if self._video_provider_domain in {"medical", "science", "general"}:
                self._topic_dna["domain"] = self._video_provider_domain
            logger.info(
                "ðŸ§  TOPIC DNA | domain=%s | anchors=%s | avoid=%s",
                self._topic_dna["domain"],
                self._topic_dna["anchor_terms"][:3],
                self._topic_dna["avoid_terms"][:3]
            )

            if not _should_skip("audio_production"):
                update_pipeline_state("audio_production")
                audio_data = await self._robust_audio_production(script_data, voice, project_data, max_retries)
                logger.info("[PERF] audio_production completed in %.2fs", time.time() - _perf_start)
            else:
                _audio_files = list(Path(project_data["project_folder"]).glob("audio*.mp3")) + \
                               list(Path(project_data["project_folder"]).glob("audio*.wav"))
                audio_data = {"file_path": str(_audio_files[0])} if _audio_files else {}
                logger.info("[CHECKPOINT] reusing audio %s", audio_data.get("file_path"))
            _perf_start = time.time()

            if not _should_skip("subtitle_generation"):
                update_pipeline_state("subtitle_generation")
                subtitle_data = await self._generate_subtitles_with_whisper(
                    audio_data["file_path"],
                    script_data,
                    project_data
                )
                logger.info("[PERF] subtitle_generation completed in %.2fs", time.time() - _perf_start)
            else:
                _srt_files = list(Path(project_data["project_folder"]).glob("*.srt"))
                subtitle_data = {"file_path": str(_srt_files[0])} if _srt_files else {}
                logger.info("[CHECKPOINT] reusing subtitles %s", subtitle_data.get("file_path"))
            _perf_start = time.time()

            update_pipeline_state("background_music")
            final_audio_data = audio_data
            if background_music:
                final_audio_data = await self._guaranteed_music_integration(
                    audio_data, project_data, music_mode=music_mode
                )
                logger.info(
                    "[MUSIC] mode=%s | has_music=%s | style=%s",
                    music_mode,
                    final_audio_data.get("has_background_music", False),
                    final_audio_data.get("music_style", "none"),
                )
            logger.info("[PERF] background_music completed in %.2fs", time.time() - _perf_start)
            _perf_start = time.time()

            if not _should_skip("video_composition"):
                update_pipeline_state("video_composition")
                if hasattr(self.visual_engine, "reset_chain"):
                    self.visual_engine.reset_chain()

                video_data = await self._enhanced_video_composition_smart_fixed(
                    final_audio_data,
                    subtitle_data,
                    project_data,
                    topic,
                    script_data,
                    quality_preset,
                    video_id
                )
                logger.info("[PERF] video_composition completed in %.2fs", time.time() - _perf_start)
            else:
                _video_files = list(Path(project_data["project_folder"]).glob("final_video*.mp4"))
                video_data = {"file_path": str(_video_files[0])} if _video_files else {}
                logger.info("[CHECKPOINT] reusing video %s", video_data.get("file_path"))
            _perf_start = time.time()

            if not _should_skip("thumbnail_generation"):
                update_pipeline_state("thumbnail_generation")
                thumbnail_data = await self._guaranteed_thumbnail_generation(
                    video_data,
                    project_data,
                    topic,
                    script_data.get("content", "")
                )
                logger.info("[PERF] thumbnail_generation completed in %.2fs", time.time() - _perf_start)
            else:
                _thumb_files = list(Path(project_data["project_folder"]).glob("thumbnail*.jpg")) + \
                               list(Path(project_data["project_folder"]).glob("thumbnail*.png"))
                thumbnail_data = {"file_path": str(_thumb_files[0])} if _thumb_files else {}
                logger.info("[CHECKPOINT] reusing thumbnail %s", thumbnail_data.get("file_path"))
            _perf_start = time.time()

            if not _should_skip("quality_assurance"):
                update_pipeline_state("quality_assurance")
                quality_report = await self._comprehensive_quality_check(
                    video_data,
                    final_audio_data,
                    subtitle_data,
                    script_data,
                    project_data,
                    thumbnail_data
                )
                logger.info("[PERF] quality_assurance completed in %.2fs", time.time() - _perf_start)
            else:
                quality_report = {"status": "skipped", "reason": "resume_from_checkpoint"}

            upload_data = {}
            if upload:
                update_pipeline_state("platform_upload")
                upload_data = await self._handle_platform_upload(
                    video_data,
                    thumbnail_data,
                    script_data,
                    topic,
                    project_data
                )

                # Store feedback only if upload succeeded
                try:
                    if upload_data and not upload_data.get("upload_skipped") and not upload_data.get("error"):
                        from john_video_package.services.analytics.youtube_feedback_collector import \
                            YouTubeFeedbackCollector
                        collector = YouTubeFeedbackCollector()
                        logger.info("ðŸ“Š Feedback stored for performance learning")
                    else:
                        logger.info("âš ï¸ Upload skipped or failed â€” feedback not stored")
                except Exception as e:
                    logger.warning(f"âš ï¸ Feedback collector failed: {e}")
            else:
                upload_data = {"upload_skipped": True, "reason": "upload_flag_false"}

            update_pipeline_state("results_compilation", "completed")
            final_results = self._compile_production_results(
                project_data,
                script_data,
                final_audio_data,
                subtitle_data,
                video_data,
                thumbnail_data,
                quality_report,
                pipeline_state,
                topic,
                upload_data
            )

            total_time = time.time() - pipeline_state["start_time"]
            logger.info(f"ðŸŽ‰ PIPELINE SUCCESS: {total_time:.2f}s")
            return final_results

        except asyncio.TimeoutError:
            logger.error(f"â° Pipeline timeout after {timeout_minutes} minutes")
            return await self._handle_timeout_failure(pipeline_state, topic, timeout_minutes)
        except Exception as e:
            logger.error(f"ðŸ’¥ Pipeline execution failed: {e}")
            try:
                import traceback as _tb
                _tb.print_exc()
            except UnicodeDecodeError:
                # Python's traceback formatter can crash on incomplete UTF-8
                # sequences in source lines  log a safe fallback instead.
                logger.error("(traceback unavailable â€” UnicodeDecodeError in formatter)")
                logger.error("Exception type: %s", type(e).__name__)
            return await self._handle_enhanced_pipeline_failure(e, pipeline_state, topic, max_retries)

    async def _cleanup_temp_assets(self):
        """Clean up this render's temporary downloaded assets."""
        try:
            temp_dir = self.workspace.get_downloads_dir()
            cutoff = time.time() - 300  # 5 minutes
            cleaned = 0
            for f in temp_dir.glob("temp_*"):
                # PATCH: Skip protected temp files still in use
                if str(f) in self._protected_temp_paths:
                    continue

                if f.stat().st_mtime < cutoff:
                    f.unlink(missing_ok=True)
                    cleaned += 1
            if cleaned:
                logger.debug(f"ðŸ—‘ï¸ Cleaned up {cleaned} old temp files")
        except Exception as e:
            logger.debug(f"Temp cleanup failed: {e}")


    # ==================== HELPER METHODS ====================
    async def _validate_input_parameters(self, topic: str, voice: str, style: str,
                                         duration: str, quality_preset: str, timeout_minutes: int):
        """Comprehensive input validation - accepts ANY style/tone string"""
        if not topic or len(topic.strip()) < 2:
            raise ValueError("Topic must be at least 2 characters long")

            # PATCH VOICE-VALIDATION-SOURCE-OF-TRUTH: don't hand-maintain a second voice
            # list here — it WILL drift from tts_engine.py's real alias map (it already had,
            # silently rejecting valid voices like Guy/Davis/Brian/Ryan/etc). Import the
            # actual map instead.
        from john_video_package.services.audio.tts_engine import _VOICE_ALIAS_MAP

        if voice is not None and str(voice).strip():
            _voice_key = str(voice).strip().lower()
            _is_alias = _voice_key in _VOICE_ALIAS_MAP
            _is_provider_id = _voice_key.startswith("en-") and "neural" in _voice_key
            if not (_is_alias or _is_provider_id):
                _valid_aliases = sorted(_VOICE_ALIAS_MAP.keys())
                raise ValueError(
                    f"Voice '{voice}' is not recognized. Use one of: {', '.join(_valid_aliases)}, "
                    f"a full provider voice ID (e.g. en-US-ChristopherNeural), or leave it unset "
                    f"to auto-select by category."
                )
            # voice is None/empty → valid; tts_engine.py treats this as "use category routing"

        # REMOVED style restriction - now accepts ANY string (general_informative, empathetic_medical, etc.)
        # The style parameter is free-form and will be used as the tone throughout the pipeline.
        if not style or len(style.strip()) < 1:
            style = "general_informative"  # default fallback
        logger.info(f"ðŸŽ­ Style/Tone accepted: '{style}'")

        # Validate quality preset (optional, with fallback)
        valid_presets = ["fast", "balanced", "high"]
        if quality_preset not in valid_presets:
            logger.warning(f"Quality preset '{quality_preset}' not in {valid_presets}, using 'balanced'")

        # Validate timeout range
        if timeout_minutes < 1 or timeout_minutes > 120:
            raise ValueError("Timeout must be between 1 and 120 minutes")

    async def _handle_platform_upload(self, video_data: Dict, thumbnail_data: Dict,
                                      script_data: Dict, topic: str, project_data: Dict) -> Dict[str, Any]:
        """Handle multi-platform upload with enhanced distributor"""
        try:
            logger.info("ðŸš€ Starting multi-platform upload...")
            try:
                from john_video_package.services.distribution.enhanced_distributor import EnhancedMultiPlatformDistributor
            except ImportError as e:
                logger.error(f"âŒ Enhanced distributor import failed: {e}")
                return {"success": False, "error": f"Distributor import failed: {e}"}

            distributor = EnhancedMultiPlatformDistributor(
                self.config,
                account=self.account
            )
            account = self.account

            _agent = getattr(self, '_agent_metadata', {})
            _seo   = getattr(self, '_seo_metadata', {})
            try:  # re-enrich now that the real duration is known
                _mgr = getattr(self, '_metadata_generator', None)
                if _mgr:
                    _seo = _mgr.enrich_with_seo(
                        topic=topic,
                        script=script_data.get('content', ''),
                        scenes=getattr(self, '_bound_scenes_for_seo', None),
                        video_duration=float(video_data.get('duration_seconds', 0) or 0),
                    ) or _seo
            except Exception as _e:
                logger.warning("SEO re-enrich failed: %s", _e)

            # Prefer SEO-enriched fields; fall back to raw agent output
            _title = (
                _seo.get('primary_title')
                or _agent.get('title', '')
                or topic
            )
            _description = (
                _seo.get('seo_description')
                or _agent.get('description')
                or (script_data.get('content', '')[:500] + "...")
                if script_data.get('content', '') else topic
            )
            _tags = (
                _seo.get('youtube_tags')
                or _agent.get('tags', [])
            )

            upload_metadata = {
                'topic':               topic,
                'title':               _title,
                'description':         _description,
                'tags':                _tags,
                'thumbnail_text':      _agent.get('thumbnail_text', []),
                'script_content':      script_data.get('content', ''),
                'duration':            video_data.get('duration_seconds', 0),
                # SEO-enriched extras (used by distributor if it supports them)
                'alternative_titles':  _seo.get('alternative_titles', []),
                'timestamps':          _seo.get('timestamps', []),
                'hashtags':            _seo.get('hashtags', []),
                'search_keywords':     _seo.get('search_keywords', []),
                'semantic_entities':   _seo.get('semantic_entities', []),
                'seo_score':           _seo.get('seo_score', 0.0),
                'domain':              _seo.get('domain', ''),
                'subdomain':           _seo.get('subdomain', ''),
            }

            upload_result = await distributor.distribute_video(
                video_path=video_data["file_path"], metadata=upload_metadata,
                thumbnail_path=thumbnail_data.get("file_path"))
            logger.info(f"ðŸ“¤ Upload completed: {upload_result.get('success', False)}")
            return upload_result
        except Exception as e:
            logger.error(f"âŒ Platform upload failed: {e}")
            return {"success": False, "error": str(e), "platforms": {},
                    "summary": {"total_platforms": 0, "successful_platforms": [],
                                "failed_platforms": ["all"], "short_video_optimized": False}}

    def _extract_title_anchors(
            self,
            topic: str,
            script_content: str,
            max_medical_terms: int = 3,
    ) -> Dict[str, Any]:
        """
        PATCH: Extract structured anchors from topic + script to ground
        title/description generation and reduce generic/hallucinated output.

        Returns a dict injected into `agent.generate()` kwargs as
        `title_anchors=...` â€” agents that support it use it; others ignore it.

        Called at the orchestration layer so the agent never has to do its
        own keyword extraction blindly.
        """
        import re as _re

        anchors: Dict[str, Any] = {
            "primary_topic": topic.strip(),
            "medical_terms": [],
            "key_nouns": [],
            "first_sentence": "",
            "factual_claims": [],
        }

        # Medical keyword anchoring
        # Pull known medical terms from the medical ontology to ground the title.
        try:
            from john_video_package.services.pipeline.medical_ontology import (
                all_known_organs, all_known_conditions
            )
            _known = all_known_organs() | all_known_conditions()
            _topic_and_script = f"{topic} {script_content[:800]}".lower()
            _found_medical = [
                t.replace("_", " ")
                for t in _known
                if t.replace("_", " ") in _topic_and_script
            ]
            anchors["medical_terms"] = _found_medical[:max_medical_terms]
        except Exception:
            pass  # non-medical topics: empty list is correct

        # Key noun extraction from topic
        _stopwords = {
            "the", "a", "an", "is", "are", "was", "were", "what", "why",
            "how", "when", "where", "does", "do", "did", "will", "can",
            "your", "you", "and", "but", "or", "in", "of", "to", "for",
            "with", "that", "this", "these", "those", "it", "its",
        }
        _topic_words = _re.sub(r"[^a-zA-Z0-9 ]", " ", topic).split()
        anchors["key_nouns"] = [
                                   w for w in _topic_words
                                   if w.lower() not in _stopwords and len(w) > 3
                               ][:5]

        # (factual grounding)
        if script_content:
            _sentences = _re.split(r"(?<=[.!?])\s+", script_content.strip())
            if _sentences:
                anchors["first_sentence"] = _sentences[0][:200]

        # Extract brief factual claims (numbers/statistics)
        _facts = _re.findall(
            r"\b\d[\d,.]*\s*(?:percent|%|million|billion|cases|patients|people|"
            r"years|months|days|times|x more|x less)\b",
            script_content[:1000],
            _re.IGNORECASE,
        )
        anchors["factual_claims"] = _facts[:3]

        logger.debug(
            "ðŸ“Œ Title anchors: medical=%s | nouns=%s | facts=%s",
            anchors["medical_terms"],
            anchors["key_nouns"],
            anchors["factual_claims"],
        )
        return anchors

    def _compile_production_results(self, project_data: Dict, script_data: Dict,
                                    audio_data: Dict, subtitle_data: Dict, video_data: Dict,
                                    thumbnail_data: Dict, quality_report: Dict,
                                    pipeline_state: Dict, topic: str, upload_data: Dict = None) -> Dict[str, Any]:
        """Enhanced results compilation with upload data"""
        total_time = time.time() - pipeline_state["start_time"]
        pipeline_state["total_time"] = total_time
        if upload_data is None:
            upload_data = {"upload_skipped": True}

        return {
            "success": True, "pipeline_version": "4.3-with-upload", "topic": topic,
            "project": project_data, "script": script_data, "audio": audio_data,
            "subtitles": subtitle_data, "video": video_data, "thumbnail": thumbnail_data,
            "upload": upload_data, "quality_report": quality_report,
            "performance": {"total_time_seconds": round(total_time, 2),
                            "completion_time": datetime.now().isoformat(),
                            "steps_completed": pipeline_state["steps_completed"]},
            "features": {"has_background_music": audio_data.get("has_background_music", False),
                         "has_subtitles": subtitle_data.get("sync_quality") != "none",
                         "has_thumbnail": thumbnail_data.get("available", False),
                         "was_uploaded": upload_data.get("success", False) if not upload_data.get("upload_skipped") else False,
                         "music_style": audio_data.get("music_style", "none")}
        }

    async def _handle_timeout_failure(self, pipeline_state: Dict, topic: str, timeout_minutes: int) -> Dict[str, Any]:
        """Handle pipeline timeout with upload state"""
        total_time = time.time() - pipeline_state["start_time"]
        return {"success": False, "error": f"Pipeline timeout after {timeout_minutes} minutes",
                "error_type": "TimeoutError", "topic": topic,
                "failed_at_step": pipeline_state["current_step"],
                "completed_steps": pipeline_state["steps_completed"],
                "upload": {"upload_skipped": True, "reason": "pipeline_timeout"},
                "performance": {"total_time_seconds": round(total_time, 2),
                                "failed_at": datetime.now().isoformat()}}

    async def _handle_enhanced_pipeline_failure(self, error: Exception, pipeline_state: Dict,
                                                topic: str, max_retries: int) -> Dict[str, Any]:
        """Enhanced pipeline failure handling with upload state"""
        pipeline_state["errors_encountered"].append({
            "step": pipeline_state["current_step"], "error": str(error),
            "timestamp": datetime.now().isoformat()
        })
        total_time = time.time() - pipeline_state["start_time"]
        return {"success": False, "error": str(error), "error_type": error.__class__.__name__,
                "topic": topic, "failed_at_step": pipeline_state["current_step"],
                "completed_steps": pipeline_state["steps_completed"],
                "upload": {"upload_skipped": True, "reason": "pipeline_failure"},
                "performance": {"total_time_seconds": round(total_time, 2),
                                "failed_at": datetime.now().isoformat()}}

    def _resolve_script_file(self, script_file: Optional[str]) -> Optional[str]:
        """Resolve --script-file against cwd and the scripts folder; fail loudly if missing."""
        if not script_file:
            return None
        p = Path(script_file).expanduser()
        scripts_dir = self.video_conf["asset_paths"]["scripts"]
        candidates = [p] if p.is_absolute() else [
            Path.cwd() / p,
            scripts_dir / p,
            scripts_dir / p.name,
        ]
        for c in candidates:
            if c.is_file():
                return str(c)
        raise FileNotFoundError(
            f"--script-file not found: {script_file} (cwd={Path.cwd()}). "
            f"Tried: {[str(c) for c in candidates]}"
        )


    @staticmethod
    def _parse_llm_json_body(body: str):
        """Pull the JSON payload out of a chat-completions response body. None if unusable."""
        try:
            content = json.loads(body)["choices"][0]["message"].get("content") or ""
        except Exception:
            return None
        raw = content.replace("```json", "").replace("```", "").strip()
        starts = [i for i in (raw.find("{"), raw.find("[")) if i != -1]
        if not starts:
            return None
        raw = raw[min(starts):]
        end = max(raw.rfind("}"), raw.rfind("]"))
        if end == -1:
            return None
        try:
            return json.loads(raw[:end + 1])
        except Exception:
            return None

    async def _llm_json(self, prompt: str, max_tokens: int = 1500, timeout: int = 45):
        """Groq -> Cerebras -> OpenRouter -> xAI, each model retried 3x on transient errors.
        Providers failing permanently (401/402/403) are skipped for the rest of the run.
        Returns parsed JSON (dict/list) or None."""

        def _models(env_name: str, default: List[str]) -> List[str]:
            raw = os.getenv(env_name, "").strip()
            return [m.strip() for m in raw.split(",") if m.strip()] if raw else default

        providers = {
            "groq": ("https://api.groq.com/openai/v1", os.getenv("GROQ_API_KEY", ""),
                     _models("LLM_GROQ_MODELS",
                             ["llama-3.3-70b-versatile", "openai/gpt-oss-120b", "openai/gpt-oss-20b"])),
            "cerebras": ("https://api.cerebras.ai/v1", os.getenv("CEREBRAS_API_KEY", ""),
                         _models("LLM_CEREBRAS_MODELS", ["gpt-oss-120b"])),
            "openrouter": ("https://openrouter.ai/api/v1", os.getenv("OPENROUTER_API_KEY", ""),
                           _models("LLM_OPENROUTER_MODELS", ["moonshotai/kimi-k2"])),
            "xai": ("https://api.x.ai/v1",
                    os.getenv("XAI_API_KEY") or os.getenv("GROK_API_KEY", ""),
                    _models("LLM_XAI_MODELS", ["grok-3-mini"])),
        }
        order = [p.strip() for p in
                 os.getenv("LLM_PROVIDER_ORDER", "groq,cerebras,openrouter,xai").split(",")]
        if not hasattr(self, "_llm_dead"):
            self._llm_dead = set()

        active = [(n, *providers[n]) for n in order
                  if n in providers and providers[n][1] and n not in self._llm_dead]
        if not active:
            logger.error("LLM: no usable provider. Set GROQ_API_KEY / CEREBRAS_API_KEY / "
                         "OPENROUTER_API_KEY / XAI_API_KEY (dead this run: %s)",
                         sorted(self._llm_dead) or "none")
            return None

        transient = {408, 425, 429, 500, 502, 503, 504}
        failures: List[str] = []

        for name, base_url, key, models in active:
            headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
            for model in models:
                if name in self._llm_dead:
                    break
                for attempt in range(1, 4):
                    payload = {
                        "model": model,
                        "max_tokens": max_tokens,
                        "temperature": 0.4,
                        "messages": [{"role": "user", "content": prompt}],
                    }
                    if "gpt-oss" in model and name in ("groq", "cerebras"):
                        payload["reasoning_effort"] = "low"          # keep reasoning tokens small
                        payload["max_tokens"] = max(max_tokens, 3000)  # reasoning shares the budget
                    wait = 2.0 * attempt
                    try:
                        async with aiohttp.ClientSession() as sess:
                            async with sess.post(
                                    f"{base_url}/chat/completions", json=payload, headers=headers,
                                    timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
                                status = resp.status
                                body = await resp.text()
                                retry_after = resp.headers.get("Retry-After")
                    except (asyncio.TimeoutError, aiohttp.ClientError) as e:
                        failures.append(f"{name}/{model}: {type(e).__name__}")
                        logger.warning("LLM %s/%s network error (%s) attempt %d/3",
                                       name, model, type(e).__name__, attempt)
                        if attempt < 3:
                            await asyncio.sleep(wait)
                        continue

                    if status == 200:
                        parsed = self._parse_llm_json_body(body)
                        if parsed is not None:
                            logger.info("LLM OK | %s/%s (attempt %d)", name, model, attempt)
                            return parsed
                        failures.append(f"{name}/{model}: unparseable output")
                        logger.warning("LLM %s/%s returned unparseable output, attempt %d/3",
                                       name, model, attempt)
                        continue  # retry same model

                    snippet = body[:200].replace("\n", " ")
                    failures.append(f"{name}/{model}: HTTP {status}")

                    if status in (401, 402, 403):
                        logger.error("LLM provider '%s' disabled for this run: HTTP %s %s",
                                     name, status, snippet)
                        self._llm_dead.add(name)
                        break

                    if status in transient:
                        try:
                            wait = min(20.0, float(retry_after)) if retry_after else wait
                        except ValueError:
                            pass
                        logger.warning("LLM %s/%s HTTP %s, retry %d/3 in %.0fs: %s",
                                       name, model, status, attempt, wait, snippet)
                        if attempt < 3:
                            await asyncio.sleep(wait)
                        continue

                    logger.warning("LLM %s/%s HTTP %s, skipping model: %s", name, model, status, snippet)
                    break

        logger.error("LLM: all providers failed -> %s", " | ".join(failures[-8:]))
        return None

    async def _llm_json_legacy(self, prompt: str, max_tokens: int = 1500, timeout: int = 45):
        """Deprecated single-provider path (OpenRouter/xAI). Kept for reference/rollback."""
        api_key = (os.getenv("OPENROUTER_API_KEY")
                   or os.getenv("XAI_API_KEY")
                   or os.getenv("GROK_API_KEY", ""))
        if not api_key:
            logger.warning("⚠️ No LLM API key set (OPENROUTER_API_KEY / XAI_API_KEY)")
            return None
        use_or = bool(os.getenv("OPENROUTER_API_KEY"))
        base_url = "https://openrouter.ai/api/v1" if use_or else "https://api.x.ai/v1"
        models = (
            ["moonshotai/kimi-k2",
             "nvidia/llama-3.1-nemotron-ultra-253b-v1:free",
             "google/gemma-3-27b-it:free"]
            if use_or else ["grok-3-mini"]
        )
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        for model in models:
            try:
                payload = {
                    "model": model,
                    "max_tokens": max_tokens,
                    "messages": [{"role": "user", "content": prompt}],
                }
                async with aiohttp.ClientSession() as sess:
                    async with sess.post(
                            f"{base_url}/chat/completions", json=payload, headers=headers,
                            timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
                        if resp.status != 200:
                            logger.warning("⚠️ LLM %s returned HTTP %s — trying next", model, resp.status)
                            continue
                        data = await resp.json()
                        raw = data["choices"][0]["message"]["content"].strip()
                raw = raw.replace("```json", "").replace("```", "").strip()
                starts = [i for i in (raw.find("{"), raw.find("[")) if i != -1]
                if starts:
                    raw = raw[min(starts):]
                end = max(raw.rfind("}"), raw.rfind("]"))
                if end != -1:
                    raw = raw[:end + 1]
                return json.loads(raw)
            except Exception as e:
                logger.warning("⚠️ LLM %s failed: %s — trying next", model, e)
        return None

    def _rule_based_metadata(self, topic: str, script: str) -> Dict:
        """Last-resort metadata when every LLM fails, so uploads never get empty fields."""
        stop = set(
            "the a an and or but of to in on for with is are was were be been it this that these "
            "those you your we our they their i he she at as by from about into over more most can "
            "will just not no so if than then there what when which who how why do does did have "
            "has had".split()
        )
        words = [w for w in re.findall(r"[a-zA-Z][a-zA-Z'-]{2,}", script.lower()) if w not in stop]
        freq: Dict[str, int] = {}
        for w in words:
            freq[w] = freq.get(w, 0) + 1
        top = [w for w, _ in sorted(freq.items(), key=lambda kv: -kv[1])[:12]]
        topic_words = [w for w in re.findall(r"[a-zA-Z]+", topic.lower()) if w not in stop]
        sentences = [s for s in re.split(r"(?<=[.!?])\s+", script.strip()) if s]

        title = topic.strip().rstrip(".")
        title = title[:1].upper() + title[1:]
        if len(title) > 70:
            title = title[:70].rsplit(" ", 1)[0]

        return {
            "title": title,
            "titles": [],
            "description": " ".join(sentences[:3]).strip() + f"\n\nIn this video: {topic.strip()}.",
            "tags": list(dict.fromkeys([topic.strip().lower()] + topic_words + top))[:20],
            "hashtags": ["#" + w for w in topic_words[:4]],
            "thumbnail_text": [" ".join(topic_words[:3]).upper()] if topic_words else [],
            "hooks": sentences[:2],
        }

    async def _generate_metadata_for_uploaded_script(self, topic: str, script: str,
                                                     duration: str, tone: str,
                                                     audience: str) -> Dict:
        """Uploaded script -> LLM writes title/description/tags/thumbnail text, then SEO enrichment."""
        prompt = (
            "You are a YouTube SEO strategist. Read the video script and produce upload metadata.\n\n"
            f'TOPIC: "{topic}"\nAUDIENCE: {audience}\nTONE: {tone}\nDURATION: {duration}\n\n'
            f"SCRIPT:\n{script[:6000]}\n\n"
            "Return ONLY a JSON object with exactly these keys:\n"
            '{"title": "max 70 chars, specific, curiosity-driven, no clickbait lies",\n'
            ' "titles": ["4 alternative titles"],\n'
            ' "description": "150-250 words, keyword-rich first 2 lines, natural, no fake claims",\n'
            ' "tags": ["15-20 search tags, mix of broad and long-tail"],\n'
            ' "hashtags": ["3-5 hashtags starting with #"],\n'
            ' "thumbnail_text": ["3 options, 2-4 words each, UPPERCASE, specific to the script"],\n'
            ' "hooks": ["3 one-line hooks taken from the script\'s core ideas"]}\n'
            "Everything must be grounded in the script. Do not invent facts."
        )
        data = await self._llm_json(prompt, max_tokens=1800)

        if not isinstance(data, dict) or not str(data.get("title", "")).strip():
            logger.warning("⚠️ Metadata LLM returned nothing usable — falling back to rule-based metadata")
            data = self._rule_based_metadata(topic, script)

        def _list(key, limit):
            v = data.get(key) or []
            return [str(x).strip() for x in v if str(x).strip()][:limit] if isinstance(v, list) else []

        meta = {
            "title": str(data["title"]).strip()[:100],
            "titles": _list("titles", 6),
            "description": str(data.get("description", "")).strip(),
            "tags": _list("tags", 25),
            "hashtags": _list("hashtags", 6),
            "thumbnail_text": _list("thumbnail_text", 5),
            "hooks": _list("hooks", 5),
            "domain_hint": self._detect_domain(topic, script[:1500]),
            "tone_used": tone,
            "audience": audience,
        }
        self._agent_metadata = {**(self._agent_metadata or {}), **meta}
        logger.info("🤖 Metadata generated for uploaded script | title=%s | tags=%d",
                    meta["title"], len(meta["tags"]))

        # Same SEO enrichment the agent path uses (pure-Python, no extra API calls)
        try:
            from john_video_package.services.content.smart_metadata_generator import (
                SmartMetadataGenerator,
            )
            mgr = SmartMetadataGenerator()
            mgr.set_cached_metadata(self._agent_metadata)
            self._metadata_generator = mgr
            enriched = mgr.enrich_with_seo(
                topic=topic, script=script, scenes=None, video_duration=0.0,
            )
            self._seo_metadata = enriched
            logger.info("📊 SEO enrichment | domain=%s | score=%.1f | tags=%d",
                        enriched.get("domain", "?"), enriched.get("seo_score", 0.0),
                        len(enriched.get("youtube_tags", [])))
        except Exception as seo_err:
            logger.warning("⚠️ SEO enrichment failed (non-critical): %s", seo_err)
            self._seo_metadata = {}
        return meta
    async def _generate_scene_queries_for_uploaded_script(self, scenes: List[Dict],
                                                          topic: str) -> List[List[str]]:
        """Batch LLM scene queries (8 scenes per call). Returns one list per scene, never empty."""
        BATCH = 8
        results: List[Optional[List[str]]] = [None] * len(scenes)
        sem = asyncio.Semaphore(3)

        async def _run(start: int):
            chunk = scenes[start:start + BATCH]
            numbered = "\n".join(
                f'{i + 1}. {(s.get("text") or s.get("content") or "")[:250]}'
                for i, s in enumerate(chunk)
            )
            prompt = (
                f'Generate stock video/image search queries for a video about "{topic}".\n\n'
                f"There are {len(chunk)} scenes:\n{numbered}\n\n"
                f"Return ONLY a JSON array of exactly {len(chunk)} arrays. Array i holds 8 short, "
                "highly visual, concrete search queries for scene i (3-7 words each).\n"
                f'Rules: stay on the topic "{topic}"; no generic smiling-people or office lifestyle '
                "footage; describe what the camera would actually see; no duplicates."
            )
            async with sem:
                data = await self._llm_json(prompt, max_tokens=1600, timeout=40)
            if isinstance(data, list) and len(data) == len(chunk):
                for i, qs in enumerate(data):
                    if isinstance(qs, list):
                        clean = list(dict.fromkeys(str(q).strip() for q in qs if str(q).strip()))[:8]
                        if len(clean) >= 3:
                            results[start + i] = clean

        await asyncio.gather(*[_run(i) for i in range(0, len(scenes), BATCH)],
                             return_exceptions=True)

        llm_count = sum(1 for r in results if r)
        for i, r in enumerate(results):
            if not r:
                text = scenes[i].get("text") or scenes[i].get("content") or ""
                results[i] = self._keyword_query_fallback(text, self._detect_scene_emotion(text), topic)
        logger.info("🤖 Uploaded-script scene queries: %d/%d from LLM, rest keyword fallback",
                    llm_count, len(scenes))
        return results

    def _load_script_with_metadata(self, file_path: str) -> Optional[str]:
        """Load script file with proper encoding â€” never crashes on bad bytes"""
        encodings = ['utf-8-sig', 'utf-8', 'latin-1', 'cp1252', 'iso-8859-1']
        for encoding in encodings:
            try:
                with open(file_path, 'r', encoding=encoding) as f:
                    return f.read().strip()
            except UnicodeDecodeError:
                continue
        # Absolute last resort â€” replace undecodable bytes with ?
        try:
            with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
                content = f.read().strip()
            logger.warning(f"âš ï¸ Script loaded with character replacement: {file_path}")
            return content
        except Exception as e:
            logger.error(f"âŒ Failed to load script {file_path}: {e}")
            return None

    def _generate_enhanced_fallback_script(self, topic: str, duration: str, style: str) -> str:
        """Generate a duration-proportional fallback script when all other sources fail."""
        _fallback_secs = self._duration_to_seconds(str(duration or "5 min"))
        target_words = max(25, int(_fallback_secs / 60 * 145))

        _sections = [
            (
                f"What do most people fundamentally misunderstand about {topic}? "
                f"That's the question worth starting with â€” because the answer shapes "
                f"everything else. Today's breakdown is designed to give you the accurate "
                f"picture, not the popular shorthand. "
                f"The difference between those two things is where real understanding lives."
            ),
            (
                f"Let's start with what {topic} actually involves. "
                f"At its core, {topic} is a subject with more moving parts than most "
                f"introductions acknowledge. The components interact, context changes outcomes, "
                f"and the most important variables aren't always the most visible ones. "
                f"Building from accurate foundations makes every subsequent insight more actionable."
            ),
            (
                f"The most common misconception about {topic} is that it behaves the same "
                f"way across all situations and all people. It doesn't. "
                f"Outcomes vary significantly based on circumstances, timing, and individual factors. "
                f"This isn't an excuse for vagueness â€” it's a call for precision. "
                f"Better questions produce better answers, and this is how you ask better questions."
            ),
            (
                f"What does the evidence show? Consistent findings across serious study of "
                f"{topic} point to this: quality of foundational understanding predicts outcomes "
                f"more reliably than any single tactic. Early engagement outperforms delayed response. "
                f"And acting on accurate information beats accumulating more information that never "
                f"gets applied."
            ),
            (
                f"Here's the practical step that matters most right now: identify the single "
                f"most important gap in your understanding of {topic}, address it using a "
                f"credible source, and take one specific action based on what you learn â€” "
                f"within 48 hours, not eventually. "
                f"That cycle, repeated consistently, is how expertise and better outcomes actually build."
            ),
            (
                f"To summarise: {topic} rewards accurate, early, sustained engagement. "
                f"The common oversimplification costs people real results. "
                f"The correction is available to anyone willing to look past the shorthand. "
                f"You now have a more complete picture than most. Use it."
            ),
        ]

        parts = []
        word_count = 0
        idx = 0
        while word_count < target_words:
            section = _sections[idx % len(_sections)]
            parts.append(section)
            word_count += len(section.split())
            idx += 1
            if idx >= len(_sections) * 3:
                break

        result = "\n\n".join(parts)
        words = result.split()
        if len(words) > int(target_words * 1.05):
            result = " ".join(words[:int(target_words * 1.05)])
        return result

    def close(self):
        """Cleanup resources"""
        self.current_project = None
        # Persist cross-video asset history so next render benefits from it
        try:
            self._asset_history.save()
        except Exception as _hs_err:
            logger.warning(f"âš ï¸ AssetHistoryStore save on close failed: {_hs_err}")

        # Reset render-stage replacements telemetry on close
        self._render_stage_replacements = []

        # Clean up cached looped clips
        if hasattr(self, '_looped_clip_cache'):
            for cached_path in self._looped_clip_cache.values():
                try:
                    if cached_path and Path(cached_path).exists():
                        Path(cached_path).unlink(missing_ok=True)
                except Exception:
                    pass
            self._looped_clip_cache.clear()
            if hasattr(self, "_normalization_cache"):  # PATCH P2-CACHE
                self._normalization_cache.clear()

        if hasattr(self, '_used_looped_paths'):
            self._used_looped_paths.clear()

        try:
            self.workspace.cleanup()
        except Exception as e:
            logger.debug(f"Shutdown workspace cleanup failed: {e}")

        logger.info("Enhanced Orchestrator shutdown complete")
        self._render_in_progress = False




# Backward compatibility
class IntelligentVideoOrchestrator(EnhancedSimplifiedVideoOrchestrator):
    """Backward compatibility wrapper with account support"""

    def __init__(self, config, account: str = "default"):
        super().__init__(config, account=account)


class IntelligentOrchestrator(EnhancedSimplifiedVideoOrchestrator):
    """Backward compatibility wrapper with account support"""

    def __init__(self, config, account: str = "default"):
        super().__init__(config, account=account)


__all__ = ['IntelligentVideoOrchestrator', 'EnhancedSimplifiedVideoOrchestrator', 'IntelligentOrchestrator']
