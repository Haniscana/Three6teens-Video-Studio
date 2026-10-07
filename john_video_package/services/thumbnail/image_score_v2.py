"""
Phase-1 composite image scorer for thumbnail selection.

    score(0..10) = 10 * ( w_rel * relevance   + w_face * face
                        + w_qual * quality    + w_comp * composition )
                   - subdomain-mismatch penalty (health only, unchanged rule)

relevance    CLIP image/text similarity (0.7) blended with the existing keyword
             SemanticScorer (0.3); keyword-only when CLIP is unavailable
face         ThumbnailScorer.score_face_v2 (size, expression match to the hook
             emotion, eyes/gaze, face sharpness/light, placement, cleanliness);
             a per-domain neutral value when the image has no face
quality      OpenCV sharpness / resolution / exposure / contrast / colour
composition  clean space for headline text away from the face

Every component is optional: if a model is missing its slot falls back to a
neutral value and the rest still work. Weights are starting values — calibrate
with verify_phase1.py. ThumbnailReuseCache / diversity penalties are NOT part
of this class; ImagePipeline still applies them exactly as before.
"""
from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional, Tuple

try:
    from .clip_relevance import ClipRelevance
    from .image_quality import measure
    from .thumbnail_domain import canonical_domain, target_expressions
    from .thumbnail_scorer import ThumbnailScorer
except ImportError:  # flat layout
    from clip_relevance import ClipRelevance  # type: ignore
    from image_quality import measure  # type: ignore
    from thumbnail_domain import canonical_domain, target_expressions  # type: ignore
    from thumbnail_scorer import ThumbnailScorer  # type: ignore

try:
    from .semantic_intelligence_patch import SemanticScorer
except ImportError:
    try:
        from semantic_intelligence_patch import SemanticScorer  # type: ignore
    except ImportError:
        SemanticScorer = None  # type: ignore

logger = logging.getLogger(__name__)

# domain -> (w_rel, w_face, w_qual, w_comp, no_face_value)
DOMAIN_WEIGHTS: Dict[str, Tuple[float, float, float, float, float]] = {
    "health":        (0.50, 0.20, 0.18, 0.12, 0.40),   # specificity > face (as before)
    "finance":       (0.40, 0.25, 0.20, 0.15, 0.35),
    "tech":          (0.45, 0.15, 0.22, 0.18, 0.50),
    "history":       (0.48, 0.12, 0.22, 0.18, 0.55),
    "spirituality":  (0.50, 0.10, 0.22, 0.18, 0.55),
    "psychology":    (0.32, 0.33, 0.20, 0.15, 0.30),
    "motivation":    (0.32, 0.33, 0.20, 0.15, 0.30),
    "education":     (0.45, 0.15, 0.22, 0.18, 0.50),
    "crime":         (0.38, 0.28, 0.20, 0.14, 0.35),
    "conspiracy":    (0.38, 0.28, 0.20, 0.14, 0.35),
    "documentary":   (0.45, 0.15, 0.22, 0.18, 0.50),
    "entertainment": (0.30, 0.35, 0.20, 0.15, 0.30),
    "politics":      (0.42, 0.20, 0.22, 0.16, 0.45),
    "general":       (0.40, 0.25, 0.20, 0.15, 0.40),
}

# Object / mechanism explainers ("How does a washing machine work?"): the picture of the
# subject matters, a face does not. (w_rel, w_face, w_qual, w_comp, no_face_value)
OBJECT_WEIGHTS = (0.55, 0.05, 0.22, 0.18, 0.55)

# Object/mechanism topics ("how does X work") rely on CLIP relevance ALONE -- no
# keyword fallback, no face signal to compensate for a weak match. The general-domain
# gate below (0.35) is tuned for topics that still have other signal; it was too
# permissive for object topics and let an off-topic image (a Stonehenge photo for
# "automatic gun") through with a middling CLIP score. This applies only when
# ctx["kind"] == "object".
OBJECT_MIN_RELEVANCE = 0.50

# Relevance gate thresholds. CLIP scale (0..1 after sigmoid) vs keyword-overlap scale.
CLIP_THRESHOLDS = {
    "health": 0.55, "finance": 0.45, "education": 0.45, "spirituality": 0.40,
    "history": 0.40, "documentary": 0.40, "crime": 0.40, "tech": 0.40,
    "psychology": 0.40, "conspiracy": 0.40, "politics": 0.40,
    "motivation": 0.35, "entertainment": 0.30, "general": 0.35,
}
KEYWORD_THRESHOLDS = {
    "health": 0.55, "finance": 0.45, "education": 0.45, "spirituality": 0.40,
    "history": 0.40, "documentary": 0.40, "crime": 0.40, "tech": 0.40,
    "motivation": 0.35, "entertainment": 0.28, "psychology": 0.35,
    "conspiracy": 0.35, "politics": 0.35, "general": 0.32,
}

