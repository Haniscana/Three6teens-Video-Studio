# John Video — Windows PyInstaller one-folder build
#
# Build from the project root on Windows:
#
#   pyinstaller packaging/john_video.spec
#
# Required external runtime files:
#   runtime/ffmpeg.exe
#   runtime/ffprobe.exe
#
# The user's writable data remains outside the bundle:
#   %LOCALAPPDATA%\JohnVideo\
#
# OAuth tokens, accounts.json and .env are deliberately NOT bundled.

from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
)


ROOT = Path(SPECPATH).resolve().parent.parent
PACKAGE = ROOT / "john_video_package"

MODEL_DIR = PACKAGE / "services" / "thumbnail" / "models"
LEGAL_DIR = PACKAGE / "gui" / "legal_content"
RUNTIME_DIR = ROOT / "runtime"


# ---------------------------------------------------------------------------
# Application resources
# ---------------------------------------------------------------------------

datas = [
    (
        str(MODEL_DIR),
        "john_video_package/services/thumbnail/models",
    ),
    (
        str(LEGAL_DIR),
        "john_video_package/gui/legal_content",
    ),
]


# ---------------------------------------------------------------------------
# Native / dynamically imported packages
#
# These are intentionally explicit because they commonly require resources
# or dynamic imports that PyInstaller's static analysis cannot fully infer.
# ---------------------------------------------------------------------------

hiddenimports = [
    # ONNX Runtime
    *collect_submodules("onnxruntime"),

    # MediaPipe
    *collect_submodules("mediapipe"),

    # Hugging Face tokenizers
    *collect_submodules("tokenizers"),

    # Transformers is imported dynamically by optional pipeline components.
    # The BART model itself is NOT bundled.
    *collect_submodules("transformers"),

    # Google OAuth / YouTube
    "googleapiclient",
    "googleapiclient.discovery",
    "google.oauth2",
    "google.oauth2.credentials",
    "google.auth.transport.requests",
    "google_auth_oauthlib",
    "google_auth_oauthlib.flow",
]


# Package data/native libraries needed by binary wheels.
for package_name in (
    "onnxruntime",
    "mediapipe",
    "cv2",
    "tokenizers",
):
    try:
        datas.extend(collect_data_files(package_name))
    except Exception:
        pass

binaries = []

for package_name in (
    "onnxruntime",
    "mediapipe",
    "cv2",
    "tokenizers",
):
    try:
        binaries.extend(collect_dynamic_libs(package_name))
    except Exception:
        pass


# ---------------------------------------------------------------------------
# FFmpeg
# ---------------------------------------------------------------------------

if RUNTIME_DIR.is_dir():
    for filename in ("ffmpeg.exe", "ffprobe.exe"):
        source = RUNTIME_DIR / filename
        if source.exists():
            binaries.append(
                (
                    str(source),
                    "runtime",
                )
            )


a = Analysis(
    [str(PACKAGE / "gui" / "__main__.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[str(ROOT / "packaging" / "runtime_ffmpeg_hook.py")],
    excludes=[
        # Development/UI frameworks not used by the desktop GUI.
        "gradio",
        "streamlit",
        "selenium",
        "webdriver_manager",
        "matplotlib",
        "sklearn",
        "scipy",
        "skimage",
        "pytest",
        "black",
        "flake8",
        "mypy",
    ],
    noarchive=False,
)


pyz = PYZ(a.pure)


exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="JohnVideo",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)


coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="JohnVideo",
)
