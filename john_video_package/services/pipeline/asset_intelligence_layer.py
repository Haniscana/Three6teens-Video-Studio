"""
Asset Intelligence Layer.

Single responsibility: hard eligibility gating over an already-scored,
already-ordered list of candidate assets. This module performs no scoring,
no ranking, and no media-type policy. It reads a read-only snapshot of
tracking state and returns the eligible subset in its original order.
"""

import logging
import re
from typing import Any, Callable, Dict, List, Tuple

from .medical_ontology import MEDICAL_ONTOLOGY

logger = logging.getLogger(__name__)

class AssetIntelligenceLayer:
    """Stateless eligibility filter for scored asset candidates."""

    _AUTHORITATIVE_SOURCES = frozenset({"wikimedia", "nih", "openi"})
    _AUTHORITY_TERMS = frozenset({
        "anatomy", "anatomical", "physiology", "physiological",
        "medical illustration", "diagram", "illustration", "atlas",
        "plate", "histology", "pathology", "scientific", "educational",
        "textbook", "cross section", "cross-section", "schematic",
    })

    @classmethod
    def medical_authority_score(cls, asset: Dict[str, Any]) -> int:
        """Score candidate-side evidence of authoritative medical imagery.

        This is deliberately provider-assisted, not provider-defined: a trusted
        source is only one point and cannot qualify an asset by itself. The
        candidate must also contain both educational/anatomical evidence and a
        term from the existing medical ontology.
        """
        if not isinstance(asset, dict) or asset.get("type") == "video":
            return 0

        text = " ".join(
            str(asset.get(field, ""))
            for field in ("title", "tags", "description", "source_url")
        ).lower()
        source = str(asset.get("source", "")).strip().lower()

        authority_hits = sum(
            1 for term in cls._AUTHORITY_TERMS
            if re.search(rf"\b{re.escape(term)}\b", text)
        )
        ontology_terms = [
            term.replace("_", " ")
            for data in MEDICAL_ONTOLOGY.values()
            for field in ("organs", "conditions")
            for term in data.get(field, [])
        ]
        ontology_hits = sum(
            1 for term in ontology_terms
            if re.search(rf"\b{re.escape(term)}\b", text)
        )

        score = min(authority_hits, 2) + min(ontology_hits, 2)
        if source in cls._AUTHORITATIVE_SOURCES:
            score += 1
        return score if authority_hits >= 2 and ontology_hits >= 2 and source in cls._AUTHORITATIVE_SOURCES else 0

    @classmethod
    def _preserve_authoritative_medical(cls, asset: Dict[str, Any], tracker_snapshot: Dict[str, Any]) -> bool:
        """Preserve a valid, relevant authority candidate from reuse filters.

        Validation has already run before this layer. This predicate does not
        exempt candidates from URL deduplication, media checks, validation, or
        the strict used-fingerprint guard.
        """
        if tracker_snapshot.get("topic_category") != "medical":
            return False
        if asset.get("media_type") not in ("IMAGE", "SVG"):
            return False
        if cls.medical_authority_score(asset) < 3:
            return False

        required_terms = tracker_snapshot.get("required_terms") or []
        intent_system = str(tracker_snapshot.get("intent_system") or "").lower()
        text = " ".join(
            str(asset.get(field, ""))
            for field in ("title", "tags", "description", "source_url")
        ).lower()
        relevant_terms = [str(term).replace("_", " ").lower() for term in required_terms if term]
        if not relevant_terms and intent_system and intent_system != "unknown":
            # Only fall back to the whole-system organ/condition vocabulary when this
            # scene gave no specific required_terms at all. Previously this fallback
            # was appended unconditionally, so a generic-but-authoritative image (e.g.
            # a generic virus-structure picture) could satisfy relevance for ANY scene
            # in that system - not just the one actually discussing that structure -
            # simply because SOME term from the whole system's vocabulary matched.
            relevant_terms.extend(
                str(term).replace("_", " ").lower()
                for field in ("organs", "conditions")
                for term in MEDICAL_ONTOLOGY.get(intent_system, {}).get(field, [])
            )
        return any(re.search(rf"\b{re.escape(term)}\b", text) for term in relevant_terms if term)

    @staticmethod
    def _relevance_terms(tracker_snapshot: Dict[str, Any]) -> List[str]:
        """Terms an on-topic medical asset must mention (any one of them).

        Built from the video topic's own anchors plus the scene's planner terms.
        System names and short tokens are excluded: "ophthalmic" or "of" in a
        file title says nothing about the scene.
        """
        generic = {"anatomy", "anatomical", "human", "body", "diagram", "medical"}
        terms: List[str] = []
        for key in ("topic_anchor_terms", "scene_plan_terms"):
            for t in tracker_snapshot.get(key) or []:
                t = str(t).replace("_", " ").strip().lower()
                if len(t) >= 4 and t not in generic and t not in terms:
                    terms.append(t)
        system = str(tracker_snapshot.get("intent_system") or "").lower()
        return [t for t in terms if t != system]

    _ANATOMY_EVIDENCE = re.compile(
        r"\b(?:anatom\w*|histolog\w*|histopatholog\w*|physiolog\w*|diagram|illustration|"
        r"atlas|plate|schematic|cross[- ]section\w*|cavity|cavities|mucos\w*|epitheli\w*|"
        r"cartilage|nerve|tissue|organ|medical|mri|ct scan)\b"
    )

    @classmethod
    def _matches_relevance(cls, asset: Dict[str, Any], terms: List[str]) -> bool:
        """On-topic = two distinct topic/scene terms, or one term plus anatomical evidence.

        One bare word is not enough: "nasal" alone also matches typefaces, helmets
        and oxygen cannulas.
        """
        text = " ".join(
            str(asset.get(f, "")) for f in ("title", "tags", "description", "source_url")
        ).lower()
        # word-start match so "nasal" does not need an exact "nasal cavity" phrase
        hits = sum(1 for t in terms if re.search(rf"\b{re.escape(t)}", text))
        if hits >= 2:
            return True
        return hits == 1 and bool(cls._ANATOMY_EVIDENCE.search(text))

    def filter(
            self,
            scored_assets: List[Dict[str, Any]],
            tracker_snapshot: Dict[str, Any],
    ) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
        """
        Return the subset of `scored_assets` eligible for selection, in their
        original (incoming) order, along with rejection-reason counts.

        `tracker_snapshot` keys:
            asset_use_counts:  Dict[str, int]   per-asset use counters
            used_fingerprints: Iterable[str]    canonical fingerprints already used
            recent_asset_ids:  List[str]        recency ring buffer
            recent_window:     int              size of the recency window to check
            hard_max_reuse:    int              max reuse allowed for videos
            strict_dedup:      bool             whether strict fingerprint dedup applies
            video_usage_count: Dict[str, int]   used only for the exhaustion fallback sort
            canonicalize:      Callable[[str], str]  URL canonicalization function

        Returns:
            (eligible_assets, rejection_counts) where rejection_counts has
            keys "diversity_limit" and "recent_window".
        """
        asset_use_counts: Dict[str, int] = tracker_snapshot.get("asset_use_counts") or {}
        used_fingerprints: set = set(tracker_snapshot.get("used_fingerprints") or [])
        recent_asset_ids: List[str] = list(tracker_snapshot.get("recent_asset_ids") or [])
        recent_window: int = tracker_snapshot.get("recent_window") or 0
        hard_max_reuse: int = tracker_snapshot.get("hard_max_reuse") or 2
        strict_dedup: bool = bool(tracker_snapshot.get("strict_dedup"))
        video_usage_count: Dict[str, int] = tracker_snapshot.get("video_usage_count") or {}
        canonicalize: Callable[[str], str] = tracker_snapshot.get("canonicalize") or (lambda u: u or "")
        eligibility_predicate = tracker_snapshot.get("eligibility_predicate")

        rejection_counts: Dict[str, int] = {
            "diversity_limit": 0, "recent_window": 0, "provider_policy": 0, "off_topic": 0,
        }
        relevance_terms = self._relevance_terms(tracker_snapshot)
        eligible: List[Dict[str, Any]] = []
        strict_dedup_rejected = False
        rejected_assets: set = set()

        recent_window_slice = recent_asset_ids[-recent_window:] if recent_window > 0 else []
        video_pool_depleted = not any(a.get("type") == "video" for a in scored_assets)

        for asset in scored_assets:
            raw_url = asset.get("url") or ""
            canon_aid = raw_url.split("?")[0] if raw_url else ""
            asset_id = asset.get("asset_id") or canon_aid or raw_url
            asset_type = asset.get("type") or "image"
            preserve_authority = self._preserve_authoritative_medical(asset, tracker_snapshot)

            if eligibility_predicate is not None and not eligibility_predicate(asset):
                rejection_counts["diversity_limit"] += 1
                rejected_assets.add(id(asset))
                continue

            if (
                    tracker_snapshot.get("topic_category") == "medical"
                    and str(asset.get("source", "")).strip().lower() not in self._AUTHORITATIVE_SOURCES
            ):
                rejection_counts["provider_policy"] += 1
                rejected_assets.add(id(asset))
                continue

            if (
                    tracker_snapshot.get("topic_category") == "medical"
                    and relevance_terms
                    and not self._matches_relevance(asset, relevance_terms)
            ):
                rejection_counts["off_topic"] += 1
                rejected_assets.add(id(asset))
                continue

            fingerprint = canonicalize(raw_url)
            if strict_dedup and fingerprint in used_fingerprints:
                rejection_counts["diversity_limit"] += 1
                strict_dedup_rejected = True
                rejected_assets.add(id(asset))
                continue

            usage = max(
                asset_use_counts.get(asset_id, 0),
                asset_use_counts.get(raw_url, 0),
                asset_use_counts.get(canon_aid, 0),
            )
            max_allowed = hard_max_reuse
            if usage >= max_allowed:
                rejection_counts["diversity_limit"] += 1
                rejected_assets.add(id(asset))
                continue

            if asset_id and asset_id in recent_window_slice:
                rejection_counts["recent_window"] += 1
                if preserve_authority:
                    pass
                elif len(eligible) >= 6:
                    rejected_assets.add(id(asset))
                    continue
                else:
                    if asset_type != "video" and video_pool_depleted:
                        pass  # override: keep asset, video pool is depleted
                    elif len(eligible) < 2:
                        pass  # override: keep asset, pool critically small
                    else:
                        rejected_assets.add(id(asset))
                        continue

            eligible.append(asset)
            if strict_dedup:
                used_fingerprints.add(fingerprint)

        if not eligible and scored_assets and not strict_dedup_rejected:
            fallback_candidates = [
                asset for asset in scored_assets
                if id(asset) not in rejected_assets
                and (eligibility_predicate is None or eligibility_predicate(asset))
            ]
            eligible = sorted(
                fallback_candidates,
                key=lambda a: video_usage_count.get(a.get("url") or "", 0),
            )[:5]

        return eligible, rejection_counts

    def filter_session_duplicates(
            self,
            ranked: List[Dict[str, Any]],
            session_used_assets: set,
            tracker_snapshot: Dict[str, Any] = None,
    ) -> List[Dict[str, Any]]:
        """
        Post-ranking session-dedup pass. Strips assets already used in this
        render session from an already-ranked list, in order. Called after
        StochasticRanker — same timing as the orchestrator's former inline
        implementation.

        Falls back to a single-element list containing the pre-filter
        top-ranked asset if every candidate is session-used (prevents a
        black/empty scene). Returns [] unchanged if `ranked` was empty.
        """
        if not ranked:
            return ranked

        best_asset = ranked[0]
        before = len(ranked)
        tracker_snapshot = tracker_snapshot or {}
        canonicalize = tracker_snapshot.get("canonicalize") or (lambda value: value or "")
        _session_fingerprints = set()
        for _used in session_used_assets:
            _session_fingerprints.add(_used)
            try:
                _session_fingerprints.add(canonicalize(_used))
            except Exception:
                pass
        filtered = [
            a for a in ranked
            if (a.get("url") or "") not in _session_fingerprints
            and canonicalize(a.get("url") or "") not in _session_fingerprints
        ]

        if len(filtered) < before:
            logger.info(
                " SESSION DEDUP: removed %d already-used assets (kept %d)",
                before - len(filtered), len(filtered)
            )

        if not filtered:
            logger.warning(" SESSION DEDUP: all candidates session-used — releasing pool for this scene")
            eligibility_predicate = tracker_snapshot.get("eligibility_predicate")
            if eligibility_predicate is None or eligibility_predicate(best_asset):
                return [best_asset]
            logger.warning(" SESSION DEDUP: best candidate is hard usage-blocked")
            return []

        return filtered