# Same rule the legacy scorer applies (semantic_intelligence_patch.compute_score_semantic).
# TODO(Phase 0): consolidate with that copy.
_SUBDOMAIN_EXCLUSIVE = {
    "diabetes": ["glucose", "insulin", "diabetic", "blood sugar"],
    "stroke": ["paralyzed", "drooping", "clot", "brain scan"],
    "hypertension": ["sphygmomanometer", "blood pressure cuff", "tensoval"],
    "heart": ["ecg", "cardiac", "chest pain", "artery"],
    "cancer": ["biopsy", "chemotherapy", "tumor", "oncology"],
    "kidney": ["kidney", "renal", "dialysis", "urine"],
}
_DIABETES_WORDS = ("diabetes", "diabetic", "blood sugar", "glucose", "insulin")


def _to_str(val: Any) -> str:
    if isinstance(val, str):
        return val
    if isinstance(val, (list, tuple)):
        return " ".join(str(v) for v in val)
    return "" if val is None else str(val)


def _path_of(img: Dict[str, Any]) -> str:
    for k in ("local_path", "url"):
        p = img.get(k)
        if p and isinstance(p, str) and os.path.exists(p):
            return p
    return ""


def _keyword_overlap(img: Dict[str, Any], topic: str) -> float:
    text = " ".join([_to_str(img.get("description")), _to_str(img.get("title")),
                     _to_str(img.get("tags"))]).lower()
    words = [w for w in topic.lower().split() if len(w) > 3]
    if not words:
        return 1.0
    return sum(1 for w in words if w in text) / len(words)

# Confusable subjects for anatomy topics: an image must match the topic's body part better than these.
_ANATOMY_CONFUSABLES = ("a brain", "a heart", "lungs", "a kidney", "a liver", "a stomach",
                        "the spine", "a skull", "a human eye", "an ear", "a hand", "a foot", "a knee")


def _contrast_for(core: str) -> List[str]:
    part = core.split()[0].lower() if core else ""
    return [f"a photo of {c}" for c in _ANATOMY_CONFUSABLES if part not in c.split()]

