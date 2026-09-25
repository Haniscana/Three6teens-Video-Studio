"""Phase-1 tests. No real model files or network required: models are stubbed
or replaced with tiny synthetic ONNX graphs that exercise the same I/O wiring.
Run:  python test_phase1.py
"""
import os
import sys
import tempfile
import types

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["THUMB_AUTO_DOWNLOAD"] = "0"          # tests must never hit the network
os.environ["THUMB_MODELS_DIR"] = tempfile.mkdtemp()

import expression_analyzer as EA
import image_quality as IQ
import clip_relevance as CR
from thumbnail_scorer import ThumbnailScorer
from thumbnail_domain import canonical_domain, target_expressions
from face_detector import FaceDetector
import image_score_v2 as V2

TMP = tempfile.mkdtemp()
PASSED = []


def test(fn):
    fn()
    PASSED.append(fn.__name__)
    print("PASS", fn.__name__)


def _textured(path, w=1280, h=720, blur=0, seed=0, bright=1.0):
    rng = np.random.default_rng(seed)
    img = (rng.random((h // 8, w // 8, 3)) * 255).astype(np.uint8)
    img = cv2.resize(img, (w, h), interpolation=cv2.INTER_CUBIC)
    for _ in range(40):  # edges
        cv2.circle(img, (int(rng.integers(0, w)), int(rng.integers(0, h))),
                   int(rng.integers(10, 80)), tuple(int(x) for x in rng.integers(0, 255, 3)), 3)
    if blur:
        img = cv2.GaussianBlur(img, (0, 0), blur)
    img = np.clip(img.astype(np.float32) * bright, 0, 255).astype(np.uint8)
    cv2.imwrite(path, img)
    return path


# ── domain ────────────────────────────────────────────────────────────────────
def test_domain_canonical():
    for raw, want in [("technology", "tech"), ("spirituality", "spirituality"), ("religion", "spirituality"),
                      ("medical", "health"), ("psychology", "psychology"), ("nonsense", "general"), (None, "general")]:
        assert canonical_domain(raw) == want, (raw, canonical_domain(raw))


def test_target_expressions():
    assert target_expressions({"search_intent": "warning_threat"})[:2] == ["fear", "surprise"]
    assert "intrigue" in target_expressions({"emotion_keywords": ["curiosity"]})
    assert target_expressions({}) == ["surprise", "fear", "intrigue"]


# ── expression ────────────────────────────────────────────────────────────────
def test_expression_mapping():
    shock = {"eyeWideLeft": .6, "eyeWideRight": .6, "browInnerUp": .6, "jawOpen": .7,
             "browOuterUpLeft": .5, "browOuterUpRight": .5}
    s = EA.summarize_blendshapes(shock)
    assert s["label"] == "surprise" and s["intensity"] > 0.8, s
    smile = EA.summarize_blendshapes({"mouthSmileLeft": .7, "mouthSmileRight": .7, "cheekSquintLeft": .5,
                                      "cheekSquintRight": .5})
    assert smile["label"] == "joy"
    neutral = EA.summarize_blendshapes({})
    assert neutral["label"] == "neutral" and neutral["eye_open"] and neutral["gaze_ok"]
    blink = EA.summarize_blendshapes({"eyeBlinkLeft": .9, "eyeBlinkRight": .9})
    assert blink["eye_open"] is False
    worried = EA.summarize_blendshapes({"browInnerUp": .6, "mouthFrownLeft": .5, "mouthFrownRight": .5})
    assert worried["label"] == "concern"
    for v in shock, :
        assert all(0 <= x <= 1 for x in EA.scores_from_blendshapes(v).values())


# ── face detector (stubbed YuNet + stubbed landmarker) ────────────────────────
class _FakeYuNet:
    def __init__(self, rows):
        self.rows, self.size = rows, None

    def setInputSize(self, sz):
        self.size = sz

    def detect(self, img):
        assert (img.shape[1], img.shape[0]) == tuple(self.size)
        return 1, (np.array(self.rows, dtype=np.float32) if self.rows else None)


class _Cat:
    def __init__(self, n, s):
        self.category_name, self.score = n, s


class _FakeLM:
    def __init__(self, bs):
        self.bs = bs

    def detect(self, image):
        return types.SimpleNamespace(face_blendshapes=[[_Cat(k, v) for k, v in self.bs.items()]])


def _row(x, y, w, h, score=0.95):
    # box + 5 landmarks (re, le, nose, rm, lm) + score, in detector-input coordinates
    re_, le_ = (x + w * .3, y + h * .38), (x + w * .7, y + h * .38)
    nose = (x + w * .5, y + h * .58)
    return [x, y, w, h, *re_, *le_, *nose, x + w * .35, y + h * .8, x + w * .65, y + h * .8, score]


def test_face_detector_schema_and_expression():
    p = _textured(os.path.join(TMP, "face.jpg"))
    shock = {"eyeWideLeft": .6, "eyeWideRight": .6, "browInnerUp": .6, "jawOpen": .7}
    fd = FaceDetector(expression_analyzer=EA.ExpressionAnalyzer(landmarker=_FakeLM(shock)))
    assert fd.enabled  # Haar fallback works with no YuNet file
    fd._yunet = _FakeYuNet([_row(60, 60, 170, 210)])  # scaled space: image is 1280 -> 640 (x0.5)
    r = fd.analyze_image(p)
    for k in ("face_detected", "face_count", "dominant_position", "eye_visible", "face_area_ratio",
              "face_dominant", "faces"):
        assert k in r  # legacy schema kept
    assert r["face_detected"] and r["face_count"] == 1 and r["detector"] == "yunet"
    f = r["faces"][0]
    assert abs(f["x"] - 120) <= 2 and abs(f["w"] - 340) <= 2, f  # scaled back x2
    assert r["dominant_position"] == "left"
    assert r["expression"] == "surprise" and r["expression_available"] and r["expression_intensity"] > 0.8
    assert r["frontal"] is True and r["gaze_ok"] is True and r["eye_visible"] is True
    assert r["face_sharpness"] > 0 and r["face_brightness"] > 0
    # no detection -> empty schema, all keys present
    fd._yunet = _FakeYuNet([])
    e = fd.analyze_image(p)
    assert e["face_detected"] is False and set(e) == set(FaceDetector._empty_result())
    # missing file never raises
    assert fd.analyze_image("/no/such.jpg")["face_detected"] is False


def test_face_detector_clipped_and_tiny():
    p = _textured(os.path.join(TMP, "face2.jpg"))
    fd = FaceDetector(expression_analyzer=EA.ExpressionAnalyzer(landmarker=_FakeLM({})))
    fd._yunet = _FakeYuNet([_row(-10, 20, 150, 200), _row(300, 300, 8, 8)])  # clipped + speck
    r = fd.analyze_image(p)
    assert r["face_count"] == 1 and r["faces"][0]["clipped"] is True


# ── face scoring v2 ───────────────────────────────────────────────────────────
def _fd(**kw):
    base = {"face_detected": True, "face_count": 1, "dominant_position": "left", "eye_visible": True,
            "face_area_ratio": 0.30, "face_dominant": True, "detector": "yunet",
            "expression_available": True, "expression": "surprise", "expression_intensity": 0.9,
            "expression_scores": {"surprise": 0.9, "fear": 0.5, "joy": 0.0},
            "gaze_ok": True, "frontal": True, "face_sharpness": 250.0, "face_brightness": 130.0,
            "faces": [{"area_ratio": 0.30, "clipped": False, "aspect_ok": True, "position": "left", "score": 0.95}]}
    base.update(kw)
    return base


def test_face_v2_ranges_and_monotonicity():
    ts = ThumbnailScorer()
    best = ts.score_face_v2(_fd(), ["surprise"])
    assert 0 <= best["score01"] <= 1 and best["score01"] > 0.85, best
    assert best["score01"] < 1.0 + 1e-9  # no saturation at a hard ceiling by construction
    worse = {
        "tiny": _fd(face_area_ratio=0.02, faces=[{"area_ratio": 0.02, "clipped": False, "aspect_ok": True}]),
        "clipped": _fd(faces=[{"area_ratio": 0.30, "clipped": True, "aspect_ok": True}]),
        "closed_eyes": _fd(eye_visible=False),
        "wrong_emotion": _fd(expression_scores={"surprise": 0.0, "joy": 0.9}, expression_intensity=0.9),
        "blurry": _fd(face_sharpness=10.0),
        "crowd": _fd(face_count=4),
        "center": _fd(dominant_position="center"),
    }
    for name, fdict in worse.items():
        s = ts.score_face_v2(fdict, ["surprise"])["score01"]
        assert s < best["score01"], (name, s, best["score01"])
    # emotion match matters only through the target
    a = ts.score_face_v2(_fd(expression_scores={"joy": 0.9, "surprise": 0.0}, expression_intensity=0.9), ["joy"])
    b = ts.score_face_v2(_fd(expression_scores={"joy": 0.9, "surprise": 0.0}, expression_intensity=0.9), ["fear"])
    assert a["score01"] > b["score01"]
    # no face
    assert ts.score_face_v2({"face_detected": False})["has_face"] is False
    # legacy scorer untouched
    assert ts.score_face_composition({"face_detected": False}) == 2.0
    # unknown expression is neutral, not punished to zero
    unk = ts.score_face_v2(_fd(expression_available=False, expression_scores={}, expression_intensity=0.0), ["fear"])
    assert unk["expression_known"] is False and unk["score01"] > 0.5


# ── image quality / composition ───────────────────────────────────────────────
def test_quality_and_composition():
    sharp = IQ.measure(_textured(os.path.join(TMP, "s.jpg")))
    blur = IQ.measure(_textured(os.path.join(TMP, "b.jpg"), blur=6))
    dark = IQ.measure(_textured(os.path.join(TMP, "d.jpg"), bright=0.15))
    assert sharp["quality"] > blur["quality"] and sharp["quality"] > dark["quality"], (sharp, blur, dark)
    assert 0 <= sharp["quality"] <= 1 and 0 <= sharp["composition"] <= 1
    # calm right half + face on the left => text should go right, and never onto the face
    img = np.full((720, 1280, 3), 120, np.uint8)
    rng = np.random.default_rng(1)
    img[:, :640] = (rng.random((720, 640, 3)) * 255).astype(np.uint8)  # busy left
    p = os.path.join(TMP, "half.jpg")
    cv2.imwrite(p, img)
    m = IQ.measure(p, faces=[{"x": 100, "y": 150, "w": 400, "h": 400}])
    assert m["text_zone"] == "right" and m["zones"]["right"] > m["zones"]["left"], m
    assert IQ.measure("/no/such.jpg") is None


# ── CLIP wiring with tiny synthetic ONNX models ───────────────────────────────
def _make_clip_files(d):
    import onnx
    from onnx import TensorProto as T, helper as h, numpy_helper as nh
    from tokenizers import Tokenizer, models, pre_tokenizers
    rng = np.random.default_rng(0)

    # vision: mean over H,W -> [N,3] @ W(3x8) -> image_embeds
    W = nh.from_array(rng.normal(size=(3, 8)).astype(np.float32), "Wv")
    g = h.make_graph(
        [h.make_node("ReduceMean", ["pixel_values"], ["m"], axes=[2, 3], keepdims=0),
         h.make_node("MatMul", ["m", "Wv"], ["image_embeds"])],
        "v", [h.make_tensor_value_info("pixel_values", T.FLOAT, ["N", 3, 224, 224])],
        [h.make_tensor_value_info("image_embeds", T.FLOAT, ["N", 8])], [W])
    mv = h.make_model(g, opset_imports=[h.make_opsetid("", 13)]); mv.ir_version = 8
    onnx.save(mv, os.path.join(d, "v.onnx"))

    # text: [mean, max] of ids -> [N,2] @ W(2x8) -> text_embeds
    Wt = nh.from_array(rng.normal(size=(2, 8)).astype(np.float32), "Wt")
    g = h.make_graph(
        [h.make_node("Cast", ["input_ids"], ["f"], to=T.FLOAT),
         h.make_node("ReduceMean", ["f"], ["a"], axes=[1], keepdims=1),
         h.make_node("ReduceMax", ["f"], ["b"], axes=[1], keepdims=1),
         h.make_node("Concat", ["a", "b"], ["ab"], axis=1),
         h.make_node("MatMul", ["ab", "Wt"], ["text_embeds"])],
        "t", [h.make_tensor_value_info("input_ids", T.INT64, ["N", 77]),
              h.make_tensor_value_info("attention_mask", T.INT64, ["N", 77])],
        [h.make_tensor_value_info("text_embeds", T.FLOAT, ["N", 8])], [Wt])
    mt = h.make_model(g, opset_imports=[h.make_opsetid("", 13)]); mt.ir_version = 8
    onnx.save(mt, os.path.join(d, "t.onnx"))

    vocab = {"<|endoftext|>": 0, "[UNK]": 1, "a": 2, "photo": 3, "of": 4, "stroke": 5, "watermark": 6,
             "on": 7, "doctor": 8, "collage": 9}
    tok = Tokenizer(models.WordLevel(vocab, unk_token="[UNK]"))
    tok.pre_tokenizer = pre_tokenizers.Whitespace()
    tok.save(os.path.join(d, "tok.json"))
    return [os.path.join(d, n) for n in ("v.onnx", "t.onnx", "tok.json")]


def test_clip_wiring():
    d = tempfile.mkdtemp()
    v, t, k = _make_clip_files(d)
    clip = CR.ClipRelevance(v, t, k)
    assert clip.available
    paths = [_textured(os.path.join(TMP, f"c{i}.jpg"), seed=i) for i in range(11)]  # > batch size 8
    res = clip.score(paths, [("stroke", 0.6), ("doctor", 0.4)])
    assert set(res) == set(paths)
    assert all(0.0 <= r["relevance"] <= 1.0 and -1.01 <= r["pos"] <= 1.01 for r in res.values())
    n_cache = len(clip._img_cache)
    res2 = clip.score(paths, [("stroke", 1.0)])
    assert len(clip._img_cache) == n_cache  # images embedded once, reused
    assert clip.score([], [("x", 1)]) == {} and clip.score(paths, []) == {}
    assert clip.score(["/no/such.jpg"], [("stroke", 1)]) == {}
    # preprocess: shape, dtype, normalisation sanity
    x = CR.preprocess_bgr(cv2.imread(paths[0]))
    assert x.shape == (3, 224, 224) and x.dtype == np.float32 and abs(float(x.mean())) < 3
    # unavailable model files -> graceful
    assert CR.ClipRelevance("/x", "/y", "/z").available is False


def test_clip_calibration_curve():
    sig = CR._sigmoid
    lo, mid, hi = sig((0.18 - CR.PIVOT) * CR.SLOPE), sig((0.25 - CR.PIVOT) * CR.SLOPE), sig((0.31 - CR.PIVOT) * CR.SLOPE)
    assert lo < 0.2 < 0.5 < mid < hi < 1.0


# ── composite scorer + pipeline integration ───────────────────────────────────
class _StubClip:
    available = True

    def __init__(self, table):
        self.table = table

    def score(self, paths, positives, negatives=None):
        return {p: {"relevance": self.table.get(os.path.basename(p), 0.1), "pos": .3, "neg": .1} for p in paths}


def _rec(name, clip_rel_key=None, **kw):
    p = _textured(os.path.join(TMP, name), seed=abs(hash(name)) % 1000)
    r = {"url": p, "local_path": p, "title": "", "description": "", "tags": [], "width": 1280, "height": 720,
         "query_used": "doctor with patient", "score": 5.0, "face_detected": False, "face_count": 0,
         "dominant_position": "center", "eye_visible": False, "face_area_ratio": 0.0,
         "face_dominant": False, "faces": []}
    r.update(kw)
    return r


def test_weights_sum_to_one():
    for d, w in V2.DOMAIN_WEIGHTS.items():
        assert abs(sum(w[:4]) - 1.0) < 1e-9, d
    from thumbnail_domain import CANONICAL_DOMAINS
    assert set(V2.DOMAIN_WEIGHTS) == set(CANONICAL_DOMAINS) == set(V2.CLIP_THRESHOLDS) == set(V2.KEYWORD_THRESHOLDS)


def test_v2_prefers_relevant_expressive_face_over_irrelevant_generic():
    stub = _StubClip({"good.jpg": 0.9, "off.jpg": 0.1})
    s = V2.ImageScoreV2(clip=stub)
    good = _rec("good.jpg", **_fd(expression_scores={"fear": 0.8, "surprise": 0.8}, expression_intensity=0.8))
    off = _rec("off.jpg")
    ctx = s.prepare([good, off], "stroke warning signs", {"semantic_profile": "health", "search_intent": "warning_threat"})
    assert ctx["domain"] == "health" and ctx["clip_used"] and "fear" in ctx["targets"]
    assert good["_v2"]["rel_source"] == "clip" and good["semantic_relevance"] == 0.9
    assert s.passes_gate(good, "health") and not s.passes_gate(off, "health")
    sg, so = s.score(good, ctx), s.score(off, ctx)
    assert sg > so and 0 <= so <= 10 and sg <= 10, (sg, so)
    assert "face_parts" in good["_v2"]["components"]


def test_v2_degrades_without_clip():
    s = V2.ImageScoreV2(clip=CR.ClipRelevance("/x", "/y", "/z"))
    r = _rec("k.jpg", title="stroke doctor")
    ctx = s.prepare([r], "stroke signs", {"semantic_profile": "health"})
    assert ctx["clip_used"] is False and r["_v2"]["rel_source"] == "keyword"
    assert 0 <= s.score(r, ctx) <= 10


def test_pipeline_v2_and_legacy():
    cwd = os.getcwd()
    os.chdir(tempfile.mkdtemp())
    try:
        import image_pipeline as IP
        good = _rec("pg.jpg", **_fd(expression_scores={"fear": 0.8, "surprise": 0.8}, expression_intensity=0.8))
        off = _rec("po.jpg")
        br = {"semantic_profile": "psychology", "search_intent": "warning_threat"}
        pipe = IP.ImagePipeline()
        assert pipe._v2 is not None
        pipe._v2.clip = _StubClip({"pg.jpg": 0.9, "po.jpg": 0.1})
        pipe._reuse_cache = None  # diversity cache is out of scope here
        best = pipe.select([off, good], "narcissist warning signs", "script", [], br)
        assert best is good and best["_v2"]["rel_source"] == "clip", best.get("provider")
        # no candidates -> unchanged AI fallback behaviour
        assert pipe.select([], "narcissist warning signs", "script", [], br)["provider"] == "ai_generator"
        # legacy forced
        os.environ["THUMB_SCORER_V2"] = "0"
        legacy = IP.ImagePipeline()
        assert legacy._v2 is None
        legacy._reuse_cache = None
        assert legacy.select([_rec("l1.jpg"), _rec("l2.jpg")], "x topic words", "s", [], br) is not None
        os.environ.pop("THUMB_SCORER_V2")
    finally:
        os.chdir(cwd)


# ── Step 1.7: literal-scene queries, neutral general domain, classifier stems ─────
def test_visual_plan_scope():
    import topic_visual_plan as VP
    assert VP.core_subject("How does a washing machine work?") == "washing machine"
    assert VP.core_subject("How is steel made?") == "steel"
    assert VP.plan_visuals("How does a washing machine work?", "", "general")["kind"] == "object"
    # narrow on purpose: other domains, people/mind topics and non-mechanism titles are untouched
    assert VP.plan_visuals("How does a washing machine work?", "", "health")["kind"] == "people"
    assert VP.plan_visuals("Why do people dream?", "", "general")["kind"] == "people"
    assert VP.plan_visuals("How does the brain work?", "", "general")["kind"] == "people"
    assert VP.plan_visuals("5 signs of stroke", "", "general")["kind"] == "people"
    dev = VP.plan_visuals("How does a washing machine work?", "", "general")
    proc = VP.plan_visuals("How is steel made?", "", "general")
    assert dev["subtype"] == "device" and proc["subtype"] == "process"
    assert "steel factory" in proc["primary"] and "washing machine inside" in dev["primary"]


def test_builder_object_topic_has_no_people_or_motivation_queries():
    from thumbnail_query_builder import ThumbnailQueryBuilder
    r = ThumbnailQueryBuilder().build_queries("How does a washing machine work?", "", [], "", 12)
    qs = " ".join(r["primary_queries"] + r["secondary_queries"]).lower()
    assert r["subject_kind"] == "object" and r["allow_faces"] is False and r["semantic_profile"] == "general"
    assert r["primary_queries"][0] == "washing machine"
    for bad in ("athlete", "gym", "alarm clock", "fist pump", "shocked", "worried", "does "):
        assert bad not in qs, bad
    # SearchPlan carries the new fields through asdict() to ImagePipeline
    from thumbnail_models import SearchPlan
    from dataclasses import asdict
    plan = asdict(SearchPlan.from_builder_result(r))
    assert plan["subject_kind"] == "object" and plan["allow_faces"] is False


def test_builder_unchanged_for_specific_domains():
    from thumbnail_query_builder import ThumbnailQueryBuilder
    r = ThumbnailQueryBuilder().build_queries("5 early signs of a stroke", "", [], "", 12)
    assert r["domain"] == "health" and r["subject_kind"] == "people" and r["allow_faces"] is True
    assert any("person" in q or "face" in q or "man" in q or "woman" in q for q in r["primary_queries"])


def test_general_domain_no_longer_falls_back_to_motivation():
    import semantic_intelligence_patch as SP
    assert SP._DOMAIN_ALIAS["general"] == "general" and "general" in SP._DOMAIN_SEMANTIC_PROFILES
    qs = SP.gen_semantic_visual_queries("general", None, "How does a washing machine work?", ["washing", "machine"])
    joined = " ".join(qs).lower()
    assert "athlete" not in joined and "alarm clock" not in joined and not any(q.startswith("does ") for q in qs)
    assert SP.SemanticScorer().get_face_weight("general") == 0.30


def test_classifier_stems_match_word_prefixes():
    from topic_classifier import classify_topic
    assert classify_topic("Signs of a narcissist")["domain"] == "psychology"
    assert classify_topic("How manipulation works")["domain"] in ("psychology",)
    assert classify_topic("5 early signs of a stroke")["domain"] == "health"      # unchanged
    assert classify_topic("How does a washing machine work?")["domain"] == "general"


def test_v2_object_kind_ignores_faces_and_targets():
    from thumbnail_domain import target_expressions
    assert target_expressions({"subject_kind": "object", "search_intent": "warning_threat"}) == []
    stub = _StubClip({"obj.jpg": 0.8, "face.jpg": 0.8})
    s = V2.ImageScoreV2(clip=stub)
    obj = _rec("obj.jpg")
    face = _rec("face.jpg", **_fd(expression_scores={"surprise": .9}, expression_intensity=.9))
    ctx = s.prepare([obj, face], "how does a washing machine work",
                    {"semantic_profile": "general", "subject_kind": "object"})
    assert ctx["kind"] == "object" and ctx["targets"] == []
    a, b = s.score(obj, ctx), s.score(face, ctx)
    assert abs(a - b) < 1.5, (a, b)   # a face must not dominate an object topic


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            test(fn)
    print(f"\n{len(PASSED)} tests passed")
