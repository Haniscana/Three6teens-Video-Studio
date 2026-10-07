"""
Asset Selector - Fetches and scores assets from Pexels, Pixabay, and Unsplash.
KEY  Anatomical keyword detection forces precise medical search queries
         so "placenta" never returns a "brain" image.
"""

import asyncio
import logging
import os
import re
import urllib.parse
import aiohttp
import time
from pathlib import Path
from typing import Dict, List, Optional,Any



logger = logging.getLogger(__name__)
try:
    from .media_classifier import classify_assets
except ImportError:
    from media_classifier import classify_assets

try:
    from intelligent_orchestrator import GenderDetector
except ImportError:
    class GenderDetector:  # ← Class at module level (0 indentation)
        female_keywords = [
            # Original
            "uterus", "vagina", "pregnancy", "pregnant", "woman", "female", "girl",
            "eclampsia", "preeclampsia", "antenatal", "maternal", "cervix", "ovary",
            # Additional anatomy & reproductive system
            "fallopian tube", "oviduct", "endometrium", "myometrium", "perineum",
            "vulva", "labia", "clitoris", "hymen", "fimbriae", "corpus luteum",
            "follicle", "oocyte", "egg cell", "ovulation", "menstruation", "menses",
            "period", "endometrial", "cervical canal", "cervical os", "uterine wall",
            # Pregnancy & childbirth
            "gravida", "para", "primigravida", "multigravida", "gestation", "gestational",
            "trimester", "amniotic sac", "amniotic fluid", "chorion", "placenta",
            "umbilical cord", "labor", "labour", "delivery", "parturition", "contraction",
            "cervical dilation", "effacement", "amniotomy", "episiotomy", "cesarean",
            "c-section", "vbac", "postpartum", "puerperium", "lactation", "breastfeeding",
            "colostrum", "milk let-down", "stillbirth", "miscarriage", "abortion",
            "ectopic pregnancy", "molar pregnancy", "hyperemesis gravidarum",
            "gestational diabetes", "placenta previa", "placental abruption",
            "amniotic fluid embolism", "postpartum hemorrhage", "uterine rupture",
            "preterm labor", "premature rupture of membranes", "chorioamnionitis",
            # Maternal health & conditions (specific to female)
            "endometriosis", "adenomyosis", "uterine fibroids", "polycystic ovary syndrome",
            "pcos", "ovarian cyst", "pelvic inflammatory disease", "pid",
            "cervicitis", "vaginitis", "bacterial vaginosis", "yeast infection",
            "candidiasis", "dysmenorrhea", "menorrhagia", "amenorrhea", "oligomenorrhea",
            "premature ovarian failure", "primary ovarian insufficiency",
            "vaginismus", "vulvodynia", "interstitial cystitis", "uterine prolapse",
            "cystocele", "rectocele", "enterocele", "fistula", "vesicovaginal fistula",
            "rectovaginal fistula", "menopause", "perimenopause", "postmenopause",
            "hot flash", "vaginal atrophy", "dyspareunia", "hormone replacement therapy",
            # Cancer & oncology (female-specific)
            "breast cancer", "ovarian cancer", "cervical cancer", "uterine cancer",
            "endometrial cancer", "vaginal cancer", "vulvar cancer", "fallopian tube cancer",
            "gestational trophoblastic disease", "cervical dysplasia", "cin",
            "hpv", "human papillomavirus", "pap smear", "pap test", "colposcopy",
            "hysterectomy", "oophorectomy", "salpingectomy", "mastectomy", "lumpectomy",
            # Procedures & exams
            "pelvic exam", "speculum", "bimanual exam", "transvaginal ultrasound",
            "hysterosalpingography", "hysteroscopy", "laparoscopy", "endometrial biopsy",
            "dilation and curettage", "d&c", "amniocentesis", "chorionic villus sampling",
            "nonstress test", "biophysical profile", "contraction stress test",
            # Hormones & physiology
            "estrogen", "progesterone", "estradiol", "estriol", "estrone", "progestin",
            "follicle-stimulating hormone", "fsh", "luteinizing hormone", "lh",
            "human chorionic gonadotropin", "hcg", "prolactin", "oxytocin", "relaxin",
            "inhibin", "activin", "anti-müllerian hormone", "amh",
            # Identity & social
            "womanhood", "femininity", "mother", "daughter", "sister", "grandmother",
            "aunt", "niece", "matriarch", "bride", "goddess", "feminine", "she", "her",
            "hers", "herself", "female-bodied", "afab", "cis woman", "trans woman",
            "transgender woman", "menstruator", "birthing parent", "gestational carrier",
            "surrogate", "egg donor", "wet nurse", "midwife", "doula", "obstetrician",
            "gynecologist", "ob/gyn", "nurse-midwife", "women's health",
            "reproductive rights", "feminine hygiene", "menstrual product",
            "tampon", "pad", "menstrual cup", "period underwear"
        ]
        male_keywords = [
            # Original
            "penis", "prostate", "testicle", "man", "male", "boy", "father",
            # Additional anatomy
            "scrotum", "testes", "epididymis", "vas deferens", "spermatic cord",
            "seminal vesicle", "ejaculatory duct", "bulbourethral gland", "cowper's gland",
            "glans", "foreskin", "prepuce", "corpora cavernosa", "corpus spongiosum",
            "urethra (male)", "prostatic urethra", "membranous urethra", "penile urethra",
            "sperm", "semen", "ejaculate", "spermatogenesis", "spermatocyte",
            "spermatid", "spermatozoon", "seminiferous tubules", "leydig cells",
            "sertoli cells", "inguinal canal", "tunica albuginea", "rete testis",
            "efferent ductules", "prostate gland", "prostatic fluid", "prostate zones",
            "central zone", "peripheral zone", "transition zone",
            # Reproductive health & conditions
            "benign prostatic hyperplasia", "bph", "prostatitis", "prostate cancer",
            "testicular cancer", "epididymitis", "orchitis", "varicocele", "hydrocele",
            "spermatocele", "testicular torsion", "hypospadias", "epispadias",
            "phimosis", "paraphimosis", "peyronie's disease", "priapism", "balanitis",
            "posthitis", "andropause", "low testosterone", "hypogonadism", "gynecomastia",
            "kallmann syndrome", "klinefelter syndrome", "cryptorchidism",
            "undescended testicle", "micropenis", "infertility (male)", "azoospermia",
            "oligospermia", "asthenozoospermia", "teratozoospermia", "erectile dysfunction",
            "ed", "premature ejaculation", "delayed ejaculation", "anejaculation",
            "retrograde ejaculation", "hematospermia", "urethritis", "prostate exam",
            "digital rectal exam", "dre", "psa test", "prostate-specific antigen",
            "transrectal ultrasound", "prostate biopsy", "vasectomy", "vasovasostomy",
            "circumcision", "penile implant", "penile prosthesis", "testosterone replacement",
            # Hormones & physiology
            "testosterone", "dihydrotestosterone", "dht", "androstenedione", "androgen",
            "androstanolone", "gonadotropin-releasing hormone", "gnrh",
            "luteinizing hormone (male)", "lh", "follicle-stimulating hormone (male)", "fsh",
            "inhibin b", "activin (male)", "sertoli cell hormone", "müllerian inhibiting substance",
            "erection", "nocturnal penile tumescence", "morning wood", "ejaculation",
            "orgasm (male)", "refractory period", "spermarche", "spermatogenic cycle",
            # Age & development
            "boyhood", "adolescent male", "young man", "middle-aged man", "elderly man",
            "senior male", "puberty (male)", "testicular growth", "voice breaking",
            "facial hair", "androgenic hair", "nocturnal emission", "wet dream",
            # Identity & social roles
            "masculinity", "manhood", "fatherhood", "husband", "son", "brother", "grandfather",
            "uncle", "nephew", "patriarch", "groom", "guy", "dude", "gentleman", "male-bodied",
            "amab", "cis man", "trans man", "transgender man", "sperm donor", "biological father",
            "surrogate father", "stepfather", "godfather", "male nurse", "male midwife",
            "andrologist", "urologist", "male reproductive specialist", "men's health",
            "men's rights", "male contraception", "condom (male)", "male birth control",
            "testicular self-exam", "andropause clinic", "low t clinic", "man cave",
            "he", "him", "his", "himself", "male chauvinism", "toxic masculinity",
            "positive masculinity", "male privilege", "patriarchy"
        ]

        def get_preferred_gender(self, scene_data, topic):
            combined = f"{scene_data.get('text', '')} {topic}".lower()
            if any(kw in combined for kw in self.female_keywords):
                return 'female'
            if any(kw in combined for kw in self.male_keywords):
                return 'male'
            return 'neutral'

        def score_gender_match(self, asset, preferred_gender):
            if preferred_gender == 'neutral':
                return 1.0
            asset_text = f"{asset.get('tags', '')} {asset.get('title', '')}".lower()
            kws = self.female_keywords if preferred_gender == 'female' else self.male_keywords
            return 1.0 if any(kw in asset_text for kw in kws) else 0.5

try:
    from .asset_cache import AssetCache
except ImportError:
    try:
        from asset_cache import AssetCache
    except ImportError:
        try:
            from .asset_cache import AssetCache
        except ImportError:
            try:
                from asset_cache import AssetCache
            except ImportError:
                class AssetCache:
                    def __init__(self, base_dir=None):
                        self.cache_dir = Path.cwd() / "assets" / "downloaded"
                        self.cache_dir.mkdir(parents=True, exist_ok=True)

                    async def download_asset(self, url, source, media_type, headers=None,
                                              width=None, height=None, file_size=None):
                        # B1: accepts (and ignores) the optional metadata
                        # kwargs so this fallback stays signature-compatible with
                        # every _download_with_retry() call site. This dummy
                        # implementation never did URL/size-based timeout
                        # classification and B1 does not add any here.
                        filename = f"{source}_{int(time.time())}.{'mp4' if media_type == 'video' else 'jpg'}"
                        local_path = self.cache_dir / filename
                        try:
                            timeout_obj = aiohttp.ClientTimeout(total=5, connect=3, sock_read=4)
                            async with aiohttp.ClientSession() as session:
                                async with session.get(url, headers=headers, timeout=timeout_obj) as resp:
                                    if resp.status == 200:
                                        with open(local_path, 'wb') as f:
                                            async for chunk in resp.content.iter_chunked(8192):
                                                f.write(chunk)
                                        return local_path
                                    else:
                                        logger.warning(
                                            "CDN returned HTTP %d for %s | url=%s",
                                            resp.status, source, url[:80]
                                        )
                        except Exception as e:
                            logger.error(f"Download failed: {e}")
                        return None



# ── Anatomical search term map ─────────────────────────────────────────────────
# When a scene mentions an organ, override the search query with these terms.
# This is the core fix for showing brain when talking about pancreas.
_ANATOMY_SEARCH_MAP = {
    # Reproductive / obstetric
    "placenta":        "placenta anatomy medical",
    "uterus":          "uterus anatomy medical illustration",
    "cervix":          "cervix anatomy medical",
    "ovary":           "ovary anatomy medical illustration",
    "fallopian":       "fallopian tube anatomy",
    "vagina":          "vaginal anatomy medical",
    "vulva":           "female anatomy medical illustration",
    "embryo":          "embryo development medical",
    "fetus":           "fetus development ultrasound",
    "amniotic":        "amniotic fluid ultrasound",
    "umbilical":       "umbilical cord medical",
    "placenta praevia":"placenta praevia ultrasound medical",
    "preeclampsia":    "pregnancy blood pressure medical",
    "eclampsia":       "pregnancy seizure medical",

    # Digestive
    "pancreas":        "pancreas anatomy medical illustration",
    "liver":           "liver anatomy medical illustration",
    "gallbladder":     "gallbladder anatomy medical",
    "spleen":          "spleen anatomy medical",
    "colon":           "colon intestine anatomy medical",
    "bowel":           "intestine anatomy medical",
    "stomach":         "stomach anatomy medical illustration",
    "esophagus":       "esophagus anatomy medical",
    "appendix":        "appendix anatomy medical",

    # Cardiovascular
    "heart":           "heart anatomy medical illustration",
    "artery":          "artery blood vessel anatomy",
    "vein":            "vein blood vessel anatomy",
    "aorta":           "aorta anatomy medical",

    # Respiratory
    "lung":            "lung anatomy medical illustration",
    "bronchi":         "bronchi lung anatomy",
    "diaphragm":       "diaphragm anatomy medical",
    "trachea":         "trachea airway anatomy",

    # Neurological
    "brain":           "brain anatomy medical illustration",
    "neuron":          "neuron brain cell medical",
    "spinal cord":     "spinal cord anatomy medical",
    "nerve":           "nerve anatomy medical",

    # Urinary
    "kidney":          "kidney anatomy medical illustration",
    "bladder":         "bladder anatomy medical",
    "ureter":          "ureter kidney anatomy",

    # Endocrine
    "thyroid":         "thyroid gland anatomy medical",
    "adrenal":         "adrenal gland anatomy",
    "pituitary":       "pituitary gland brain",

    # Musculoskeletal
    "bone":            "bone anatomy medical",
    "joint":           "joint anatomy medical illustration",
    "muscle":          "muscle anatomy medical",
    "spine":           "spine vertebrae anatomy medical",

    # Blood / immune
    "blood":           "blood cells microscope medical",
    "red blood":       "red blood cells microscope",
    "white blood":     "white blood cells immune",
    "platelet":        "platelets blood microscope",

    # Skin
    "skin":            "skin anatomy layers medical",
    "derma":           "skin dermis anatomy medical",

    # Procedures
    "ultrasound":      "ultrasound scan medical procedure",
    "mri":             "mri scan brain medical",
    "ct scan":         "ct scan radiology medical",
    "x-ray":           "x-ray radiology medical",
    "surgery":         "surgery operating room medical",
    "biopsy":          "biopsy procedure medical",
    "injection":       "injection medical procedure",
}

# Longer multi-word phrases checked first
_ANATOMY_PHRASES = sorted(_ANATOMY_SEARCH_MAP.keys(), key=len, reverse=True)

# ── CHANGE 3: concept-specificity helpers (additive to semantic scoring) ────
# Generalizes to any domain (medicine, physics, history, biology, ...) without
# a hard-coded ontology: it distinguishes "candidate names the exact scene
# concept" from "candidate only shares broader context vocabulary" from
# "no concept-level evidence at all". Existing keyword-overlap scoring in
# _semantic_relevance_score() is untouched; this only adds a bounded signal.
_CONCEPT_STOPWORDS = {
    "the", "a", "an", "of", "in", "on", "and", "or", "for", "to", "is",
    "are", "was", "were", "with", "by", "at", "as", "this", "that", "it",
}

# Bounded, explainable specificity tiers (EXACT > CLOSE > PARENT > SAME_SYSTEM > 0).
# Kept well under the generic-penalty (-5) / mismatch (-10) magnitudes so a
# specificity bonus can never itself launder a candidate past a hard filter.
_CONCEPT_EXACT_BONUS = 6.0
_CONCEPT_CLOSE_BONUS = 3.5
_CONCEPT_PARENT_BONUS = 1.5
_CONCEPT_SAME_SYSTEM_BONUS = 0.8

# ── Anatomical system identity map (scoring-only). NOT used by
# _extract_anatomy_query()/_apply_provider_anatomy_vocabulary() — retrieval
# keeps using _ANATOMY_SEARCH_MAP exactly as before, untouched. This map
# reuses every _ANATOMY_SEARCH_MAP key (labelled with its organ system) plus
# a small number of sub-structure/broader-system terms, so scoring can tell
# EXACT structure / substructure / parent organ / same broader system apart
# from a genuinely different anatomical system, without a second, divergent
# vocabulary.
_ANATOMY_SYSTEM_MAP: Dict[str, str] = {
    # Reuse every existing _ANATOMY_SEARCH_MAP key's organ grouping.
    "placenta": "reproductive", "uterus": "reproductive", "cervix": "reproductive",
    "ovary": "reproductive", "fallopian": "reproductive", "vagina": "reproductive",
    "vulva": "reproductive", "embryo": "reproductive", "fetus": "reproductive",
    "amniotic": "reproductive", "umbilical": "reproductive",
    "placenta praevia": "reproductive", "preeclampsia": "reproductive",
    "eclampsia": "reproductive",
    "pancreas": "digestive", "liver": "digestive", "gallbladder": "digestive",
    "spleen": "digestive", "colon": "digestive", "bowel": "digestive",
    "stomach": "digestive", "esophagus": "digestive", "appendix": "digestive",
    "heart": "cardiovascular", "artery": "cardiovascular", "vein": "cardiovascular",
    "aorta": "cardiovascular",
    "lung": "respiratory", "bronchi": "respiratory", "diaphragm": "respiratory",
    "trachea": "respiratory",
    "brain": "nervous", "neuron": "nervous", "spinal cord": "nervous",
    "nerve": "nervous",
    "kidney": "urinary", "bladder": "urinary", "ureter": "urinary",
    "thyroid": "endocrine", "adrenal": "endocrine", "pituitary": "endocrine",
    "bone": "musculoskeletal", "joint": "musculoskeletal",
    "muscle": "musculoskeletal", "spine": "musculoskeletal",
    "blood": "hematologic", "red blood": "hematologic",
    "white blood": "hematologic", "platelet": "hematologic",
    "skin": "integumentary", "derma": "integumentary",
    # NOTE: ultrasound/mri/ct scan/x-ray/surgery/biopsy/injection are
    # deliberately left unmapped — they're cross-cutting procedure terms,
    # not a body system, so they must never contribute a same/different-
    # system signal on their own.

    # New: sub-structure and broader-system terms, same systems as above.
    "nephron": "urinary", "glomerulus": "urinary", "renal corpuscle": "urinary",
    "urinary system": "urinary",
    "alveoli": "respiratory", "alveolus": "respiratory",
    "alveolar sac": "respiratory", "respiratory system": "respiratory",
    "cardiac valve": "cardiovascular", "cardiovascular system": "cardiovascular",
    "hepatocyte": "digestive", "intestinal villi": "digestive",
    "digestive system": "digestive",
    "neural tissue": "nervous", "nervous system": "nervous",
}


