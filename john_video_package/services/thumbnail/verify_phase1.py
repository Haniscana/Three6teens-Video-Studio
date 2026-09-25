"""
verify_phase1.py — run this ONCE on your own machine (i5-11th gen, and an older
box) after installing requirements-phase1.txt.

It (1) downloads/locates the four models, (2) checks each one really loads and
has the input/output layout the code expects, (3) times every stage per image,
and (4) prints raw CLIP cosines + face/expression readings for YOUR images so
PIVOT / SLOPE / thresholds / expression weights can be calibrated.

    python verify_phase1.py --images path/to/sample_images --topic "5 signs of a stroke"
"""
import argparse
import glob
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model_assets as MA


def _t(fn, *a, **k):
    t0 = time.perf_counter()
    out = fn(*a, **k)
    return out, (time.perf_counter() - t0) * 1000.0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", default="", help="folder of sample .jpg/.png (5-30 is plenty)")
    ap.add_argument("--topic", default="a video topic")
    ap.add_argument("--no-download", action="store_true")
    args = ap.parse_args()
    if args.no_download:
        os.environ["THUMB_AUTO_DOWNLOAD"] = "0"

    print("== 1. Model files")
    ok = {}
    for key in MA.MODELS:
        p = MA.get_model_path(key, download=not args.no_download)
        ok[key] = p
        size = f"{os.path.getsize(p) / 1e6:.1f} MB" if p else "-"
        print(f"  {key:16s} {'OK ' if p else 'MISSING'} {size:>9s}  {p or MA.MODELS[key]['url']}")
    print(f"  models dir: {MA.models_dir()}")

    print("\n== 2. Loading + layout checks")
    import cv2
    print(f"  OpenCV {cv2.__version__}  FaceDetectorYN={'yes' if hasattr(cv2, 'FaceDetectorYN') else 'NO (upgrade opencv-python)'}")
    from face_detector import FaceDetector
    fd = FaceDetector()
    print(f"  FaceDetector backend = {fd.backend}   (want 'yunet')")
    expr = fd._get_expr()
    print(f"  Expression analyzer  = {'available' if expr and expr.available else 'UNAVAILABLE'}")
    from clip_relevance import ClipRelevance
    clip = ClipRelevance()
    print(f"  CLIP                 = {'available' if clip.available else 'UNAVAILABLE'}")
    if clip.available:
        print(f"    image input {clip._v_in!r} size {clip._size}, output {clip._v_out!r}")
        print(f"    text inputs {clip._t_inputs}, output {clip._t_out!r}")

    paths = sorted(p for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp")
                   for p in glob.glob(os.path.join(args.images, ext))) if args.images else []
    if not paths:
        print("\n(no --images given: skipping timing/calibration)")
        return 0 if all(ok.values()) else 1

    print(f"\n== 3. Timing on {len(paths)} images (ms per image)")
    from image_quality import measure
    face_ms, q_ms, out = [], [], []
    for p in paths:
        r, ms = _t(fd.analyze_image, p)
        face_ms.append(ms)
        _, qms = _t(measure, p, r.get("faces"))
        q_ms.append(qms)
        out.append((p, r))
    print(f"  face+expression  median {statistics.median(face_ms):.0f}  max {max(face_ms):.0f}")
    print(f"  quality+layout   median {statistics.median(q_ms):.0f}  max {max(q_ms):.0f}")
    if clip.available:
        clip._img_cache.clear()
        _, ms = _t(clip.score, paths, [(args.topic, 1.0)])
        print(f"  CLIP (batch of {len(paths)}, cold)  total {ms:.0f} ms  = {ms / len(paths):.0f} per image")
        _, ms2 = _t(clip.score, paths, [(args.topic, 1.0)])
        print(f"  CLIP (warm cache)                  total {ms2:.0f} ms")

    print(f"\n== 4. Calibration data for topic: {args.topic!r}")
    res = clip.score(paths, [(args.topic, 1.0)]) if clip.available else {}
    print(f"  {'image':34s} {'clip_rel':>8s} {'pos_cos':>8s} {'neg_cos':>8s}  faces expr(intensity)  area")
    for p, r in out:
        c = res.get(p, {})
        print(f"  {os.path.basename(p)[:34]:34s} {c.get('relevance', float('nan')):8.3f} "
              f"{c.get('pos', float('nan')):8.4f} {c.get('neg', float('nan')):8.4f}  "
              f"{r['face_count']:>5d} {r['expression']}({r['expression_intensity']:.2f})  {r['face_area_ratio']:.2f}")
    print("\nHow to use this: images you consider RIGHT for the topic should have clip_rel >= ~0.6 and\n"
          "WRONG ones <= ~0.3. If not, shift THUMB_CLIP_PIVOT (default 0.24) toward the pos_cos midpoint\n"
          "between your right and wrong groups, and adjust THUMB_CLIP_SLOPE. Eyeball expression labels against\n"
          "the faces; if 'surprise' fires on calm faces, raise the saturation constants in\n"
          "expression_analyzer.scores_from_blendshapes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
