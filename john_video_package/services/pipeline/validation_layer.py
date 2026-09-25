"""
validation_layer.py
===================
Ontology-aware hard gate between asset fetch and the scoring engine.

Only assets that PASS ALL checks proceed to scoring.
This layer never scores — it only accepts or rejects.

Validation steps (in order):
  1. System Check      — asset system must match intent system or connected system
  2. Anatomical Check  — asset must contain at least one known organ or condition
  3. Forbidden Check   — reject cross-system anatomy and forbidden_systems
  4. Lifestyle Filter  — reject non-medical / lifestyle imagery

Integration
-----------
  assets = ValidationLayer().validate(assets, intent)
"""

from __future__ import annotations

import logging
import re
from typing import Dict, List, Optional, Tuple

from .medical_ontology import (
    MEDICAL_ONTOLOGY,
    get_system_for_organ,
    are_systems_compatible,
    is_system_forbidden,
    all_known_organs,
    all_known_conditions,
    SEMANTIC_SIGNAL_MAP,
)

try:
    from .category_classifier import (
        TOPIC_PASS_KEYWORDS as _TOPIC_PASS_KEYWORDS,
        TOPIC_LIFESTYLE_WHITELIST as _TOPIC_LIFESTYLE_WHITELIST,
        CATEGORY_HARD_REJECT as _CATEGORY_HARD_REJECT,
        word_match,
    )
except ImportError:
    from category_classifier import (
        TOPIC_PASS_KEYWORDS as _TOPIC_PASS_KEYWORDS,
        TOPIC_LIFESTYLE_WHITELIST as _TOPIC_LIFESTYLE_WHITELIST,
        CATEGORY_HARD_REJECT as _CATEGORY_HARD_REJECT,
        word_match,
    )

# ── Phase 1A / Invariant 3 & 6: MediaType import ──────────────────────────
try:
    from .media_classifier import MediaType
except ImportError:
    from media_classifier import MediaType

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Hard-coded lifestyle / non-medical reject signals
# ---------------------------------------------------------------------------
_LIFESTYLE_SIGNALS = frozenset({
    "smiling", "smile", "laughing", "laugh", "happy", "happiness",
    "office", "business", "corporate", "meeting", "conference",
    "vacation", "holiday", "beach", "travel", "tourism",
    "restaurant", "coffee", "food", "cooking", "recipe",
    "shopping", "mall", "fashion", "model", "influencer",
    "party", "celebration", "birthday", "wedding",
    "nature", "landscape", "scenery", "forest", "mountain",
    "sports", "gym", "workout",
    "pregnancy", "pregnant", "pregnancy test", "family", "friends",
    "handshake", "office handshake",
})

_GENERIC_HUMANS = frozenset({
    "woman", "man", "person", "people", "patient", "adult", "child"
})

_MEDICAL_QUALIFIERS = frozenset({
    "medical", "clinical", "anatomy", "anatomy", "diagram",
    "illustration", "healthcare", "doctor", "nurse", "patient",
    "hospital", "clinic", "lab", "laboratory", "scan",
    "ultrasound", "mri", "xray", "x-ray", "ct", "histology",
    "pathology", "surgical", "therapeutic",
})

# Clinical keyword pass: any of these in asset text signals a relevant real-world
# medical visual for clinical/general modality. No strict ontology match required.
_CLINICAL_PASS_KEYWORDS = frozenset({
    "doctor", "patient", "hospital", "clinic", "nurse", "medical",
    "treatment", "healthcare", "physician", "clinical", "surgery",
    "care", "health", "medicine", "therapy", "examination",
    "consultation", "ward", "emergency", "diagnostic", "wellness",
    "checkup", "check-up", "procedure", "operating", "stethoscope",
})


def _asset_text(asset: Dict) -> str:
    """Combine all searchable text fields of an asset into one lowercase string."""
    parts = [
        asset.get("title", ""),
        asset.get("tags", ""),
        asset.get("description", ""),
        asset.get("source", ""),
    ]
    return " ".join(str(p) for p in parts).lower()


# Canonical download-URL field names in priority order. Different providers/
# normalizer versions in this codebase use different names for the same
# concept (e.g. CandidateCollector's AssetCandidate uses "download_url";
# the legacy AssetSelector fetch dicts use "url"). Checking in priority
# order means a correctly-fetched asset is never rejected purely because
# its canonical key differs from whichever one was hardcoded here.
_DOWNLOAD_URL_FIELDS = ("download_url", "url", "original_url", "source_url", "video_url", "preview_url")

# Canonical asset-type field names, in priority order, each holding a
# string value (as opposed to "media_type", which may be a MediaType enum
# used separately by Gate -1 and is intentionally not read here).
_ASSET_TYPE_FIELDS = ("type", "asset_type")

