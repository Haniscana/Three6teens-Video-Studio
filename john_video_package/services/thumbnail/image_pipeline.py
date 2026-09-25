import logging
import os
from typing import List as _List, Dict as _Dict2, Optional as _Opt

logger = logging.getLogger(__name__)

try:
    from .ai_thumbnail_generator import AIThumbnailGenerator
    from .thumbnail_caption_generator import generate_thumbnail_text
    from .thumbnail_scorer import ThumbnailScorer as _TS
except ImportError:
    from ai_thumbnail_generator import AIThumbnailGenerator
    from thumbnail_caption_generator import generate_thumbnail_text
    from thumbnail_scorer import ThumbnailScorer as _TS

# ── PATCH: Semantic scorer import ────────────────────────────────────────
# ── PATCH: Semantic scorer import ────────────────────────────────────────
try:
    from .semantic_intelligence_patch import SemanticScorer as _SemScorer
    from .semantic_intelligence_patch import compute_score_semantic as _css
    from .semantic_intelligence_patch import ThumbnailReuseCache as _ReuseCache
    from .semantic_intelligence_patch import classify_visual_archetype as _classify_archetype
except ImportError:
    try:
        from semantic_intelligence_patch import SemanticScorer as _SemScorer
        from semantic_intelligence_patch import compute_score_semantic as _css
        from semantic_intelligence_patch import ThumbnailReuseCache as _ReuseCache
        from semantic_intelligence_patch import classify_visual_archetype as _classify_archetype
    except ImportError:
        _SemScorer        = None
        _css              = None
        _ReuseCache       = None
        _classify_archetype = None
# ── END PATCH ────────────────────────────────────────────────────────────

# Phase 1: model-based scorer (CLIP + face expression + quality + composition).
# Optional: any import/model failure silently keeps the legacy scoring path.
# Set THUMB_SCORER_V2=0 to force legacy.
try:
    from .image_score_v2 import ImageScoreV2 as _ImageScoreV2
except ImportError:
    try:
        from image_score_v2 import ImageScoreV2 as _ImageScoreV2
    except ImportError:
        _ImageScoreV2 = None
# END Phase 1 import

# ── PATCH: Relevance gate thresholds (Issue 2A) ───────────────────────────
# Higher = stricter relevance required before emotional scoring
_RELEVANCE_THRESHOLDS = {
    "health":        0.55,
    "medical":       0.55,
    "finance":       0.45,
    "education":     0.45,
    "theology":      0.40,
    "history":       0.40,
    "documentary":   0.40,
    "crime":         0.40,
    "tech":          0.40,
    "ai":            0.40,
    "motivation":    0.35,
    "entertainment": 0.28,
    "general":       0.32,
}
# Target media balance: soft penalty when images exceed 30 % of selections
_TARGET_MAX_IMAGE_RATIO = 0.30


MIN_ACCEPTABLE_SCORE  = 4.5
# Domain-specific thresholds (set in select() based on builder_result)
HEALTH_MIN_ACCEPTABLE_SCORE = 6.5  # Medical images can be lower; specificity > face
AI_MAX_USAGE_PER_RUN  = 5
_FACE_COMP_WEIGHT     = 1.8