class ImageScoreV2:
    def __init__(self, clip: Optional[ClipRelevance] = None,
                 scorer: Optional[ThumbnailScorer] = None) -> None:
        self.clip = clip or ClipRelevance()
        self.scorer = scorer or ThumbnailScorer()
        self._sem = SemanticScorer() if SemanticScorer is not None else None
        self.clip_max = int(os.getenv("THUMB_CLIP_MAX", "24"))

    # ── context + per-candidate annotation ────────────────────────────────────
    def prepare(self, images: List[Dict[str, Any]], topic: str,
                builder_result: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        br = builder_result or {}
        raw_domain = br.get("semantic_profile", br.get("domain", "general"))
        ctx = {
            "topic": topic,
            "raw_domain": raw_domain,
            "domain": canonical_domain(raw_domain),
            "subdomain": br.get("subdomain"),
            "targets": target_expressions(br),
            "kind": br.get("subject_kind", "people"),
            "core": br.get("subject_core") or "",
            "clip_used": False,
        }

        # 1) CLIP relevance for the strongest candidates (by the fetcher's own score)
        clip_scores: Dict[int, Dict[str, float]] = {}
        if self.clip.available:
            ranked = sorted((im for im in images if _path_of(im)),
                            key=lambda im: im.get("score", 0), reverse=True)[: self.clip_max]
            groups: Dict[str, List[Dict[str, Any]]] = {}
            for im in ranked:
                groups.setdefault(str(im.get("query_used") or "").strip(), []).append(im)
            for query, members in groups.items():
                positives = [(topic, 1.0)]
                contrast = None
                if ctx["kind"] == "object" and ctx["core"].endswith(" anatomy"):
                    positives = [(ctx["core"], 1.0)]
                    contrast = _contrast_for(ctx["core"])
                res = self.clip.score([_path_of(m) for m in members], positives, contrast=contrast)
                for m in members:
                    r = res.get(_path_of(m))
                    if r:
                        clip_scores[id(m)] = r
            ctx["clip_used"] = bool(clip_scores)

        # 2) annotate every candidate
        for im in images:
            v2: Dict[str, Any] = {"rel_source": "keyword"}
            r = clip_scores.get(id(im))
            if r is not None:
                v2.update({"rel_source": "clip", "clip": r})
                im["semantic_relevance"] = r["relevance"]
            elif im.get("semantic_relevance") is None:
                im["semantic_relevance"] = round(_keyword_overlap(im, topic), 3)
            p = _path_of(im)
            m = measure(p, im.get("faces")) if p else None
            if m:
                v2["measure"] = {k: m[k] for k in ("quality", "composition", "text_zone", "sharpness")}
            im["_v2"] = v2
        return ctx

    # ── gate ──────────────────────────────────────────────────────────────────
    def threshold_for(self, img: Dict[str, Any], domain: str, kind: str = "people") -> float:
        if kind == "object":
            return OBJECT_MIN_RELEVANCE
        d = canonical_domain(domain)
        source = (img.get("_v2") or {}).get("rel_source", "keyword")
        table = CLIP_THRESHOLDS if source == "clip" else KEYWORD_THRESHOLDS
        return table.get(d, table["general"])

    def passes_gate(self, img: Dict[str, Any], domain: str, kind: str = "people") -> bool:
        rel = img.get("semantic_relevance")
        if rel is None:
            return True
        return rel >= self.threshold_for(img, domain, kind)

    # ── score ─────────────────────────────────────────────────────────────────
    def score(self, img: Dict[str, Any], ctx: Dict[str, Any]) -> float:
        domain = ctx["domain"]
        if ctx.get("kind") == "object":
            w_rel, w_face, w_qual, w_comp, no_face = OBJECT_WEIGHTS
        else:
            w_rel, w_face, w_qual, w_comp, no_face = DOMAIN_WEIGHTS.get(domain, DOMAIN_WEIGHTS["general"])
        v2 = img.setdefault("_v2", {})

        # relevance
        sem_kw = 0.5
        if self._sem is not None:
            try:
                sem_kw = self._sem.score(img, ctx["topic"], ctx["raw_domain"], ctx["subdomain"]) / 10.0
            except Exception:
                sem_kw = 0.5
        clip_rel = (v2.get("clip") or {}).get("relevance")
        rel = 0.7 * clip_rel + 0.3 * sem_kw if clip_rel is not None else sem_kw

        # face
        face_data = {k: img.get(k) for k in (
            "face_detected", "face_count", "dominant_position", "eye_visible",
            "face_area_ratio", "face_dominant", "faces", "detector", "expression",
            "expression_scores", "expression_intensity", "expression_available",
            "gaze_ok", "frontal", "face_sharpness", "face_brightness")}
        fr = self.scorer.score_face_v2(face_data, ctx["targets"])
        face_c = fr["score01"] if fr["has_face"] else no_face

        # quality / composition
        meas = v2.get("measure") or {}
        qual = meas.get("quality", 0.5)
        comp = meas.get("composition", 0.5)

        total = w_rel * rel + w_face * face_c + w_qual * qual + w_comp * comp
        score10 = 10.0 * total - self._subdomain_penalty(img, ctx)

        v2["components"] = {
            "relevance": round(rel, 3), "clip": clip_rel, "keyword": round(sem_kw, 3),
            "face": round(face_c, 3), "face_parts": fr.get("components", {}),
            "expression": img.get("expression"), "expression_match": fr.get("expression_match"),
            "quality": qual, "composition": comp, "text_zone": meas.get("text_zone"),
        }
        return round(max(0.0, score10), 2)

    @staticmethod
    def _subdomain_penalty(img: Dict[str, Any], ctx: Dict[str, Any]) -> float:
        if ctx["domain"] != "health":
            return 0.0
        topic = ctx["topic"].lower()
        if any(w in topic for w in _DIABETES_WORDS):
            return 0.0
        text = " ".join([_to_str(img.get("description")), _to_str(img.get("title")),
                         _to_str(img.get("tags"))]).lower()
        for other, kws in _SUBDOMAIN_EXCLUSIVE.items():
            if other == ctx.get("subdomain"):
                continue
            if any(kw in text for kw in kws):
                return 2.5
        return 0.0

    def summary(self, img: Dict[str, Any]) -> str:
        c = (img.get("_v2") or {}).get("components") or {}
        if not c:
            return ""
        return (f"rel={c.get('relevance')} (clip={c.get('clip')}) face={c.get('face')} "
                f"expr={c.get('expression')} qual={c.get('quality')} comp={c.get('composition')}")