# Provider-specific type synonyms -> canonical "image"/"video"/"svg" vocabulary
# used by QuerySynthesizer's expected_asset_types ("image", "video", "any").
_ASSET_TYPE_SYNONYMS = {
    "image": "image", "photo": "image", "picture": "image", "img": "image",
    "video": "video", "clip": "video", "movie": "video", "footage": "video",
    "svg": "svg", "vector": "svg",
}


def _resolve_download_url(asset: Dict) -> str:
    """Recover a usable download URL regardless of which canonical field
    name the upstream normalizer used. Handles the common nested shapes
    (Wikimedia's "imageinfo" list, Pexels/Pixabay's "video_files" list)
    in addition to flat string fields. Empty string if nothing usable."""
    for field_name in _DOWNLOAD_URL_FIELDS:
        val = asset.get(field_name)
        if isinstance(val, str) and val.strip():
            return val.strip()

    imageinfo = asset.get("imageinfo")
    if isinstance(imageinfo, list) and imageinfo:
        val = imageinfo[0].get("url") if isinstance(imageinfo[0], dict) else None
        if isinstance(val, str) and val.strip():
            return val.strip()

    video_files = asset.get("video_files")
    if isinstance(video_files, list):
        for f in video_files:
            if isinstance(f, dict):
                val = f.get("link") or f.get("url")
                if isinstance(val, str) and val.strip():
                    return val.strip()

    return ""


def _resolve_asset_type(asset: Dict) -> str:
    """Recover the asset's type as one of the canonical values QuerySynthesizer
    expects ("image"/"video"/"svg"), regardless of which field name or
    provider-specific synonym the upstream normalizer used. Unknown/absent
    values fall through to '' rather than a guessed default, so genuinely
    unclassifiable assets still fail the type check rather than being
    silently accepted."""
    for field_name in _ASSET_TYPE_FIELDS:
        val = asset.get(field_name)
        if isinstance(val, str) and val.strip():
            canonical = _ASSET_TYPE_SYNONYMS.get(val.strip().lower())
            if canonical:
                return canonical
    return ""


def _detect_asset_systems(text: str) -> List[str]:
    """Return all ontology systems that the asset text is associated with."""
    found = []
    for system, data in MEDICAL_ONTOLOGY.items():
        terms = data.get("organs", []) + data.get("conditions", [])
        for term in terms:
            if re.search(rf"\b{re.escape(term.lower())}\b", text):
                if system not in found:
                    found.append(system)
                break  # one match per system is enough
    return found


def _detect_asset_systems_with_hits(text: str) -> Dict[str, List[str]]:
    """
    Like _detect_asset_systems, but returns every distinct organ/condition
    term matched per system (not just the first). Used to distinguish a
    strongly-evidenced system detection (multiple distinct specific terms)
    from a weak one (a single, often generic, term — e.g. a system matching
    only via its own bare name, like "blood").
    """
    found: Dict[str, List[str]] = {}
    for system, data in MEDICAL_ONTOLOGY.items():
        terms = data.get("organs", []) + data.get("conditions", [])
        hits = [t for t in terms if re.search(rf"\b{re.escape(t.lower())}\b", text)]
        if hits:
            found[system] = hits
    return found


