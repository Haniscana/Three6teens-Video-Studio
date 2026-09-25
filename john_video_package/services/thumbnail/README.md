# Phase 1: model-based image selection
Install: pip install -r requirements-phase1.txt
Drop-in: copy the .py files next to your existing ones (4 are modified: face_detector, thumbnail_scorer, image_pipeline, stock_image_fetcher; see patches/).
First run downloads YuNet, MediaPipe face_landmarker and CLIP ONNX to ./models (THUMB_AUTO_DOWNLOAD=0 to disable).
Then run: python verify_phase1.py --images <sample_folder> --topic "<topic>"   (checks models, timings, calibration)
Tests: python test_phase1.py (no models needed)
Switches: THUMB_SCORER_V2=0 (legacy), THUMB_FACE_BACKEND=haar, THUMB_EXPRESSION=0, THUMB_CLIP_MAX, THUMB_CLIP_PIVOT/SLOPE.