class ImagePipeline:

    def __init__(self):
        self.ai_generator = AIThumbnailGenerator()
        self.scorer = _TS()
        self.ai_used_count = 0
        self.semantic_scorer = _SemScorer() if _SemScorer is not None else None
        self.last_ranked: _List[_Dict2] = []  # Phase 1: filled by select(), see there
        # Phase 1: v2 scorer (None => legacy path)
        self._v2 = None
        if _ImageScoreV2 is not None and os.getenv("THUMB_SCORER_V2", "1") != "0":
            try:
                self._v2 = _ImageScoreV2(scorer=self.scorer)
            except Exception as exc:
                logger.warning("ImageScoreV2 init failed, using legacy scoring: %s", exc)
        # ── PATCH: reuse memory + media balance tracker ───────────────────
        self._reuse_cache = _ReuseCache() if _ReuseCache is not None else None
        self._media_tracker = {"video": 0, "image": 0}  # per-run counts
        # ── END PATCH ────────────────────────────────────────────────────

    def select(
            self,
            images: _List[_Dict2],
            topic: str,
            script: str,
            hooks: _List[str],
            builder_result: _Opt[_Dict2] = None,
            script_thumbnail_candidates: _Opt[_List[str]] = None,
    ) -> _Opt[_Dict2]:
        self.last_ranked = []
        if not images:
            return self._ai_fallback(topic, script, hooks, builder_result,
                                     script_thumbnail_candidates=script_thumbnail_candidates)

        _domain = (builder_result or {}).get("semantic_profile", "general")
        _niche = (builder_result or {}).get("niche", _domain)
        _subdomain = (builder_result or {}).get("subdomain")
        _min_score = HEALTH_MIN_ACCEPTABLE_SCORE if _domain == "health" else MIN_ACCEPTABLE_SCORE

        # Phase 1: annotate candidates (CLIP relevance, quality, composition)
        _v2 = self._v2
        _v2_ctx = None
        if _v2 is not None:
            try:
                _v2_ctx = _v2.prepare(images, topic, builder_result)
                print(f"? Scorer v2 active | domain={_v2_ctx['domain']} "
                      f"clip={_v2_ctx['clip_used']} targets={_v2_ctx['targets']}")
            except Exception as exc:
                logger.warning("Scorer v2 prepare failed, using legacy scoring: %s", exc)
                _v2 = None

        # ── Stage 1 – Relevance Gate ─────────────────────────────────────────
        _rel_threshold = _RELEVANCE_THRESHOLDS.get(_domain, _RELEVANCE_THRESHOLDS["general"])
        if _v2 is not None:
            _relevant = [img for img in images if _v2.passes_gate(img, _domain, _v2_ctx.get("kind", "people"))]
        else:
            _relevant = [img for img in images
                         if self._passes_relevance_gate(img, topic, _rel_threshold)]
        if not _relevant:
            _relevant = images

        # ── Stage 2 – Hard-block images seen in last 20 videos ───────────────
        if self._reuse_cache:
            _before = len(_relevant)
            _relevant = [img for img in _relevant
                         if not self._reuse_cache.is_hard_blocked(img)]
            _blocked = _before - len(_relevant)
            if _blocked:
                print(f"🚫 Hard-blocked {_blocked} image(s) seen in last 20 videos")
            if not _relevant:
                print("⚠️  All candidates recently used — reuse unavoidable")
                _relevant = images

        # ── Stage 3 – Score remaining candidates ─────────────────────────────
        for img in _relevant:
            if _v2 is not None:
                try:
                    base = _v2.score(img, _v2_ctx)
                except Exception as exc:
                    logger.warning("Scorer v2 score failed (%s); legacy for this image", exc)
                    base = (_css(img, topic, domain=_domain, subdomain=_subdomain,
                                 face_scorer=self.scorer)
                            if _css is not None else self._compute_score(img, topic))
            elif _css is not None:
                base = _css(img, topic, domain=_domain,
                            subdomain=_subdomain, face_scorer=self.scorer)
            else:
                base = self._compute_score(img, topic)

            reuse_pen = (self._reuse_cache.compute_reuse_penalty(img, topic, _niche)
                         if self._reuse_cache else 0.0)
            diversity_pen = self._media_diversity_penalty(img)
            img["score"] = round(max(0.0, base - reuse_pen - diversity_pen), 2)
            img["_reuse_penalty"] = reuse_pen
            img["_diversity_penalty"] = diversity_pen

        _relevant.sort(key=lambda x: x["score"], reverse=True)
        best = _relevant[0]

        # Phase 1 fix: expose the fully v2-scored, gate/reuse-filtered, sorted
        # candidate list so a caller can pick a *properly scored* runner-up
        # (e.g. when an external diversity gate hard-blocks `best`) instead of
        # re-sorting the raw, unfiltered `images` list by a stale pre-scoring
        # value. Cleared at the top of each select() call.
        self.last_ranked = list(_relevant)

        print(f"🔍 Best composite score: {best['score']:.2f} "
              f"| face={best.get('face_detected', False)} "
              f"| eye={best.get('eye_visible', False)} "
              f"| reuse_pen={best.get('_reuse_penalty', 0.0):.2f} "
              f"| div_pen={best.get('_diversity_penalty', 0.0):.2f}")
        if _v2 is not None:
            print(f"? v2 components: {_v2.summary(best)}")

        # REPLACE 1/2
        if best["score"] >= _min_score:
            self._finalize_selection(best, topic, _niche)
            return best

        # A genuinely on-topic photo beats a gradient text card: accept a relevance-passing
        # best at 75 % of the bar (health's 6.5 bar otherwise sends most runs to the fallback).
        _best_rel = best.get("semantic_relevance")
        if _v2 is not None:
            _rel_threshold = _v2.threshold_for(best, _domain, _v2_ctx.get("kind", "people"))
        if _best_rel is not None and _best_rel >= _rel_threshold and best["score"] >= _min_score * 0.75:
            print(f"Accepting on-topic image below bar: score={best['score']:.2f} rel={_best_rel:.2f}")
            self._finalize_selection(best, topic, _niche)
            return best

        face_candidates = [
            img for img in _relevant
            if img.get("face_dominant") and img.get("eye_visible")
        ]
        if face_candidates:
            best_face = max(face_candidates, key=lambda x: x["score"])
            _face_weight = (builder_result or {}).get("face_weight", 0.30)
            if best_face["score"] >= _min_score * 0.80:
                # ── PATCH: topic sanity check on face images ──────────────────
                _face_text = " ".join([
                    best_face.get("description", ""),
                    best_face.get("title", ""),
                    " ".join(best_face.get("tags", [])),
                ]).lower()
                _topic_meaningful = [
                    w for w in topic.lower().split()
                    if len(w) > 4 and w not in {
                        "about", "these", "every", "signs", "never",
                        "early", "first", "silent", "their", "which",
                        "should", "ignore", "build", "overcome", "forever",
                    }
                ]
                _face_topic_match = any(w in _face_text for w in _topic_meaningful)
                # Phase 1: a CLIP-verified image counts as on-topic even with sparse tags
                if not _face_topic_match and _v2 is not None:
                    _face_topic_match = (
                        (best_face.get("_v2") or {}).get("rel_source") == "clip"
                        and _v2.passes_gate(best_face, _domain, _v2_ctx.get("kind", "people")))
                # For non-health domains, require at least one topic word match
                if _face_topic_match or _domain == "health":
                    print("🎯 Selecting face-dominant image (eye-visible override)")
                    self._finalize_selection(best_face, topic, _niche)
                    return best_face
                else:
                    print("⚠️  Face image rejected — topic mismatch, falling back to semantic best")
                    # ── PATCH B3-FIX: return semantic best instead of AI fallback ──
                    # best is already the top-scored non-face-filtered candidate
                    if best["score"] >= _min_score * 0.70:
                        self._finalize_selection(best, topic, _niche)
                        return best
                    # ── END PATCH ───────────────────────────────────────────────
                # ── END PATCH ─────────────────────────────────────────────────

        print("⚠️  Weak stock scores -> AI fallback")
        return self._ai_fallback(topic, script, hooks, builder_result,
                                 script_thumbnail_candidates=script_thumbnail_candidates)

    def _compute_score(self, image: _Dict2, topic: str) -> float:
        score = 5.0

        text = (
                image.get("description", "") + " " + image.get("title", "")
        ).lower()
        if topic.lower() in text:
            score += 2.0
        for word in ["medical", "health", "doctor", "patient"]:
            if word in text:
                score += 0.5
                break

        face_data = {
            "face_detected": image.get("face_detected", False),
            "face_count": image.get("face_count", 0),
            "dominant_position": image.get("dominant_position", "center"),
            "eye_visible": image.get("eye_visible", False),
            "face_area_ratio": image.get("face_area_ratio", 0.0),
            "face_dominant": image.get("face_dominant", False),
            "faces": image.get("faces", []),
        }
        fc_score = self.scorer.score_face_composition(face_data)
        score += fc_score * _FACE_COMP_WEIGHT / 10.0

        if face_data["face_detected"]:
            faces = face_data.get("faces", [])
            if faces:
                largest = max(faces, key=lambda f: f.get("area_ratio", 0))
                if largest.get("area_ratio", 0) < 0.02:
                    score -= 2.0
                if largest. get("clipped", False):
                    score -= 1.0
                if not face_data["eye_visible"]:
                    score -= 0.5

        # ── Emotion congruence gate ────────────────────────────────────────
        # Penalise obviously mismatched face expressions.
        # Uses image description/tags only — no CV expression classifier.
        _positive_face_tags = {"smile", "smiling", "happy", "laugh", "cheerful",
                               "joy", "grin", "celebrate", "excited"}
        _fear_captions = {"warning", "danger", "kills", "deadly", "failing",
                          "destroying", "attack", "toxic", "risk", "silent"}
        _img_text = " ".join([
            image.get("description", ""),
            " ".join(image.get("tags", [])),
        ]).lower()
        _topic_lower = topic.lower()
        _has_positive_face = any(t in _img_text for t in _positive_face_tags)
        _is_fear_context = any(t in _topic_lower for t in _fear_captions)
        if _has_positive_face and _is_fear_context and face_data["face_detected"]:
            score -= 1.5  # soft penalty — doesn't disqualify, just de-prioritises
        # ── END emotion congruence gate ───────────────────────────────────

        return round(max(0.0, score), 2)



    def _passes_relevance_gate(self, img: _Dict2, topic: str, threshold: float) -> bool:
        """
        Stage-1 gate: discard candidates below minimum semantic relevance.
        Uses pre-computed 'semantic_relevance' key if present (set by semantic_intelligence_patch),
        otherwise falls back to fast keyword overlap.
        """
        rel = img.get("semantic_relevance")
        if rel is None:
            tags = img.get("tags", [])
            tag_str = " ".join(tags) if isinstance(tags, list) else str(tags)
            text = " ".join([
                img.get("description", ""),
                img.get("title", ""),
                tag_str,
            ]).lower()
            # Only content words (len > 3) to reduce noise
            words = [w for w in topic.lower().split() if len(w) > 3]
            if not words:
                return True
            matched = sum(1 for w in words if w in text)
            rel = matched / len(words)
            img["semantic_relevance"] = round(rel, 3)
        return rel >= threshold

    def _media_diversity_penalty(self, img: _Dict2) -> float:
        """
        Soft penalty to maintain ~70–85 % video / 15–30 % image balance.
        Videos never penalised. Images penalised only once image ratio > 30 %.

        IMPORTANT: Only activates when the tracker contains at least one video.
        In a pure stock-image pipeline (no videos), this penalty must be zero —
        otherwise every image gets penalised relative to an empty video bucket,
        collapsing all scores to ~2.x and forcing unwanted AI fallback.
        """
        # ── PATCH: guard — no penalty without videos in the pool ─────────
        if self._media_tracker["video"] == 0:
            return 0.0
        # ── END PATCH ─────────────────────────────────────────────────────
        total = self._media_tracker["video"] + self._media_tracker["image"]
        if total == 0:
            return 0.0
        media_type = str(img.get("media_type", img.get("type", "image"))).lower()
        if media_type in ("video", "clip", "footage"):
            return 0.0
        img_ratio = self._media_tracker["image"] / total
        if img_ratio > _TARGET_MAX_IMAGE_RATIO:
            # Penalty scales from 0 up to ~2.0 as image ratio exceeds target
            return round((img_ratio - _TARGET_MAX_IMAGE_RATIO) * 8.0, 2)
        return 0.0

    def _finalize_selection(self, img: _Dict2, topic: str, niche: str):
        """Record selection in reuse cache and update media type tracker."""
        if self._reuse_cache:
            self._reuse_cache.record(img, topic, niche)
        media_type = str(img.get("media_type", img.get("type", "image"))).lower()
        if media_type in ("video", "clip", "footage"):
            self._media_tracker["video"] += 1
        else:
            self._media_tracker["image"] += 1

    def _ai_fallback(
            self, topic: str, script: str, hooks: _List[str],
            builder_result: _Opt[_Dict2] = None,
            external_captions: _Opt[_List[str]] = None,
            script_thumbnail_candidates: _Opt[_List[str]] = None,
    ) -> _Opt[_Dict2]:
        if self.ai_used_count >= AI_MAX_USAGE_PER_RUN:
            print("⚠️  AI limit reached -> returning None")
            return None

        domain = (builder_result or {}).get("semantic_profile",
                                            (builder_result or {}).get("domain", "general"))
        subdomain = (builder_result or {}).get("subdomain")

        # ── Build llm_candidates: external lines first, then script extraction ──
        try:
            from thumbnail_caption_generator import extract_caption_lines_from_script
            _script_lines = extract_caption_lines_from_script(script)
        except ImportError:
            _script_lines = []

        _llm_candidates = list(external_captions or []) + _script_lines

        caption = generate_thumbnail_text(
            topic, script, hooks,
            llm_candidates=_llm_candidates or None,
            script_thumbnail_candidates=script_thumbnail_candidates or None,
        )
        # ── END PATCH ────────────────────────────────────────────────────────────

        path = self.ai_generator.generate(topic, caption, domain=domain, draw_text=False)

        if not path:
            return None

        self.ai_used_count += 1
        return {
            "url": path, "local_path": path, "provider": "ai_generator",
            "score": 8.5, "type": "thumbnail", "caption": caption,
            "domain": domain, "subdomain": subdomain,
            "face_detected": False, "face_count": 0,
            "dominant_position": "center", "eye_visible": False,
            "face_area_ratio": 0.0, "face_dominant": False, "faces": [],
        }