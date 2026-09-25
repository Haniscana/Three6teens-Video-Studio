from typing import Dict as _Dict


class ThumbnailScorer:
    """
    CTR-driven thumbnail scorer with face-composition analysis.
    """

    def __init__(self):
        self.weights = {
            "image":       0.35,
            "hook":        0.25,
            "emotion":     0.15,
            "face_comp":   0.25,
        }

    def score_thumbnail(
        self,
        image_score:      float,
        hook_score:       float,
        emotion_weights:  _Dict[str, float],
        face_data:        _Dict,
        emotion_keywords: list = None,
    ) -> float:
        if emotion_weights:
            em = sum(emotion_weights.values()) / len(emotion_weights)
        else:
            em = 0.3

        fc = self.score_face_composition(face_data)

        total = (
            image_score * self.weights["image"]
            + hook_score  * self.weights["hook"]
            + em          * self.weights["emotion"] * 10.0
            + fc          * self.weights["face_comp"]
        )
        return round(total, 2)

    def score_face_composition(self, face_data: _Dict) -> float:
        if not face_data or not face_data.get("face_detected"):
            return 2.0

        score      = 5.0
        faces      = face_data.get("faces", [])
        n          = len(faces)
        largest    = max(faces, key=lambda f: f.get("area_ratio", 0)) if faces else {}
        ar         = largest.get("area_ratio", 0.0)
        eye_vis    = face_data.get("eye_visible", False)
        dominant   = face_data.get("face_dominant", False)
        clipped    = largest.get("clipped", False)
        aspect_ok  = largest.get("aspect_ok", True)
        pos        = largest.get("position", "center")

        if dominant and n == 1:
            score += 3.0
        elif n == 1:
            score += 1.5

        if eye_vis:
            score += 2.0

        if clipped:
            score -= 1.0
        else:
            score += 1.5

        if aspect_ok:
            score += 1.0
        else:
            score -= 0.5

        if pos in ("left", "right"):
            score += 1.0

        if 0.12 <= ar <= 0.40:
            score += 0.5
        elif ar < 0.03:
            score -= 1.5
        elif ar > 0.55:
            score -= 1.0

        extra = max(n - 1, 0)
        score -= extra * 0.5

        return round(max(0.0, min(score, 10.0)), 2)

    def is_composition_acceptable(self, face_data: _Dict, min_score: float = 4.0) -> bool:
        return self.score_face_composition(face_data) >= min_score

    def get_domain_face_weight(self, domain: str) -> float:
        """
        Return domain-adaptive face composition weight.
        Replaces the hardcoded _FACE_COMP_WEIGHT = 1.8 in image_pipeline.py.
        """
        # ── PATCH: domain-aware face weight ──────────────────────────────
        try:
            from .semantic_intelligence_patch import SemanticScorer as _SS
        except ImportError:
            try:
                from semantic_intelligence_patch import SemanticScorer as _SS
            except ImportError:
                return 0.30
        return _SS().get_face_weight(domain)
        # ── END PATCH ────────────────────────────────────────────────────

    # ── Phase 1: normalised face scoring (v2) ────────────────────────────────
    # The legacy score_face_composition() above is untouched. It can sum to 14
    # and is clipped at 10, so many good faces tie at the maximum. v2 uses six
    # bounded 0..1 components with explicit weights (starting values — tune
    # with verify_phase1.py):
    _V2_WEIGHTS = {
        "size": 0.20, "expression": 0.25, "eyes_gaze": 0.15,
        "sharp_light": 0.15, "placement": 0.10, "clean": 0.15,
    }
    _SIZE_CURVE = [(0.03, 0.0), (0.12, 0.6), (0.20, 1.0), (0.45, 1.0), (0.60, 0.6), (0.80, 0.2)]

    @staticmethod
    def _interp(x: float, pts) -> float:
        if x <= pts[0][0]:
            return pts[0][1]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if x <= x1:
                return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        return pts[-1][1]

    def score_face_v2(self, face_data: _Dict, target_expressions: list = None) -> _Dict:
        """
        Returns {"score01": 0..1, "has_face": bool, "components": {...},
                 "expression_known": bool, "expression_match": 0..1}.
        `target_expressions`: labels (surprise/fear/concern/joy/serious/intrigue)
        that would suit the video's hook emotion.
        """
        if not face_data or not face_data.get("face_detected"):
            return {"score01": 0.0, "has_face": False, "components": {},
                    "expression_known": False, "expression_match": 0.0}

        faces = face_data.get("faces", []) or []
        n = max(len(faces), int(face_data.get("face_count", 1) or 1))
        largest = max(faces, key=lambda f: f.get("area_ratio", 0)) if faces else {}
        ar = float(face_data.get("face_area_ratio", largest.get("area_ratio", 0.0)) or 0.0)

        # 1 size
        size = self._interp(ar, self._SIZE_CURVE)

        # 2 expression (intensity + match to the hook emotion)
        known = bool(face_data.get("expression_available"))
        match = 0.0
        if known:
            scores = face_data.get("expression_scores", {}) or {}
            inten = float(face_data.get("expression_intensity", 0.0) or 0.0)
            if target_expressions:
                match = max((float(scores.get(e, 0.0)) for e in target_expressions), default=0.0)
                expr = 0.6 * match + 0.4 * inten
            else:
                match = inten
                expr = inten
        else:
            expr = 0.4  # unknown: neither reward nor punish

        # 3 eyes open / gaze / frontal
        eyes = 1.0 if face_data.get("eye_visible") else 0.2
        if face_data.get("gaze_ok") is False:
            eyes *= 0.6
        if face_data.get("frontal") is False:
            eyes *= 0.75

        # 4 sharpness + exposure of the face itself
        fs = float(face_data.get("face_sharpness", 0.0) or 0.0)
        fb = float(face_data.get("face_brightness", 0.0) or 0.0)
        if fs > 0 and fb > 0:
            sharp = max(0.0, min(1.0, (fs - 20.0) / 180.0))
            if 85.0 <= fb <= 190.0:
                expo = 1.0
            elif fb < 85.0:
                expo = max(0.0, (fb - 30.0) / 55.0)
            else:
                expo = max(0.0, (245.0 - fb) / 55.0)
            sharp_light = 0.6 * sharp + 0.4 * expo
        else:
            sharp_light = 0.5

        # 5 placement: a side face leaves room for the headline
        pos = face_data.get("dominant_position", largest.get("position", "center"))
        placement = 1.0 if pos in ("left", "right") else 0.55

        # 6 cleanliness
        clean = 1.0
        if largest.get("clipped"):
            clean -= 0.5
        if largest.get("aspect_ok") is False:
            clean -= 0.2
        if n > 1:
            clean -= min(0.45, 0.15 * (n - 1))
        if face_data.get("detector") == "yunet" and float(largest.get("score", 1.0)) < 0.7:
            clean *= 0.85
        clean = max(0.0, clean)

        comps = {"size": size, "expression": expr, "eyes_gaze": eyes,
                 "sharp_light": sharp_light, "placement": placement, "clean": clean}
        total = sum(self._V2_WEIGHTS[k] * comps[k] for k in comps)
        return {
            "score01": round(max(0.0, min(1.0, total)), 3),
            "has_face": True,
            "components": {k: round(v, 3) for k, v in comps.items()},
            "expression_known": known,
            "expression_match": round(match, 3),
        }
