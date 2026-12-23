# Third-Party Notices and Attribution Inventory

**Project:** Three6teens Video Studio (John Video)  
**Inventory status:** Preliminary — release compliance review still required  
**Last reviewed:** 2026-12-23

This file records third-party software, model assets, and external content sources identified in the source repository. It is not a claim that every dependency or packaged binary has been exhaustively audited. Exact versions and the contents of a particular Windows release must be checked before distributing that release.

The Three6teens proprietary source-available licence applies only to original Three6teens materials. It does not replace, narrow, or override rights and obligations under third-party licences.

## 1. FFmpeg and FFprobe (Windows runtime)

The Windows PyInstaller specification includes:

- `runtime/ffmpeg.exe`
- `runtime/ffprobe.exe`

The files are tracked using Git LFS. The repository contains LFS pointers rather than the executable contents. The build specification copies them into the packaged application under `runtime`.

**Previously verified in the project build review (29–30 October 2026):** both executables were present in the runtime package and launched successfully. Both reported version `N-127233-g452820cba6-20261007` (build date `2026-10-07`). The recorded file sizes were 138,241,536 bytes for `ffmpeg.exe` and 138,030,080 bytes for `ffprobe.exe`. These checks establish the tested binaries' presence, execution, and reported version; they do not, by themselves, establish the binary distributor, source archive, build configuration, or licence obligations.

**Upstream project:** https://ffmpeg.org/  
**Official legal guidance:** https://ffmpeg.org/legal.html  
**Official source repository:** https://git.ffmpeg.org/ffmpeg.git

FFmpeg is generally available under LGPL 2.1-or-later, but some optional components are GPL-licensed. The applicable obligations depend on the exact binary build configuration and linked libraries.

**Still unresolved for licensing purposes:** the original binary provider/download URL, exact source archive or build recipe, build configuration (`-buildconf`), enabled GPL/nonfree components, linked libraries, corresponding source availability, and the notices/source or relinking materials required for the distributed build. The version string alone does not establish whether this is an LGPL-only or GPL-enabled build. Do not assume LGPL-only status.

The earlier execution/version checks should not be repeated solely for this inventory update. The remaining task is to establish provenance and inspect the licensing characteristics of the exact build that was tested and packaged. Preserve the corresponding FFmpeg licence and notices with the release.

## 2. On-demand machine-learning and vision assets

The source code in `john_video_package/services/thumbnail/model_assets.py` defines on-demand downloads for the following assets:

| Asset | Upstream source configured in the application | Status |
|---|---|---|
| YuNet face detector | OpenCV Zoo — https://github.com/opencv/opencv_zoo | Exact model-file licence/notice must be verified for the downloaded revision. |
| MediaPipe Face Landmarker | Google-hosted MediaPipe model assets — https://storage.googleapis.com/mediapipe-models/ | Exact model terms and required notices must be verified for the downloaded asset. |
| CLIP vision ONNX | Xenova — https://huggingface.co/Xenova/clip-vit-base-patch32 | Verify model-card licence and the exact ONNX file/revision. |
| CLIP text ONNX | Xenova — https://huggingface.co/Xenova/clip-vit-base-patch32 | Verify model-card licence and the exact ONNX file/revision. |
| CLIP tokenizer | Xenova — https://huggingface.co/Xenova/clip-vit-base-patch32 | Verify model-card licence and the exact tokenizer revision. |

The downloader currently documents that integrity hashes are not pinned. Model downloads should be versioned and integrity-checked for reproducible releases. Do not treat the licence of a Python package as automatically covering separately downloaded model weights or model assets.

The repository also declares packages such as MediaPipe, ONNX Runtime, Transformers, and Tokenizers. Their package licences do not by themselves establish the licences of separately downloaded models.

## 3. Python dependencies

The runtime dependency declarations are in `pyproject.toml` and `requirements.txt`. They include, among others:

- NumPy, pandas, Pillow, OpenCV, ImageHash
- MoviePy, imageio, imageio-ffmpeg, pydub
- aiofiles, aiohttp, requests, urllib3, PyYAML, python-dotenv
- edge-tts, gTTS, OpenAI, Groq, Cerebras, ElevenLabs SDKs
- Google API Python Client and Google authentication libraries
- Gradio, Streamlit, Transformers, Tokenizers
- ONNX, ONNX Runtime, MediaPipe
- ffmpeg-python, Selenium, Beautiful Soup, lxml
- scikit-image, scikit-learn, SciPy, Matplotlib
- cryptography, bcrypt, and other supporting packages

The manifests use version lower bounds rather than a complete, reproducible lock of the resolved dependency graph. Consequently, this source inventory does not assert exact versions or provide a complete licence attribution for every direct and transitive package.

For each release, generate and retain the resolved dependency list (including transitive packages), then verify the licence and required notices against the exact installed distributions. Include the relevant third-party licence texts and notices in the distributed application where required.

One identified upstream reference: the Google API Python Client is distributed under Apache License 2.0. See https://github.com/googleapis/google-api-python-client and its repository licence. This does not determine the licences of all Google authentication packages or their transitive dependencies.

## 4. External media and service providers

The application can retrieve media or communicate with third-party services. These are service/content terms, not a substitute for software-package licences.

- Pexels: https://www.pexels.com/license/
- Pixabay: https://pixabay.com/service/license-summary/
- Unsplash: https://unsplash.com/license

The applicable terms may vary by asset and service. Users must check the rights, restrictions, attribution requirements, and third-party rights applicable to each downloaded or generated asset. Availability through the application does not itself grant unrestricted rights to redistribute an asset.

The application also integrates with third-party AI, speech, authentication, and publishing providers. Their API terms, privacy policies, and usage restrictions apply independently.

## 5. Project-owned media

The project maintainer has confirmed that the three background-music tracks and the intro video currently included in the repository are their own materials. No third-party attribution is identified as necessary for those specific assets on the basis of that confirmation.

## 6. Release checklist

Before publishing a packaged release:

- [x] Confirm FFmpeg and FFprobe were present in the runtime package, launched successfully, and reported version `N-127233-g452820cba6-20261007` in the October 2026 build review.
- [ ] Identify the exact FFmpeg and FFprobe binary provider/source and record the build configuration; determine LGPL/GPL status.
- [ ] Inspect all FFmpeg-related DLLs and other bundled native libraries.
- [ ] Include applicable FFmpeg licence texts, notices, source/relinking materials, and other compliance materials.
- [ ] Record exact model asset revisions, licences, and integrity hashes.
- [ ] Export the complete resolved Python dependency graph, including transitive dependencies.
- [ ] Verify package licences and include required third-party notices.
- [ ] Inspect the final installer/application directory to confirm what is actually bundled.
- [ ] Re-run this review whenever dependency versions, model assets, or packaged binaries change.

**Important:** This document is a disclosure and audit record, not legal advice or a certification of release compliance. Items explicitly marked as unverified must be resolved before making a distribution-compliance claim.