def _normalize_concept_text(s: str) -> str:
    """Lowercase, strip punctuation (keep word chars/hyphens), collapse whitespace."""
    s = (s or "").lower()
    s = re.sub(r"[^\w\s-]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _concept_token_variants(tok: str) -> set:
    """Cheap singular/plural variants for one normalized token."""
    variants = {tok}
    if tok.endswith("ies") and len(tok) > 4:
        variants.add(tok[:-3] + "y")
    elif tok.endswith("es") and len(tok) > 4:
        variants.add(tok[:-2])
        variants.add(tok[:-1])
    elif tok.endswith("s") and len(tok) > 3:
        variants.add(tok[:-1])
    else:
        variants.add(tok + "s")
    return variants


def _extract_concept_tokens(concept_norm: str) -> list:
    """Significant tokens of a normalized concept phrase (stopwords removed)."""
    return [t for t in concept_norm.split() if t and t not in _CONCEPT_STOPWORDS]


def _concept_specificity_bonus(concept_raw: str, context_raw: str, asset_raw: str) -> float:
    """
    Bounded, additive specificity signal. `concept_raw` is the scene's
    specific subject (the `topic` argument already threaded through
    _score_asset/_semantic_relevance_score). `context_raw` is the broader
    scene narration text the concept came from. `asset_raw` is the
    candidate's combined title/tags/description/query/categories metadata.

    Tiers (word-boundary matching only — no bare substring checks, so
    "kidney" never accidentally matches inside "kidney disease" as if it
    were the same concept, and "brain" never matches inside "hypothalamus"):

      EXACT  — the full concept phrase (or its singular/plural variant)
               appears contiguously in the asset metadata.
      CLOSE  — every significant concept token appears in the asset
               metadata as whole words, just not contiguously (handles
               reordering/inserted words, e.g. "diagram of the nephron").
      PARENT — no concept-token evidence, but the asset metadata shares
               vocabulary with the surrounding scene context that isn't
               part of the concept phrase itself (broader-category
               evidence derived from the scene, not an invented ontology).
      (none) — no concept or context evidence; existing overlap/penalty
               logic in _semantic_relevance_score is unaffected.
    """
    concept_norm = _normalize_concept_text(concept_raw)
    if not concept_norm:
        return 0.0
    asset_norm = _normalize_concept_text(asset_raw)
    if not asset_norm:
        return 0.0

    concept_tokens = _extract_concept_tokens(concept_norm)
    if not concept_tokens:
        return 0.0

    asset_words = set(re.findall(r"[a-z0-9]+", asset_norm))

    # EXACT: contiguous phrase match (word-boundaried), trying the phrase
    # as-is and with a singular/plural variant of its last token.
    last_variants = _concept_token_variants(concept_tokens[-1])
    phrase_variants = {concept_norm}
    for v in last_variants:
        phrase_variants.add(" ".join(concept_tokens[:-1] + [v]).strip())
    for phrase in phrase_variants:
        if phrase and re.search(r"\b" + re.escape(phrase) + r"\b", asset_norm):
            return _CONCEPT_EXACT_BONUS

    # CLOSE: every concept token present as a whole word, any order,
    # allowing singular/plural variants per token.
    if len(concept_tokens) >= 1:
        all_present = all(
            _concept_token_variants(tok) & asset_words for tok in concept_tokens
        )
        if all_present:
            return _CONCEPT_CLOSE_BONUS

    # PARENT/CATEGORY: no concept-token evidence — fall back to whether the
    # asset shares *other* scene-context vocabulary (the concept's own
    # tokens excluded), which is the only concept-hierarchy signal available
    # without inventing a fixed ontology.
    context_norm = _normalize_concept_text(context_raw)
    if context_norm:
        context_tokens = [
            t for t in _extract_concept_tokens(context_norm)
            if len(t) >= 4 and t not in concept_tokens
        ]
        context_hit = any(
            _concept_token_variants(t) & asset_words for t in context_tokens
        )
        if context_hit:
            return _CONCEPT_PARENT_BONUS

    # SAME SYSTEM: no literal word-level overlap either, but the concept
    # (plus its surrounding scene context) and the asset both resolve to
    # the same anatomical system via _ANATOMY_SYSTEM_MAP — e.g. concept
    # "nephron" (scene also says "kidney") vs. asset "urinary system": a
    # valid broader fallback (req. 8/17), ranked below PARENT word-level
    # evidence but above no signal at all. Never fires for a resolved
    # *different* system — that is _is_medical_mismatch's hard -10 penalty,
    # applied later in _semantic_relevance_score and unaffected here.
    scene_blob = f"{concept_norm} {context_norm}"
    scene_systems = {v for k, v in _ANATOMY_SYSTEM_MAP.items() if k in scene_blob}
    if scene_systems:
        asset_systems = {v for k, v in _ANATOMY_SYSTEM_MAP.items() if k in asset_norm}
        if asset_systems and not scene_systems.isdisjoint(asset_systems):
            return _CONCEPT_SAME_SYSTEM_BONUS

    return 0.0


# ── Christian/Biblical semantic enrichment ──────────────────────────────────
_BIBLICAL_TRIGGER_TERMS = {
    # Persons
    "jesus", "christ", "messiah", "moses", "elijah", "elisha", "david",
    "solomon", "abraham", "isaac", "jacob", "joseph", "noah", "jonah",
    "daniel", "ezekiel", "isaiah", "jeremiah", "john the baptist",
    "mary", "joseph of nazareth", "paul", "peter", "apostle", "disciple",
    "prophet", "pharaoh", "goliath", "samson", "gideon", "ruth", "esther",
    # Events / concepts
    "crucifixion", "resurrection", "baptism", "last supper", "sermon",
    "transfiguration", "ascension", "pentecost", "passover", "exodus",
    "parting of the sea", "ten commandments", "burning bush",
    "garden of gethsemane", "calvary", "golgotha", "bethlehem", "nazareth",
    # Genres / framing words
    "biblical", "scripture", "gospel", "old testament", "new testament",
    "holy bible", "parable", "covenant", "tabernacle", "ark of the covenant",
    "synagogue", "temple of jerusalem", "promised land", "israelite",
    "hebrew", "judea", "galilee", "canaan", "sinai",
}

_BIBLICAL_ENRICHMENT_TERMS = [
    "biblical era", "ancient Judea", "biblical robes", "desert wilderness",
    "cinematic", "ancient Israel", "historical Christian", "torchlight",
]

_MODERN_CHURCH_PENALTY_TERMS = {
    "conference", "modern worship", "podcast", "studio", "microphone",
    "seminar", "concert stage", "led church", "motivational speaker",
    "office", "stage lighting",
}

# Terms that signal an asset is an educational diagram or illustration.
# Used in _score_asset to exempt these images from the base video-preference demotion.
_ANTI_CINEMATIC_OK_TERMS = frozenset({
    "diagram", "illustration", "schematic", "labeled", "annotated",
    "microscopy", "histology", "pathology", "specimen", "chart",
    "infographic", "cross-section", "anatomy diagram", "medical illustration",
    "educational infographic", "anatomical chart",
})


def _detect_biblical_context(text: str, topic: str) -> bool:
    """Return True if scene or topic implies a Christian/biblical narrative."""
    combined = (text + " " + topic).lower()
    return any(term in combined for term in _BIBLICAL_TRIGGER_TERMS)


def _enrich_biblical_query(base_query: str, scene_text: str, topic: str) -> str:
    """
    Replace a generic query with a biblical-era enriched version.
    Keeps any anatomical or medical terms untouched (those are handled upstream).
    Works on Pexels by using natural-language descriptive terms Pexels indexes.
    """
    combined = (scene_text + " " + topic).lower()

    # Detect primary subject from biblical trigger terms
    subject_hint = ""
    for term in _BIBLICAL_TRIGGER_TERMS:
        if term in combined and len(term) > 4:
            subject_hint = term
            break  # use first (longest won't matter much here — order is fine)

    # Build enriched query: subject + era atmosphere + base visual context
    enrichment = " ".join(_BIBLICAL_ENRICHMENT_TERMS[:4])
    if subject_hint:
        enriched = f"{subject_hint} {enrichment}"
    else:
        enriched = f"biblical {enrichment}"

    logger.info(f"  Biblical enrichment: '{base_query}' → '{enriched}'")
    return enriched


def _extract_anatomy_query(text: str, topic: str) -> Optional[str]:
    """
    Return a precise medical search query if an anatomical term is detected
    in the scene text or topic. Returns None if no organ detected.
    Checks multi-word phrases before single words to avoid false matches.
    """
    combined = (text + " " + topic).lower()
    for phrase in _ANATOMY_PHRASES:
        if phrase in combined:
            return _ANATOMY_SEARCH_MAP[phrase]
    return None

# ── Stage 2A: Provider Registry ─────────────────────────────────────────────
PROVIDER_REGISTRY: Dict[str, Dict[str, Any]] = {
    "wikimedia": {
        "domains": {"medical", "historical", "spiritual", "sports", "general"},
        # CHANGE 2: added spiritual/sports so Wikimedia isn't structurally
        # excluded from _select_sources() before fetching even begins.
        # Kept lowest priority in both (4) — same tier as "general" — so it
        # gets a real opportunity without displacing the domain-specific
        # providers (pexels/pixabay) that already lead those domains.
        "domain_priority": {"medical": 2, "historical": 1, "spiritual": 4, "sports": 4, "general": 4, "science": 1},
        "modalities": {"diagram", "general"},
        "enabled": True, "timeout": 20, "retries": 0, "max_assets": 20,
        "confidence": 0.9,
        "query_transformer": "wikimedia", "requires_health_check": False,
    },
    "openi": {
        "domains": {"medical"},
        "domain_priority": {"medical": 1},
        "modalities": {"diagram", "clinical", "general"},
        "enabled": True, "timeout": 20, "retries": 0, "max_assets": 20,
        "confidence": 1.0,
        "query_transformer": None, "requires_health_check": True,
    },
    "pexels": {
        "domains": {"medical", "historical", "spiritual", "sports", "general"},
        "domain_priority": {"medical": 3, "historical": 3, "spiritual": 1, "sports": 1, "general": 2, "science": 2},
        "modalities": {"general", "clinical"},
        "enabled": True, "timeout": 8, "retries": 0, "max_assets": 15,
        "confidence": 0.0,
        "query_transformer": None, "requires_health_check": False,
    },
    "pixabay": {
        "domains": {"medical", "historical", "spiritual", "sports", "general"},
        "domain_priority": {"medical": 4, "historical": 4, "spiritual": 2, "sports": 2, "general": 3, "science": 3},
        "modalities": {"general"},
        "enabled": True, "timeout": 8, "retries": 0, "max_assets": 15,
        "confidence": -0.25,
        "query_transformer": None, "requires_health_check": True,
    },
    "unsplash": {
        "domains": {"historical", "spiritual", "general"},
        "domain_priority": {"historical": 2, "spiritual": 3, "general": 1, "science": 4},
        "modalities": {"general"},
        "enabled": True, "timeout": 8, "retries": 0, "max_assets": 15,
        "confidence": -0.5,
        "query_transformer": None, "requires_health_check": False,
    },
}

# Provider-aware anatomy query vocabulary.
# Centralized here (not scattered through fetch methods) so every provider
# funnels through one transformation point: _transform_query_for_provider().
# Generic stock-photography phrasing that anatomy-inventory providers don't
# index well — stripped ONLY from queries that already carry anatomy signal,
# never injected or removed from non-anatomy (lifestyle/clinical/general)
# queries, which pass through completely unchanged.
# 1 — asset_selector.py
_STOCK_PHOTO_CONTAMINANT_PHRASES = (
    "doctor talking", "hospital patient",  # multi-word phrases first
    "people", "interaction", "lifestyle",
)

STRICT_TEXT_FALLBACK = True  # single switch; False restores old best-available behaviour

_GENERIC_STOCK_TERMS = (
    "smiling", "smile", "smiles", "cheerful", "happy doctor", "happy nurse",
    "handshake", "shaking hands", "hallway", "corridor", "waiting room",
    "reception", "reception desk", "team meeting", "business meeting",
    "medical team", "healthcare team", "healthcare worker", "healthcare workers",
    "healthcare professional", "healthcare professionals",
    "medical professional", "medical professionals", "medical office",
    "doctor's office", "doctors office", "clipboard", "generic healthcare",
    "corporate nurse", "doctor and patient", "doctor with patient",
    "doctor talking", "patient consultation", "medical consultation",
    "medical background", "medical concept", "healthcare concept",
    "stock photo", "stock footage",
)
_GENERIC_STOCK_PATTERN = re.compile(
    r"\b(?:" + "|".join(
        re.escape(t) for t in sorted(_GENERIC_STOCK_TERMS, key=len, reverse=True)
    ) + r")\b"
)


def is_generic_stock_asset(asset) -> bool:
    """True if the asset's own metadata marks it as generic filler stock."""
    if not isinstance(asset, dict):
        return False
    text = " ".join(
        str(asset.get(k) or "") for k in ("title", "tags", "description")
    ).lower()
    return bool(text) and _GENERIC_STOCK_PATTERN.search(text) is not None
# Minimal, generic anatomical framing appended ONLY when a provider's own
# vocabulary isn't already present. Deliberately system-agnostic (no
# 'neuroanatomy'/'histology' etc. auto-injected here) so this can never
# assign the wrong system to a query — it only reinforces "this is an
# anatomy image", never which anatomy.
_WIKIMEDIA_ANATOMY_MARKERS = ("anatomical diagram", "anatomy", "anatom")
_PIXABAY_ANATOMY_MARKERS = ("medical illustration", "anatomy", "anatom")
_PEXELS_ANATOMY_MARKERS = ("medical", "scan", "biology", "anatom")

# Detection signal for "is this query actually anatomy". Deliberately NOT
# the broad _ANATOMY_ROUTE_TERMS set (that includes generic words like
# 'diagram'/'illustration'/'structure' shared by non-medical educational
# content, e.g. a photosynthesis diagram). Reuses _ANATOMY_SEARCH_MAP's
# existing organ/procedure keys (already in this file — no new classifier)
# plus the strict anatomy phrasing named in the desired policy itself.
_STRICT_ANATOMY_VOCAB_TERMS = frozenset([
    "human anatomy", "anatomical diagram", "medical illustration",
    "labeled anatomy", "cross section", "cross-section",
    "anatomical structure", "neuroanatomy", "histology", "medical diagram",
])

# Retrieval-only canonical entities. This is intentionally separate from the
# medical ontology and scoring maps: it normalizes only outbound provider
# queries and does not change intent, validation, or asset scoring semantics.
_RETRIEVAL_MEDICAL_ENTITY_ALIASES: Dict[str, tuple[str, ...]] = {
    "renal corpuscle": ("renal corpuscle",),
    "glomerulus": ("glomerulus", "glomeruli"),
    "nephron": ("nephron", "nephrons"),
    "glomerular filtration": ("glomerular filtration",),
    "renal filtration": ("renal filtration",),
    "sinoatrial node": ("sinoatrial node", "SA node"),
    "cardiac conduction": ("cardiac conduction",),
    "cardiac pacemaker": ("cardiac pacemaker",),
}

_WIKIMEDIA_MOOD_STOPWORDS = frozenset([
    "stylized", "silhouette", "glowing", "subtle", "pulsing",
    "symbolic", "representation", "dramatic", "extreme", "closeup",
    "isolated", "rhythmically", "gently", "softly", "branding",
    "energy", "pathways", "settling", "composition", "minimalist",
])

# Retrieval-boundary compaction for Wikimedia only (see Wikimedia branch of
# _transform_query_for_provider). Generic, closed-set filler words — no
# medical ontology, no organ names. Collapses long narrative AI-plan
# sentences into a short, inventory-search-friendly query without
# inventing or substituting any new terms.
_GENERIC_NARRATIVE_STOPWORDS = frozenset([
    "the", "a", "an", "and", "or", "of", "in", "on", "at", "to", "for",
    "with", "from", "into", "through", "during", "initial", "selective",
    "including", "involving", "via", "by", "as", "is", "are", "was",
    "were", "be", "being", "been", "that", "this", "these", "those",
    "it", "its", "their", "his", "her", "which", "while", "within",
])


# ── P1.1: Query-compaction tiered prioritization (asset_selector.py only) ──
# Generic, closed-set template scaffolding that recurs across AI-synthesized
# visual queries ("diagram of X", "medical illustrations of Y ..."). Kept
# deliberately tiny and generic — NOT a domain dictionary — so it only
# de-prioritizes literal template wording, never a real subject/entity.
# Distinct in purpose from _WIKIMEDIA_ANATOMY_MARKERS / _PIXABAY_ANATOMY_MARKERS
# / _STRICT_ANATOMY_VOCAB_TERMS above, which drive query *injection*, not
# compaction *de-prioritization*.
_QUERY_TEMPLATE_BOILERPLATE = frozenset([
    "diagram", "diagrams", "illustration", "illustrations",
    "medical", "anatomical", "process",
])

# Reuse the existing ontology morphology primitives (P0) instead of
# reimplementing plural/singular matching here. medical_ontology.py itself
# is not modified.
try:
    from .medical_ontology import matches_ontology_term, all_known_organs, all_known_conditions
except ImportError:
    try:
        from .medical_ontology import matches_ontology_term, all_known_organs, all_known_conditions
    except ImportError:
        matches_ontology_term = None
        all_known_organs = lambda: set()
        all_known_conditions = lambda: set()

# Precomputed once: every canonical organ/condition term known to the
# ontology. Used only to *detect* whether a surviving query token is a
# recognized medical entity (Tier 2 below); morphology (plural/irregular
# forms) is still resolved by matches_ontology_term() itself, so this
# performs no independent plural handling of its own.
_ALL_ONTOLOGY_TERMS = (
    (all_known_organs() | all_known_conditions()) if matches_ontology_term else frozenset()
)


def _is_known_ontology_token(norm_token: str) -> bool:
    """True if norm_token (already lowercased/punctuation-stripped) matches
    a known ontology organ/condition term, including its regular plural or
    irregular inflection (e.g. glomerulus/glomeruli), via the shared
    matches_ontology_term() morphology primitive."""
    if not matches_ontology_term or not norm_token:
        return False
    return any(matches_ontology_term(term, norm_token) for term in _ALL_ONTOLOGY_TERMS)


def _term_priority(word: str, norm: str, idx: int, anchor_norm: Optional[str]) -> tuple:
    """
    Deterministic tier assignment for one surviving query token, used only
    to decide which terms survive the max_terms cap. Lower tuples sort
    first (= kept preferentially). Tiers:
      0   = explicit anchor term
      1   = known medical ontology organ/condition (morphology-aware)
      2.0 = distinctive lexical term that looks like a named entity
            (capitalized, not the first surviving token) — lightweight,
            deterministic named-entity signal; no NER subsystem
      2.1 = other distinctive (non-boilerplate) lexical term
      3   = query-template boilerplate scaffolding
    Ties within a tier are broken purely by original left-to-right
    position (idx) — never randomly, never via LLM/network calls.
    """
    if anchor_norm and norm == anchor_norm:
        return (0, 0, idx)
    if _is_known_ontology_token(norm):
        return (1, 0, idx)
    if norm in _QUERY_TEMPLATE_BOILERPLATE:
        return (3, 0, idx)
    looks_like_entity = idx > 0 and word[:1].isupper()
    return (2, 0 if looks_like_entity else 1, idx)


def _canonicalize_retrieval_medical_entity(query: str) -> tuple[str, Optional[str]]:
    """Replace one longest matching retrieval alias with its canonical phrase."""
    matches = []
    for canonical_order, (canonical, aliases) in enumerate(_RETRIEVAL_MEDICAL_ENTITY_ALIASES.items()):
        for alias in aliases:
            for match in re.finditer(rf"(?<!\w){re.escape(alias)}(?!\w)", query, flags=re.IGNORECASE):
                matches.append((-len(alias), match.start(), canonical_order, canonical, match))
    if not matches:
        return query, None
    _, _, _, canonical, match = min(matches, key=lambda item: item[:3])
    return f"{query[:match.start()]}{canonical}{query[match.end():]}", canonical


# Commons search (CirrusSearch) ANDs every term against a file's title,
# description and categories, so each extra scaffolding word ("active",
# "biological", "anatomical diagram") shrinks the result set toward zero.
# These words carry no retrieval value for Commons and are dropped from the
# relaxed variants below.
_WIKIMEDIA_RELAX_DROP = frozenset({
    "anatomical", "anatomy", "diagram", "illustration", "image", "images",
    "active", "biological", "biology", "normal", "human", "view", "views",
    "structure", "structures", "function", "functions", "process", "concept",
    "overview", "detailed", "medical", "scientific", "educational",
})


def _wikimedia_relaxed_queries(query: str, anchor_term: str = None, protected_terms=None) -> List[str]:
    """Ordered ladder of progressively shorter Commons queries.

    [0] the query exactly as given
    [1] scaffolding removed, at most 3 terms
    [2] the 2 most specific terms
    [3] a single term, ONLY if it is a protected (topic/scene) term

    `protected_terms` are the video topic's subject and the scene's planner terms.
    Every relaxed variant must still contain one of them, otherwise a query like
    "ophthalmic" or "complex" matches opticians, hospitals and fossils.
    """
    base = " ".join(str(query or "").split())
    if not base:
        return []
    words = [w.strip(".,;:\"'()[]") for w in base.split()]
    words = [w for w in words if w]
    seen, content = set(), []
    for w in words:
        lw = w.lower()
        if lw in _WIKIMEDIA_RELAX_DROP or lw in seen:
            continue
        seen.add(lw)
        content.append(w)
    if not content:
        content = words[:1]

    prot = {str(p).lower().strip() for p in (protected_terms or []) if p}

    def _is_prot(w: str) -> bool:
        lw = w.lower()
        return lw in prot or lw.rstrip("s") in prot

    anchor_norm = (anchor_term or "").lower().strip()

    def _specificity(item):
        idx, w = item
        lw = w.lower()
        is_anchor = bool(anchor_norm) and (lw in anchor_norm.split() or lw == anchor_norm)
        return (0 if _is_prot(w) else 1, 0 if is_anchor else 1, -len(w), idx)

    def _top(n):
        ranked = sorted(enumerate(content), key=_specificity)[:n]
        return " ".join(w for _, w in sorted(ranked, key=lambda p: p[0]))

    ladder = [base, _top(3), _top(2)]
    _single = _top(1)
    if _is_prot(_single):
        ladder.append(_single)
    out, seen_q = [], set()
    for q in ladder:
        if prot and q != base and not any(_is_prot(w) for w in q.split()):
            continue
        key = q.lower()
        if q and key not in seen_q:
            seen_q.add(key)
            out.append(q)
    return out

def _compact_narrative_query(
        query: str, max_terms: int = 5, anchor_term: str = None,
        protected_phrase: Optional[str] = None,
) -> str:
    words = query.split()
    if len(words) <= max_terms and not anchor_term:
        return query

    kept = [
        w for w in words
        if w.lower().strip(".,;:") not in _GENERIC_NARRATIVE_STOPWORDS
        and w.lower().strip(".,;:") not in _WIKIMEDIA_MOOD_STOPWORDS
    ]
    if not kept:
        kept = words  # never collapse to nothing

    # Case-insensitive de-duplication of surviving terms (first occurrence
    # wins). AI-synthesized narrative queries frequently repeat the same
    # subject word (e.g. "Blood filtration ... Blood filtration ..."); a
    # literal repeat adds no additional search signal and previously
    # consumed a truncation slot that a genuinely distinct term (e.g.
    # "kidneys") needed. This only collapses exact case-insensitive
    # repeats — it never merges or drops distinct lexical items.
    seen_norm = set()
    deduped = []
    for w in kept:
        norm = w.lower().strip(".,;:")
        if norm in seen_norm:
            continue
        seen_norm.add(norm)
        deduped.append(w)
    kept = deduped

    anchor_injected = False
    if anchor_term and anchor_term.lower() not in " ".join(kept).lower():
        kept = [anchor_term] + kept
        anchor_injected = True

    if len(kept) <= max_terms:
        return " ".join(kept)

    # Tiered semantic prioritization: rank surviving terms so positional
    # truncation can no longer discard high-information terms (anchor,
    # ontology entities, distinctive lexical/named-entity terms) in favor
    # of early-occurring template scaffolding.
    anchor_norm = anchor_term.lower().strip() if anchor_term else None
    protected_positions = set()
    if protected_phrase:
        protected_tokens = [w.lower().strip(".,;:") for w in protected_phrase.split()]
        kept_tokens = [w.lower().strip(".,;:") for w in kept]
        for start in range(len(kept_tokens) - len(protected_tokens) + 1):
            if kept_tokens[start:start + len(protected_tokens)] == protected_tokens:
                protected_positions = set(range(start, start + len(protected_tokens)))
                break

    def _priority(pair):
        index, word = pair
        if index in protected_positions:
            return (-1, 0, index)
        return _term_priority(word, word.lower().strip(".,;:"), index, anchor_norm)

    if anchor_injected:
        # The injected anchor is always kept and always first; only the
        # remaining terms compete for the rest of the budget.
        anchor_word = kept[0]
        rest = list(enumerate(kept[1:], start=1))
        rest.sort(key=_priority)
        top_rest = rest[: max(0, max_terms - 1)]
        top_rest.sort(key=lambda pair: pair[0])
        return " ".join([anchor_word] + [w for _, w in top_rest])

    indexed = list(enumerate(kept))
    indexed.sort(key=_priority)
    top = indexed[:max_terms]
    top.sort(key=lambda pair: pair[0])
    return " ".join(w for _, w in top)


class AssetSelector:
    """Smart asset selector with multi-source fetching, anatomical precision, and gender detection."""

    def _log_provider_connection_issue(self, provider: str, error: Exception) -> None:
        """
         connection-failure diagnostics. First connection failure for
        a given provider during this render logs at WARNING; subsequent
        failures from that same provider degrade to DEBUG so a sustained
        outage doesn't flood the logs. Does not alter acquisition/retry
        behavior — callers still return [] exactly as before.
        """
        if provider not in self._provider_connection_warned:
            self._provider_connection_warned.add(provider)
            logger.warning(f"{provider.capitalize()} connection issue (further failures logged at DEBUG): {error}")
        else:
            logger.debug(f"{provider.capitalize()} connection error: {error}")

    def __init__(self, config: Dict, asset_cache=None):
        self.config = config
        self.cache = asset_cache if asset_cache else AssetCache(Path.cwd() / "assets" / "downloaded")
        self.used_assets = set()
        self._url_use_count: Dict[str, int] = {}  # per-URL reuse counter
        self.api_keys = self._load_api_keys()
        self.gender_detector = GenderDetector()

        self.weights = {
            'anatomy_exact': 10,
            'body_part': 5,
            'scene_type': 3,
            'human_presence': 2,
            'quality': 2,
        }
        self.human_keywords = [
            # Original
            'person', 'people', 'human', 'patient', 'doctor', 'nurse',
            'man', 'woman', 'boy', 'girl', 'child', 'mother', 'father',

            # GENERAL / NEUTRAL TERMS
            'human being', 'individual', 'adult', 'minor', 'teen', 'teenager',
            'adolescent', 'youth', 'young person', 'elder', 'senior', 'elderly person',
            'older adult', 'middle-aged person', 'infant', 'toddler', 'preschooler',
            'school-age child', 'preteen', 'tween', 'young adult', 'adult human',
            'mortal', 'earthling', 'homo sapiens', 'humanoid', 'personhood',

            # GENDER & IDENTITY (inclusive)
            'male', 'female', 'non-binary', 'genderqueer', 'agender', 'bigender',
            'genderfluid', 'gender nonconforming', 'transgender', 'trans man',
            'trans woman', 'cisgender', 'cis man', 'cis woman', 'intersex person',
            'two-spirit', 'androgyne', 'demiboy', 'demigirl', 'gender diverse person',

            # CLINICAL & MEDICAL ROLES (extended)
            'physician', 'medical doctor', 'surgeon', 'pediatrician', 'geriatrician',
            'obstetrician', 'gynecologist', 'urologist', 'cardiologist', 'neurologist',
            'oncologist', 'radiologist', 'anesthesiologist', 'psychiatrist',
            'dermatologist', 'emergency physician', 'general practitioner', 'gp',
            'family doctor', 'internist', 'hospitalist', 'resident physician', 'intern',
            'fellow', 'attending physician', 'medical student', 'med student',
            'nurse practitioner', 'np', 'registered nurse', 'rn', 'licensed practical nurse',
            'lpn', 'nurse midwife', 'nurse anesthetist', 'clinical nurse specialist',
            'certified nursing assistant', 'cna', 'patient care technician', 'pct',
            'paramedic', 'emergency medical technician', 'emt', 'midwife', 'doula',
            'phlebotomist', 'medical assistant', 'ma', 'lab technician', 'radiology tech',
            'pharmacist', 'clinical pharmacist', 'physical therapist', 'pt',
            'occupational therapist', 'ot', 'speech therapist', 'respiratory therapist',
            'dietitian', 'nutritionist', 'social worker', 'medical social worker',
            'patient advocate', 'case manager', 'care coordinator', 'health coach',
            'community health worker', 'chaplain', 'hospital chaplain', 'medical interpreter',
            'receptionist (medical)', 'medical secretary', 'healthcare administrator',

            # PATIENT & CAREGIVER ROLES
            'caregiver', 'family caregiver', 'primary caregiver', 'home health aide',
            'personal care assistant', 'live-in caregiver', 'family member', 'parent',
            'guardian', 'legal guardian', 'next of kin', 'spouse', 'partner', 'domestic partner',
            'significant other', 'life partner', 'caretaker', 'attendant',

            # LIFE STAGES & DEVELOPMENTAL STATUS
            'newborn', 'neonate', 'infant', 'baby', 'toddler', 'preschooler',
            'kindergartener', 'elementary school child', 'preteen', 'tween',
            'adolescent', 'teen', 'teenager', 'young adult', 'adult', 'middle-aged',
            'older adult', 'senior citizen', 'elder', 'aged person', 'octogenarian',
            'nonagenarian', 'centenarian', 'fetus', 'embryo', 'zygote', 'blastocyst',

            # FAMILIAL & SOCIAL RELATIONSHIPS
            'mother', 'father', 'parent', 'grandmother', 'grandfather', 'grandparent',
            'son', 'daughter', 'child', 'offspring', 'sibling', 'brother', 'sister',
            'twin', 'identical twin', 'fraternal twin', 'triplet', 'cousin', 'uncle',
            'aunt', 'niece', 'nephew', 'grandson', 'granddaughter', 'stepmother',
            'stepfather', 'stepchild', 'stepson', 'stepdaughter', 'stepbrother',
            'stepsister', 'half-brother', 'half-sister', 'adoptive parent', 'foster parent',
            'foster child', 'godparent', 'godchild', 'guardian', 'ward', 'spouse',
            'husband', 'wife', 'partner', 'widow', 'widower', 'orphan', 'surrogate',
            'egg donor', 'sperm donor', 'gestational carrier', 'birth parent', 'biological parent',

            # OCCUPATIONS & SOCIAL ROLES (general)
            'teacher', 'student', 'worker', 'employee', 'employer', 'colleague',
            'manager', 'supervisor', 'leader', 'follower', 'citizen', 'resident',
            'immigrant', 'refugee', 'tourist', 'traveler', 'homeless person',
            'prisoner', 'inmate', 'patient', 'client', 'customer', 'consumer',
            'volunteer', 'activist', 'protester', 'veteran', 'military person',
            'soldier', 'police officer', 'firefighter', 'priest', 'rabbi', 'imam',
            'monk', 'nun', 'pastor', 'minister', 'missionary', 'prophet', 'disciple',
            'saint', 'sage', 'guru', 'master', 'apprentice', 'intern', 'trainee',

            # BODY / PHYSICAL REFERENCE (neutral)
            'body', 'human body', 'corpse', 'deceased person', 'dead body', 'remains',
            'cadaver', 'organ donor', 'living donor', 'blood donor', 'corporeal being',

            # GROUP REFERENCES
            'crowd', 'population', 'community', 'society', 'public', 'masses',
            'humanity', 'humankind', 'mankind', 'peoplekind', 'folk', 'folks',
            'citizenry', 'populace', 'dwellers', 'inhabitants', 'residents',
            'locals', 'natives', 'tribe', 'clan', 'family unit', 'household',

            # LEGAL / PHILOSOPHICAL
            'person (legal)', 'natural person', 'legal person', 'juridical person',
            'entity', 'individual (legal)', 'human rights holder', 'citizen (legal)',
            'national', 'alien (legal)', 'non-citizen', 'stateless person',
            'asylum seeker', 'displaced person', 'internally displaced person', 'idp',

            # VULNERABLE POPULATIONS
            'vulnerable person', 'at-risk individual', 'disabled person',
            'person with disability', 'chronically ill patient', 'terminally ill patient',
            'hospice patient', 'palliative care patient', 'mental health patient',
            'psychiatric patient', 'substance user', 'addict', 'person in recovery',
            'survivor', 'cancer survivor', 'stroke survivor', 'trauma survivor',
            'victim', 'accident victim', 'crime victim', 'abuse survivor',

            # DIVERSITY, CULTURE, BELIEF
            'indigenous person', 'aboriginal person', 'first nations person',
            'tribal member', 'ethnic minority', 'racial minority', 'person of color',
            'bipoc', 'white person', 'asian person', 'black person', 'latinx person',
            'middle eastern person', 'south asian person', 'east asian person',
            'pacific islander', 'mixed race person', 'multiracial person',
            'religious person', 'atheist', 'agnostic', 'secular person', 'believer',
            'non-believer', 'spiritual person',
        ]
        self._recent_tags = []
        self._CDN_UA = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        )
        self._WIKIMEDIA_UA = (
            "JohnVideoPipeline/4.0 "
            "(contact: djrickkhalifa316@gmail.com)"
        )
        self._source_success_rate: Dict[str, float] = {
            "pexels": 1.0,
            "pixabay:image": 0.6,
            "pixabay:video": 0.6,
            "unsplash": 0.5,
            "wikimedia": 0.9,
            "openi": 0.8,
        }
        self._source_call_count: Dict[str, int] = {
            s: 0 for s in self._source_success_rate
        }
        self._pixabay_video_cooldown_until: Optional[float] = None
        self._PIXABAY_VIDEO_COOLDOWN_SECS: float = 120.0
        self._pixabay_video_probe_pending: bool = False
        self._provider_health: Dict[str, Dict[str, float]] = {}
        self._provider_connection_warned: set = set()

        # motion-aware video query suffixes
        self._VIDEO_MOTION_TERMS = [
            # Original
            "real footage", "people", "interaction",
            "hospital scene", "treatment process",
            "daily life", "close-up human", "movement",

            # CAMERA MOTION & SHOT TYPES
            "static shot", "fixed camera", "handheld shot", "shaky camera",
            "steady cam", "tripod shot", "drone shot", "aerial motion",
            "panning", "pan left", "pan right", "tilting", "tilt up", "tilt down",
            "tracking shot", "dolly shot", "dolly in", "dolly out", "zoom in",
            "zoom out", "crash zoom", "slow zoom", "rapid zoom", "rack focus",
            "focus pull", "follow shot", "following subject", "POV shot",
            "point of view", "over-the-shoulder shot", "walking shot",
            "running shot", "jib shot", "crane shot", "slider shot", "gimbal shot",
            "rotating camera", "360-degree shot", "spinning camera", "whip pan",
            "whip tilt", "snap zoom", "dutch angle motion", "rolling camera",
            "vertical pan", "horizontal pan", "diagonal pan", "arc shot",
            "orbital shot", "parallax motion", "hyperlapse", "timelapse motion",

            # HUMAN MOVEMENT & BODY MOTION
            "walking", "strolling", "marching", "pacing", "limping", "hobbling",
            "running", "jogging", "sprinting", "racing", "jumping", "leaping",
            "hopping", "skipping", "crawling", "creeping", "sliding", "gliding",
            "rolling on ground", "tumbling", "falling down", "tripping", "stumbling",
            "standing up", "sitting down", "lying down", "reclining", "stretching",
            "bending over", "kneeling", "squatting", "crouching", "lunging",
            "reaching up", "reaching out", "grabbing", "grasping", "holding",
            "pushing", "pulling", "lifting", "carrying", "dragging", "shoving",
            "punching", "kicking", "slapping", "hitting", "waving", "pointing",
            "gesturing", "nodding", "shaking head", "shrugging", "clapping",
            "stomping", "dancing", "swaying", "rocking", "fidgeting", "trembling",
            "shaking", "shivering", "sweating visibly", "breathing heavily",
            "coughing", "sneezing", "yawning", "blinking rapidly", "looking around",
            "turning head", "turning body", "spinning around", "backing up",
            "stepping aside", "ducking", "dodging", "catching", "throwing",
            "kicking object", "stomping foot", "knee bending", "arm swinging",
            "leg lifting", "hip swaying", "shoulder rolling", "neck stretching",

            # FACIAL & EYE MOVEMENT
            "eye movement", "eye tracking", "looking left", "looking right",
            "looking up", "looking down", "glancing", "staring", "gazing",
            "winking", "blinking", "squinting", "rolling eyes", "eyebrow raise",
            "frowning", "smiling", "grimacing", "lip movement", "talking mouth",
            "chewing", "swallowing", "licking lips", "biting lip", "puffing cheeks",
            "flaring nostrils", "wrinkling nose", "head tilt", "head bob",

            # MEDICAL & CLINICAL MOTION
            "patient moving", "patient walking", "patient sitting up",
            "patient lying down", "patient turning in bed", "patient shifting weight",
            "patient reaching for bed rail", "patient pressing call button",
            "doctor walking", "nurse walking", "medical staff moving",
            "gurney transport", "stretcher movement", "wheelchair rolling",
            "hospital bed movement", "IV pole rolling", "medical equipment transport",
            "surgical hand motion", "surgeon hand movement", "scalpel motion",
            "suture motion", "needle insertion", "catheter movement",
            "stethoscope placement", "blood pressure cuff inflation",
            "syringe plunger press", "injection motion", "bandage wrapping",
            "wound cleaning motion", "gauze application", "glove removal",
            "hand washing motion", "scrubbing motion", "mask adjustment",
            "gown donning", "glove donning", "equipment reaching", "monitor glancing",
            "chart flipping", "writing on clipboard", "typing on keyboard (medical)",
            "ultrasound probe movement", "transducer sliding", "stretcher loading",
            "ambulance gurney loading", "patient transfer motion",

            # TREATMENT & PROCEDURE MOTION
            "CPR compression motion", "chest compression rhythm", "rescue breathing",
            "defibrillator pad placement", "shock delivery motion", "intubation motion",
            "ventilator adjustment", "oxygen mask placement", "nasal cannula insertion",
            "blood draw motion", "venipuncture", "finger prick", "urine test strip dip",
            "pill dispensing", "pill swallowing", "liquid medicine pouring",
            "inhaler actuation", "nebulizer mist motion", "physical therapy movement",
            "rehabilitation exercise", "range of motion test", "joint flexion",
            "joint extension", "muscle contraction visible", "tendon tap (reflex)",
            "gait analysis motion", "balance test movement", "standing from chair",
            "walking down hallway", "climbing stairs (medical test)", "holding rail",

            # DAILY LIFE & ACTIVITIES OF DAILY LIVING
            "eating", "chewing food", "drinking", "sipping", "biting", "swallowing",
            "cooking", "chopping vegetables", "stirring pot", "flipping food",
            "washing dishes", "cleaning table", "sweeping floor", "mopping",
            "vacuuming motion", "dusting", "making bed", "folding laundry",
            "ironing clothes", "dressing up", "buttoning shirt", "zipping zipper",
            "tying shoelaces", "putting on shoes", "taking off clothes",
            "bathing motion", "showering", "washing hair", "brushing teeth",
            "flossing", "rinsing mouth", "shaving", "applying makeup",
            "brushing hair", "combing hair", "drying hair", "clipping nails",
            "walking dog", "carrying groceries", "lifting box", "pushing cart",
            "pulling suitcase", "opening door", "closing door", "unlocking door",
            "locking door", "turning doorknob", "pressing elevator button",
            "riding escalator", "walking up stairs", "walking down stairs",
            "sitting on couch", "lying on bed", "watching TV", "using phone",
            "typing on keyboard", "using mouse", "scrolling screen", "swiping touchscreen",
            "tapping screen", "writing by hand", "drawing", "reading book",
            "turning page", "holding book", "using remote control", "drinking coffee",
            "eating breakfast", "preparing meal", "setting table", "clearing table",

            # SOCIAL & INTERPERSONAL INTERACTION MOTION
            "handshake", "hugging", "embracing", "kissing cheek", "holding hands",
            "pat on back", "touching shoulder", "pushing away", "pulling closer",
            "high five", "fist bump", "waving hello", "waving goodbye", "blowing kiss",
            "nodding yes", "shaking head no", "finger pointing", "thumbs up",
            "thumbs down", "hand heart", "peace sign", "okay sign", "saluting",
            "bowing", "curtsying", "hand on heart", "arms crossed", "hands on hips",
            "finger snapping", "hand raising (classroom)", "arm raising (voting)",
            "standing in line", "walking together", "walking in group",
            "crowd moving", "people parting", "people gathering", "circle formation",
            "huddle motion", "group hug", "assisting someone up", "helping to walk",
            "supporting elbow", "guiding by hand", "pointing direction",

            # EMOTIONAL & REFLEX MOVEMENTS
            "flinching", "recoiling", "jerking back", "freezing in place",
            "tense posture", "relaxed posture", "slumping shoulders", "chest puffing",
            "foot tapping nervously", "finger tapping", "leg bouncing", "hand wringing",
            "face palming", "head in hands", "covering face", "covering mouth",
            "hand over heart", "clutching chest", "gripping armrest", "pacing anxiously",
            "rocking back and forth", "self-soothing motion", "thumb sucking (infant)",
            "hair twirling", "nail biting", "knuckle cracking", "neck rubbing",
            "shoulder shrugging (nervous)", "eye rubbing", "nose touching",

            # EXERCISE & PHYSICAL ACTIVITY MOTION
            "jumping jacks", "push-up motion", "sit-up motion", "squat motion",
            "lunge motion", "leg raise", "arm raise", "shoulder press", "bicep curl",
            "tricep extension", "chest press", "rowing motion", "running in place",
            "high knees", "butt kicks", "mountain climbers", "burpee motion",
            "plank hold (static)", "side plank", "crunches", "bicycle crunch",
            "jump rope motion", "stretching arms", "stretching legs", "torso twist",
            "side bend", "forward fold", "backbend", "yoga flow", "sun salutation",
            "downward dog", "upward dog", "cat-cow stretch", "child's pose",

            # OBJECT INTERACTION & MANIPULATION
            "picking up object", "putting down object", "dropping object",
            "catching object", "throwing object", "kicking object", "rolling object",
            "sliding object", "pushing object", "pulling object", "rotating object",
            "spinning object", "shaking object", "tapping object", "knocking on door",
            "ringing bell", "pressing button", "flipping switch", "turning knob",
            "pulling lever", "inserting key", "turning key", "opening drawer",
            "closing drawer", "sliding door", "folding paper", "unfolding paper",
            "crumpling paper", "tearing paper", "cutting with scissors",
            "gluing motion", "taping motion", "stapling motion", "hole punching",

            # VEHICLE & MOBILITY DEVICE MOTION
            "driving car", "steering wheel turning", "pedal pressing", "gear shifting",
            "turning signal motion", "braking motion", "accelerating motion",
            "bicycle pedaling", "scooter riding", "skateboard rolling", "wheelchair pushing",
            "wheelchair self-propelling", "walker moving", "cane tapping", "crutches walking",
            "gurney rolling", "stretcher carrying (two people)", "ambulance motion (vehicle)",
            "bus riding motion", "train motion", "airplane turbulence motion",

            # SCENE TRANSITIONS & ENVIRONMENT MOTION
            "scene change", "cut transition", "dissolve", "fade in", "fade out",
            "wipe transition", "slide transition", "zoom transition", "camera shake transition",
            "flash transition", "slow motion scene", "fast motion scene", "reverse motion",
            "freeze frame", "time jump", "split screen motion", "picture-in-picture movement",
            "text overlay scroll", "subtitles scrolling", "credits rolling",
            "background moving", "foreground action", "depth motion", "parallax scrolling",

            # MEDICAL MONITOR & DEVICE MOTION
            "heart rate monitor line moving", "ECG tracing scrolling", "respiratory rate wave",
            "blood pressure gauge needle moving", "pulse oximeter reading change",
            "thermometer reading rising", "infusion pump roller moving", "ventilator bellows moving",
            "patient monitor alarm flashing (light motion)", "IV drip chamber dripping (liquid motion)",
            "urine bag filling (liquid level rising)", "suction canister filling",
            "hospital bed articulating", "bed rail raising/lowering", "overhead light repositioning",
            "medical boom arm swinging", "monitor screen refresh motion",
        ]
        self._SOURCE_SUCCESS_THRESHOLD = 0.5  # min rate for Pixabay to be used
        self.MAX_USAGE_PER_VIDEO = 2
        self.MAX_USAGE_PER_IMAGE = 2
        self._current_render_eligibility = None
        self._current_render_commit = None
        self.GLOBAL_RECENT_WINDOW = 5  # wider anti-cluster window
        self._last_used_urls: list = []  # ring-buffer for recent window
        self._image_use_count: dict = {}  # separate image usage counter
        self._used_image_ids: set = set()
        # Rejection reason accounting
        self.asset_rejections: dict = {
            "diversity_limit": 0,
            "recent_window": 0,
            "invalid_url": 0,
            "source_failure": 0,
        }
        self._total_duration: float = 0.0  # set by orchestrator before scene loop

    def _load_api_keys(self) -> Dict:
        return {
            'pexels':   os.getenv('PEXELS_API_KEY', ''),
            'pixabay':  os.getenv('PIXABAY_API_KEY', ''),
            'unsplash': os.getenv('UNSPLASH_ACCESS_KEY', ''),
        }

    @staticmethod
    def is_valid_asset(asset: dict) -> bool:
        """Return True only if asset has a non-empty URL."""
        url = asset.get("url", "") or ""
        return bool(url.strip())

    @staticmethod
    def _canonical_url(url: str) -> str:
        """Strip query params so trimmed/looped variants of the same clip compare equal."""
        import urllib.parse as _up
        try:
            p = _up.urlparse(url)
            return _up.urlunparse((p.scheme, p.netloc, p.path, "", "", ""))
        except Exception:
            return url

    @staticmethod
    def _safe_int(value, default: int = 0) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _clean_wikimedia_html(raw: str, max_len: int = 500) -> str:
        """Strip HTML markup/entities from Wikimedia extmetadata text
        fields (e.g. ImageDescription) and cap length. Deterministic,
        no external calls."""
        if not raw:
            return ""
        import re as _re
        import html as _html
        try:
            text = _re.sub(r"<[^>]+>", " ", str(raw))
            text = _html.unescape(text)
            text = _re.sub(r"\s+", " ", text).strip()
            return text[:max_len]
        except Exception:
            return ""

    @staticmethod
    def _parse_wikimedia_categories(raw: str, max_categories: int = 15) -> List[str]:
        """Parse Wikimedia extmetadata 'Categories' (pipe-delimited HTML
        string) into a clean, deduplicated list of category names."""
        if not raw:
            return []
        import re as _re
        import html as _html
        try:
            text = _re.sub(r"<[^>]+>", " ", str(raw))
            text = _html.unescape(text)
            parts = [p.strip().replace("_", " ") for p in text.split("|")]
            seen = set()
            out: List[str] = []
            for part in parts:
                key = part.lower()
                if part and key not in seen:
                    seen.add(key)
                    out.append(part)
                if len(out) >= max_categories:
                    break
            return out
        except Exception:
            return []


    def _get_source_fingerprint(self, asset: Dict) -> str:
        """Return a stable fingerprint for the SOURCE asset, not the processed file."""
        url = asset.get("url", "")
        if not url:
            return ""
        # Strip query params for API URLs
        canonical = self._canonical_url(url)

        # For processed files, extract original source URL from metadata
        local_path = asset.get("local_path", "")
        if local_path and "_looped_" in local_path or "_trimmed_" in local_path:
            # Try to find original URL in usage tracking
            for stored_url, count in self._url_use_count.items():
                if stored_url and stored_url in local_path or hash(stored_url) in local_path:
                    return self._canonical_url(stored_url)

        return canonical

    @staticmethod
    def _is_portrait_video(asset: dict) -> bool:
        """Return True if asset is a portrait/near-square video (ratio < 1.5). Hard-reject these."""
        local_path = asset.get("local_path") or asset.get("file_path") or ""
        if not local_path or asset.get("type") != "video":
            return False
        try:
            from moviepy import VideoFileClip as _VFC
            _clip = _VFC(local_path)
            _w, _h = _clip.size
            _clip.close()
            return (_w / _h) < 1.5 if _h > 0 else False
        except Exception:
            return False

    @staticmethod
    def _infer_scene_media_intent(scene_text: str, topic: str) -> str:
        """
        Deterministic keyword-based media intent classifier.
        Returns: 'video_heavy' | 'balanced' | 'image_heavy'
        NO LLM calls. Pure keyword matching.
        """
        _combined = (scene_text + " " + topic).lower()

        _VIDEO_HEAVY_KW = {
            "action", "movement", "moving", "running", "walking", "swimming",
            "farming", "harvest", "planting", "plowing", "tilling", "irrigation",
            "surgery", "surgical", "procedure", "operation", "demonstration",
            "travel", "journey", "driving", "flying", "sailing",
            "animal", "wildlife", "grazing", "herd", "flock",
            "machinery", "machine", "equipment operating", "construction",
            "exercise", "workout", "sport", "playing", "dancing",
            "cooking", "preparing", "assembling", "building",
            "protest", "march", "rally", "crowd moving",
            "emergency", "rescue", "firefighting", "ambulance",
        }
        _IMAGE_HEAVY_KW = {
            "anatomy", "diagram", "chart", "graph", "infographic", "illustration",
            "comparison", "compare",
            "timeline",
            "symbol", "symbolism",
            "structure", "system", "cycle", "process diagram", "flowchart",
            "stages of", "types of", "classification", "category",
            "medical diagram", "cross-section", "anatomy of",
            "chemistry", "physics", "biology",
            "formula", "equation", "calculation",
            "map", "geography", "distribution", "region",
        }

        _video_hits = sum(1 for kw in _VIDEO_HEAVY_KW if kw in _combined)
        _image_hits = sum(1 for kw in _IMAGE_HEAVY_KW if kw in _combined)

        if _video_hits > _image_hits and _video_hits >= 1:
            return "video_heavy"
        elif _image_hits > _video_hits and _image_hits >= 1:
            return "image_heavy"
        return "balanced"

    def _diversity_hard_reject(self, asset: dict) -> str | None:
        if not self.is_valid_asset(asset):
            return "invalid_url"

        url = asset.get("url", "")
        canonical = self._canonical_url(url)

        # Check recent window by canonical URL (catches looped/trimmed variants)
        recent_canonicals = [self._canonical_url(u) for u in self._last_used_urls[-self.GLOBAL_RECENT_WINDOW:]]
        if canonical in recent_canonicals:
            return "recent_window"

        asset_type = asset.get("type", "image")
        usage = self._url_use_count.get(canonical, self._url_use_count.get(url, 0))

        if asset_type == "video" and usage >= self.MAX_USAGE_PER_VIDEO:
            return "diversity_limit"
        if asset_type == "image" and usage >= self.MAX_USAGE_PER_IMAGE:
            return "diversity_limit"

        if asset_type == "image" and (url in self._used_image_ids or canonical in self._used_image_ids):
            return "diversity_limit"

        return None

    def set_current_render_usage_callbacks(self, eligibility, commit) -> None:
        """Attach the orchestrator's authoritative current-render ledger."""
        self._current_render_eligibility = eligibility
        self._current_render_commit = commit

    def _get_headers(self, source: str, is_cdn: bool = True) -> Dict:
        """Return HTTP headers for a download request.
        CDN downloads (is_cdn=True) must NOT include API auth keys —
        sending them causes 403s on Pexels/Pixabay CDN servers.
        """
        # Wikimedia's UA policy asks for a descriptive, contactable UA on ALL
        # requests (upload.wikimedia.org included), not a browser string.
        if source == "wikimedia":
            base = {"User-Agent": self._WIKIMEDIA_UA}
        else:
            base = {"User-Agent": self._CDN_UA}
        if not is_cdn:
            # API search calls — include auth
            if source == 'pexels':
                key = self.api_keys.get('pexels', '')
                if key:
                    base['Authorization'] = key
            elif source == 'unsplash':
                key = self.api_keys.get('unsplash', '')
                if key:
                    base['Authorization'] = f'Client-ID {key}'
        return base

    from typing import List

    # Keywords that warrant precision medical image sources
    _ANATOMY_ROUTE_TERMS = frozenset([
        "anatomy", "diagram", "labeled", "structure", "illustration",
        "cross-section", "histology", "pathology", "medical illustration",
        "dissection", "3d render", "schematic",
    ])
    _SCAN_ROUTE_TERMS = frozenset([
        # Original
        "xray", "x-ray", "mri", "ct scan", "ct ", "radiology",
        "ultrasound", "scan", "fluoroscopy", "pet scan", "echocardiogram",
        "microscope", "histology",

        # X-RAY & RADIOGRAPHY
        "radiograph", "plain film", "plain radiograph", "conventional radiography",
        "digital radiography", "dr", "computed radiography", "cr", "portable x-ray",
        "mobile x-ray", "chest x-ray", "cxr", "chest radiograph", "abdominal x-ray",
        "kidney-ureter-bladder x-ray", "kub", "extremity x-ray", "hand x-ray",
        "foot x-ray", "wrist x-ray", "ankle x-ray", "shoulder x-ray", "knee x-ray",
        "hip x-ray", "pelvis x-ray", "spine x-ray", "cervical spine x-ray",
        "thoracic spine x-ray", "lumbar spine x-ray", "sacrum x-ray", "coccyx x-ray",
        "skull x-ray", "facial bone x-ray", "sinus x-ray", "dental x-ray",
        "panoramic x-ray", "cephalometric x-ray", "mastoid x-ray", "orbital x-ray",
        "nasal bone x-ray", "clavicle x-ray", "rib x-ray", "sternum x-ray",
        "scapula x-ray", "bone age x-ray", "weight-bearing x-ray", "standing x-ray",
        "stress x-ray", "dual-energy x-ray", "dex", "dual-energy x-ray absorptiometry",
        "dexa scan", "bone densitometry", "bone density scan",

        # CT (COMPUTED TOMOGRAPHY)
        "computed tomography", "computerized tomography", "cat scan", "ct imaging",
        "contrast-enhanced ct", "non-contrast ct", "ct with contrast", "ct angiography",
        "cta", "ct venography", "ct perfusion", "ct urography", "ct colonography",
        "virtual colonoscopy", "ct enterography", "ct myelography", "ct arthrography",
        "ct sialography", "ct bronchoscopy", "virtual bronchoscopy", "ct chest",
        "ct thorax", "ct abdomen", "ct pelvis", "ct head", "ct brain", "ct sinus",
        "ct facial bones", "ct temporal bones", "ct orbit", "ct spine", "ct cervical spine",
        "ct thoracic spine", "ct lumbar spine", "ct maxillofacial", "ct musculoskeletal",
        "ct cardiac", "cardiac ct", "coronary ct angiography", "ccta", "ct calcium score",
        "calcium scoring ct", "ct lung screening", "low-dose ct", "high-resolution ct",
        "hrct", "cone beam ct", "cbct", "dental cone beam ct", "spectral ct",
        "dual-energy ct", "photon-counting ct", "flat-panel ct", "4d ct", "4d-ct",
        "dynamic ct", "cine ct", "volume ct", "helical ct", "spiral ct", "multi-slice ct",
        "multidetector ct", "mdct", "64-slice ct", "128-slice ct", "256-slice ct",
        "320-slice ct", "pet/ct", "spect/ct", "ct/x-ray hybrid",

        # MRI (MAGNETIC RESONANCE IMAGING)
        "magnetic resonance imaging", "mr scan", "mri scan", "functional mri",
        "fmri", "diffusion mri", "diffusion-weighted imaging", "dwi",
        "diffusion tensor imaging", "dti", "perfusion mri", "mr perfusion",
        "magnetic resonance angiography", "mra", "magnetic resonance venography",
        "mrv", "magnetic resonance spectroscopy", "mrs", "mr spectroscopy",
        "cardiac mri", "cmr", "breast mri", "prostate mri", "brain mri",
        "head mri", "spine mri", "cervical spine mri", "thoracic spine mri",
        "lumbar spine mri", "whole spine mri", "orbital mri", "mri of orbit",
        "temporomandibular joint mri", "tmj mri", "mri arthrography", "mr arthrogram",
        "mri enterography", "mr enterography", "mri defecography", "mr defecography",
        "mri cholangiopancreatography", "mrcp", "magnetic resonance cholangiopancreatography",
        "mr urography", "mri urogram", "fetal mri", "motion-corrected mri",
        "gadolinium-enhanced mri", "non-contrast mri", "t1-weighted mri", "t1 mri",
        "t2-weighted mri", "t2 mri", "fluid-attenuated inversion recovery", "flair",
        "proton density mri", "pd mri", "gradient echo mri", "gre", "spin echo mri",
        "turbo spin echo", "fast spin echo", "steady-state free precession", "ssfp",
        "susceptibility-weighted imaging", "swi", "magnetic resonance elastography",
        "mre", "intraoperative mri", "iomri", "open mri", "closed bore mri",
        "high-field mri", "3t mri", "3 tesla mri", "7t mri", "ultra-high-field mri",
        "low-field mri", "pet/mri", "mr/pet hybrid",

        # ULTRASOUND & SONOGRAPHY
        "sonography", "sonogram", "us", "ultrasonography", "diagnostic ultrasound",
        "b-mode ultrasound", "brightness mode ultrasound", "a-mode ultrasound",
        "amplitude mode ultrasound", "m-mode ultrasound", "motion mode ultrasound",
        "doppler ultrasound", "doppler", "color doppler", "power doppler",
        "spectral doppler", "pulsed-wave doppler", "continuous-wave doppler",
        "duplex ultrasound", "triplex ultrasound", "elastography", "shear wave elastography",
        "strain elastography", "contrast-enhanced ultrasound", "ceus", "microbubble ultrasound",
        "3d ultrasound", "4d ultrasound", "real-time 3d ultrasound", "fetal ultrasound",
        "obstetric ultrasound", "pregnancy ultrasound", "transvaginal ultrasound",
        "endovaginal ultrasound", "transabdominal ultrasound", "transrectal ultrasound",
        "trus", "transperineal ultrasound", "transesophageal echocardiography", "tee",
        "transthoracic echocardiography", "tte", "stress echocardiography", "dobutamine stress echo",
        "vascular ultrasound", "carotid ultrasound", "carotid doppler", "venous ultrasound",
        "arterial ultrasound", "lower extremity venous duplex", "upper extremity venous duplex",
        "abdominal ultrasound", "hepatic ultrasound", "renal ultrasound", "kidney ultrasound",
        "bladder ultrasound", "gallbladder ultrasound", "spleen ultrasound", "pancreas ultrasound",
        "pelvic ultrasound", "transvaginal pelvic ultrasound", "breast ultrasound", "breast sonogram",
        "thyroid ultrasound", "thyroid sonogram", "scrotal ultrasound", "testicular ultrasound",
        "penile ultrasound", "musculoskeletal ultrasound", "msk ultrasound", "shoulder ultrasound",
        "knee ultrasound", "ankle ultrasound", "wrist ultrasound", "elbow ultrasound",
        "hip ultrasound (infant)", "neonatal head ultrasound", "cranial ultrasound",
        "ocular ultrasound", "orbital ultrasound", "endoscopic ultrasound", "eus",
        "intravascular ultrasound", "ivus", "intracardiac echocardiography", "ice",
        "laparoscopic ultrasound", "bronchial ultrasound", "ebus", "endo-bronchial ultrasound",
        "point-of-care ultrasound", "pocus", "bedside ultrasound", "emergency ultrasound",
        "e-fast", "extended focused assessment with sonography in trauma",
        "fast scan", "focused assessment with sonography in trauma",

        # NUCLEAR MEDICINE & PET
        "nuclear medicine scan", "gamma camera", "scintigraphy", "planar scintigraphy",
        "spect", "single photon emission computed tomography", "spect/ct",
        "pet", "positron emission tomography", "pet/ct", "pet/mri",
        "bone scan", "bone scintigraphy", "three-phase bone scan", "whole body bone scan",
        "thyroid scan", "thyroid uptake scan", "radioactive iodine uptake", "raiu",
        "parathyroid scan", "sestamibi scan", "mibi scan", "cardiac spect",
        "myocardial perfusion scan", "mps", "nuclear stress test", "cardiolite scan",
        "myoview scan", "ventilation-perfusion scan", "v/q scan", "lung scan",
        "renal scan", "renogram", "mag3 scan", "dmsa scan", "renal cortical scan",
        "hepatobiliary scan", "hida scan", "cholescintigraphy", "gallbladder scan",
        "gastric emptying scan", "gastric scintigraphy", "gastrointestinal bleed scan",
        "tagged red blood cell scan", "meckel's scan", "sentinel lymph node scan",
        "lymphoscintigraphy", "octreotide scan", "somatostatin receptor scintigraphy",
        "mibg scan", "metaiodobenzylguanidine scan", "indium white blood cell scan",
        "infection scan", "inflammation scan", "daTscan", "dopamine transporter scan",
        "amyloid pet scan", "amyloid imaging", "fdg pet", "fdg pet/ct", "florbetapir pet",
        "flutemetamol pet", "flortaucipir pet", "tau pet", "psma pet", "psma pet/ct",
        "prostate-specific membrane antigen pet", "ga-68 dotatate pet", "dotatate pet/ct",
        "f-18 fluciclovine pet", "axumin pet", "rubidium pet", "ammonia pet",
        "fluorodopa pet", "f-dopa pet", "fluorocholine pet", "c-11 choline pet",

        # FLUOROSCOPY & REAL-TIME X-RAY
        "real-time x-ray", "x-ray video", "dynamic x-ray", "continuous x-ray",
        "c-arm fluoroscopy", "mobile c-arm", "fixed fluoroscopy", "digital fluoroscopy",
        "image intensifier", "flat panel detector fluoroscopy", "barium swallow",
        "barium esophagram", "esophagram", "upper gi series", "upper gastrointestinal series",
        "barium meal", "small bowel follow-through", "sbft", "small intestine series",
        "barium enema", "lower gi series", "air contrast enema", "double contrast enema",
        "defecography", "voiding cystourethrogram", "vcug", "cystourethrogram",
        "retrograde urethrogram", "hysterosalpingogram", "hsg", "hysterosalpingography",
        "myelogram", "myelography", "ct myelogram", "arthrogram", "joint contrast study",
        "sialogram", "salivary gland study", "dacryocystogram", "tear duct study",
        "sinogram", "fistulogram", "loopogram", "ileal conduit study", "nephrostogram",
        "tubogram", "percutaneous transhepatic cholangiogram", "ptc",
        "endoscopic retrograde cholangiopancreatography", "ercp", "intraoperative cholangiogram",
        "discogram", "discography", "venogram", "venography", "digital subtraction angiography",
        "dsa", "angiogram", "arteriogram", "intra-arterial dsa",

        # BREAST IMAGING
        "mammogram", "mammography", "screening mammogram", "diagnostic mammogram",
        "digital mammogram", "full-field digital mammography", "ffdm", "3d mammogram",
        "breast tomosynthesis", "digital breast tomosynthesis", "dbt", "contrast-enhanced mammogram",
        "cesm", "contrast-enhanced spectral mammography", "breast mri", "breast mri with contrast",
        "abbreviated breast mri", "fast breast mri", "breast ultrasound", "breast sonogram",
        "automated breast ultrasound", "abus", "whole breast ultrasound", "breast elastography",
        "breast ductogram", "galactogram", "ductography", "pneumocystography", "breast cyst aspiration",
        "breast biopsy imaging guidance", "stereotactic breast biopsy", "mri-guided breast biopsy",
        "ultrasound-guided breast biopsy", "wire localization mammogram", "seed localization",
        "radioactive seed localization", "rsl", "breast lymphoscintigraphy", "sentinel node breast scan",

        # VASCULAR & CARDIAC IMAGING
        "cardiac cath", "cardiac catheterization", "coronary angiogram", "coronary angiography",
        "invasive coronary angiogram", "left heart cath", "right heart cath", "intravascular ultrasound",
        "ivus", "optical coherence tomography", "oct", "fractional flow reserve", "ffr",
        "instantaneous wave-free ratio", "ifr", "cardiac ct", "coronary cta", "ccta",
        "cardiac mri", "cmr", "cardiac pet", "cardiac spect", "cardiac nuclear scan",
        "aortogram", "aortic angiogram", "peripheral angiogram", "runoff study",
        "extremity angiogram", "renal angiogram", "mesenteric angiogram", "cerebral angiogram",
        "carotid angiogram", "vertebral angiogram", "pulmonary angiogram",
        "aortic arch angiogram", "thoracic aorta angiogram", "abdominal aorta angiogram",
        "venogram lower extremity", "venogram upper extremity", "inferior venacavogram",
        "ivc filter study", "superior venacavogram", "svc study",

        # DENTAL & MAXILLOFACIAL IMAGING
        "dental radiography", "intraoral x-ray", "periapical x-ray", "bitewing x-ray",
        "occlusal x-ray", "panoramic radiograph", "panorex", "panoramic x-ray",
        "cephalometric radiograph", "ceph x-ray", "lateral cephalogram", "cone beam ct",
        "dental cbct", "dental ct", "maxillofacial ct", "facial bone ct", "temporomandibular joint ct",
        "tmj ct", "temporomandibular joint mri", "tmj mri", "dental mri", "dental panoramic mri",
        "sialography (dental)", "salivary gland x-ray",

        # INTERVENTIONAL RADIOLOGY & GUIDED PROCEDURES
        "interventional radiology", "ir procedure", "image-guided procedure",
        "fluoroscopic guidance", "ct guidance", "ultrasound guidance", "mri guidance",
        "biopsy needle guidance", "aspiration guidance", "drainage guidance",
        "abscess drainage", "fluid aspiration", "thoracentesis", "thoracentesis guidance",
        "paracentesis", "paracentesis guidance", "lumbar puncture guidance",
        "joint injection guidance", "epidural injection guidance", "nerve block guidance",
        "tumor ablation guidance", "radiofrequency ablation guidance", "cryoablation guidance",
        "microwave ablation guidance", "vascular access guidance", "central line placement",
        "picc line placement", "peripherally inserted central catheter", "port placement",
        "biopsy (ct guided)", "biopsy (us guided)", "biopsy (fluoro guided)", "fine needle aspiration",
        "fna", "core needle biopsy", "cnb", "vacuum-assisted biopsy", "stereotactic biopsy",

        # ENDOSCOPY & INTERNAL VISUALIZATION (scope-based)
        "endoscopy", "endoscopic imaging", "video endoscopy", "capsule endoscopy",
        "pill cam", "wireless capsule endoscopy", "colonoscopy", "sigmoidoscopy",
        "flexible sigmoidoscopy", "rigid sigmoidoscopy", "proctoscopy", "anoscopy",
        "upper endoscopy", "esophagogastroduodenoscopy", "egd", "gastroscopy",
        "duodenoscopy", "enteroscopy", "balloon enteroscopy", "spiral enteroscopy",
        "bronchoscopy", "video bronchoscopy", "narrow band imaging bronchoscopy",
        "autofluorescence bronchoscopy", "nasopharyngoscopy", "laryngoscopy",
        "direct laryngoscopy", "indirect laryngoscopy", "rigid laryngoscopy",
        "flexible laryngoscopy", "rhinoscopy", "otoscopy", "ear endoscopy",
        "cystoscopy", "urethroscopy", "ureteroscopy", "nephroscopy", "hysteroscopy",
        "uterine endoscopy", "amnioscopy", "fetoscopy", "laparoscopy", "peritoneoscopy",
        "thoracoscopy", "mediastinoscopy", "arthroscopy", "joint endoscopy",
        "shoulder arthroscopy", "knee arthroscopy", "hip arthroscopy", "ankle arthroscopy",
        "wrist arthroscopy", "elbow arthroscopy", "ventriculoscopy", "neuroendoscopy",

        # MICROSCOPY & HISTOLOGY (original "microscope", "histology")
        "light microscopy", "brightfield microscopy", "phase contrast microscopy",
        "differential interference contrast microscopy", "dic", "darkfield microscopy",
        "fluorescence microscopy", "confocal microscopy", "laser scanning confocal microscopy",
        "lsm", "two-photon microscopy", "multiphoton microscopy", "super-resolution microscopy",
        "stimulated emission depletion microscopy", "sted", "structured illumination microscopy",
        "sim", "electron microscopy", "transmission electron microscopy", "tem",
        "scanning electron microscopy", "sem", "cryo-electron microscopy", "cryo-em",
        "atomic force microscopy", "afm", "digital microscopy", "whole slide imaging",
        "wsi", "virtual microscopy", "tissue histology", "histopathology", "histologic analysis",
        "frozen section histology", "permanent section histology", "paraffin section",
        "h&e stain", "hematoxylin and eosin stain", "immunohistochemistry", "ihc",
        "immunofluorescence", "in situ hybridization", "fish", "fluorescence in situ hybridization",
        "chromogenic in situ hybridization", "cis", "histochemistry", "enzyme histochemistry",
        "cytology", "cytopathology", "fine needle aspiration cytology", "fnac",
        "exfoliative cytology", "pap smear", "pap test cytology", "cervical cytology",
        "urine cytology", "pleural fluid cytology", "peritoneal fluid cytology",
        "csf cytology", "cerebrospinal fluid cytology", "histomorphometry",
        "image cytometry", "flow cytometry", "tissue microarray", "tma",

        # GENERAL & OTHER IMAGING MODALITIES
        "diagnostic imaging", "medical imaging", "clinical imaging", "in vivo imaging",
        "molecular imaging", "hybrid imaging", "optical imaging", "near-infrared imaging",
        "diffuse optical tomography", "dot", "photoacoustic imaging", "optoacoustic imaging",
        "thermography", "thermal imaging", "infrared thermography", "digital thermography",
        "electrical impedance tomography", "eit", "magnetic particle imaging", "mpi",
        "magnetic source imaging", "msi", "magnetoencephalography", "meg",
        "computer-aided detection", "cad", "computer-aided diagnosis", "cade",
        "teleradiology", "remote imaging", "portable imaging", "mobile imaging",
        "point-of-care imaging", "bedside imaging", "handheld ultrasound", "pocket ultrasound",
        "dental imaging", "veterinary imaging", "research imaging", "preclinical imaging",
    ])

    # asset_selector.py — _select_sources, lines 1101-1129
    def _select_sources(self, query: str, modality: str = "general", domain: str = None,
                         operation: str = "image", medical: bool = False,
                         scene_provider_domain: str = None) -> List[str]:
        q = query.lower()

        provider_domain = scene_provider_domain or domain or "general"

        if medical or scene_provider_domain == "medical":
            return ["wikimedia"]

        # MEDICAL-PEXELS-EXCLUDE: these precision routes are only ever
        # reached via medical-only trigger terms (_ANATOMY_ROUTE_TERMS /
        # _SCAN_ROUTE_TERMS), but `domain` is the authoritative medical signal
        # set by _is_medical_topic() upstream — gate on it explicitly rather
        # than relying on term-matching alone.
        _is_medical_domain = (domain == "medical")
        _is_structural_medical = (
            modality in {"diagram", "microscopy"}
            or "anatom" in q
            or any(t in q for t in _STRICT_ANATOMY_VOCAB_TERMS)
            or any(
                alias in q
                for aliases in _RETRIEVAL_MEDICAL_ENTITY_ALIASES.values()
                for alias in aliases
            )
        )

        # Precision routing: anatomy diagrams → wikimedia first
        if modality == "diagram" or any(k in q for k in self._ANATOMY_ROUTE_TERMS):
            if _is_medical_domain:
                sources = ["wikimedia", "pixabay"]
                logger.debug(" Source route: anatomy/diagram → %s", sources)
                return sources
            # General/static imagery still uses the complete configured
            # general-provider ecosystem.  Fall through to the registry
            # below so Wikimedia remains eligible without excluding
            # providers such as Unsplash.
            logger.debug(" Source route: general anatomy/diagram → registry")

        # Precision routing: scans / radiology → openi first
        _scan_route_match = any(
            (
                re.search(rf"(?<![a-z]){re.escape(k.strip())}(?![a-z])", q)
                if len(k.strip()) <= 3
                else k in q
            )
            for k in self._SCAN_ROUTE_TERMS
        )
        if _scan_route_match:
            sources = ["openi", "pixabay"] if _is_medical_domain else ["openi", "pexels", "pixabay"]
            # This precision route bypasses the registry-driven loop.
            # below (and its health-check gate), so an unhealthy Open-i was never
            # excluded here even after PROVIDER_REGISTRY["openi"]["requires_health_check"]
            # was turned on. Apply the same existing gate/threshold here instead of
            # building a second health system.
            if PROVIDER_REGISTRY.get("openi", {}).get("requires_health_check") and \
                    self._source_success_rate.get("openi", 0.0) < self._SOURCE_SUCCESS_THRESHOLD:
                sources = [s for s in sources if s != "openi"]
                logger.debug(" Source route: scan/radiology → %s (openi unhealthy, skipped)", sources)
            else:
                logger.debug(" Source route: scan/radiology → %s", sources)
            return sources

        # Stage 2A — registry-driven routing.
        domain_key = provider_domain
        candidates = []
        for name, cfg in PROVIDER_REGISTRY.items():
            if not cfg["enabled"] or domain_key not in cfg["domain_priority"]:
                continue
            # MEDICAL-PEXELS-EXCLUDE: keep Pexels out of structural
            # medical routes, while allowing it for clinical/general medical
            # scenes such as consultation, monitoring, and prevention.
            if domain_key == "medical" and name == "pexels" and _is_structural_medical:
                continue
            if cfg.get("requires_health_check"):
                if name == "pixabay" and operation == "video":
                    # A2: Pixabay-video eligibility (threshold + cooldown +
                    # single-probe recovery) is decided exclusively in
                    # _fetch_all_videos. Gating it here too, with a flat
                    # threshold check, would exclude Pixabay from `sources`
                    # before the video loop ever runs — permanently locking
                    # it out with no path back in, since a plain threshold
                    # check can't express "one probe call is now eligible".
                    pass
                else:
                    # A2: every other health-checked provider keeps its
                    # existing bare-name key; only Pixabay is operation-
                    # qualified, and only its image key is checked here
                    # (currently the only health-checked provider besides
                    # Pixabay is openi, which is image-only).
                    _health_key = self._pixabay_health_key("image") if name == "pixabay" else name
                    if self._source_success_rate.get(_health_key, 0.0) < self._SOURCE_SUCCESS_THRESHOLD:
                        continue
            candidates.append((name, cfg["domain_priority"][domain_key]))
        candidates.sort(key=lambda t: t[1])
        # MEDICAL-PEXELS-EXCLUDE: default fallback must not reintroduce
        # Pexels for medical scenes when the registry loop yields no candidates.
        _default_sources = ["wikimedia", "pixabay"] if domain_key == "medical" else ["pexels", "pixabay"]
        sources = [c[0] for c in candidates] or _default_sources
        logger.debug(" Source route: domain=%s → %s", domain_key, sources)
        return sources

    def _transform_query_for_provider(self, query: str, provider: str, anchor_term: str = None) -> str:
        cfg = PROVIDER_REGISTRY.get(provider, {})
        q, _retrieval_entity = _canonicalize_retrieval_medical_entity(query)

        # Provider-aware anatomy vocabulary. Only engages when the
        # incoming query already carries anatomy/diagram signal (same signal
        # _select_sources() uses for anatomy routing, plus an "anatom" prefix
        # check to also catch "anatomical"). Non-anatomy queries — lifestyle,
        # clinical interaction, general science — are returned unchanged for
        # every provider, so Pexels/Pixabay competitiveness there is untouched.
        ql = q.lower()
        is_anatomy_query = (
            "anatom" in ql
            or any(k in ql for k in _ANATOMY_SEARCH_MAP)
            or any(t in ql for t in _STRICT_ANATOMY_VOCAB_TERMS)
            or _retrieval_entity is not None
        )
        if is_anatomy_query:
            q = self._apply_provider_anatomy_vocabulary(q, provider)

        if cfg.get("query_transformer") == "wikimedia":
            cleaned = re.sub(r"-\S+", "", q)
            for term in self._VIDEO_MOTION_TERMS:
                cleaned = cleaned.replace(f" {term}", "")
            cleaned = " ".join(cleaned.split())
            compacted = _compact_narrative_query(
                cleaned,
                max_terms=4,
                anchor_term=anchor_term,
                protected_phrase=_retrieval_entity,
            )
            if compacted != cleaned:
                logger.info(
                    "RETRIEVAL_QUERY_NORMALIZED provider=wikimedia original=%r normalized=%r anchor=%r",
                    cleaned, compacted, anchor_term,
                )
            return compacted
        return q

    def _apply_provider_anatomy_vocabulary(self, query: str, provider: str) -> str:
        """Patch G: shape an anatomy-flavored query for one provider's search
        model, without ever changing the semantic subject. The subject itself
        (e.g. 'hippocampus') is left exactly as-is — only generic stock-photo
        contamination is stripped (for the two inventory-driven providers)
        and a minimal, system-agnostic anatomical marker is added if none is
        already present. Never invoked for non-anatomy queries (see caller).
        """
        ql = query.lower()

        # Strip stock-photo contamination for the educational/inventory
        # providers — this is precisely what produced 0-result phrasing like
        # "anatomy hippocampus people" / "anatomy hippocampus interaction".
        # Pexels is NOT stripped here — broader stock vocabulary is exactly
        # what its search model rewards, so its own terms are left intact.
        if provider in ("wikimedia", "pixabay"):
            cleaned = query
            for phrase in _STOCK_PHOTO_CONTAMINANT_PHRASES:
                cleaned = re.sub(rf"\b{re.escape(phrase)}\b", "", cleaned, flags=re.IGNORECASE)
            cleaned = " ".join(cleaned.split())
            query = cleaned or query  # never collapse the subject away
            ql = query.lower()

        if provider == "wikimedia":
            if not any(m in ql for m in _WIKIMEDIA_ANATOMY_MARKERS):
                # One marker word, not two: Commons ANDs terms, and
                # "anatomical diagram" (2 terms) rarely co-occurs in descriptions.
                query = f"{query} anatomy"
        elif provider == "pixabay":
            if not any(m in ql for m in _PIXABAY_ANATOMY_MARKERS):
                query = f"{query} medical illustration"
        elif provider == "pexels":
            # Pexels has no anatomical-diagram inventory; hyper-specific
            # clinical/latin phrasing returns 0 results there. Keep the
            # subject, broaden the framing instead of stripping it away.
            if not any(m in ql for m in _PEXELS_ANATOMY_MARKERS):
                query = f"{query} medical"

        return " ".join(query.split())

    def _build_video_queries(self, base_query: str) -> List[str]:
        """
        Expand a base query with motion-aware terms so Pexels surfaces
        real-world footage instead of static stock photos. (PATCH)
        """
        queries = [base_query]
        for suffix in self._VIDEO_MOTION_TERMS:
            candidate = f"{base_query} {suffix}"
            if candidate not in queries:
                queries.append(candidate)
        return queries[:8]  # cap at 8 to avoid rate-limit hammering

    def _pixabay_health_key(self, operation: str) -> str:
        """
        A2: operation-qualified health identity for Pixabay.

        Returns "pixabay:image" or "pixabay:video" so image and video calls
        never write to (or gate off of) the same success-rate entry. Only
        Pixabay is split this way — every other provider keeps its existing
        bare-name key, per the approved A2 design.
        """
        assert operation in ("image", "video"), f"unknown pixabay operation: {operation}"
        return f"pixabay:{operation}"

    def _update_source_rate(self, source: str, success: bool):
        """
        Exponential moving average of success rate per source. (PATCH)
        success=True  → call returned ≥1 asset
        success=False → call returned []
        """
        alpha = 0.2  # learning rate
        prev = self._source_success_rate.get(source, 1.0)
        self._source_success_rate[source] = round(
            alpha * (1.0 if success else 0.0) + (1 - alpha) * prev, 3
        )
        self._source_call_count[source] = self._source_call_count.get(source, 0) + 1
        logger.debug(
            "SourceRate[%s]=%.3f (calls=%d)",
            source, self._source_success_rate[source],
            self._source_call_count[source],
        )

    def _build_search_query(self, scene_data: Dict, topic: str) -> str:
        """
        Build API-friendly search query.
        Priority:
          1. Modality gate — anatomy override ONLY for diagram modality
          2. Body part from scene metadata
          3. Medical condition
          4. Scene text keywords
          5. Topic words

         For clinical/general modality, the anatomy override is skipped.
        "heart anatomy medical illustration" routes to wikimedia (diagrams);
        for a clinical scene we want "heart medical doctor" on pexels instead.
        """
        scene_text = scene_data.get("text", "")
        modality = scene_data.get("modality", "general")

        # ── 1. Anatomy override — all modalities except clinical ──────────────
        # clinical modality uses real-world photography; all others (general,
        # diagram, etc.) should route organ/body-part scenes to precise medical
        # queries so the API returns medical images rather than generic footage.
        if modality not in ("clinical",):
            anatomy_query = _extract_anatomy_query(scene_text, topic)
            if anatomy_query:
                logger.info(f" Anatomy override query: '{anatomy_query}'")
                return anatomy_query

        # Christian/Biblical enrichment.
        # Runs ONLY for biblical genre; skips anatomy/medical paths entirely.
        # Enriches Pexels queries toward ancient biblical-era visuals.
        if _detect_biblical_context(scene_text, topic):
            base_query = " ".join([
                w for w in scene_text.split()[:3] if len(w) > 3
            ]) or topic
            return _enrich_biblical_query(base_query, scene_text, topic)

        # ── 2. Body part ──────────────────────────────────────────────────────
        stopwords = {
            # ORIGINAL
            "the", "a", "an", "this", "that", "these", "those", "your", "their",
            "what", "when", "where", "which", "would", "could", "should", "will",
            "can", "may", "might", "how", "why", "who", "also", "very", "just",
            "from", "into", "with", "have", "been", "were", "they", "some", "most",
            "more", "such", "while", "about", "than", "then", "here", "there",

            # ARTICLES & DETERMINERS
            "the", "a", "an", "and", "nor", "or", "so", "but", "yet", "for",
            "this", "that", "these", "those", "some", "any", "no", "every", "each",
            "either", "neither", "both", "all", "several", "enough", "much", "many",
            "few", "little", "less", "more", "most", "such", "which", "what", "whose",
            "whom", "whatever", "whichever", "whoever", "whomever",

            # DEMONSTRATIVES
            "this", "that", "these", "those", "such", "same", "different",

            # POSSESSIVES & PRONOUNS
            "my", "your", "his", "her", "its", "our", "their", "one's",
            "mine", "yours", "hers", "ours", "theirs", "one",
            "i", "you", "he", "she", "it", "we", "they",
            "me", "him", "her", "us", "them",
            "myself", "yourself", "himself", "herself", "itself", "ourselves", "yourselves", "themselves",
            "thee", "thy", "thine", "ye", "thyself",

            # QUESTION WORDS (Interrogatives)
            "what", "when", "where", "which", "who", "whom", "whose", "why", "how",
            "whatever", "whenever", "wherever", "whichever", "whoever", "whomever",
            "whereby", "wherein", "whereupon", "wherever", "wheresoever",

            # MODALS & AUXILIARY VERBS
            "be", "am", "are", "is", "was", "were", "being", "been",
            "have", "has", "had", "having", "do", "does", "did", "doing",
            "can", "could", "will", "would", "shall", "should", "may", "might", "must",
            "ought", "need", "dare", "used to",

            # PREPOSITIONS
            "about", "above", "across", "after", "against", "along", "amid", "among",
            "around", "as", "at", "before", "behind", "below", "beneath", "beside",
            "between", "beyond", "by", "concerning", "considering", "despite",
            "down", "during", "except", "excepting", "for", "from", "given", "in",
            "inside", "into", "like", "near", "of", "off", "on", "onto", "out",
            "outside", "over", "past", "regarding", "round", "since", "through",
            "throughout", "to", "toward", "towards", "under", "underneath",
            "until", "unto", "up", "upon", "with", "within", "without",

            # CONJUNCTIONS
            "and", "or", "nor", "but", "so", "for", "yet", "either", "neither",
            "both", "not only", "as", "because", "since", "thus", "hence",
            "therefore", "whereas", "while", "whilst", "whereupon", "wherewith",

            # COMMON ADVERBS
            "very", "just", "also", "too", "only", "even", "so", "such", "quite",
            "rather", "somewhat", "somehow", "anyway", "anyways", "anywhere",
            "everywhere", "nowhere", "somewhere", "always", "never", "often",
            "sometimes", "usually", "frequently", "rarely", "seldom", "ever",
            "hardly", "barely", "scarcely", "almost", "nearly", "approximately",
            "actually", "basically", "literally", "seriously", "simply", "totally",
            "absolutely", "completely", "entirely", "fully", "perfectly", "purely",
            "quite", "rather", "really", "somewhat", "pretty", "fairly", "merely",
            "mostly", "largely", "generally", "particularly", "especially", "specifically",
            "namely", "instead", "otherwise", "otherwise", "else", "meanwhile",
            "nonetheless", "nevertheless", "notwithstanding", "accordingly",
            "consequently", "henceforth", "thence", "thenceforth", "thereby",
            "therein", "thereof", "thereon", "thereto", "therewith", "wherein",
            "whereof", "whereon", "whereto", "wherewith",

            # COMMON ADJECTIVES (filler)
            "different", "same", "other", "another", "such", "certain", "various",
            "several", "numerous", "multiple", "single", "double", "individual",
            "particular", "specific", "general", "common", "typical", "usual",
            "normal", "ordinary", "regular", "standard", "basic", "main", "major",
            "minor", "significant", "important", "necessary", "possible",
            "likely", "unlikely", "clear", "obvious", "simple", "complex",
            "easy", "hard", "difficult", "good", "bad", "nice", "fine", "great",
            "big", "small", "large", "little", "high", "low", "long", "short",
            "wide", "narrow", "deep", "shallow", "heavy", "light", "fast", "slow",
            "early", "late", "old", "new", "young", "current", "previous",
            "following", "various", "sundry", "diverse",

            # QUANTIFIERS & NUMBERS (general)
            "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
            "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth",
            "ninth", "tenth", "last", "next", "previous", "prior", "subsequent",
            "all", "every", "each", "both", "half", "whole", "entire", "total",
            "full", "complete", "partial", "some", "any", "no", "none", "zero",
            "several", "many", "much", "more", "most", "less", "least", "few",
            "fewer", "fewest", "little", "lesser", "enough", "plenty", "sufficient",
            "insufficient", "adequate", "inadequate", "numerous", "countless",
            "innumerable", "myriad", "multiple", "single", "alone", "only", "sole",

            # COMPARATIVES & SUPERLATIVES
            "more", "most", "less", "least", "better", "best", "worse", "worst",
            "greater", "greatest", "lesser", "least", "further", "farther",
            "closer", "closest", "higher", "highest", "lower", "lowest",
            "older", "oldest", "newer", "newest", "younger", "youngest",
            "earlier", "earliest", "later", "latest", "bigger", "biggest",
            "smaller", "smallest", "larger", "largest", "taller", "tallest",
            "shorter", "shortest", "wider", "widest", "narrower", "narrowest",
            "deeper", "deepest", "shallower", "shallowest", "heavier", "heaviest",
            "lighter", "lightest", "faster", "fastest", "slower", "slowest",

            # COMMON VERBS (non-content)
            "be", "am", "are", "is", "was", "were", "being", "been",
            "have", "has", "had", "having", "do", "does", "did", "doing",
            "get", "gets", "got", "getting", "become", "becomes", "became", "becoming",
            "seem", "seems", "seemed", "seeming", "appear", "appears", "appeared", "appearing",
            "say", "says", "said", "saying", "make", "makes", "made", "making",
            "go", "goes", "went", "going", "take", "takes", "took", "taking",
            "come", "comes", "came", "coming", "see", "sees", "saw", "seeing",
            "look", "looks", "looked", "looking", "find", "finds", "found", "finding",
            "give", "gives", "gave", "giving", "use", "uses", "used", "using",

            # MISCELLANEOUS FILLER WORDS
            "etc", "etc.", "namely", "including", "included", "includes", "including",
            "excluding", "excluded", "excludes", "particularly", "especially", "specifically",
            "generally", "usually", "typically", "commonly", "often", "sometimes",
            "occasionally", "frequently", "rarely", "seldom", "never", "always",
            "constantly", "continuously", "consistently", "invariably", "inevitably",
            "basically", "essentially", "fundamentally", "practically", "virtually",
            "nearly", "almost", "approximately", "roughly", "around", "about",
            "exactly", "precisely", "directly", "indirectly", "simply", "merely",
            "purely", "solely", "only", "just", "alone", "together", "separately",
            "individually", "collectively", "jointly", "mutually", "respectively",
            "consecutively", "alternatively", "optionally", "necessarily",
            "unnecessarily", "reasonably", "unreasonably", "arguably", "debatably",
            "potentially", "possibly", "probably", "certainly", "definitely",
            "absolutely", "positively", "negatively", "relatively", "comparatively",
            "proportionally", "inversely", "directly", "indirectly", "accordingly",
            "consequently", "subsequently", "previously", "previously",
            "meanwhile", "simultaneously", "concurrently", "subsequently",
            "hence", "thence", "thenceforth", "thenceforward", "thereafter",
            "thereupon", "whereupon", "hereafter", "hereby", "herein", "hereof",
            "hereto", "hereunder", "hereupon", "herewith", "thereabout",
            "thereafter", "thereby", "therefor", "therefore", "therefrom",
            "therein", "thereinafter", "thereof", "thereon", "thereto", "thereunder",
            "thereupon", "therewith", "whereafter", "whereby", "wherefrom",
            "wherein", "whereof", "whereon", "whereto", "whereunder", "wherewith",

            # LATIN & COMMON ABBREVIATIONS (filler)
            "e.g.", "e.g", "eg", "i.e.", "ie", "etc.", "etc", "et al.", "et al",
            "viz.", "viz", "vs.", "vs", "versus", "ca.", "ca", "circa",
            "ibid.", "ibid", "op. cit.", "loc. cit.", "passim", "infra", "supra",

            # CONTRACTIONS
            "i'm", "you're", "he's", "she's", "it's", "we're", "they're",
            "i've", "you've", "we've", "they've", "i'll", "you'll", "he'll",
            "she'll", "it'll", "we'll", "they'll", "i'd", "you'd", "he'd",
            "she'd", "it'd", "we'd", "they'd", "don't", "doesn't", "didn't",
            "isn't", "aren't", "wasn't", "weren't", "hasn't", "haven't",
            "hadn't", "won't", "wouldn't", "shan't", "shouldn't", "can't",
            "cannot", "couldn't", "mustn't", "mightn't", "needn't", "daren't",
            "oughtn't", "let's", "that's", "what's", "who's", "where's",
            "when's", "why's", "how's", "there's", "here's",

            # MISCELLANEOUS SYMBOLS (if cleaning text)
            "'s", "'re", "'ve", "'ll", "'d", "'t", "n't", "...", "…", "etc",
            "et cetera", "so-called", "so called",
        }
        query_parts = []

        body_part = scene_data.get("body_part", "")
        if body_part and body_part not in ("general", ""):
            query_parts.append(body_part)

        # ── 3. Medical condition ───────────────────────────────────────────────
        condition = scene_data.get("medical_condition", "")
        if condition and condition.strip():
            query_parts.append(condition)

        # ── 4. Scene text keywords ─────────────────────────────────────────────
        clean_text = re.sub(r"[^a-zA-Z0-9 ]", " ", scene_text).lower()
        words = clean_text.split()
        keywords = [w for w in words if w not in stopwords and len(w) > 3 and not w.isdigit()]
        for kw in keywords[:2]:
            if kw not in query_parts:
                query_parts.append(kw)

        # ── 5. Topic anchor ────────────────────────────────────────────────────
        clean_topic = re.sub(r"[^a-zA-Z0-9 ]", " ", topic).lower().strip()
        for tw in clean_topic.split()[:2]:
            if tw not in stopwords and tw not in query_parts:
                query_parts.append(tw)

        # De-duplicate, cap at 4 terms
        seen, unique = set(), []
        for p in query_parts:
            if p not in seen:
                seen.add(p)
                unique.append(p)

        result = " ".join(unique[:4]) if unique else clean_topic

        # RULE5: If >50% of the assembled query is generic filler, rebuild from specifics only.
        _GENERIC_FILLER = {
            "healthcare", "doctor", "hospital", "medical", "clinic",
            "b-roll", "wellness", "health", "doctors", "nurses", "nurse", "staff", "team",
        }
        _words = result.split()
        _generic_count = sum(1 for w in _words if w.lower() in _GENERIC_FILLER)
        _specificity = (len(_words) - _generic_count) / max(len(_words), 1)
        if _specificity < 0.5:
            _specific = []
            if body_part and body_part not in ("general", ""):
                _specific.append(body_part)
            if condition and condition.strip():
                _specific.append(condition)
            if not _specific:
                _specific = [w for w in clean_topic.split() if w not in _GENERIC_FILLER]
            result = " ".join(_specific[:4]) if _specific else clean_topic
            logger.info(
                " QUERY SPECIFICITY: generic=%d/%d (%.2f) — rebuilt: '%s'",
                _generic_count, len(_words), _specificity, result
            )

        # Enrich image-oriented queries with visual type hints based on domain
        _enrich_domain = scene_data.get("_domain", "")
        if not _enrich_domain:
            _enrich_domain = "medical" if modality in ("diagram", "clinical") else ""
            # Medical enrichment: ONLY activate when domain is genuinely medical.
            # Do NOT trigger on modality=="diagram" alone — diagrams exist for farming,
            # history, economics, etc. and must not receive medical vocabulary.
        if _enrich_domain == "medical":
            _med_enrichment = "anatomy diagram labeled illustration MRI CT scan educational graphic medical infographic"
            result = f"{result} {_med_enrichment}"
        elif modality == "diagram" and _enrich_domain not in ("medical",):
             # Non-medical diagram: use generic educational enrichment only
            result = f"{result} diagram infographic labeled illustration"
        elif _enrich_domain in ("historical", "biblical", "ancient"):
            result = f"{result} map illustration terrain artwork timeline"
        elif _enrich_domain == "educational":
            result = f"{result} diagram infographic labeled illustration"
        # 1B: Domain-aware negative prompts
        _NEGATIVE_PROMPTS = {
            "medical": " -fitness -wellness -lifestyle -gym -coffee -influencer -smiling -happy -office -nature -travel -sunset",
            "religious": " -wellness -travel -lifestyle -gym -coffee -influencer -nature -sunset -beach -ocean -motivational -cinematic",
            "sports": " -medical -hospital -anatomy -office -business -wellness",
            "historical": " -modern -smartphone -car -office -skyscraper -laptop",
        }

        _domain_hint = scene_data.get("_domain", "general")
        _negative = _NEGATIVE_PROMPTS.get(_domain_hint, "")
        if _negative:
            result = f"{result}{_negative}"
            logger.info(f" Added negative prompts for domain={_domain_hint}")


        logger.info(f" Search query: '{result}'")
        return result

    async def _download_with_retry(
            self,
            url: str,
            source: str,
            media_type: str,
            headers: Optional[Dict] = None,
            # B1: optional real asset metadata, threaded through to the
            # download-timeout classification boundary in AssetCache.download_asset().
            # Untrusted/absent by design — callers pass whatever the candidate
            # dict happens to carry (or nothing) via .get(), never assumed present.
            width: Optional[int] = None,
            height: Optional[int] = None,
            file_size: Optional[int] = None
    ) -> Optional[Path]:
        """
         single bounded outer call — AssetCache.download_asset()
        owns all retry/backoff/cooldown behavior internally. This wrapper
        only enforces the outer timeout ceiling below.
        On any failure → return None immediately so caller falls back to image.
        """
        if not url or not url.strip():
            self.asset_rejections["invalid_url"] = self.asset_rejections.get("invalid_url", 0) + 1
            logger.warning(" Skipping download — empty URL (source=%s)", source)
            return None

        try:
            # The cache owns one bounded active candidate window. This outer
            # ceiling prevents a caller from waiting beyond that same window;
            # per-URL cooldown remains state only and is not slept here.
            _outer_timeout = (
                getattr(self.cache, "_WIKIMEDIA_MAX_TRANSFER_DEADLINE_SECS", 90.0)
                if source == "wikimedia" else 150.0
            )
            result = await asyncio.wait_for(
                self.cache.download_asset(
                    url=url,
                    source=source,
                    media_type=media_type,
                    headers=headers,
                    width=width,
                    height=height,
                    file_size=file_size
                ),
                timeout=_outer_timeout
            )
            return result or None
        except asyncio.TimeoutError:
            logger.warning(" Download timeout (fail-fast) source=%s url=%s", source, url[:80])
        except Exception as e:
            logger.warning("Download error (fail-fast): %s", e)

        logger.debug("Download failed – caller will use image fallback")
        return None
    # ── API fetchers ───────────────────────────────────────────────────────────

    async def _fetch_all_images(self, query: str, modality: str = "general", domain: str = None,
                                 allowed_sources: Optional[List[str]] = None,
                                 anchor_term: str = None, medical: bool = False,
                                 scene_provider_domain: str = None) -> List[Dict]:
        domain_key = domain or "general"
        if medical or scene_provider_domain == "medical":
            sources = ["wikimedia"]
        elif allowed_sources is not None:
            sources = list(allowed_sources)
        else:
            sources = self._select_sources(
                query, modality, domain, operation="image", medical=medical,
                scene_provider_domain=scene_provider_domain,
            )
        provider_domain_key = scene_provider_domain or domain_key
        tiers: Dict[int, List[str]] = {}
        for s in sources:
            cfg = PROVIDER_REGISTRY.get(s, {})
            p = cfg.get("domain_priority", {}).get(provider_domain_key, 99)
            tiers.setdefault(p, []).append(s)

        assets: List[Dict] = []
        logger.info(" PROVIDER_ORDER domain=%s sources=%s", provider_domain_key, sources)
        for tier in sorted(tiers.keys()):
            tasks, tier_sources = [], []
            for source in tiers[tier]:
                q = self._transform_query_for_provider(query, source, anchor_term=anchor_term)
                if source == 'pexels' and self.api_keys.get('pexels'):
                    tasks.append(self._fetch_pexels_images(q));
                    tier_sources.append(source)
                elif source == 'pixabay' and self.api_keys.get('pixabay'):
                    tasks.append(self._fetch_pixabay_images(q));
                    tier_sources.append(source)
                elif source == 'unsplash' and self.api_keys.get('unsplash'):
                    tasks.append(self._fetch_unsplash_images(q));
                    tier_sources.append(source)
                elif source == 'wikimedia':
                    tasks.append(self._fetch_wikimedia_images(q, anchor_term=anchor_term));
                    tier_sources.append(source)
                elif source == 'openi':
                    tasks.append(self._fetch_openi_images(q));
                    tier_sources.append(source)
            if not tasks:
                continue
            _t0 = time.time()
            results = await asyncio.gather(*tasks, return_exceptions=True)
            _latency = time.time() - _t0
            for src, result in zip(tier_sources, results):
                # A2: only Pixabay's health identity is operation-qualified;
                # _provider_health (call/latency stats, not the gate) stays
                # keyed by bare `src` for every provider, unchanged.
                _health_key = self._pixabay_health_key("image") if src == "pixabay" else src
                if isinstance(result, list):
                    self._update_source_rate(_health_key, bool(result))
                    self._provider_health.setdefault(src, {"returned": 0, "timeout_count": 0, "latency_sum": 0.0,
                                                           "calls": 0})
                    self._provider_health[src]["returned"] += len(result)
                    self._provider_health[src]["latency_sum"] += _latency
                    self._provider_health[src]["calls"] += 1
                    assets.extend(result)
                    logger.info("Provider=%s query='%s' returned=%d", src, query[:60], len(result))
                else:
                    self._update_source_rate(_health_key, False)
                    self._provider_health.setdefault(src, {"returned": 0, "timeout_count": 0, "latency_sum": 0.0,
                                                           "calls": 0})
                    self._provider_health[src]["timeout_count"] += 1
                    logger.info("Provider=%s query='%s' failed=%s", src, query[:60], result)

        if assets:
            _src_tally: dict = {}
            _src_tally: dict = {}
            for _a in assets:
                _src_tally[_a.get("source", "?")] = _src_tally.get(_a.get("source", "?"), 0) + 1
            if assets:
                _winner = max(_src_tally, key=_src_tally.get)
                logger.info(" IMAGE_PROVIDER winner=%s | counts=%s", _winner, _src_tally)
            logger.info(
                " [IMAGE_FETCH] domain=%s query=%r total=%d counts=%s",
                domain_key, query[:60], len(assets), _src_tally,
            )

            classify_assets(assets)
        for _a in assets:
            if _a.get("source") == "wikimedia":
                logger.info(
                    "WIKIMEDIA_CLASSIFICATION_DEBUG url=%r mime=%r extension=%r media_type=%r",
                    _a.get("url"), _a.get("mime"), _a.get("extension"), _a.get("media_type"),
                )
        return assets

    async def _fetch_wikimedia_images(self, query: str, anchor_term: str = None) -> List[Dict]:
        """Fetch Wikimedia images, relaxing the query when it returns nothing.

        Commons ANDs all terms, so a long keyword query usually returns 0.
        Each shorter variant is tried only if the previous one came back empty
        for a non-transient reason (429/503/504/timeouts stop the ladder so we
        never multiply load on a throttled endpoint).
        """
        _protected = getattr(self, "_wikimedia_protected_terms", None) or None
        for _i, _variant in enumerate(_wikimedia_relaxed_queries(query, anchor_term, _protected)):
            self._wikimedia_last_status = 200
            _assets = await self._fetch_wikimedia_images_single(_variant, anchor_term=anchor_term)
            if _assets:
                if _i:
                    logger.info(
                        "WIKIMEDIA_QUERY_RELAXED step=%d original=%r used=%r results=%d",
                        _i, query, _variant, len(_assets),
                    )
                return _assets
            if getattr(self, "_wikimedia_last_status", 200) in (429, 503, 504, None):
                break
        return []

    async def _fetch_wikimedia_images_single(self, query: str, anchor_term: str = None) -> List[Dict]:
        """Fetch Wikimedia images with retry/backoff on transient failures.

     WIKIMEDIA_ONLY scenes have no cross-provider fallback (by design —
     see [STATIC_VISUAL_SOURCE_POLICY]), so a bare 429/503/timeout here
     used to mean an immediate empty result for the whole scene. This
     retries those specific transient cases (not permanent 4xx like a
     malformed query) before giving up.
     """
        _max_attempts = 3
        _backoff_base = 1.5  # seconds; doubles each retry, honors Retry-After if present
        _last_status = None
        for _attempt in range(1, _max_attempts + 1):
            _assets, _status, _retry_after = await self._fetch_wikimedia_images_once(query, anchor_term=anchor_term)
            _last_status = _status
            if _assets:
                return _assets
            _is_retryable = _status in (429, 503, 504, None)  # None == connection/timeout error
            if not _is_retryable or _attempt == _max_attempts:
                break
            _sleep_for = _retry_after if _retry_after else _backoff_base * (2 ** (_attempt - 1))
            logger.info(
                "WIKIMEDIA_RETRY attempt=%d/%d status=%s query=%r sleeping=%.1fs",
                _attempt, _max_attempts, _status, query, _sleep_for,
            )
            await asyncio.sleep(_sleep_for)
        if _last_status in (429, 503, 504, None):
            logger.warning("WIKIMEDIA_RETRY_EXHAUSTED query=%r last_status=%s", query, _last_status)
        self._wikimedia_last_status = _last_status
        return []

    async def _fetch_wikimedia_images_once(self, query: str, anchor_term: str = None):
        import aiohttp
        import json as _json
        import traceback as _traceback
        url = "https://commons.wikimedia.org/w/api.php"
        # Restrict Commons' own search to raster/bitmap files — the only
        # MIME types accepted by the allowlist below (jpeg/png/webp/gif).
        # This keeps PDFs (and SVG "drawing" files, also unsupported by
        # that allowlist) out of the result set at the search stage,
        # instead of downloading them and rejecting them afterward.
        # `query` itself is left untouched — it's still what every
        # WIKIMEDIA_REQUEST/WIKIMEDIA_SUMMARY log line reports via
        # transformed_query=%r / query=%r for diagnostics; the actual
        # request string (with the filetype restriction) is visible via
        # the existing params=%r logging below, so no new log is needed.
        _gsrsearch = f"{query} filetype:bitmap"
        params = {
            "action": "query",
            "generator": "search",
            "gsrsearch": _gsrsearch,
            "gsrnamespace": 6,
            "gsrlimit": 20,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata|mime|size",
            "format": "json"
        }
        _t0 = time.monotonic()
        _status = None
        _pages_returned = 0
        _pages_with_imageinfo = 0
        _pages_skipped = 0
        _assets_created = 0
        _unsupported_mime = 0
        _namespace_histogram: Dict[int, int] = {}

        logger.info(
            "WIKIMEDIA_REQUEST url=%s params=%r transformed_query=%r",
            url, params, query,
        )

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                        url, params=params, timeout=20,
                        headers={"User-Agent": self._WIKIMEDIA_UA},
                ) as resp:
                    _status = resp.status
                    _headers = resp.headers
                    _important_headers = {
                        k: _headers.get(k)
                        for k in ("Content-Type", "Content-Length", "Date", "Server", "X-Cache")
                        if _headers.get(k) is not None
                    }
                    logger.info(
                        "WIKIMEDIA_RESPONSE status=%s final_url=%s content_type=%s headers=%r",
                        _status, str(resp.url), _headers.get("Content-Type"), _important_headers,
                    )

                    # Parse once for both logging and asset extraction
                    try:
                        data = await resp.json(content_type=None)
                    except (_json.JSONDecodeError, UnicodeDecodeError) as parse_err:
                        # JSON parse failed — capture raw text for diagnostics
                        raw_body = await resp.text()
                        logger.warning(
                            "WIKIMEDIA_JSON_ERROR exception=%r raw_body_preview=%r",
                            parse_err, raw_body[:1000],
                        )
                        return [], _status, None

                    if resp.status != 200:
                        logger.warning(
                            "WIKIMEDIA_HTTP_ERROR status=%s query=%r",
                            _status, query,
                        )
                        _retry_after_hdr = _headers.get("Retry-After")
                        _retry_after_val = None
                        if _retry_after_hdr:
                            try:
                                _retry_after_val = float(_retry_after_hdr)
                            except ValueError:
                                _retry_after_val = None
                        return [], _status, _retry_after_val

                    top_keys = list(data.keys()) if isinstance(data, dict) else []
                    _continue_token = data.get("continue") if isinstance(data, dict) else None
                    _query_block = data.get("query", {}) if isinstance(data, dict) else {}
                    _query_keys = list(_query_block.keys()) if isinstance(_query_block, dict) else []
                    pages = _query_block.get("pages", {}) if isinstance(_query_block, dict) else {}
                    _pages_present = pages is not None and len(pages) > 0
                    logger.info(
                        "WIKIMEDIA_SCHEMA keys=%r continue=%r query_keys=%r pages_present=%s page_count=%d",
                        top_keys, _continue_token, _query_keys, _pages_present, len(pages),
                    )

                    assets = []
                    for pid, p in pages.items():
                        _pages_returned += 1
                        _title = p.get("title", "")
                        _ns = p.get("ns")
                        _imageinfo_list = p.get("imageinfo")
                        _has_imageinfo = bool(_imageinfo_list)
                        _namespace_histogram[_ns] = _namespace_histogram.get(_ns, 0) + 1

                        if not _has_imageinfo:
                            _pages_skipped += 1
                            continue

                        _pages_with_imageinfo += 1
                        _info = p.get("imageinfo", [{}])[0]
                        img = _info.get("url")
                        if img:
                            _mime = (_info.get("mime") or "").split(";")[0].strip().lower()
                            if _mime and _mime not in ("image/jpeg", "image/png", "image/webp", "image/gif"):
                                _unsupported_mime += 1
                                continue
                            _meta = _info.get("extmetadata", {}) or {}
                            _page_title = p.get("title", "")

                            # F: enrich with ImageDescription / Categories
                            # from extmetadata. Falls back to title-only behavior
                            # when Wikimedia metadata is absent, per existing
                            # 'description'/'tags' schema (no parallel schema).
                            _raw_img_desc = (_meta.get("ImageDescription") or {}).get("value", "")
                            _wm_description = self._clean_wikimedia_html(_raw_img_desc)

                            _raw_categories = (_meta.get("Categories") or {}).get("value", "")
                            _wm_categories = self._parse_wikimedia_categories(_raw_categories)

                            if _wm_categories:
                                _tag_parts = ([_page_title] if _page_title else []) + _wm_categories
                                _wm_tags = ", ".join(_tag_parts)
                            else:
                                _wm_tags = _page_title

                            assets.append({
                                'source': 'wikimedia',
                                'type': 'image',
                                'url': img,
                                'title': _page_title,
                                'tags': _wm_tags,
                                'description': _wm_description,
                                'filename': f"wikimedia_{pid}.jpg",
                                'width': self._safe_int(_info.get("width"), 0),
                                'height': self._safe_int(_info.get("height"), 0),
                                # B1: iiprop already requests "size" (see
                                # request params above); it was fetched but
                                # discarded. Surfaced here as file_size so the
                                # download-timeout classification boundary has
                                # real byte-size metadata for this candidate.
                                'file_size': self._safe_int(_info.get("size"), 0),
                                'license': _meta.get("LicenseShortName", {}).get("value"),
                                'attribution': _meta.get("Artist", {}).get("value"),
                                'source_url': img,
                                'mime': _info.get("mime"),  # ← ADDED: Phase 1A MIME field
                                'query': query,
                            })
                            _assets_created += 1

                    logger.info(
                        "WIKIMEDIA_NAMESPACE_SUMMARY query=%r pages=%d namespaces=%r "
                        "imageinfo_pages=%d no_imageinfo_pages=%d assets_created=%d",
                        query, _pages_returned, _namespace_histogram,
                        _pages_with_imageinfo, _pages_skipped, _assets_created,
                    )
                    logger.info(
                        "WIKIMEDIA_SUMMARY request_status=%r pages_returned=%d pages_with_imageinfo=%d "
                        "pages_skipped=%d unsupported_mime=%d assets_created=%d elapsed_sec=%.3f query=%r",
                        _status, _pages_returned, _pages_with_imageinfo, _pages_skipped,
                        _unsupported_mime, _assets_created, time.monotonic() - _t0, query,
                    )
                    return assets, _status, None

        except Exception as e:
            logger.warning(
                "WIKIMEDIA_EXCEPTION exception=%s traceback=%s query=%r elapsed_sec=%.3f",
                e, _traceback.format_exc(), query, time.monotonic() - _t0,
            )

        logger.info(
            "WIKIMEDIA_SUMMARY request_status=%r pages_returned=%d pages_with_imageinfo=%d "
            "pages_skipped=%d unsupported_mime=%d assets_created=%d elapsed_sec=%.3f query=%r",
            _status, _pages_returned, _pages_with_imageinfo, _pages_skipped,
            _unsupported_mime, _assets_created, time.monotonic() - _t0, query,
        )
        return [], _status, None

    # CHANGE 4: Wikimedia video/animation MIME allowlist. Deliberately
    # narrower than the image allowlist — only actual video containers the
    # existing FFmpeg/MoviePy pipeline already handles for every other
    # provider's video assets. GIF is intentionally NOT here: it is already
    # accepted by the image path's MIME allowlist (image/gif, see
    # _fetch_wikimedia_images_once) and continues to compete as an image
    # candidate rather than becoming a new, unverified video code path.
    _WIKIMEDIA_VIDEO_MIME_EXT = {
        "video/webm": "webm",
        "video/ogg": "ogv",
    }

    async def _fetch_wikimedia_videos(self, query: str, anchor_term: str = None) -> List[Dict]:
        """Fetch Wikimedia video/animation candidates, with the same
        retry/backoff shape as _fetch_wikimedia_images (see that method's
        docstring — WIKIMEDIA_ONLY scenes have no cross-provider fallback)."""
        _max_attempts = 3
        _backoff_base = 1.5
        _last_status = None
        for _attempt in range(1, _max_attempts + 1):
            _assets, _status, _retry_after = await self._fetch_wikimedia_videos_once(query, anchor_term=anchor_term)
            _last_status = _status
            if _assets:
                return _assets
            _is_retryable = _status in (429, 503, 504, None)
            if not _is_retryable or _attempt == _max_attempts:
                break
            _sleep_for = _retry_after if _retry_after else _backoff_base * (2 ** (_attempt - 1))
            logger.info(
                "WIKIMEDIA_VIDEO_RETRY attempt=%d/%d status=%s query=%r sleeping=%.1fs",
                _attempt, _max_attempts, _status, query, _sleep_for,
            )
            await asyncio.sleep(_sleep_for)
        if _last_status in (429, 503, 504, None):
            logger.warning("WIKIMEDIA_VIDEO_RETRY_EXHAUSTED query=%r last_status=%s", query, _last_status)
        return []

    async def _fetch_wikimedia_videos_once(self, query: str, anchor_term: str = None):
        """Same Commons `generator=search` shape as _fetch_wikimedia_images_once,
        but scoped to filetype:video and gated on the video MIME allowlist
        instead of the bitmap/image one. Unsupported containers (e.g. Ogg
        Theora audio-only, or anything not in _WIKIMEDIA_VIDEO_MIME_EXT) are
        rejected here rather than passed through mislabeled."""
        import aiohttp
        import json as _json
        import traceback as _traceback
        url = "https://commons.wikimedia.org/w/api.php"
        _gsrsearch = f"{query} filetype:video"
        params = {
            "action": "query",
            "generator": "search",
            "gsrsearch": _gsrsearch,
            "gsrnamespace": 6,
            "gsrlimit": 20,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata|mime|size|duration",
            "format": "json"
        }
        _t0 = time.monotonic()
        _status = None
        _pages_returned = 0
        _pages_with_imageinfo = 0
        _pages_skipped = 0
        _assets_created = 0
        _unsupported_mime = 0
        _namespace_histogram: Dict[int, int] = {}

        logger.info(
            "WIKIMEDIA_VIDEO_REQUEST url=%s params=%r transformed_query=%r",
            url, params, query,
        )

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                        url, params=params, timeout=20,
                        headers={"User-Agent": self._WIKIMEDIA_UA},
                ) as resp:
                    _status = resp.status
                    _headers = resp.headers

                    try:
                        data = await resp.json(content_type=None)
                    except (_json.JSONDecodeError, UnicodeDecodeError) as parse_err:
                        raw_body = await resp.text()
                        logger.warning(
                            "WIKIMEDIA_VIDEO_JSON_ERROR exception=%r raw_body_preview=%r",
                            parse_err, raw_body[:1000],
                        )
                        return [], _status, None

                    if resp.status != 200:
                        logger.warning(
                            "WIKIMEDIA_VIDEO_HTTP_ERROR status=%s query=%r",
                            _status, query,
                        )
                        _retry_after_hdr = _headers.get("Retry-After")
                        _retry_after_val = None
                        if _retry_after_hdr:
                            try:
                                _retry_after_val = float(_retry_after_hdr)
                            except ValueError:
                                _retry_after_val = None
                        return [], _status, _retry_after_val

                    _query_block = data.get("query", {}) if isinstance(data, dict) else {}
                    pages = _query_block.get("pages", {}) if isinstance(_query_block, dict) else {}

                    assets = []
                    for pid, p in pages.items():
                        _pages_returned += 1
                        _ns = p.get("ns")
                        _imageinfo_list = p.get("imageinfo")
                        _has_imageinfo = bool(_imageinfo_list)
                        _namespace_histogram[_ns] = _namespace_histogram.get(_ns, 0) + 1

                        if not _has_imageinfo:
                            _pages_skipped += 1
                            continue

                        _pages_with_imageinfo += 1
                        _info = p.get("imageinfo", [{}])[0]
                        vid_url = _info.get("url")
                        if not vid_url:
                            continue

                        _mime = (_info.get("mime") or "").split(";")[0].strip().lower()
                        _ext = self._WIKIMEDIA_VIDEO_MIME_EXT.get(_mime)
                        if not _ext:
                            # Rejects unsupported containers (e.g. Ogg audio,
                            # or any container our download/render stack
                            # hasn't been verified against) instead of
                            # guessing they'll work as video.
                            _unsupported_mime += 1
                            continue

                        _meta = _info.get("extmetadata", {}) or {}
                        _page_title = p.get("title", "")

                        _raw_img_desc = (_meta.get("ImageDescription") or {}).get("value", "")
                        _wm_description = self._clean_wikimedia_html(_raw_img_desc)

                        _raw_categories = (_meta.get("Categories") or {}).get("value", "")
                        _wm_categories = self._parse_wikimedia_categories(_raw_categories)

                        if _wm_categories:
                            _tag_parts = ([_page_title] if _page_title else []) + _wm_categories
                            _wm_tags = ", ".join(_tag_parts)
                        else:
                            _wm_tags = _page_title

                        assets.append({
                            'source': 'wikimedia',
                            'type': 'video',
                            'url': vid_url,
                            'title': _page_title,
                            'tags': _wm_tags,
                            'description': _wm_description,
                            'filename': f"wikimedia_video_{pid}.{_ext}",
                            'width': self._safe_int(_info.get("width"), 0),
                            'height': self._safe_int(_info.get("height"), 0),
                            'duration': self._safe_int(_info.get("duration"), 0),
                            # B1: iiprop already requests "size" (see
                            # request params above); it was fetched but
                            # discarded. Surfaced here as file_size so the
                            # download-timeout classification boundary has
                            # real byte-size metadata for this candidate.
                            'file_size': self._safe_int(_info.get("size"), 0),
                            'license': _meta.get("LicenseShortName", {}).get("value"),
                            'attribution': _meta.get("Artist", {}).get("value"),
                            'source_url': vid_url,
                            'mime': _info.get("mime"),
                            'query': query,
                        })
                        _assets_created += 1

                    logger.info(
                        "WIKIMEDIA_VIDEO_SUMMARY request_status=%r pages_returned=%d pages_with_imageinfo=%d "
                        "pages_skipped=%d unsupported_mime=%d assets_created=%d elapsed_sec=%.3f query=%r",
                        _status, _pages_returned, _pages_with_imageinfo, _pages_skipped,
                        _unsupported_mime, _assets_created, time.monotonic() - _t0, query,
                    )
                    return assets, _status, None

        except Exception as e:
            logger.warning(
                "WIKIMEDIA_VIDEO_EXCEPTION exception=%s traceback=%s query=%r elapsed_sec=%.3f",
                e, _traceback.format_exc(), query, time.monotonic() - _t0,
            )

        return [], _status, None

    async def _fetch_all_videos(self, query: str, modality: str = "general", domain: str = None,
                                medical: bool = False,
                                scene_provider_domain: str = None) -> List[Dict]:
        sources = self._select_sources(query, modality, domain, operation="video", medical=medical,
                                       scene_provider_domain=scene_provider_domain)

        tasks_meta = []  # (source, coroutine)
        _pixabay_probe_this_call = False  # settled against the result below
        for source in sources:
            if source == "pexels" and self.api_keys.get("pexels"):
                tasks_meta.append((source, self._fetch_pexels_videos(query)))
            elif source == "pixabay" and self.api_keys.get("pixabay"):
                # A2: video-only gate — threshold, then cooldown, then a
                # single probe once the cooldown expires.
                _video_key = self._pixabay_health_key("video")
                _rate = self._source_success_rate.get(_video_key, 0.0)
                _now = time.time()
                if _rate >= self._SOURCE_SUCCESS_THRESHOLD:
                    # Normal gate passes — no cooldown involved.
                    tasks_meta.append((source, self._fetch_pixabay_videos(query)))
                elif self._pixabay_video_cooldown_until is None:
                    # Gate just tripped (first time we've seen it below
                    # threshold since the last time it recovered/settled).
                    # Arm the cooldown and skip this call; do NOT probe yet.
                    self._pixabay_video_cooldown_until = _now + self._PIXABAY_VIDEO_COOLDOWN_SECS
                    logger.info(
                        " Pixabay video below gate (rate=%.2f) — cooldown armed for %.0fs",
                        _rate, self._PIXABAY_VIDEO_COOLDOWN_SECS,
                    )
                elif self._pixabay_video_probe_pending:
                    # Checkpoint 6 / Defect 1: a probe is already in
                    # flight from a concurrent _fetch_all_videos() call on
                    # this same AssetSelector (intelligent_orchestrator.py
                    # runs several of these concurrently under
                    # asyncio.Semaphore(4)).
                    logger.info(
                        " Pixabay video skipped (probe already in flight, rate=%.2f)",
                        _rate,
                    )
                elif _now >= self._pixabay_video_cooldown_until:
                    # Cooldown expired — exactly ONE probe call is eligible.
                    _pixabay_probe_this_call = True
                    self._pixabay_video_probe_pending = True
                    logger.info(" Pixabay video PROBE firing (rate=%.2f, cooldown expired)", _rate)
                    tasks_meta.append((source, self._fetch_pixabay_videos(query)))
                else:
                    logger.info(
                        " Pixabay video skipped (rate=%.2f, cooldown %.0fs remaining)",
                        _rate, self._pixabay_video_cooldown_until - _now,
                    )
            elif source == "wikimedia" and medical:
                # Medical source policy explicitly permits Wikimedia video,
                # including medical scenes whose display domain is sports.
                tasks_meta.append((source, self._fetch_wikimedia_videos(query)))
            # unsplash / openi are image-only — skip for videos. Wikimedia is
            # image-only everywhere except the medical-video branch above.

        if not tasks_meta:
            return []

        try:
            results = await asyncio.gather(*[t[1] for t in tasks_meta], return_exceptions=True)
        except asyncio.CancelledError:
            # Checkpoint 6 / Defect 2: get_best_asset() wraps this call.
            # in asyncio.wait_for(...). If that timeout fires while a
            # Pixabay probe is in flight, the Task running this coroutine is
            # cancelled at this await — before the settlement loop below
            # ever runs — which used to leave probe_pending stuck True and
            # cooldown_until stuck in the past.
            if _pixabay_probe_this_call and self._pixabay_video_probe_pending:
                self._pixabay_video_probe_pending = False
                self._pixabay_video_cooldown_until = time.time() + self._PIXABAY_VIDEO_COOLDOWN_SECS
                logger.info(
                    " Pixabay video PROBE cancelled — cooldown re-armed for %.0fs",
                    self._PIXABAY_VIDEO_COOLDOWN_SECS,
                )
            raise
        assets = []
        _video_src_tally: dict = {}
        for (source, _), result in zip(tasks_meta, results):
            if source == "pixabay":
                _video_key = self._pixabay_health_key("video")
                _success = isinstance(result, list) and bool(result)
                # Existing EMA math, untouched — the probe only restores the
                # ability to observe health, it never forces the score up.
                self._update_source_rate(_video_key, _success)
                if _success:
                    assets.extend(result)
                    _video_src_tally[source] = _video_src_tally.get(source, 0) + len(result)
                elif isinstance(result, Exception):
                    logger.debug("Fetch video error [%s]: %s", source, result)
                if _pixabay_probe_this_call and self._pixabay_video_probe_pending:
                    self._pixabay_video_probe_pending = False
                    if _success:
                        # Recovered enough to observe — let the normal gate
                        # (threshold check above) govern from here.
                        self._pixabay_video_cooldown_until = None
                    else:
                        # Probe failed — re-arm the cooldown so we don't
                        # hammer Pixabay; do not fire again until it expires.
                        self._pixabay_video_cooldown_until = time.time() + self._PIXABAY_VIDEO_COOLDOWN_SECS
                        logger.info(" Pixabay video PROBE failed — cooldown re-armed for %.0fs",
                                    self._PIXABAY_VIDEO_COOLDOWN_SECS)
            else:
                if isinstance(result, list) and result:
                    self._update_source_rate(source, True)
                    assets.extend(result)
                    _video_src_tally[source] = _video_src_tally.get(source, 0) + len(result)
                else:
                    self._update_source_rate(source, False)
                    if isinstance(result, Exception):
                        logger.debug("Fetch video error [%s]: %s", source, result)

        logger.info(
            " [VIDEO_FETCH] query=%r domain=%s total=%d counts=%s",
            query, domain, len(assets), _video_src_tally,
        )

        # ── Phase 1A: same single authoritative classification point as the ──
        # image path (Invariant 2 — one implementation, called exactly once).
        classify_assets(assets)
        return assets
    async def _fetch_pexels_images(self, query: str) -> List[Dict]:
        key = self.api_keys.get('pexels')
        if not key: return []
        timeout_obj = aiohttp.ClientTimeout(total=5, connect=3)  #
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    "https://api.pexels.com/v1/search",
                    headers={'Authorization': key},
                    params={'query': query, 'per_page': 8},
                    timeout=timeout_obj
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return [{
                            'source': 'pexels', 'type': 'image',
                            'url': p.get('src', {}).get('large', ''),
                            'title': p.get('alt', ''),
                            'tags':  p.get('alt', ''),
                            'filename': f"pexels_{p['id']}.jpg",
                            'width': p.get('width', 0), 'height': p.get('height', 0),
                        } for p in data.get('photos', [])]
        except (aiohttp.ClientConnectorError, aiohttp.ClientConnectionError, ConnectionError) as e:
            self._log_provider_connection_issue('pexels', e)
        except Exception as e:
            logger.debug(f"Pexels images error: {e}")
        return []

    async def _fetch_pexels_videos(self, query: str) -> List[Dict]:
        key = self.api_keys.get('pexels')
        if not key: return []
        timeout_obj = aiohttp.ClientTimeout(total=5, connect=3)  #
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                        "https://api.pexels.com/videos/search",
                        headers={'Authorization': key},
                        params={'query': query, 'per_page': 8, 'orientation': 'landscape'},
                        timeout=timeout_obj
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        assets = []
                        for video in data.get('videos', []):
                            # AFTER
                            video_files = video.get('video_files', [])
                            video_url = None
                            # Prefer landscape (width >= height) HD/SD file
                            for _qual in ['hd', 'sd']:
                                for f in video_files:
                                    if f.get('quality') == _qual:
                                        _fw = f.get('width', 0)
                                        _fh = f.get('height', 0)
                                        if _fw and _fh and (_fw / _fh) >= 1.5:
                                            video_url = f.get('link')
                                            break
                                if video_url:
                                    break
                            # Fallback: accept any hd/sd if no landscape found
                            if not video_url:
                                for f in video_files:
                                    if f.get('quality') in ['hd', 'sd']:
                                        video_url = f.get('link')
                                        break
                            if video_url:
                                url_slug = video.get('url', '').rstrip('/').split('/')[-1].replace('-', ' ')
                                assets.append({
                                    'source': 'pexels',
                                    'type': 'video',
                                    'url': video_url,
                                    # (query-echo contamination): do not use the search
                                    # query as title/tags. The query describes what we asked
                                    # for, not what this specific clip actually shows, and
                                    # validation_layer treats these fields as evidence of the
                                    # asset's own relevance. Only the Pexels URL slug (actual
                                    # provider-supplied metadata) is used; if it's empty we
                                    # leave the field empty rather than inventing semantics
                                    # from the query.
                                    'title': url_slug,
                                    'tags': url_slug,
                                    'filename': f"pexels_video_{video['id']}.mp4",
                                    'width': video.get('width', 0),
                                    'height': video.get('height', 0),
                                    'duration': video.get('duration', 0),
                                })
                        return assets  # outside the for-loop — collects all videos
        except (aiohttp.ClientConnectorError, aiohttp.ClientConnectionError, ConnectionError) as e:
            self._log_provider_connection_issue('pexels', e)
        except Exception as e:
            logger.debug(f"Pexels videos error: {e}")
        return []

    def _pixabay_health_key(self, operation: str) -> str:
        """
        A2: operation-qualified health identity for Pixabay.

        Returns "pixabay:image" or "pixabay:video" so image and video calls
        never write to (or gate off of) the same success-rate entry. Only
        Pixabay is split this way — every other provider keeps its existing
        bare-name key, per the approved A2 design.
        """
        assert operation in ("image", "video"), f"unknown pixabay operation: {operation}"
        return f"pixabay:{operation}"

    async def _fetch_pixabay_images(self, query: str) -> List[Dict]:
        key = self.api_keys.get('pixabay')
        if not key: return []
        timeout_obj = aiohttp.ClientTimeout(total=5, connect=3)  #
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    "https://pixabay.com/api/",
                    params={'key': key, 'q': query, 'image_type': 'photo',
                            'per_page': 8, 'safesearch': 'true'},
                    timeout=timeout_obj
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return [{
                            'source': 'pixabay', 'type': 'image',
                            'url': hit['largeImageURL'],
                            'title': hit.get('tags', ''),
                            'tags':  hit.get('tags', ''),
                            'filename': f"pixabay_{hit['id']}.jpg",
                            'width': hit.get('imageWidth', 0),
                            'height': hit.get('imageHeight', 0),
                        } for hit in data.get('hits', [])[:8]]
        except (aiohttp.ClientConnectorError, aiohttp.ClientConnectionError, ConnectionError) as e:
            self._log_provider_connection_issue('pixabay', e)
        except Exception as e:
            logger.debug(f"Pixabay images error: {e}")
        return []

    async def _fetch_pixabay_videos(self, query: str) -> List[Dict]:
        key = self.api_keys.get('pixabay')
        if not key: return []
        # Reuse the same generic-stopword compaction already used for Wikimedia
        # (see _transform_query_for_provider). Pixabay's video search is a
        # keyword search, not a semantic one, so long AI narrative sentences
        # here return 0 hits, which trips the _source_success_rate circuit
        # breaker in _fetch_all_videos and disables Pixabay video for the rest
        # of the run. `query` itself is untouched for logging elsewhere.
        _compacted_video_q = _compact_narrative_query(query)
        if _compacted_video_q != query:
            logger.info(
                "RETRIEVAL_QUERY_NORMALIZED provider=pixabay_video original=%r normalized=%r",
                query, _compacted_video_q,
            )
        timeout_obj = aiohttp.ClientTimeout(total=5, connect=3)
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                        "https://pixabay.com/api/videos/",
                        params={'key': key, 'q': _compacted_video_q, 'per_page': 8, 'safesearch': 'true',
                                'orientation': 'horizontal'},
                        timeout=timeout_obj
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        assets = []
                        for hit in data.get('hits', [])[:8]:
                            videos = hit.get('videos', {})
                            video_url = None
                            chosen_size = None
                            # Prefer medium/small to avoid 90-145 MB large files timing out
                            for quality in ['medium', 'small', 'large']:
                                v = videos.get(quality, {})
                                candidate_url = v.get('url')
                                file_size = v.get('size', 0)
                                if candidate_url and (file_size == 0 or file_size <= 40 * 1024 * 1024):
                                    video_url = candidate_url
                                    chosen_size = file_size
                                    break
                            # If nothing fits size cap, use medium anyway (better than large)
                            if not video_url:
                                for quality in ['medium', 'small', 'large']:
                                    v = videos.get(quality, {})
                                    if v.get('url'):
                                        video_url = v['url']
                                        chosen_size = v.get('size', 0)
                                        break
                            if video_url:
                                # (invalid_dimensions false-positive): Pixabay's video API
                                # has no top-level hit['width']/hit['height'] -- those keys only
                                # exist on the image API. For videos, dimensions live per quality
                                # variant under hit['videos'][quality]. hit.get('width', 0) was
                                # silently defaulting to 0 for every video (not None), which
                                # VIE's _check_dimensions treats as an invalid dimension (0 <= 0)
                                # rather than "unknown" -- rejecting 100% of Pixabay video
                                # candidates. Read width/height from the same `v` variant dict
                                # the video_url itself was chosen from.
                                _chosen_video = v if isinstance(v, dict) else {}
                                assets.append({
                                    'source': 'pixabay', 'type': 'video',
                                    'url': video_url,
                                    'title': hit.get('tags', ''),
                                    'tags': hit.get('tags', ''),
                                    'filename': f"pixabay_video_{hit['id']}.mp4",
                                    'width': _chosen_video.get('width') or None,
                                    'height': _chosen_video.get('height') or None,
                                    'duration': hit.get('duration', 0),
                                    'file_size': chosen_size or 0,
                                })
                        # Log a summary for debugging the circuit breaker
                        if assets:
                            logger.info(
                                "PIXABAY_VIDEO_FETCH query=%r returned=%d assets",
                                _compacted_video_q, len(assets)
                            )
                        else:
                            logger.info(
                                "PIXABAY_VIDEO_FETCH query=%r returned=0 assets",
                                _compacted_video_q
                            )
                        return assets
                    else:
                        # Log non-200 responses for debugging
                        logger.warning(
                            "PIXABAY_VIDEO_FETCH query=%r status=%d response=%s",
                            _compacted_video_q, resp.status, await resp.text()[:500] if resp.status != 200 else ""
                        )
                        return []
        except (aiohttp.ClientConnectorError, aiohttp.ClientConnectionError, ConnectionError) as e:
            self._log_provider_connection_issue('pixabay', e)
            logger.warning("PIXABAY_VIDEO_FETCH error: %s", str(e))
        except asyncio.TimeoutError:
            logger.warning("PIXABAY_VIDEO_FETCH timeout after 5s for query=%r", _compacted_video_q)
        except Exception as e:
            logger.debug(f"Pixabay videos error: {e}")
        return []

    async def _fetch_unsplash_images(self, query: str) -> List[Dict]:
        key = self.api_keys.get('unsplash')
        if not key: return []
        timeout_obj = aiohttp.ClientTimeout(total=5, connect=3)  #
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    "https://api.unsplash.com/search/photos",
                    headers={'Authorization': f'Client-ID {key}'},
                    params={'query': query, 'per_page': 8},
                    timeout=timeout_obj
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return [{
                            'source': 'unsplash', 'type': 'image',
                            'url': r.get('urls', {}).get('regular', ''),
                            'title': r.get('alt_description', ''),
                            'tags':  ' '.join(t['title'] for t in r.get('tags', [])),
                            'filename': f"unsplash_{r['id']}.jpg",
                            'width': r.get('width', 0), 'height': r.get('height', 0),
                        } for r in data.get('results', [])]
        except Exception as e:
            logger.debug(f"Unsplash images error: {e}")
        return []

    async def _fetch_openi_images(self, query: str) -> List[Dict]:
        import aiohttp
        import json as _json
        import traceback as _traceback
        url = "https://openi.nlm.nih.gov/api/search"
        params = {
            "q": query,
            "m": 20
        }
        _t0 = time.monotonic()
        _status = None
        _assets_for_summary: List[Dict] = []

        logger.info(
            "OPENI_REQUEST url=%s query=%r params=%r timeout=%s",
            url, query, params, 20,
        )

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params, timeout=20) as resp:
                    _status = resp.status
                    _headers = resp.headers
                    _important_headers = {
                        k: _headers.get(k)
                        for k in ("Content-Type", "Content-Length", "Date", "Server", "X-Cache")
                        if _headers.get(k) is not None
                    }
                    logger.info(
                        "OPENI_RESPONSE status=%s final_url=%s content_type=%s headers=%r",
                        _status, str(resp.url), _headers.get("Content-Type"), _important_headers,
                    )

                    # Parse once for both logging and asset extraction
                    try:
                        data = await resp.json(content_type=None)
                    except (_json.JSONDecodeError, UnicodeDecodeError) as parse_err:
                        # JSON parse failed — capture raw text for diagnostics
                        raw_body = await resp.text()
                        logger.warning(
                            "OPENI_JSON_ERROR exception=%r raw_body_preview=%r",
                            parse_err, raw_body[:1000],
                        )
                        return []

                    if resp.status == 200:
                        # Handle API errors from JSON body
                        if isinstance(data, dict):
                            if "Query-Error" in data:
                                logger.warning(
                                    "OPENI_QUERY_ERROR status=%s message=%r",
                                    _status, data.get("Query-Error"),
                                )
                            top_keys = list(data.keys())
                            logger.info("OPENI_SCHEMA keys=%r", top_keys)

                            _list = data.get("list") if isinstance(data, dict) else None
                            if _list is not None:
                                logger.info("OPENI_LIST_STATS present=True length=%d", len(_list))
                            else:
                                logger.info("OPENI_LIST_STATS present=False")
                        else:
                            logger.warning(
                                "OPENI_UNEXPECTED_JSON_TYPE status=%s type=%r preview=%r",
                                _status, type(data).__name__, str(data)[:200],
                            )
                            return []

                        assets = []
                        for item in data.get("list", []):
                            img = item.get("imgLarge")
                            if img:
                                logger.debug(
                                    "OPENI_ASSET id=%r title=%r image_url=%r",
                                    item.get("id", ""), item.get("title", ""), img,
                                )
                                assets.append({
                                    'source': 'openi',
                                    'type': 'image',
                                    'url': img,
                                    'title': item.get("title", ""),
                                    'tags': item.get("title", ""),
                                    'filename': f"openi_{item.get('id', '')}.jpg",
                                    'width': item.get("width", 0),
                                    'height': item.get("height", 0),
                                    'license': item.get("license"),
                                    'attribution': "NLM Open-i",
                                    'source_url': img,
                                })
                        _assets_for_summary = assets
                        logger.info(
                            "OPENI_SUMMARY assets_returned=%d response_status=%r query=%r elapsed_sec=%.3f",
                            len(assets), _status, query, time.monotonic() - _t0,
                        )
                        return assets
                    else:
                        logger.warning(
                            "OPENI_HTTP_ERROR status=%s content_type=%s body_preview=%r",
                            _status, _headers.get("Content-Type"), (await resp.text())[:500],
                        )
        except Exception as e:
            logger.warning(
                "OPENI_EXCEPTION exception=%s traceback=%s query=%r elapsed_sec=%.3f",
                e, _traceback.format_exc(), query, time.monotonic() - _t0,
            )

        logger.info(
            "OPENI_SUMMARY assets_returned=%d response_status=%r query=%r elapsed_sec=%.3f",
            len(_assets_for_summary), _status, query, time.monotonic() - _t0,
        )
        return []

    # ── Scoring ────────────────────────────────────────────────────────────────

    def _is_medical_mismatch(self, scene_text: str, asset_text: str) -> bool:
        """
        True only when scene and asset both name a resolvable anatomical
        system (via _ANATOMY_SYSTEM_MAP) and those systems are disjoint —
        a genuine cross-system mismatch (e.g. scene mentions nephron/kidney
        [urinary] but asset is lung [respiratory]). Same-system matches,
        including parent/child structures (nephron vs. kidney) and
        multi-system scenes ("heart to the lungs"), are NOT flagged.
        Terms with no resolvable system (procedures, generic/unmapped
        text) contribute no signal, so unrelated-but-not-contradicted
        candidates (e.g. "abdomen", "generic medical anatomy") are never
        hard-rejected here — they simply score lower elsewhere.
        """
        terms = _ANATOMY_SYSTEM_MAP.keys()
        scene_hits = [t for t in terms if t in scene_text]
        asset_hits = [t for t in terms if t in asset_text]
        if not (scene_hits and asset_hits):
            return False
        scene_systems = {_ANATOMY_SYSTEM_MAP[t] for t in scene_hits}
        asset_systems = {_ANATOMY_SYSTEM_MAP[t] for t in asset_hits}
        return scene_systems.isdisjoint(asset_systems)

    def _semantic_relevance_score(self, asset: Dict, scene_data: Dict, topic: str) -> float:
        score = 0.0
        text = f"{scene_data.get('text','')} {topic}".lower()
        asset_text = f"{asset.get('title','')} {asset.get('tags','')}".lower()
        keywords = set(re.findall(r'\b[a-z]{4,}\b', text))
        asset_words = set(re.findall(r'\b[a-z]{4,}\b', asset_text))
        overlap = keywords & asset_words
        score += len(overlap) * 2.5
        medical_terms = ["disease","organ","blood","infection","patient","surgery"]
        for term in medical_terms:
            if term in text and term in asset_text:
                score += 3
        if any(g in asset_text for g in ["nature","office","teamwork","landscape"]):
            score -= 5

        _asset_meta_text = " ".join(str(asset.get(k, "")) for k in
                                     ("title", "tags", "description", "categories"))
        score += _concept_specificity_bonus(
            concept_raw=topic,
            context_raw=scene_data.get("text", ""),
            asset_raw=_asset_meta_text,
        )
        if self._is_medical_mismatch(text, asset_text):
            return -10
        return score

    # 2: language-aware secondary ranking preference for medical
    # images. Conservative, dependency-free classification used ONLY as a
    # small tie-break nudge in _score_asset — never as a filter. No provider
    # currently returns a reliable per-asset language field (Wikimedia
    # extmetadata's ImageDescription can be multi-lingual with no simple
    # top-level code; OpenI/NLM has none), so this falls back to the local
    # heuristic branch described by the retrieval specification.
    _NON_LATIN_SCRIPT_PATTERN = re.compile(
        r'[\u0600-\u06FF\u0750-\u077F'   # Arabic
        r'\u4E00-\u9FFF\u3400-\u4DBF'    # CJK ideographs
        r'\u3040-\u30FF'                 # Japanese kana
        r'\uAC00-\uD7AF'                 # Hangul
        r'\u0400-\u04FF'                 # Cyrillic
        r'\u0590-\u05FF'                 # Hebrew
        r'\u0900-\u097F'                 # Devanagari
        r'\u0E00-\u0E7F'                 # Thai
        r'\u0370-\u03FF'                 # Greek
        r']'
    )
    # Latin-script function-word signals. Deliberately short and specific to
    # avoid false positives on Latin/Greek-root anatomical terms shared
    # across languages (e.g. "nephron", "glomerulus" read identically in
    # EN/DE/FR titles) — a single stray hit must not flip the classification.
    _LATIN_LANG_SIGNALS = {
        "de": {"und", "der", "die", "das", "mit", "für", "eine", "eines", "niere", "aufbau"},
        "fr": {"le", "les", "des", "avec", "une", "du", "et"},
        "es": {"el", "los", "las", "con", "para", "una", "del"},
        "pt": {"com", "para", "uma", "do", "os", "as"},
        "it": {"il", "lo", "gli", "delle", "per", "una"},
    }
    _LANGUAGE_PREFERENCE_NUDGE = 0.008  # small tie-break only; see _score_asset step 15

    def _detect_asset_language(self, text: str) -> str:
        """Conservative language classification for ranking only (never a
        filter). Returns 'en', a Latin-language code ('de'/'fr'/'es'/'pt'
        /'it'), 'non-latin' for clearly non-Latin scripts, or 'unknown'
        (the safe default — no penalty applied) when evidence is weak.
        """
        if not text:
            return "unknown"
        if self._NON_LATIN_SCRIPT_PATTERN.search(text):
            return "non-latin"
        _words = set(re.findall(r"[a-zà-ÿäöüßñãõç]+", text.lower()))
        if not _words:
            return "unknown"
        _best_lang, _best_hits = None, 0
        for _lang, _signals in self._LATIN_LANG_SIGNALS.items():
            _hits = len(_words & _signals)
            if _hits > _best_hits:
                _best_lang, _best_hits = _lang, _hits
        # Require >=2 distinct non-English function-word hits before
        # concluding non-English — one ambiguous token is not enough.
        if _best_hits >= 2:
            return _best_lang
        _english_signals = {"the", "and", "with", "of", "showing", "diagram", "image", "photo", "view"}
        if _words & _english_signals:
            return "en"
        return "unknown"

    def _diversity_penalty(self, asset: Dict, recent_tags: list = None) -> float:
        tags = asset.get("tags", "").lower()
        _ref = recent_tags if recent_tags is not None else self._recent_tags
        penalty = 0
        for t in _ref:
            if t in tags:
                penalty += 2
        return penalty

    def _score_asset(
            self,
            asset: Dict,
            scene_data: Dict,
            preferred_gender: str = "neutral",
            recent_tags: list = None,  # P7: snapshot parameter
    ) -> float:
        """
        Score an asset and return a normalised 0.0–1.0 value.

        Scoring layers (applied in order):
          1. Semantic relevance (keyword overlap, medical term match)
          2. Modality-aware type bonus/demotion
          3. Medical precision rebalance (all modalities, image assets only)
          4. Generic-video suppression (medical scenes, video assets only)
          5. Gender match multiplier (all image assets)
          6. Recency diversity penalty
          7. Anti-repetition penalty
          8. Novelty bonus / usage penalty
          9. Image jitter (stable per url+scene pair)
          10. Normalisation → 0.0–1.0
          11. Biblical modern-content post-penalty
        """
        topic = scene_data.get("topic", scene_data.get("text", ""))
        modality = scene_data.get("modality", "general")

        # ── Hard gate: cross-anatomical-system mismatch ─────────────────────
        # _is_medical_mismatch is a genuine hard-reject signal (scene and
        # asset both name a resolvable anatomical system, and those systems
        # are disjoint). It MUST be evaluated before any additive bonus
        # (medical precision-image +4.0, primary-provider +3.5, clinical-
        # video +3.0, etc.) gets a chance to run — previously the -10 was
        # only the *starting* `raw` value inside _semantic_relevance_score,
        # so those later modifiers could push a wrong-system candidate back
        # into a competitive normalised score. Hard-rejecting here, before
        # any bonus is applied, mirrors the existing forbidden_visuals/era
        # hard-reject pattern below and matches the required priority order
        # (semantic correctness > anatomical identity > source/provider
        # quality > secondary preferences). Same-system fallbacks
        # (nephron -> glomerulus -> kidney -> urinary system) are
        # unaffected: _is_medical_mismatch only fires on disjoint systems.
        _mismatch_scene_text = f"{scene_data.get('text', '')} {topic}".lower()
        _mismatch_asset_text = f"{asset.get('title', '')} {asset.get('tags', '')}".lower()
        if self._is_medical_mismatch(_mismatch_scene_text, _mismatch_asset_text):
            return 0.0

        # Read visual plan if available — provides preferred_media, era, forbidden_visuals
        _vplan = scene_data.get("visual_plan")
        _plan_preferred_media = getattr(_vplan, "preferred_media", None)
        _plan_era = getattr(_vplan, "visual_era", "")
        _plan_forbidden = getattr(_vplan, "forbidden_visuals", [])

        # Hard-reject assets matching forbidden_visuals from the plan
        if _plan_forbidden:
            _asset_text = f"{asset.get('title', '')} {asset.get('tags', '')} {asset.get('description', '')}".lower()
            for _forbidden in _plan_forbidden:
                if _forbidden.lower() in _asset_text:
                    return 0.0  # hard reject

        # Era filter — reject modern-era assets for biblical/historical/ancient scenes
        _MODERN_SIGNALS = {"smartphone", "car", "skyscraper", "office", "laptop", "drone", "led screen", "television"}
        if _plan_era and _plan_era.lower() in ("biblical", "ancient", "historical", "medieval"):
            _asset_text = f"{asset.get('title', '')} {asset.get('tags', '')}".lower()
            if any(sig in _asset_text for sig in _MODERN_SIGNALS):
                return 0.01  # near-zero — effectively rejected (era mismatch)

        raw = self._semantic_relevance_score(asset, scene_data, topic)

        # ── 1. Modality-aware type bonuses ──────────────────────────────────
        asset_type = asset.get("type", "image")

        _domain_hint = scene_data.get("_domain", "general")

        if asset_type == "video":
            if modality == "clinical":
                raw += 3.0
                logger.debug(" Clinical video boost (+3.0)")
            elif _plan_preferred_media == "image":
                raw -= 1.5  # plan says image — suppress video
                logger.debug(" Plan prefers image — video suppressed (-1.5)")
            elif _plan_preferred_media == "video":
                raw += 2.5  # plan confirmed video
                logger.debug(" Plan prefers video (+2.5)")
            elif _domain_hint in ("historical", "biblical", "ancient"):
                raw += 0.5
                logger.debug(" Historical domain video boost (+0.5)")
            elif _domain_hint == "sports":
                raw += 2.0
                logger.debug(" Sports video boost (+2.0)")
            else:
                _EDU_DOMAINS_VID = {"medical", "anatomy", "educational", "documentary", "science", "historical",
                                    "biblical", "ancient"}
                if _domain_hint in _EDU_DOMAINS_VID:
                    raw += 0.4  # educational: reduced video advantage
                    logger.debug(" Video base boost (+0.4) educational domain | modality=%s domain=%s",
                                 modality, _domain_hint)
                else:
                    raw += 1.2  # neutral (was +3.0)
                    logger.debug(" Video base boost (+1.2) | modality=%s", modality)

        elif asset_type == "image":
            if modality == "diagram":
                raw += 1.5
                logger.debug(" Diagram image boost (+1.5)")
            elif _plan_preferred_media == "image":
                raw += 1.5  # plan explicitly chose image
                logger.debug(" Plan prefers image (+1.5)")
            elif _plan_preferred_media == "video":
                raw -= 1.0  # plan chose video — demote image
                logger.debug(" Plan prefers video — image demoted (-1.0)")
            elif _domain_hint in ("historical", "biblical", "ancient", "educational"):
                raw += 1.5
                logger.debug(" Historical/educational image boost (+1.5)")
            elif _domain_hint in ("medical", "anatomy", "science", "documentary"):
                raw += 1.2
                logger.debug(" Medical/science image boost (+1.2) | domain=%s", _domain_hint)
            else:
                # 6: exempt educational diagram images from base demotion.
                # Diagrams have white backgrounds and labels by design — that is
                # their purpose, not a quality deficiency.
                _ANTI_CINEMATIC_OK_TERMS = {"diagram", "illustration", "chart", "labeled", "infographic", "anatomy"}
                _asset_str = f"{asset.get('title', '')} {asset.get('tags', '')} {asset.get('description', '')}".lower()
                _edu_domains = {"medical", "anatomy", "educational", "documentary", "science"}
                if any(t in _asset_str for t in _ANTI_CINEMATIC_OK_TERMS) and _domain_hint in _edu_domains:
                    logger.debug(" Edu-diagram: base demotion skipped | domain=%s", _domain_hint)
                else:
                    raw -= 0.5
                    logger.debug(" Image mild demotion (-0.5) | modality=%s", modality)

        # ── 2. Medical precision rebalance (runs for ALL modalities) ────────
        # Precision images from wikimedia/openi, or with scan/anatomy signals,
        # receive a boost regardless of modality label.
        # Generic-video suppression runs for video assets in medical scenes.
        _topic_text = scene_data.get("topic", scene_data.get("text", "")).lower()
        _scene_is_medical = any(
            kw in _topic_text
            for kw in (
                # ORIGINAL
                "hiv", "cancer", "diabetes", "anatomy", "organ", "virus",
                "disease", "symptom", "treatment", "diagnosis", "surgery",
                "pregnancy", "infection", "cardiac", "neuro", "immune",
                "clinical", "pathology", "medical", "patient",

                # INFECTIOUS DISEASES
                "aids", "hiv/aids", "tuberculosis", "tb", "malaria", "covid", "covid-19",
                "sars-cov-2", "influenza", "flu", "h1n1", "ebola", "zika", "dengue",
                "chikungunya", "west nile", "lyme disease", "borreliosis", "leprosy",
                "cholera", "typhoid", "dysentery", "hepatitis a", "hepatitis b", "hepatitis c",
                "hpv", "human papillomavirus", "herpes", "hsv", "varicella", "chickenpox",
                "shingles", "herpes zoster", "measles", "mumps", "rubella", "polio",
                "poliomyelitis", "rabies", "tetanus", "pertussis", "whooping cough",
                "diphtheria", "meningitis", "encephalitis", "sepsis", "septicemia",
                "endocarditis", "pneumonia", "bronchitis", "sinusitis", "otitis media",
                "urinary tract infection", "uti", "pyelonephritis", "cystitis",
                "cellulitis", "necrotizing fasciitis", "gangrene", "osteomyelitis",
                "septic arthritis", "peritonitis", "appendicitis", "diverticulitis",
                "cholecystitis", "pancreatitis", "gastroenteritis", "clostridium difficile",
                "c. diff", "helicobacter pylori", "h. pylori", "salmonella", "e. coli",
                "listeria", "campylobacter", "staphylococcus", "staph", "mrsa",
                "methicillin-resistant staphylococcus aureus", "streptococcus", "strep throat",
                "pneumococcus", "neisseria", "gonorrhea", "syphilis", "chlamydia",
                "trichomoniasis", "candidiasis", "yeast infection", "fungal infection",
                "aspergillosis", "cryptococcosis", "histoplasmosis", "toxoplasmosis",
                "leishmaniasis", "trypanosomiasis", "schistosomiasis", "roundworm",
                "tapeworm", "pinworm", "hookworm", "scabies", "lice", "pediculosis",

                # CANCERS & ONCOLOGY
                "carcinoma", "sarcoma", "leukemia", "lymphoma", "myeloma", "melanoma",
                "glioma", "mesothelioma", "breast cancer", "lung cancer", "prostate cancer",
                "colon cancer", "colorectal cancer", "rectal cancer", "pancreatic cancer",
                "liver cancer", "hepatocellular carcinoma", "stomach cancer", "gastric cancer",
                "esophageal cancer", "throat cancer", "laryngeal cancer", "oral cancer",
                "ovarian cancer", "cervical cancer", "uterine cancer", "endometrial cancer",
                "vaginal cancer", "vulvar cancer", "testicular cancer", "penile cancer",
                "bladder cancer", "kidney cancer", "renal cell carcinoma", "thyroid cancer",
                "brain cancer", "brain tumor", "pituitary tumor", "meningioma",
                "bone cancer", "osteosarcoma", "ewing sarcoma", "skin cancer", "basal cell",
                "squamous cell carcinoma", "hodgkin lymphoma", "non-hodgkin lymphoma",
                "acute lymphoblastic leukemia", "all", "acute myeloid leukemia", "aml",
                "chronic lymphocytic leukemia", "cll", "chronic myeloid leukemia", "cml",
                "multiple myeloma", "metastasis", "metastatic cancer", "stage 4 cancer",
                "malignancy", "malignant", "benign tumor", "neoplasm", "carcinoid",
                "germ cell tumor", "neuroblastoma", "retinoblastoma", "wilms tumor",
                "astrocytoma", "glioblastoma", "gbm", "medulloblastoma", "epithelioid",

                # CHRONIC & METABOLIC DISEASES
                "diabetes mellitus", "type 1 diabetes", "type 2 diabetes", "gestational diabetes",
                "hypertension", "high blood pressure", "hypotension", "low blood pressure",
                "hyperlipidemia", "high cholesterol", "atherosclerosis", "arteriosclerosis",
                "coronary artery disease", "cad", "heart failure", "congestive heart failure",
                "chf", "arrhythmia", "atrial fibrillation", "afib", "ventricular tachycardia",
                "bradycardia", "tachycardia", "chronic kidney disease", "ckd", "renal failure",
                "end-stage renal disease", "esrd", "chronic obstructive pulmonary disease",
                "copd", "emphysema", "chronic bronchitis", "asthma", "allergy", "allergic",
                "anaphylaxis", "autoimmune disease", "lupus", "sle", "systemic lupus erythematosus",
                "rheumatoid arthritis", "ra", "psoriatic arthritis", "ankylosing spondylitis",
                "multiple sclerosis", "ms", "inflammatory bowel disease", "ibd",
                "crohn disease", "ulcerative colitis", "celiac disease", "coeliac",
                "hashimoto thyroiditis", "graves disease", "addison disease", "cushing syndrome",
                "sarcoidosis", "scleroderma", "systemic sclerosis", "sjogren syndrome",
                "mixed connective tissue disease", "mctd", "vasculitis", "polymyalgia rheumatica",
                "giant cell arteritis", "myasthenia gravis", "guillain-barre syndrome",
                "chronic fatigue syndrome", "myalgic encephalomyelitis", "me/cfs",
                "fibromyalgia", "osteoporosis", "osteopenia", "rickets", "scurvy",
                "pellagra", "beriberi", "kwashiorkor", "marasmus", "obesity", "overweight",
                "metabolic syndrome", "gout", "pseudogout", "hemochromatosis", "porphyria",
            )
        )
        _asset_src = asset.get("source", "")
        if _scene_is_medical:
            _asset_text_med = f"{asset.get('title', '')} {asset.get('tags', '')}".lower()
            _GENERIC_VID_SIGNALS = (
                # ORIGINAL
                "smiling", "smile", "handshake", "hallway", "corridor",
                "happy doctor", "happy nurse", "waiting room", "reception",
                "cheerful", "team meeting",
                # ... (keep existing _GENERIC_VID_SIGNALS content)
            )
            _PRECISION_IMG_SIGNALS = (
                # ORIGINAL
                "anatomy", "diagram", "illustration", "histology", "pathology",
                "mri", "ct", "xray", "x-ray", "ultrasound", "microscope",
                "cross-section", "clinical scan", "medical illustration",
                # ... (keep existing _PRECISION_IMG_SIGNALS content)
            )
            _PRECISION_SOURCES = ("wikimedia", "openi")

            # 2 — asset_selector.py
            if STRICT_TEXT_FALLBACK and is_generic_stock_asset(asset):
                asset["_generic_stock"] = True
                logger.debug("Generic medical stock hard-rejected (text fallback preferred) | src=%s", _asset_src)
                return 0.0

            if asset_type == "video":
                if any(sig in _asset_text_med for sig in _GENERIC_VID_SIGNALS):
                    raw -= 5.0
                    logger.debug(" Medical generic-video suppression -5.0 | src=%s", _asset_src)
            elif asset_type == "image":
                if (_asset_src in _PRECISION_SOURCES
                        or any(sig in _asset_text_med for sig in _PRECISION_IMG_SIGNALS)):
                    raw += 4.0
                    logger.debug(" Medical precision-image boost +4.0 | src=%s", _asset_src)

        # ── PRIMARY IMAGE PROVIDER BOOST (wikimedia / openverse / unsplash) ──
        # These are first-class providers, not fallback-only.
        _PRIMARY_IMAGE_PROVIDERS = ("wikimedia", "openverse", "unsplash")
        _wm_keep = (
                _domain_hint in ("medical", "anatomy", "science", "historical", "biblical",
                                    "ancient", "documentary", "educational")
                or scene_data.get("_provider_domain") in ("medical", "science")
                or _scene_is_medical
        )
        _wm_neutral = (_asset_src == "wikimedia") and not _wm_keep
        if asset_type == "image" and _asset_src in _PRIMARY_IMAGE_PROVIDERS and not _wm_neutral:
            _EDU_BOOST_DOMAINS = {"medical", "anatomy", "educational", "documentary", "science",
                                  "historical", "biblical", "ancient"}
            if _domain_hint in _EDU_BOOST_DOMAINS:
                raw += 3.5
                logger.debug("[VISUAL] provider=%s type=image primary_edu_boost=+3.5 domain=%s",
                             _asset_src, _domain_hint)
            else:
                raw += 1.5
                logger.debug("[VISUAL] provider=%s type=image primary_boost=+1.5", _asset_src)

        # ── 3. Gender weighting (all image assets) ───────────────────────────
        if asset_type == "image":
            gender_mult = self.gender_detector.score_gender_match(asset, preferred_gender)
            raw *= gender_mult

        # 4. Recency diversity penalty using the current snapshot.
        raw -= self._diversity_penalty(asset, recent_tags)

        # ── 5. Anti-repetition penalty ───────────────────────────────────────
        asset_url = asset.get("url", "")
        if asset_url and asset_url in self.used_assets:
            raw -= 3.0
            logger.debug(" Anti-repetition penalty -3.0 | url=%s", asset_url[:60])

        # ── 6. Novelty bonus / usage penalty ─────────────────────────────────
        url = asset.get("url", "")
        usage_count = self._url_use_count.get(url, 0)
        novelty_bonus = 1.3 if usage_count == 0 else 1.0
        usage_penalty = 1.0 + (usage_count * 1.5)
        raw = (raw * novelty_bonus) / usage_penalty

        # ── 7. Image jitter — stable per (url, scene) pair ───────────────────
        if asset_type == "image":
            import random as _rng
            _url_seed = hash(asset.get("url", "") + str(id(scene_data))) & 0xFFFFFF
            _rng_local = _rng.Random(_url_seed)
            raw *= _rng_local.uniform(0.85, 1.15)

        # ── 8. Normalise: raw=-10→0.0 | raw=0→0.286 | raw=25→1.0 ────────────
        score = max(0.0, min(1.0, (raw + 10.0) / 35.0))
        cfg = PROVIDER_REGISTRY.get(asset.get("source"), {})
        if not _wm_neutral:
            score += cfg.get("confidence", 0.0) * 0.04
        score = max(0.0, min(1.0, score))

        # ── 9. Biblical modern-content post-penalty ──────────────────────────
        if _detect_biblical_context(
                scene_data.get("text", ""), scene_data.get("topic", "")
        ):
            _MODERN_CHURCH_PENALTY_TERMS = {
                "conference", "stage", "audience", "microphone", "spotlight",
                "modern church", "megachurch", "podcast", "studio", "professional lighting",
                "wireless mic", "headset", "laptop", "projector screen", "led wall",
            }
            asset_text = f"{asset.get('tags', '')} {asset.get('title', '')}".lower()
            if any(pt in asset_text for pt in _MODERN_CHURCH_PENALTY_TERMS):
                score *= 0.4
                logger.debug("  Modern-church penalty applied to asset")

        # ── 10. Cross-domain quality safety ──────────────────────────────────
        _asset_txt_qs = f"{asset.get('tags', '')} {asset.get('title', '')} {asset.get('description', '')}".lower()
        _MEDICAL_JUNK = {"party", "wedding", "birthday", "smiling couple", "lifestyle", "fashion", "celebration"}
        _SPORTS_JUNK = {"hospital", "surgery", "anatomy", "mri", "x-ray", "pathology"}
        _HIST_JUNK = {"skyscraper", "highway", "smartphone", "laptop", "modern fashion", "electronics", "office"}
        _OCEAN_TERMS = {"ocean", "sea", "beach", "wave", "marine", "underwater"}

        if _domain_hint == "medical" and any(t in _asset_txt_qs for t in _MEDICAL_JUNK):
            score *= 0.25
            logger.debug(" Quality safety: medical-junk penalty ×0.25 | domain=medical")
        elif _domain_hint == "sports" and any(t in _asset_txt_qs for t in _SPORTS_JUNK):
            score *= 0.25
            logger.debug(" Quality safety: sports-junk penalty ×0.25 | domain=sports")
        elif _domain_hint in ("historical", "biblical", "ancient") and any(t in _asset_txt_qs for t in _HIST_JUNK):
            score *= 0.20
            logger.debug(" Quality safety: historical-junk penalty ×0.20 | domain=%s", _domain_hint)
        # Ocean penalty: suppress ocean/sea imagery unless topic explicitly mentions it
        if any(t in _asset_txt_qs for t in _OCEAN_TERMS):
            _topic_text_qs = scene_data.get("topic", scene_data.get("text", "")).lower()
            if not any(t in _topic_text_qs for t in _OCEAN_TERMS):
                score *= 0.15
                logger.debug(" Quality safety: ocean off-topic penalty ×0.15")

        # ── 11. Phase 2A metadata adjustments ────────────────────────────────
        # Media-intent modality bonus.
        _scene_intent = scene_data.get("_media_intent", "balanced")
        _asset_src_p3 = asset.get("source", "")
        _DIAGRAM_SOURCES = {"wikimedia", "openverse", "openi"}
        _asset_tags_p3 = f"{asset.get('title', '')} {asset.get('tags', '')} {asset.get('description', '')}".lower()
        _is_diagram_asset = (
                (_asset_src_p3 in _DIAGRAM_SOURCES and not _wm_neutral)
                or any(t in _asset_tags_p3 for t in
                       ("diagram", "illustration", "chart", "infographic", "anatomy", "labeled"))
        )

        if _scene_intent == "image_heavy":
            if asset_type == "image":
                score = min(1.0, score + 0.18)
                logger.debug("[MEDIA_RANK] image_heavy +0.18 image boost | src=%s", _asset_src_p3)
                if _is_diagram_asset:
                    score = min(1.0, score + 0.12)
                    logger.debug("[MEDIA_RANK] diagram_bonus +0.12 | src=%s", _asset_src_p3)
            elif asset_type == "video":
                score = max(0.0, score - 0.08)
                logger.debug("[MEDIA_RANK] image_heavy -0.08 video suppression")
        elif _scene_intent == "video_heavy":
            if asset_type == "video":
                score = min(1.0, score + 0.15)
                logger.debug("[MEDIA_RANK] video_heavy +0.15 video boost")
            elif asset_type == "image":
                score = max(0.0, score - 0.06)
                logger.debug("[MEDIA_RANK] video_heavy -0.06 image suppression")
        else:  # balanced
            if asset_type == "image":
                score = min(1.0, score + 0.06)
                logger.debug("[MEDIA_RANK] balanced +0.06 image nudge | src=%s", _asset_src_p3)

        # Quota-aware soft pressure: if orchestrator injected _quota_image_pressure, apply it
        _quota_pressure = scene_data.get("_quota_image_pressure", 0.0)
        if _quota_pressure != 0.0 and asset_type == "image":
            score = min(1.0, score + _quota_pressure)
            logger.debug("[MEDIA_RANK] quota_pressure=%.2f applied to image", _quota_pressure)
        elif _quota_pressure != 0.0 and asset_type == "video":
            score = max(0.0, score - _quota_pressure * 0.5)
            logger.debug("[MEDIA_RANK] quota_pressure=%.2f applied as video suppression", _quota_pressure)

        # ── 12. Diagram preference boost ─────────────────────────────────────
        if scene_data.get("_prefers_diagrams") and asset_type == "image":
            score = min(1.0, score + 0.15)
            logger.debug(" Phase2A diagram-preference boost +0.15")

        # ── 13. Avoid domains penalty ────────────────────────────────────────
        _avoid_domains = scene_data.get("_avoid_domains")
        if _avoid_domains:
            _asset_combined = (
                f"{asset.get('source', '')} {asset.get('title', '')} "
                f"{asset.get('tags', '')} {asset.get('description', '')}"
            ).lower()
            for _dom in _avoid_domains:
                if _dom.lower() in _asset_combined:
                    score = max(0.0, score - 0.10)
                    logger.debug(" Phase2A avoid-domain penalty -0.10 | domain=%s", _dom)
                    break

        # ── 14. Visual bias nudge ────────────────────────────────────────────
        _visual_bias = scene_data.get("_visual_bias")
        if _visual_bias == "image" and asset_type == "image":
            score = min(1.0, score + 0.08)
            logger.debug(" Phase2A visual-bias image nudge +0.08")
        elif _visual_bias == "video" and asset_type == "video":
            score = min(1.0, score + 0.08)
            logger.debug(" Phase2A visual-bias video nudge +0.08")
        elif _visual_bias == "image" and asset_type == "video":
            score = max(0.0, score - 0.05)
            logger.debug(" Phase2A visual-bias video suppression -0.05")
        elif _visual_bias == "video" and asset_type == "image":
            score = max(0.0, score - 0.05)
            logger.debug(" Phase2A visual-bias image suppression -0.05")

        # ── 15. Language secondary preference (medical images only) ─────────
        # Language is only a small tie-break nudge, never a filter.
        # Gated to medical scenes + image assets per spec ("non-medical scene
        # → language does not distort selection"). Magnitude (0.008) is kept
        # well below the smallest realistic semantic-score gap (a single
        # keyword-overlap difference in _semantic_relevance_score is already
        # ~0.07 normalised) so a stronger non-English match always still
        # outranks a weaker English one in the edge-case handling.
        if _scene_is_medical and asset_type == "image":
            _lang_text = f"{asset.get('title', '')} {asset.get('description', '')} {asset.get('tags', '')}"
            _asset_lang = self._detect_asset_language(_lang_text)
            if _asset_lang == "en":
                score = min(1.0, score + self._LANGUAGE_PREFERENCE_NUDGE)
                logger.debug(" Language nudge +%.3f | lang=en", self._LANGUAGE_PREFERENCE_NUDGE)
            elif _asset_lang != "unknown":
                score = max(0.0, score - self._LANGUAGE_PREFERENCE_NUDGE)
                logger.debug(" Language nudge -%.3f | lang=%s", self._LANGUAGE_PREFERENCE_NUDGE, _asset_lang)

        return score

    # ── Main entry ─────────────────────────────────────────────────────────────

    async def get_best_asset(self, scene_data: Dict, topic: str,
                            media_type: str, target_duration: float = 10.0,
                            total_duration: float = 0.0) -> Optional[Dict]:
        logger.info(f" get_best_asset | topic='{topic}' | type={media_type}")
        scene_data['target_duration'] = target_duration
        # Retain total_duration for legacy telemetry only; reuse eligibility
        # is always the fixed current-render maximum of two.
        if total_duration > 0:
            self._total_duration = total_duration

        # Extract modality for source routing and scoring.
        # Defaults to "general" so legacy call-sites work unchanged.
        modality = scene_data.get("modality", "general")
        logger.info(f" AssetSelector modality={modality}")

        query = self._build_search_query(scene_data, topic)

        # Video deadline: 5s | Image deadline: 10s (Wikimedia/Openverse are slower)
        # CHANGE 2: _image_fetch_deadline is now armed just before image
        # retrieval actually starts (see below), not here — arming it here,
        # before video retrieval ran, meant video's own wall-clock time
        # silently ate into image's nominal 10s budget, starving slower
        # low-priority providers like Wikimedia. Video's budget is unaffected.
        _video_fetch_deadline = time.time() + 5.0

        # Detect domain for source routing
        _domain = None
        topic_lower = topic.lower()
        scene_text_lower = scene_data.get("text", "").lower()
        combined_lower = f"{topic_lower} {scene_text_lower}"
        _video_provider_domain = (
            scene_data.get("_video_provider_domain")
            or scene_data.get("video_provider_domain")
        )
        if _video_provider_domain not in {"medical", "science", "general"}:
            # this used to call self._is_medical_topic(), which is not
            # defined on AssetSelector and raised AttributeError on every call.
            # AssetSelector has no classifier of its own by design — the
            # orchestrator is the single source of truth and already writes
            # _video_provider_domain / _medical_topic onto scene_data before
            # this runs. Only fall back to "general" if that's truly absent.
            _video_provider_domain = "general"
        _medical_scene = bool(
            scene_data.get("_medical_topic", _video_provider_domain == "medical")
        )
        _medical_policy = _video_provider_domain == "medical"
        scene_data["_video_provider_domain"] = _video_provider_domain

        # Sports detection
        sports_keywords = ["football", "soccer", "basketball", "tennis", "cricket", "rugby",
                           "sports", "athlete", "player", "coach", "stadium", "match", "game"]
        if any(kw in combined_lower for kw in sports_keywords):
            _domain = "sports"

        # Historical detection
        historical_keywords = ["history", "ancient", "historical", "medieval", "renaissance",
                               "civilization", "empire", "kingdom", "pharaoh", "dynasty"]
        if any(kw in combined_lower for kw in historical_keywords):
            _domain = "historical"

        # Medical detection
        if _medical_scene:
            _domain = "medical"

        # Spiritual detection
        spiritual_keywords = ["god", "faith", "prayer", "church", "bible", "jesus", "spiritual",
                              "worship", "gospel", "soul", "heaven", "blessing", "divine"]
        if any(kw in combined_lower for kw in spiritual_keywords):
            _domain = "spiritual"

        if _domain:
            scene_data["_domain"] = _domain
        scene_data["_medical_topic"] = _medical_scene

        async def _timed_videos(q, mod="general", dom=None):
            rem = max(_video_fetch_deadline - time.time(), 0.5)
            try:
                return await asyncio.wait_for(
                    self._fetch_all_videos(
                        q, mod, dom, medical=_medical_policy,
                        scene_provider_domain=_video_provider_domain,
                    ), timeout=rem
                )
            except asyncio.TimeoutError:
                logger.warning(" Video fetch timeout q='%s'", q)
                return []

        async def _timed_images(q, mod="general", dom=None):
            rem = max(_image_fetch_deadline - time.time(), 1.0)
            try:
                result = await asyncio.wait_for(
                    self._fetch_all_images(
                        q, mod, dom, medical=_medical_policy,
                        scene_provider_domain=_video_provider_domain,
                    ), timeout=rem
                )
                if result:
                    _providers = {a.get("source", "?") for a in result}
                    for _p in _providers:
                        logger.info(" Image provider completed: %s | q='%s'", _p, q)
                return result
            except asyncio.TimeoutError:
                logger.warning(" Image fetch timeout q='%s'", q)
                return []

        # ── Fetch candidates ──────────────────────────────────────────────────
        video_assets = await _timed_videos(query, modality, _domain)
        video_assets = [v for v in video_assets if v.get("duration", 0) >= 2]

        # Hard-reject portrait and near-square video assets.
        # Check metadata dimensions first (fast, no file I/O); fallback to file inspection.
        def _is_portrait_meta(a: dict) -> bool:
            _w = a.get("width") or a.get("w") or 0
            _h = a.get("height") or a.get("h") or 0
            if _w and _h:
                return (_w / _h) < 1.5
            return False

        _before_portrait_filter = len(video_assets)
        video_assets = [v for v in video_assets if not _is_portrait_meta(v)]
        if len(video_assets) < _before_portrait_filter:
            logger.info(
                " PORTRAIT REJECT: removed %d portrait/near-square videos (kept %d landscape)",
                _before_portrait_filter - len(video_assets), len(video_assets)
            )

        # CHANGE 2: arm the image budget now, right before image retrieval
        # starts, so it's a genuine 10s image budget rather than a countdown
        # that began (and partly elapsed) before video retrieval ran.
        _image_fetch_deadline = time.time() + 10.0
        _fetch_deadline = _image_fetch_deadline  # keep legacy name pointing at image deadline
        image_assets = await _timed_images(query, modality, _domain)

        # ── Decide asset pool ─────────────────────────────────────────────────
        PREFER_IMAGE_SCENE_TYPES = {
            'anatomy', 'diagnosis', 'infection',
            'historical', 'biblical', 'ancient', 'map', 'diagram',
            'educational', 'illustration', 'timeline', 'scientific',
        }
        PREFER_VIDEO_MODALITIES = {'clinical'}  # removed 'general' — too broad
        scene_type = scene_data.get('scene_type', '')
        _domain_hint = scene_data.get("_domain", "general")
        # Domain-level image preference (broader than scene_type)
        _domain_prefers_image = _domain_hint in ("historical", "biblical", "ancient", "educational")
        # Adaptive threshold: sports need clear motion advantage; medical/historical images are first-class
        _IMAGE_INSERT_THRESHOLD_MAP = {
            "medical": 0.55,
            "historical": 0.60,
            "biblical": 0.60,
            "educational": 0.60,
            "sports": 0.80,
            "general": 0.65,
        }
        _IMAGE_INSERT_THRESHOLD = _IMAGE_INSERT_THRESHOLD_MAP.get(_domain_hint, 0.65)
        _soft_image_domains = {"medical", "anatomy", "educational", "historical", "documentary"}
        _soft_image_eligible = (
                _domain_hint in _soft_image_domains
                or scene_type in PREFER_IMAGE_SCENE_TYPES
                or modality == "diagram"
        )

        preferred_gender = self.gender_detector.get_preferred_gender(scene_data, topic)

        # P7: snapshot recent_tags for stable scoring
        _recent_tags_snapshot = list(self._recent_tags)

        # Score everything so we can compare across types
        for a in video_assets:
            a['score'] = self._score_asset(a, scene_data, preferred_gender, recent_tags=_recent_tags_snapshot)
        for a in image_assets:
            a['score'] = self._score_asset(a, scene_data, preferred_gender, recent_tags=_recent_tags_snapshot)

        top_video_score = max((v['score'] for v in video_assets), default=0.0)
        top_image_score = max((i['score'] for i in image_assets), default=0.0)

        # IMAGE SUPPRESSION RULE.
        # Images are allowed when:
        #   (a) No videos exist, OR
        #   (b) Scene type or domain explicitly prefers images, OR
        #   (c) Image score exceeds video score (1.0x threshold — was 1.5x)
        _soft_image_insert = (
                _soft_image_eligible
                and top_video_score > 0.0
                and top_image_score >= _IMAGE_INSERT_THRESHOLD * top_video_score
        )
        _image_allowed = (
                not video_assets
                or scene_type in PREFER_IMAGE_SCENE_TYPES
                or _domain_prefers_image
                or top_image_score > top_video_score
                or _soft_image_insert  # Soft threshold for anatomy/educational content.
        )

        # Detect if this is a medical domain (requires precision, not forced video)
        _is_medical_domain = self._is_medical_topic(topic, scene_data.get("text", ""))

        if _is_medical_domain or _domain_prefers_image:
            # Medical and historical/biblical/educational: images + videos compete on equal footing.
            assets = []
            if image_assets:
                assets.extend(image_assets)
            if video_assets:
                assets.extend(video_assets)
            logger.info(
                " DECISION: equal competition (domain=%s) — %d total assets | "
                "top_image=%.3f top_video=%.3f",
                _domain_hint, len(assets), top_image_score, top_video_score,
            )
            assets.sort(key=lambda a: a.get("score", 0.0), reverse=True)

        elif video_assets and modality in PREFER_VIDEO_MODALITIES:
            assets = video_assets
            logger.info(" DECISION: video (clinical) | top_score=%.2f", top_video_score)
        elif _image_allowed and not video_assets:
            assets = image_assets
            logger.info(" DECISION: image (no videos found)")
        elif _image_allowed and top_image_score > top_video_score:
            assets = image_assets if image_assets else video_assets
            logger.info(" DECISION: image wins (score %.2f vs video %.2f)",
                        top_image_score, top_video_score)
        elif video_assets and not _image_allowed:
            assets = video_assets
            logger.info(" DECISION: video (image suppressed) | top_score=%.2f", top_video_score)
        elif video_assets and image_assets and top_video_score > top_image_score * 1.20:
            # Fair competition override: educational domains allow image at 70% of video score
            _FAIR_COMP_DOMAINS = {"medical", "anatomy", "educational", "documentary",
                                  "science", "historical", "biblical", "ancient"}
            _image_fair_win = (
                    _domain_hint in _FAIR_COMP_DOMAINS
                    and top_image_score >= top_video_score * 0.70
            )
            if _image_fair_win:
                assets = image_assets + video_assets
                assets.sort(key=lambda a: a.get("score", 0.0), reverse=True)
                logger.info(
                    "[VISUAL_DECISION] scene=%s winner=image(fair) video_score=%.3f "
                    "image_score=%.3f reason=domain_image_preference domain=%s",
                    scene_data.get("scene_index", "?"), top_video_score, top_image_score, _domain_hint,
                )
            else:
                assets = video_assets
                _reason = "domain_video_preference" if _domain_hint not in _FAIR_COMP_DOMAINS else "image_low_relevance"
                logger.info(
                    "[VISUAL_DECISION] scene=%s winner=video video_score=%.3f "
                    "image_score=%.3f reason=%s",
                    scene_data.get("scene_index", "?"), top_video_score, top_image_score, _reason,
                )
        elif video_assets and image_assets:
            # Fair competition — merge and let score sort decide
            assets = video_assets + image_assets
            assets.sort(key=lambda a: a.get("score", 0.0), reverse=True)
            logger.info(
                "[VISUAL_DECISION] scene=%s winner=competition video_score=%.3f "
                "image_score=%.3f reason=video_motion_advantage",
                scene_data.get("scene_index", "?"), top_video_score, top_image_score,
            )
            logger.info(" DECISION: image-video competition | videos=%d images=%d",
                        len(video_assets), len(image_assets))
        elif video_assets:
            assets = video_assets
            logger.info(" DECISION: video (no images) | top_score=%.2f", top_video_score)
        else:
            assets = image_assets
            logger.info(" DECISION: image (last resort)")

        # ── Fallback to topic query if still empty ────────────────────────────
        if not assets:
            logger.info(f" Fallback query: '{topic}'")
            if media_type == 'video':
                assets = await _timed_videos(topic, modality, _domain)
                assets = [v for v in assets if v.get("duration", 0) >= 2]
            if not assets:
                assets = await _timed_images(topic, modality, _domain)
            for a in assets:
                a['score'] = self._score_asset(a, scene_data, preferred_gender, recent_tags=_recent_tags_snapshot)

        if not assets:
            logger.warning(f"No assets found for '{query}'")
            return None

        # ── Sort by score ─────────────────────────────────────────────────────
            # 3 — asset_selector.py
        assets.sort(key=lambda x: x.get('score', 0), reverse=True)

        if STRICT_TEXT_FALLBACK:
            _n_before = len(assets)
            assets = [a for a in assets if not a.get("_generic_stock")]
            if len(assets) < _n_before:
                logger.info("Dropped %d generic stock candidate(s) - text fallback preferred",
                            _n_before - len(assets))
            if not assets:
                logger.warning("No non-generic assets for '%s' - caller should use text fallback", query)
                return None

        # ── Quality filter (0.0–1.0 scale) ────────────────────────────────────
                # 4 — asset_selector.py
        filtered = [a for a in assets if a.get("score", 0) >= 0.15]
        if not filtered and STRICT_TEXT_FALLBACK:
            logger.info("All assets below quality floor - text fallback preferred over best-available stock")
            return None
        if not filtered:
            logger.info(" All assets below quality threshold — using best available")
            filtered = assets  # never return empty-handed

        # Removed the unconditional video-first reorder that
        # previously ran here. It contradicted the score ordering already
        # established by `assets.sort()` above: `_score_asset()` already
        # applies a bounded preferred_media scoring bonus/demotion (see the
        # modality-aware type bonus block), so once eligibility and scoring
        # have run, `filtered` is already in the correct rank order. Forcing
        # every video ahead of every image regardless of score let a
        # lower-ranked video outrank a higher-scoring image any time
        # `_image_allowed` was true for a reason other than an outright
        # top-score win (e.g. scene_type in PREFER_IMAGE_SCENE_TYPES, or
        # `_soft_image_insert`) — exactly the contradiction this change
        # removes. `_image_allowed`, `_domain_prefers_image`,
        # `_soft_image_insert`, `PREFER_IMAGE_SCENE_TYPES`,
        # `_IMAGE_INSERT_THRESHOLD_MAP`, and `_score_asset()` itself are
        # all unchanged; `filtered` now simply keeps the score-sorted order.
        logger.info(
            " Final order follows score (video-first override removed) | "
            "top_video=%.3f top_image=%.3f image_allowed=%s",
            top_video_score, top_image_score, _image_allowed,
        )

        # ── Fixed current-render hard maximum ────────────────────────────────
        max_reuse = 2
        self.MAX_USAGE_PER_VIDEO = max_reuse
        self.MAX_USAGE_PER_IMAGE = max_reuse

        chosen = None
        _reject_stats: dict = {"diversity_limit": 0, "recent_window": 0, "invalid_url": 0}
        for candidate in filtered:
            if (self._current_render_eligibility is not None
                    and not self._current_render_eligibility(candidate)):
                _reject_stats["diversity_limit"] += 1
                continue
            reason = self._diversity_hard_reject(candidate)
            if reason:
                _reject_stats[reason] = _reject_stats.get(reason, 0) + 1
                self.asset_rejections[reason] = self.asset_rejections.get(reason, 0) + 1
                logger.debug(" Hard-reject [%s] | url=%s", reason,
                             candidate.get("url", "")[:60])
                continue
            chosen = candidate
            break

        if any(_reject_stats.values()):
            logger.info(" Diversity hard-rejects this scene: %s", _reject_stats)

        if chosen is None:
            valid_filtered = [
                c for c in filtered
                if self.is_valid_asset(c)
                and (
                    self._current_render_eligibility is None
                    or self._current_render_eligibility(c)
                )
                and not self._diversity_hard_reject(c)
            ]
            if valid_filtered:
                logger.info(" All hard-rejected — picking globally least-used valid asset")
                chosen = min(valid_filtered,
                             key=lambda a: self._url_use_count.get(a.get("url", ""), 0))
            else:
                logger.warning(" No valid-URL candidates — returning None")
                return None

        if chosen is None:
            return None
        if chosen.get('score', 0) <= 0:
            logger.warning(f" Chosen asset has score={chosen.get('score', 0):.3f} — proceeding with best available")

        # Download before consuming a usage slot. Legacy selector callers have
        # no later render-processing hook, so a successful downloaded asset is
        # the acceptance boundary for this alternate path.
        url = chosen.get('url', '')
        canonical = self._canonical_url(url)
        headers = self._get_headers(chosen['source'])
        local_path = await self._download_with_retry(
            url=chosen['url'],
            source=chosen['source'],
            media_type=media_type,
            headers=headers,
            # B1: real asset metadata, when the candidate carries it.
            width=chosen.get('width'),
            height=chosen.get('height'),
            file_size=chosen.get('file_size'),
        )

        if not local_path:
            logger.error(
                " DOWNLOAD FAILED | url='%s' | source=%s | type=%s",
                chosen.get("url", "")[:100], chosen.get("source", "?"), media_type,
            )
            return None

        if self._current_render_commit is not None:
            if not self._current_render_commit(chosen):
                logger.warning(" CURRENT_RENDER_LIMIT after download | url='%s'", url[:100])
                return None

        # Keep the selector's local diagnostics in sync only after successful
        # download/acceptance; failed attempts do not consume usage.
        self._url_use_count[canonical] = self._url_use_count.get(canonical, 0) + 1
        self._url_use_count[url] = self._url_use_count.get(url, 0) + 1
        self.used_assets.add(url)
        self.used_assets.add(canonical)
        self._last_used_urls.append(url)
        self._last_used_urls = self._last_used_urls[-self.GLOBAL_RECENT_WINDOW:]
        if chosen.get("type", "image") == "image":
            self._used_image_ids.add(url)
            self._used_image_ids.add(canonical)
        if chosen.get("type") == "image":
            self._image_use_count[canonical] = self._image_use_count.get(canonical, 0) + 1
        self._recent_tags.append(chosen.get("tags", "")[:30])
        self._recent_tags = self._recent_tags[-5:]

        logger.info(f" URL use count: {self._url_use_count[canonical]}/{max_reuse} | score: {chosen['score']:.3f}")

        chosen['local_path'] = str(local_path)
        chosen['final_score'] = chosen['score']
        logger.info(
            " FINAL DECISION: %s %s | source=%s | score=%.3f | modality=%s",
            chosen.get("type", "?"), media_type, chosen.get("source", "?"),
            chosen["score"], modality,
        )
        return chosen
