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

**Previously verified in the project build review (29–30 October 2026):** both executables were present in the runtime package and launched successfully. Both reported version `N-127233-g452820cba6-20261007` (build date `2026-10-07`). The recorded file sizes were 138,241,536 bytes for `ffmpeg.exe` and 138,030,080 bytes for `ffprobe.exe`.

**Additional binary inspection (23 December 2026):** the actual Windows PE executables were retrieved from Git LFS and inspected on Linux. Their SHA-256 hashes match the LFS object IDs recorded by Git:
- `ffmpeg.exe`: `650d2f1e367239b41f5c597da641ea80edcd54e2a0712322ee30cb09ab86e751`
- `ffprobe.exe`: `d271fb28e847e976ba62cb3b614b073b8d7cecc0bbf698ab22abd8419daa979e`

The embedded build-configuration strings in both binaries report the same configuration and version:
- Version: `N-127233-g452820cba6-20261007`
- `--enable-version3`
- No `--enable-gpl` flag appears in the embedded configuration.
- No `--enable-nonfree` flag appears in the embedded configuration.
- `--disable-libx264` and `--disable-libx265` appear.
- `--enable-libopenh264` appears.
- The embedded component licence strings identify libavcodec, libavformat, libavfilter, and libavdevice as LGPL version 3 or later.

These findings are consistent with an FFmpeg build using LGPL v3-or-later rather than enabling FFmpeg's GPL components. They are extracted from embedded binary strings, not yet confirmed by executing `-buildconf` and `-L` on the Windows binaries. The build flags also do not establish the licence or provenance of every external library included in the build.

The configuration contains `--pkg-config-flags=--static`; this alone does **not** prove that the FFmpeg executable is fully statically linked. The actual link mode and the presence of external DLLs must be established from the packaged runtime.

**Upstream project:** https://ffmpeg.org/  
**Official legal guidance:** https://ffmpeg.org/legal.html  
**Official source repository:** https://git.ffmpeg.org/ffmpeg.git  
**FFmpeg licence details:** https://github.com/FFmpeg/FFmpeg/blob/master/LICENSE.md

FFmpeg documents LGPL v2.1-or-later as its default licence, with `--enable-version3` selecting LGPL v3-or-later when GPL components are not enabled. FFmpeg's official compliance guidance calls for corresponding source code, build/configuration information, and appropriate linking/relinking arrangements. The exact obligations depend on the binary and its linked libraries.

**OpenH264:** the build enables `libopenh264`. The upstream OpenH264 project publishes BSD-licensed source. Cisco's separately provided OpenH264 binary has additional patent-portfolio licensing terms; do not assume those Cisco binary terms apply to this FFmpeg build without establishing which OpenH264 library binary was linked. The OpenH264 source licence and any applicable patent licensing need to be assessed against the actual linked library.

**Still unresolved for licensing purposes:** the original FFmpeg binary provider/download URL; exact source archive and build recipe; source commit and patches; versions and licences of linked external libraries (including the actual OpenH264 library); whether the build is dynamically or statically linked; corresponding source availability; and the notices/source/relinking materials required for this distribution. The hashes identify the exact binaries in this repository but do not identify their publisher or prove compliance.

The earlier execution/version checks should not be repeated solely for this inventory update. The remaining task is to establish provenance and inspect the licensing characteristics of the exact build that was tested and packaged. Preserve the corresponding FFmpeg and external-library licence texts and notices with the release.

## 2. On-demand machine-learning and vision assets

The source code in `john_video_package/services/thumbnail/model_assets.py` defines on-demand downloads for the following assets:

| Asset | Upstream source configured in the application | Status |
|---|---|---|
| YuNet face detector | OpenCV Zoo — https://github.com/opencv/opencv_zoo | Exact model-file licence/notice must be verified for the downloaded revision. |
| MediaPipe Face Landmarker | Google-hosted MediaPipe model assets — https://storage.googleapis.com/mediapipe-models/ | Exact model terms and required notices must be verified for the downloaded asset. |
| CLIP vision ONNX | Xenova — https://huggingface.co/Xenova/clip-vit-base-patch32 | Verify model-card licence and the exact ONNX file/revision. |
| CLIP text ONNX | Xenova — https://huggingface.co/Xenova/clip-vit-base-patch32 | Verify model-card licence and the exact tokenizer revision. |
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
- [x] Retrieve the Git LFS binaries and record SHA-256 hashes matching the repository's LFS object IDs.
- [x] Extract embedded FFmpeg build configuration indicators: `--enable-version3`, no `--enable-gpl` or `--enable-nonfree` flag found, `--disable-libx264`, and `--enable-libopenh264`.
- [ ] Confirm runtime `-buildconf` and `-L` output, if possible, against the extracted strings.
- [ ] Identify the exact FFmpeg and FFprobe binary provider/source, source commit/archive, patches, and build recipe.
- [ ] Identify versions, licences, and provenance of external libraries linked into FFmpeg, including the OpenH264 library.
- [ ] Establish whether the executable is dynamically or statically linked and satisfy the corresponding LGPL v3 obligations.
- [ ] Include applicable FFmpeg and external-library licence texts, notices, source/relinking materials, and other compliance materials.
- [ ] Record exact model asset revisions, licences, and integrity hashes.
- [ ] Export the complete resolved Python dependency graph, including transitive dependencies.
- [ ] Verify package licences and include required third-party notices.
- [ ] Inspect the final installer/application directory to confirm what is actually bundled.
- [ ] Re-run this review whenever dependency versions, model assets, or packaged binaries change.

**Important:** This document is a disclosure and audit record, not legal advice or a certification of release compliance. Items explicitly marked as unverified must be resolved before making a distribution-compliance claim.