class ValidationLayer:
    """
    Hard gate: runs four sequential checks on every fetched asset.
    Returns only assets that pass all checks.

    Usage
    -----
        validated = ValidationLayer().validate(raw_assets, intent)
    """

    def __init__(self):
        self._known_organs     = all_known_organs()
        self._known_conditions = all_known_conditions()


    # ------------------------------------------------------------------ #
    # Public API                                                           #
    # ------------------------------------------------------------------ #

    def validate(
            self,
            assets: List[Dict],
            intent: Dict,
            topic_category: str = "medical",
            avoid_terms: Optional[List[str]] = None,
            expected_asset_types: Optional[List[str]] = None,
    ) -> List[Dict]:
        """
        Validate a list of raw assets against a structured intent.

        Parameters
        ----------
        assets : list   Raw asset dicts from fetch layer (canonical AssetNormalizer schema).
        intent : dict   Output of SceneDirector's ontology_intent.
        topic_category : str  Topic category for routing validation logic.
        avoid_terms : list  Optional SceneDirector.avoid_terms — prohibited-subject reject.
        expected_asset_types : list  Optional expected types from the search plan — type-mismatch reject.

        Returns
        -------
        list  Subset of assets that passed all checks.
        """
        if not assets:
            return []

        intent_system = intent.get("system", "unknown")
        avoid_terms = avoid_terms or []
        expected_asset_types = expected_asset_types or []
        passed: List[Dict] = []
        rejected_counts = {
            "system": 0, "anatomical": 0, "forbidden": 0, "lifestyle": 0,
            "video_low_signal": 0, "irrelevant": 0, "unsupported_media": 0,
            "malformed_metadata": 0, "missing_download_url": 0, "missing_preview": 0,
            "low_resolution": 0, "invalid_duration": 0, "invalid_license": 0,
            "asset_type_mismatch": 0, "prohibited_subject": 0, "duplicate_identifier": 0,
            "video_no_relevance": 0,
        }

        seen_ids = set()
        for asset in assets:
            aid = asset.get("asset_id")
            if aid and aid in seen_ids:
                rejected_counts["duplicate_identifier"] += 1
                continue
            if aid:
                seen_ids.add(aid)

            text = _asset_text(asset)

            ok, reason = self._check_all(
                text, intent_system, intent, asset, topic_category=topic_category,
                avoid_terms=avoid_terms, expected_asset_types=expected_asset_types,
            )
            if ok:
                asset["_validated"] = True
                passed.append(asset)
            else:
                rejected_counts[reason] = rejected_counts.get(reason, 0) + 1
                logger.debug(
                    "REJECTED [%s] | reason=%s | title='%s'",
                    asset.get("source", "?"),
                    reason,
                    asset.get("title", "")[:60],
                )
                # [VALIDATION_REJECTED] diagnostic log — per-asset detail for
                # tracing which candidates a given rejection reason (e.g.
                # anatomical/prohibited_subject) actually removed. Additive
                # only: does not affect rejected_counts, passed/failed
                # outcome, or any other behavior. All fields use safe
                # .get()/getattr access so missing metadata on any given
                # asset can never raise here or change validation results.
                try:
                    _scene_id = (asset.get("scene_index") if asset else None)
                    if _scene_id is None:
                        _scene_id = intent.get("scene_index") if isinstance(intent, dict) else None
                    logger.debug(
                        "[VALIDATION_REJECTED] scene=%s provider=%s asset_id=%s type=%s "
                        "media_type=%s title=%r description=%r query=%r reason=%s url=%s",
                        _scene_id,
                        asset.get("source") if asset else None,
                        asset.get("asset_id") if asset else None,
                        _resolve_asset_type(asset) if asset else None,
                        asset.get("media_type") if asset else None,
                        (asset.get("title") if asset else None),
                        (asset.get("description") if asset else None),
                        (asset.get("query") if asset else None),
                        reason,
                        _resolve_download_url(asset) if asset else None,
                    )
                except Exception:
                    # Diagnostic logging must never be able to break validation.
                    logger.debug("[VALIDATION_REJECTED] logging failed for asset_id=%s", (asset or {}).get("asset_id"))

        total_rejected = sum(rejected_counts.values())
        top_reason = max(rejected_counts, key=rejected_counts.get) if total_rejected else "none"
        logger.info(
            "ValidationLayer: %d/%d passed | rejected: %s | top_reason=%s",
            len(passed), len(assets), rejected_counts, top_reason,
        )
        return passed

    def _modality_check(self, text: str, intent: Dict) -> bool:
        modality = intent.get("modality", "diagram")

        medical_hits = any(k in text for k in [
            "medical", "clinical", "hospital", "doctor", "patient"
        ])

        if modality == "diagram":
            return (
                    any(k in text for k in ["diagram", "anatomy", "illustration"])
                    or medical_hits
            )

        if modality == "video":
            return (
                    any(k in text for k in ["surgery", "procedure", "treatment"])
                    or medical_hits
            )

        return True

    def _check_all(
            self,
            text: str,
            intent_system: str,
            intent: Dict,
            asset: Dict = None,
            topic_category: str = "medical",
            avoid_terms: List[str] = None,
            expected_asset_types: List[str] = None,
    ) -> Tuple[bool, str]:
        """
        Run all validation checks.
        Returns (True, '') if passed or (False, reason) if rejected.

        Priority gates (in order):
          -2. STRUCTURAL/METADATA HARD REJECTS (merged from EligibilityGate)
          -1. UNSUPPORTED MEDIA (Phase 1A, Invariant 3/6)
           0. NON-MEDICAL TOPIC FAST-TRACK — routes non-medical topics
           1. VIDEO FAST-PASS — videos always pass for clinical/general
           2. MEDICAL CONTEXT OVERRIDE — any medical keyword → pass
           3. CLINICAL/GENERAL relaxed gate
           4. DIAGRAM strict gate
        """
        modality = intent.get("modality", "general")
        avoid_terms = avoid_terms or []
        expected_asset_types = expected_asset_types or []

        # ──────────────────────────────────────────────────────────────────
        # GATE -2 — STRUCTURAL/METADATA HARD REJECTS (merged from EligibilityGate;
        # field names below use the canonical AssetNormalizer schema, not the
        # AssetCandidate attribute names the original rules used).
        # ──────────────────────────────────────────────────────────────────
        _a = asset or {}
        if not _a.get("asset_id") or not _a.get("source"):
            return False, "malformed_metadata"
        _resolved_url = _resolve_download_url(_a)
        if not _resolved_url:
            return False, "missing_download_url"
        if not _a.get("thumb_url") and not _resolved_url:
            return False, "missing_preview"
        _resolved_type = _resolve_asset_type(_a)
        if _resolved_type == "image" and _a.get("width") and _a.get("height"):
            if _a["width"] < 480 or _a["height"] < 360:
                return False, "low_resolution"
        if _resolved_type == "video" and _a.get("duration"):
            if _a["duration"] < 1.0 or _a["duration"] > 120.0:
                return False, "invalid_duration"
        _lic = (_a.get("license") or "").strip().lower()
        if _lic and _lic in ("none", "all rights reserved", "rights-managed", "copyrighted"):
            return False, "invalid_license"
        if expected_asset_types and "any" not in expected_asset_types \
                and _resolved_type not in expected_asset_types:
            return False, "asset_type_mismatch"
        if avoid_terms and topic_category == "medical":
            _avoid_lower = [t.lower() for t in avoid_terms if t]
            if _avoid_lower and word_match(text, _avoid_lower):
                return False, "prohibited_subject"

        # ──────────────────────────────────────────────────────────────────
        # GATE -1 — UNSUPPORTED MEDIA (Phase 1A, Invariant 3/6)
        # ValidationLayer is the policy owner for media suitability, but it
        # never determines media type itself -- it only consumes the
        # already-classified `asset["media_type"]` produced upstream by
        # media_classifier.py. No URL/MIME inspection happens here.
        # Applies before topic routing: an unsupported file is unsupported
        # regardless of topic category.
        # ──────────────────────────────────────────────────────────────────
        _media_type = (asset.get("media_type") if asset else None) or MediaType.UNKNOWN
        if _media_type not in (MediaType.IMAGE, MediaType.VIDEO, MediaType.SVG):
            logger.debug(
                "REJECT [unsupported_media] media_type=%s title='%s'",
                _media_type, (asset or {}).get("title", "")[:60],
            )
            return False, "unsupported_media"

        # ──────────────────────────────────────────────────────────────────
        # GATE 0 — NON-MEDICAL TOPIC FAST-TRACK
        # For non-medical topics, use topic-specific pass logic instead of
        # the medical keyword gates. Medical accuracy is irrelevant here.
        # ──────────────────────────────────────────────────────────────────
        if topic_category != "medical":
            # Video fast-pass: all non-clearly-irrelevant videos pass
            if asset and asset.get("type") == "video":
                if not self._lifestyle_filter_for_category(text, topic_category):
                    return False, "lifestyle"
                # Cross-category hard reject applies to videos too
                _cat_rejects = _CATEGORY_HARD_REJECT.get(topic_category, set())
                if _cat_rejects and word_match(text, _cat_rejects):
                    logger.debug(
                        "REJECT [cross_category video] topic=%s text='%s'",
                        topic_category, text[:60],
                    )
                    return False, "irrelevant"
                _tt = getattr(self, "topic_terms", None) or []
                if _tt and len(text.strip()) >= 20 and not word_match(text, _tt):
                    return False, "irrelevant"
                return True, ""  # video fast-pass for non-medical
            # Image check: must have at least one topic-relevant keyword
            _tt = getattr(self, "topic_terms", None) or []
            if _tt and len(text.strip()) >= 20 and not word_match(text, _tt):
                return False, "irrelevant"
            _topic_pass_words = _TOPIC_PASS_KEYWORDS.get(
                topic_category, _TOPIC_PASS_KEYWORDS["general"]
            )
            if word_match(text, _topic_pass_words):
                return True, ""
            # Sparse metadata pass: trust the search query
            if len(text.strip()) < 20 and asset:
                if asset.get("source", "") in ("pexels", "pixabay", "unsplash"):
                    return True, ""
            # Reject only if clearly irrelevant to the topic
            _CLEARLY_IRRELEVANT_NON_MEDICAL = {
                "surgery", "hospital room", "x-ray", "mri scan", "anatomy",
                "dissection", "pathology", "clinical procedure",
            }
            if any(k in text for k in _CLEARLY_IRRELEVANT_NON_MEDICAL):
                return False, "irrelevant"
                # Category cross-contamination check: reject wrong-domain keywords
            _cat_rejects = _CATEGORY_HARD_REJECT.get(topic_category, set())
            if _cat_rejects and word_match(text, _cat_rejects):
                logger.debug(
                    "REJECT [cross_category] topic=%s text='%s'",
                    topic_category, text[:60],
                )
                return False, "irrelevant"
            # Default pass for non-medical
            return True, ""

        # ──────────────────────────────────────────────────────────────────
        # GATE 1 — VIDEO FAST-PASS
        # Videos from Pexels/Pixabay are pre-scoped by search query.
        # Rejecting them via ontology checks causes the 0-video failure.
        # Only hard-reject videos that are lifestyle-dominated.
        # ──────────────────────────────────────────────────────────────────
        if asset and asset.get("type") == "video":
            # Hard lifestyle reject (beach, vacation, party, etc.)
            if not self._lifestyle_filter(text):
                logger.debug("VIDEO rejected [lifestyle] title='%s'", asset.get("title", "")[:50])
                return False, "lifestyle"

            # PATCH: narrow the confirmed video fast-pass asymmetry. Previously
            # a medical video only had to clear the lifestyle filter, while
            # images had to additionally clear a positive relevance check
            # (medical-context override / clinical keyword / anatomical
            # check). When the scene itself supplies concrete relevance
            # information (required_terms or a named condition), a video must
            # now clear that same kind of positive relevance check — reusing
            # the existing _anatomical_check / _system_check — instead of
            # bypassing it purely because it is a video.
            #
            # If the scene has no concrete relevance terms at all, there is
            # nothing meaningful to check the video against, so the original
            # fallback (pass) is preserved. Sparse/near-empty asset metadata
            # from a trusted stock provider also stays non-fatal, matching
            # the same sparse-metadata fallback already used elsewhere in
            # this file for images.
            _scene_has_relevance_terms = bool(intent.get("required_terms")) or bool(
                intent.get("condition")
            ) or (intent_system != "unknown")
            if _scene_has_relevance_terms:
                if len(text.strip()) < 20 and asset.get("source", "") in (
                        "pexels", "pixabay", "unsplash"):
                    logger.debug(
                        "VIDEO fast-pass [sparse_metadata] title='%s'",
                        asset.get("title", "")[:50],
                    )
                    return True, ""

                # 🔥 ROOT-CAUSE FIX (bypass #3): _anatomical_check() matches
                # organs/conditions from ANY system, so it can never be used
                # as a positive-relevance signal once a specific system has
                # been resolved — it would let e.g. "liver anatomy" pass an
                # intent_system="urinary" scene purely because "liver" is
                # *some* known organ. When a system is resolved, relevance
                # must be judged by the system-aware _system_check() (which
                # itself still allows required_terms/semantic-signal rescue
                # for scene-specific evidence). _anatomical_check() remains
                # the fallback only when there is no resolved system to
                # check against at all.
                if intent_system != "unknown":
                    _video_has_positive_relevance = self._system_check(
                        text, intent_system, intent.get("required_terms", []),
                        system_attention=intent.get("system_attention", {}),
                        modality=modality,
                    )
                else:
                    _video_has_positive_relevance = self._anatomical_check(text, intent)
                if not _video_has_positive_relevance:
                    logger.debug(
                        "VIDEO rejected [no_positive_relevance] title='%s'",
                        asset.get("title", "")[:50],
                    )
                    return False, "video_no_relevance"

            # Everything else passes — video is pre-filtered by search query
            logger.debug("VIDEO fast-pass | modality=%s title='%s'", modality, asset.get("title", "")[:50])
            return True, ""

        # ──────────────────────────────────────────────────────────────────
        # GATE 2 — MEDICAL CONTEXT OVERRIDE (images)
        # If asset text contains clear medical/clinical signals, pass it.
        # Avoids ~3100 anatomical rejects on real-world stock images.
        # ──────────────────────────────────────────────────────────────────
        _MEDICAL_CONTEXT_WORDS = {
            "doctor", "patient", "hospital", "clinic", "treatment",
            "medical", "nurse", "healthcare", "physician", "clinical",
            "surgery", "procedure", "therapy", "examination", "care",
            "diagnostic", "stethoscope", "ward", "emergency", "operating",
        }
        # 🔥 ROOT-CAUSE FIX (bypass #1): this override must not apply to a
        # strict diagram scene once a specific system has been resolved —
        # otherwise ANY asset mentioning generic medical wording (e.g.
        # "doctor", "hospital") satisfies a resolved-system diagram scene
        # regardless of anatomy. Generic clinical B-roll is still fine for
        # clinical/general modality, and unresolved (unknown) system scenes
        # keep their existing generic medical/clinical behavior — only the
        # resolved-system + diagram combination needs strict, system-specific
        # anatomical relevance (enforced further below by the diagram gate's
        # _system_check() / _forbidden_check() / _anatomical_check() calls).
        _diagram_strict = (modality == "diagram" and intent_system != "unknown")
        if any(w in text for w in _MEDICAL_CONTEXT_WORDS) and not _diagram_strict:
            # Still reject pure lifestyle
            if not self._lifestyle_filter(text):
                return False, "lifestyle"
            logger.debug("PASS [medical_context_override] text_snippet='%s'", text[:60])
            return True, ""

        # ──────────────────────────────────────────────────────────────────
        # CLINICAL / GENERAL MODALITY — relaxed gate for stock imagery
        # ──────────────────────────────────────────────────────────────────
        if modality in ("clinical", "general"):
            # Hard reject: pure lifestyle
            if not self._lifestyle_filter(text):
                return False, "lifestyle"

            # Pass: any clinical keyword
            if any(k in text for k in _CLINICAL_PASS_KEYWORDS):
                logger.debug("PASS [clinical_keyword] modality=%s", modality)
                return True, ""

            # Pass: medical qualifier present
            medical_hits = sum(
                1 for q in _MEDICAL_QUALIFIERS
                if re.search(rf"\b{re.escape(q)}\b", text)
            )
            if medical_hits >= 1:
                logger.debug("PASS [medical_qualifier] hits=%d modality=%s", medical_hits, modality)
                return True, ""

            # Pass: sparse metadata from stock provider (query already scoped it)
            if len(text.strip()) < 20 and asset:
                if asset.get("source", "") in ("pexels", "pixabay", "unsplash"):
                    logger.debug("PASS [sparse_stock_metadata] source=%s", asset.get("source"))
                    return True, ""

            # Pass: any anatomical signal
            if self._anatomical_check(text, intent):
                return True, ""

            # RELAXED: reject ONLY if clearly irrelevant (landscapes, cars, etc.)
            # Do NOT reject just because anatomy keywords are missing from sparse metadata.
            _CLEARLY_IRRELEVANT = {
                "landscape", "scenery", "mountain", "forest", "ocean", "beach",
                "car", "vehicle", "automobile", "motorcycle", "airplane",
                "food", "recipe", "cooking", "restaurant", "meal",
                "fashion", "model", "influencer", "shopping", "mall",
            }
            if any(k in text for k in _CLEARLY_IRRELEVANT):
                logger.debug("REJECT [clearly_irrelevant] modality=%s text='%s'", modality, text[:60])
                return False, "anatomical"

            # Default pass for clinical/general — trust search context
            logger.debug("PASS [default_clinical_general] modality=%s text='%s'", modality, text[:60])
            return True, ""

        # ──────────────────────────────────────────────────────────────────
        # DIAGRAM MODALITY — strict ontology validation
        # ──────────────────────────────────────────────────────────────────

        # Lifestyle filter
        if not self._lifestyle_filter(text):
            return False, "lifestyle"

        if self._generic_human_filter(text):
            return False, "generic"

        generic_hits = sum(1 for g in _GENERIC_HUMANS if re.search(rf"\b{g}\b", text))
        if generic_hits > 2:
            return False, "generic"

        # System match
        if intent_system != "unknown":
            if not self._system_check(
                    text, intent_system, intent.get("required_terms", []),
                    system_attention=intent.get("system_attention", {}),
                    modality=modality,
            ):
                return False, "system"
            if self._forbidden_check(text, intent_system):
                return False, "forbidden"

        # Anatomical validation
        if not self._anatomical_check(text, intent):
            if not any(q in text for q in _MEDICAL_QUALIFIERS):
                return False, "anatomical"

        # Modality enforcement
        if not self._modality_check(text, intent):
            return False, "modality"

        return True, ""

    # ---- Check 1: System Match -------------------------------------------
    def _system_check(
            self, text: str, intent_system: str,
            required_terms: Optional[List[str]] = None,
            system_attention: Optional[Dict[str, float]] = None,
            modality: str = "general",
    ) -> bool:
        """
        Check if asset system matches intent system or is compatible.
        🔥 FIX: Added clinical/general override for medical B-roll.

        🔥 ROOT-CAUSE FIX (bypass #2): the clinical/general override below,
        and the "fallback: allow medical context" branch further down, both
        let generic medical wording (doctor/patient/hospital/medical/...)
        substitute for real system-specific anatomical evidence. That is
        correct for a clinical/general scene (real-world medical B-roll has
        no reason to show precise anatomy), but wrong for a strict diagram
        scene once a system has been resolved — a diagram claiming to show
        the urinary system needs urinary anatomy, not a generic "doctor with
        patient" stock photo. `_diagram_strict` gates both bypasses off in
        that one combination only; every other combination (clinical/general
        modality, or an unresolved/unknown system) keeps the exact prior
        behavior.
        🔥 FIX: Unknown-to-ontology candidates are no longer rejected outright
        when the scene's own required_terms (already-computed, scene-specific
        evidence — same source _anatomical_check uses) positively match the
        candidate text. This does not touch the explicit-compatible or
        explicit-forbidden paths below; it only widens the case where the
        ontology has no term for the candidate at all.

        B4: Added a second, narrower rescue — _semantic_signal_rescue() —
        alongside _required_terms_rescue(). It requires INDEPENDENT
        asset-side evidence (>=2 distinct SEMANTIC_SIGNAL_MAP keys found in
        the asset's own text that carry weight for intent_system — the same
        "2 distinct terms" strength bar already used a few lines below by
        `strongly_conflicting`, and by `_anatomical_check`'s own
        `medical_hits >= 2`) AND scene-side system_attention for
        intent_system at or above 0.5 — the exact threshold already used
        for this same purpose in scoring_engine.py's `_compute_strict`
        (`if attn_score >= 0.5`). Neither signal can rescue alone; system
        attention only ever narrows/confirms existing asset text evidence,
        it never substitutes for it. Reached only from the same two call
        sites _required_terms_rescue() already fires from, so it inherits
        the same safety envelope: never reached when asset_systems is
        forbidden or strongly-conflicting (both return False earlier).
        """
        _diagram_strict = (modality == "diagram" and intent_system != "unknown")

        # -----------------------------------
        # CLINICAL / GENERAL OVERRIDE
        # Allows medical B-roll (doctor, patient, hospital) without strict system match
        # -----------------------------------
        if intent_system != "unknown" and not _diagram_strict:
            clinical_keywords = [
                "doctor", "patient", "hospital", "clinic", "treatment",
                "medical", "healthcare", "nurse", "physician", "clinical",
                "care", "consultation", "examination", "ward", "emergency"
            ]

            if any(k in text for k in clinical_keywords):
                medical_hits = sum(
                    1 for q in _MEDICAL_QUALIFIERS
                    if re.search(rf"\b{re.escape(q)}\b", text)
                )
                if medical_hits >= 1:
                    logger.debug(f"Clinical override PASS: medical_hits={medical_hits}")
                    return True

        def _required_terms_rescue() -> bool:
            # Positive, scene-specific evidence already computed upstream
            # (same source _anatomical_check uses). A single short/generic
            # term shouldn't be able to rescue arbitrary candidates, so
            # require actual specificity (len > 3) to match.
            for term in (required_terms or []):
                t = term.lower().strip()
                if len(t) > 3 and re.search(rf"\b{re.escape(t)}\b", text):
                    logger.debug("System rescue PASS via required_terms: term=%r", t)
                    return True
            return False

        def _semantic_signal_rescue() -> bool:
            # B4: independent ASSET-SIDE evidence from SEMANTIC_SIGNAL_MAP,
            # gated by scene-side system_attention. Scene attention alone
            # can NEVER pass an asset here — it only confirms/weights
            # evidence that must already exist in the asset's own text.
            if not intent_system or intent_system == "unknown":
                return False

            _attn = (system_attention or {}).get(intent_system, 0.0)
            if _attn < 0.5:
                # Same threshold already used for this exact purpose in
                # scoring_engine.py's _compute_strict (`attn_score >= 0.5`).
                return False

            _distinct_signal_hits = [
                key for key, weights in SEMANTIC_SIGNAL_MAP.items()
                if weights.get(intent_system, 0.0) > 0.0
                   and re.search(rf"\b{re.escape(key)}\b", text)
            ]

            # Same strength bar already used a few lines below for
            # `strongly_conflicting`, and in _anatomical_check's
            # `medical_hits >= 2` — a single generic hit (e.g. a bare
            # word like "fever") is not treated as reliable evidence.
            if len(_distinct_signal_hits) >= 2:
                logger.debug(
                    "System rescue PASS via semantic_signal: system=%s attn=%.2f hits=%s",
                    intent_system, _attn, _distinct_signal_hits,
                )
                return True
            return False

        asset_systems = _detect_asset_systems(text)

        # 🔥 UNKNOWN INTENT FIX
        if intent_system == "unknown":
            medical_hits = sum(
                1 for q in _MEDICAL_QUALIFIERS
                if re.search(rf"\b{re.escape(q)}\b", text)
            )
            return medical_hits >= 1  # was 2 → too strict

        if asset_systems:
            if any(are_systems_compatible(intent_system, asys) for asys in asset_systems):
                return True

            # Forbidden systems are always a hard reject — never rescued,
            # regardless of evidence strength.
            if any(is_system_forbidden(intent_system, asys) for asys in asset_systems):
                return False

            # 🔥 SAFETY-AWARE RESCUE: distinguish a strongly-evidenced
            # conflicting system (>=2 distinct organ/condition terms matched
            # for that system — real, independent confirmation) from a
            # weakly-evidenced one (exactly 1 term, often the system's own
            # generic self-name, e.g. "blood" matching the "blood" system).
            # A weak/single-term conflicting match is not reliable proof of
            # true incompatibility, so scene-specific required_terms are
            # allowed to rescue it. A strong (>=2 term) conflicting match is
            # treated as a confident, genuine incompatible-system detection
            # and is never rescued — this is what blocks the adversarial
            # "blood filtration machine ... plasma apheresis" case (which
            # matches BOTH "blood" and "plasma", two distinct blood-system
            # terms) while still allowing a candidate whose only conflicting
            # evidence is a single generic term to be rescued by genuine
            # scene evidence.
            hits_by_system = _detect_asset_systems_with_hits(text)
            strongly_conflicting = any(
                len(hits) >= 2 for sysname, hits in hits_by_system.items()
                if sysname in asset_systems
            )
            if strongly_conflicting:
                return False

            return _required_terms_rescue() or _semantic_signal_rescue()

        # fallback: allow medical context (skipped for a strict resolved-system
        # diagram scene — see _diagram_strict note in the docstring above;
        # generic medical wording alone must not satisfy a diagram scene that
        # has already resolved a specific anatomical system)
        if not _diagram_strict:
            medical_hits = sum(
                1 for q in _MEDICAL_QUALIFIERS
                if re.search(rf"\b{re.escape(q)}\b", text)
            )
            if medical_hits >= 1:
                return True

        # Ontology has no system for this candidate at all (asset_systems
        # is empty — no organ/condition term matched anything). Only here
        # can scene-specific required_terms or independent semantic-signal
        # evidence rescue it.
        return _required_terms_rescue() or _semantic_signal_rescue()


    # ---- Check 2: Anatomical Validation ----------------------------------

    def _anatomical_check(self, text: str, intent: Dict) -> bool:
        """
        Adaptive anatomical check:
        - Strong pass: required_terms / organs / conditions
        - Weak pass: medical qualifiers (for real-world assets)
        """

        # 1. Required terms
        for term in intent.get("required_terms", []):
            if re.search(rf"\b{re.escape(term.lower())}\b", text):
                return True

        # 2. Known organs
        for organ in self._known_organs:
            if re.search(rf"\b{re.escape(organ)}\b", text):
                return True

        # 3. Known conditions
        for cond in self._known_conditions:
            phrase = cond.replace("_", " ")
            if phrase in text or re.search(rf"\b{re.escape(cond)}\b", text):
                return True

        # 🔥 CRITICAL FIX: allow REAL medical visuals
        medical_hits = sum(
            1 for q in _MEDICAL_QUALIFIERS
            if re.search(rf"\b{re.escape(q)}\b", text)
        )

        return medical_hits >= 2  # was too strict before

    def _generic_human_filter(self, text: str) -> bool:
        count = sum(
            1 for g in _GENERIC_HUMANS
            if re.search(rf"\b{g}\b", text)
        )

        medical_hits = sum(
            1 for q in _MEDICAL_QUALIFIERS
            if re.search(rf"\b{re.escape(q)}\b", text)
        )

        # return TRUE = reject
        return count > 3 and medical_hits == 0
    # ---- Check 3: Forbidden Check ----------------------------------------

    def _forbidden_check(self, text: str, intent_system: str) -> bool:
        """
        Return True (i.e. REJECT) if asset contains anatomy from a
        forbidden system relative to intent_system.
        """
        forbidden_systems = MEDICAL_ONTOLOGY.get(intent_system, {}).get(
            "forbidden_systems", []
        )
        for fsys in forbidden_systems:
            for organ in MEDICAL_ONTOLOGY.get(fsys, {}).get("organs", []):
                if re.search(rf"\b{re.escape(organ)}\b", text):
                    logger.debug(
                        "Forbidden cross-system organ '%s' (from '%s') found in asset",
                        organ, fsys,
                    )
                    return True  # reject
        return False  # no forbidden term found

    # ---- Check 4: Lifestyle Filter ---------------------------------------

    def _lifestyle_filter_for_category(self, text: str, topic_category: str) -> bool:
        """
        Category-aware lifestyle filter. Returns True = PASS.
        For non-medical topics, removes category-relevant lifestyle signals
        from the rejection set.
        """
        whitelist = _TOPIC_LIFESTYLE_WHITELIST.get(topic_category, set())
        effective_signals = _LIFESTYLE_SIGNALS - whitelist
        lifestyle_hits = sum(
            1 for sig in effective_signals
            if re.search(rf"\b{re.escape(sig)}\b", text)
        )
        # For non-medical: only reject if strongly lifestyle-irrelevant
        # i.e. landscape/vacation content on a business video
        return lifestyle_hits <= 2

    def _lifestyle_filter(self, text: str) -> bool:
        """
        Return True (PASS) if the asset is NOT a lifestyle image.
        Reject if lifestyle signals outweigh medical qualifiers.
        """
        lifestyle_hits = sum(
            1 for sig in _LIFESTYLE_SIGNALS
            if re.search(rf"\b{re.escape(sig)}\b", text)
        )
        if lifestyle_hits == 0:
            return True  # definitely not lifestyle

        medical_hits = sum(
            1 for q in _MEDICAL_QUALIFIERS
            if re.search(rf"\b{re.escape(q)}\b", text)
        )

        # Allow if medical qualifiers clearly outweigh lifestyle signals
        # Reject ONLY if strongly lifestyle-dominated
        return not (lifestyle_hits > 2 and medical_hits == 0)