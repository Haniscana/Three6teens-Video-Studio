from __future__ import annotations

import asyncio
import base64
import dataclasses
import io
import logging
import os
import queue
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from john_video_package.config.app_paths import (
    data_root,
    is_frozen,
    projects_root,
    use_data_root,
)
from john_video_package.gui import theme
from john_video_package.gui.app import PROJECT_ROOT, EmbeddedPage
from john_video_package.services.publishing import publisher

PROJECTS_ROOT = projects_root(PROJECT_ROOT / "projects")
MAX_OUTPUT_LINES = 2000
LOG_RETENTION_DAYS = 5

# (label shown in the GUI, value passed to --duration)
DURATIONS = (
    ("15 seconds", "15 seconds"),
    ("30 seconds", "30 seconds"),
    ("1 minute", "1 minute"),
    ("3 minutes", "3 minutes"),
    ("5 minutes", "5 minutes"),
    ("7 minutes", "7 minutes"),
    ("10 minutes", "10 minutes"),
    ("12 minutes", "12 minutes"),
    ("15 minutes", "15 minutes"),
)
STYLES = (
    ("Educational", "educational"),
    ("Conversational", "conversational"),
    ("Technical", "technical"),
    ("Storytelling", "storytelling"),
    ("Persuasive", "persuasive"),
)
AUDIENCES = ("General", "Students", "Professionals", "Beginners")
TONES = (
    ("Auto", "auto"),
    ("Medical / Serious", "medical_serious"),
    ("Spiritual / Inspirational", "spiritual_inspirational"),
    ("General / Informative", "general_informative"),
)
_LEGACY_VOICES = {"EMMA", "BRIAN", "AMY", "JOANNA"}
THUMBNAIL_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
THUMBNAIL_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_THUMBNAIL_BYTES = 2 * 1024 * 1024
PREVIEW_TEXT = "Hello, this is a preview of the selected voice."
PREVIEW_DIR_PREFIX = "john_video_preview_"
_TTS_LOGGER = "john_video_package.services.audio.tts_engine"
_TTS_FAILURE_MARKERS = ("[TTS-FALLBACK]", "Pipeline failed")


def voice_names() -> list[str]:
    from john_video_package.core.models import VoiceOption

    names = [v.value for v in VoiceOption if v.name not in _LEGACY_VOICES]
    return names or ["Christopher"]


class _TtsFailureCapture(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.ERROR)
        self.failed = False

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        if any(marker in message for marker in _TTS_FAILURE_MARKERS):
            self.failed = True


def generate_voice_preview(text: str, voice: str, output_path: str) -> None:
    from john_video_package.core.models import VideoConfig
    from john_video_package.services.audio.tts_engine import ProfessionalTTSEngine

    engine = ProfessionalTTSEngine(VideoConfig())
    capture = _TtsFailureCapture()
    tts_logger = logging.getLogger(_TTS_LOGGER)
    tts_logger.addHandler(capture)
    try:
        asyncio.run(engine.generate_speech(text, output_path, voice))
    finally:
        tts_logger.removeHandler(capture)
    if capture.failed or not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError("No TTS provider could produce audio for this voice.")


def _remove_preview_dir(path: Path | None) -> None:
    if path is not None and path.parent.name.startswith(PREVIEW_DIR_PREFIX):
        shutil.rmtree(path.parent, ignore_errors=True)


def validate_thumbnail(path: Path) -> str | None:
    if not path.is_file():
        return "The selected file does not exist or is not a regular file."
    if path.suffix.lower() not in THUMBNAIL_SUFFIXES:
        return "Unsupported image type. Use a JPG, PNG or WebP file."
    try:
        from PIL import Image
    except ImportError:
        return "Pillow is required to use another thumbnail (pip install pillow)."
    try:
        with Image.open(path) as img:
            image_format = img.format
            img.verify()
    except Exception:
        return "The selected file could not be read as an image."
    if image_format not in THUMBNAIL_FORMATS:
        return "The file contents are not a JPEG, PNG or WebP image."
    return None


def prepare_upload_thumbnail(path: Path, workdir: Path) -> Path:
    if not path.is_file():
        raise FileNotFoundError(f"The selected thumbnail no longer exists: {path}")
    if path.suffix.lower() in {".jpg", ".jpeg"} and path.stat().st_size <= MAX_THUMBNAIL_BYTES:
        return path

    from PIL import Image

    with Image.open(path) as img:
        rgb = img.convert("RGB")
    target = workdir / "thumbnail.jpg"
    for limit in (None, (1920, 1080), (1280, 720)):
        candidate = rgb
        if limit is not None:
            candidate = rgb.copy()
            candidate.thumbnail(limit)
        for quality in (92, 85, 75, 65):
            candidate.save(target, "JPEG", quality=quality)
            if target.stat().st_size <= MAX_THUMBNAIL_BYTES:
                return target
    raise ValueError("The thumbnail is larger than 2 MB after compression. Choose a smaller image.")


def open_path(path: Path, parent: tk.Misc) -> None:
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(path))
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(
                ["xdg-open", str(path)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
    except OSError as exc:
        messagebox.showerror("Open", f"Could not open the file ({type(exc).__name__}).", parent=parent)


def size_dialog(window: tk.Toplevel, master: tk.Misc, width: int, height: int) -> None:
    window.update_idletasks()
    screen_w, screen_h = window.winfo_screenwidth(), window.winfo_screenheight()
    max_w, max_h = screen_w - 80, screen_h - 140
    min_w = min(window.winfo_reqwidth(), max_w)
    min_h = min(window.winfo_reqheight(), max_h)
    width = min(max(width, min_w), max_w)
    height = min(max(height, min_h), max_h)
    window.minsize(min_w, min_h)

    x = (screen_w - width) // 2
    y = (screen_h - height) // 3
    try:
        if master.winfo_ismapped() and master.winfo_width() > 1:
            x = master.winfo_rootx() + (master.winfo_width() - width) // 2
            y = master.winfo_rooty() + (master.winfo_height() - height) // 3
    except tk.TclError:
        pass
    x = min(max(x, 0), screen_w - width)
    y = min(max(y, 0), screen_h - height - 60)
    window.geometry(f"{width}x{height}+{x}+{y}")


def _grab(window: tk.Toplevel) -> None:
    try:
        window.wait_visibility()
        window.grab_set()
    except tk.TclError:
        pass


class ProcessRunner:
    """Runs the CLI as a subprocess and reports output and exit on the Tk thread."""

    def __init__(self, widget: tk.Misc, on_output, on_exit):
        self.widget = widget
        self.on_output = on_output
        self.on_exit = on_exit
        self.proc: subprocess.Popen | None = None
        self.cancelled = False
        self._lines: queue.Queue = queue.Queue()
        self._poll_id = None
        self._kill_id = None

    @property
    def running(self) -> bool:
        return self.proc is not None

    def start(self, cmd: list[str]) -> None:
        env = dict(
            os.environ,
            PYTHONUNBUFFERED="1",
            PYTHONIOENCODING="utf-8",
            JOHN_VIDEO_NO_PROMPT="1",
        )
        child_cwd = PROJECT_ROOT
        if use_data_root():
            child_cwd = data_root()
            child_cwd.mkdir(parents=True, exist_ok=True)
            env["JOHN_VIDEO_HOME"] = str(child_cwd)
            if not is_frozen():
                env["PYTHONPATH"] = os.pathsep.join(
                    p for p in (str(PROJECT_ROOT), env.get("PYTHONPATH")) if p
                )
        extra = {}
        if os.name == "nt":
            extra["creationflags"] = subprocess.CREATE_NO_WINDOW
        else:
            extra["start_new_session"] = True
        proc = subprocess.Popen(
            cmd,
            cwd=str(child_cwd),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            **extra,
        )
        self.proc = proc
        self.cancelled = False
        self._lines = queue.Queue()
        threading.Thread(
            target=self._read, args=(proc, self._lines), name="create-reader", daemon=True
        ).start()
        self._poll_id = self.widget.after(100, self._poll)

    @staticmethod
    def _read(proc: subprocess.Popen, lines: queue.Queue) -> None:
        try:
            for line in proc.stdout:
                lines.put(("line", line))
        except Exception:
            pass
        finally:
            lines.put(("done", proc.wait()))

    def _poll(self) -> None:
        self._poll_id = None
        chunk: list[str] = []
        done = None
        try:
            for _ in range(500):
                kind, payload = self._lines.get_nowait()
                if kind == "line":
                    chunk.append(payload)
                else:
                    done = payload
                    break
        except queue.Empty:
            pass

        if chunk:
            self.on_output("".join(chunk))
        if done is not None:
            self.proc = None
            self._cancel_after("_kill_id")
            self.on_exit(done, self.cancelled)
            return
        if self.widget.winfo_exists():
            self._poll_id = self.widget.after(100, self._poll)

    def _cancel_after(self, attr: str) -> None:
        after_id = getattr(self, attr)
        if after_id is not None:
            try:
                self.widget.after_cancel(after_id)
            except tk.TclError:
                pass
            setattr(self, attr, None)

    def _signal(self, force: bool) -> None:
        proc = self.proc
        if proc is None or proc.poll() is not None:
            return
        try:
            if os.name == "nt":
                proc.kill() if force else proc.terminate()
            else:
                os.killpg(proc.pid, signal.SIGKILL if force else signal.SIGTERM)
        except OSError:
            pass

    def cancel(self) -> None:
        if self.proc is None:
            return
        self.cancelled = True
        self._signal(force=False)
        self._kill_id = self.widget.after(5000, lambda: self._signal(force=True))

    def terminate(self) -> None:
        self._cancel_after("_poll_id")
        self._cancel_after("_kill_id")
        self._signal(force=True)


class ThumbnailChoice:
    def __init__(self) -> None:
        self.mode = "generated"
        self.external: Path | None = None

    def resolve(self, generated: Path | None) -> Path | None:
        return self.external if self.mode == "external" else generated

    def problem(self) -> str | None:
        if self.mode != "external":
            return None
        if self.external is None:
            return (
                "Choose an image for 'Use another thumbnail', "
                "or switch back to the generated thumbnail."
            )
        if not self.external.is_file():
            return f"The selected thumbnail no longer exists:\n{self.external}"
        return None


class ThumbnailSelector(ttk.Frame):
    def __init__(self, master: tk.Misc, choice: ThumbnailChoice, on_change=None):
        super().__init__(master)
        self.choice = choice
        self._on_change = on_change
        self._enabled = True
        self._mode_var = tk.StringVar(value=choice.mode)
        self._name_var = tk.StringVar()
        self.columnconfigure(0, weight=1)

        self._generated_radio = ttk.Radiobutton(
            self, text="Use generated thumbnail", variable=self._mode_var,
            value="generated", command=self._select_mode,
        )
        self._generated_radio.grid(row=0, column=0, sticky="w")
        self._external_radio = ttk.Radiobutton(
            self, text="Use another thumbnail", variable=self._mode_var,
            value="external", command=self._select_mode,
        )
        self._external_radio.grid(row=1, column=0, sticky="w")

        row = ttk.Frame(self)
        row.grid(row=2, column=0, sticky="ew", pady=(4, 0))
        row.columnconfigure(2, weight=1)
        self._browse_button = ttk.Button(
            row, text="Browse...", command=self._browse, style="Action.TButton"
        )
        self._browse_button.grid(row=0, column=0)
        self._clear_button = ttk.Button(
            row, text="Clear", command=self._clear, style="Action.TButton"
        )
        self._clear_button.grid(row=0, column=1, padx=8)
        ttk.Label(
            row, textvariable=self._name_var, foreground=theme.TEXT_SECONDARY, wraplength=240
        ).grid(row=0, column=2, sticky="w")
        self.refresh()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self.refresh()

    def refresh(self) -> None:
        external = self.choice.mode == "external"
        self._mode_var.set(self.choice.mode)
        radio_state = "normal" if self._enabled else "disabled"
        self._generated_radio.configure(state=radio_state)
        self._external_radio.configure(state=radio_state)
        self._browse_button.configure(state="normal" if self._enabled and external else "disabled")
        self._clear_button.configure(
            state="normal" if self._enabled and external and self.choice.external else "disabled"
        )
        if self.choice.external is not None:
            self._name_var.set(f"Selected: {self.choice.external.name}")
        else:
            self._name_var.set("No external thumbnail selected")

    def _notify(self) -> None:
        self.refresh()
        if self._on_change is not None:
            self._on_change()

    def _select_mode(self) -> None:
        self.choice.mode = self._mode_var.get()
        self._notify()

    def _browse(self) -> None:
        parent = self.winfo_toplevel()
        chosen = filedialog.askopenfilename(
            parent=parent,
            title="Select a thumbnail image",
            filetypes=[("Images", "*.jpg *.jpeg *.png *.webp"), ("All files", "*.*")],
        )
        if not chosen:
            return
        path = Path(chosen)
        problem = validate_thumbnail(path)
        if problem:
            messagebox.showerror("Thumbnail", problem, parent=parent)
            return
        self.choice.external = path
        self._notify()

    def _clear(self) -> None:
        self.choice.external = None
        self.choice.mode = "generated"
        self._notify()


PUBLISH_PLATFORMS = ("YouTube",)
NO_ACCOUNTS_TEXT = "No accounts configured"


def account_label(slug: str) -> str:
    return slug.replace("_", " ").title()


def platform_accounts(platform: str) -> list[str]:
    if platform != "YouTube":
        return []
    try:
        from john_video_package.services.publishing import accounts

        return accounts.connected_accounts()
    except Exception:
        return []


class PublishTarget:
    def __init__(self) -> None:
        self.platform = PUBLISH_PLATFORMS[0]
        self.account: str | None = None

    def problem(self) -> str | None:
        if self.account is None:
            return "Select an account to publish to."
        if self.account not in platform_accounts(self.platform):
            return f"{account_label(self.account)} is no longer connected."
        return None


class PublishTargetSelector(ttk.Frame):
    def __init__(self, master: tk.Misc, target: PublishTarget, on_change=None):
        super().__init__(master)
        self.target = target
        self._on_change = on_change
        self._enabled = True
        self._slugs: dict[str, str] = {}
        self._platform_var = tk.StringVar(value=target.platform)
        self._account_var = tk.StringVar()
        self.columnconfigure(3, weight=1)

        ttk.Label(self, text="Platform").grid(row=0, column=0, sticky="w", padx=(0, 8))
        self._platform_box = ttk.Combobox(
            self, textvariable=self._platform_var, values=list(PUBLISH_PLATFORMS),
            state="readonly", width=12,
        )
        self._platform_box.grid(row=0, column=1, ipady=3)
        self._platform_box.bind("<<ComboboxSelected>>", lambda _e: self._select_platform())
        ttk.Label(self, text="Account").grid(row=0, column=2, sticky="w", padx=(16, 8))
        self._account_box = ttk.Combobox(
            self, textvariable=self._account_var, state="readonly", width=28
        )
        self._account_box.grid(row=0, column=3, sticky="ew", ipady=3)
        self._account_box.bind("<<ComboboxSelected>>", lambda _e: self._select_account())
        self._manage_button = ttk.Button(
            self, text="Manage Accounts", command=self._manage, style="Action.TButton"
        )
        self._manage_button.grid(row=0, column=4, padx=(8, 0))
        self.refresh()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self.refresh()

    def refresh(self) -> None:
        slugs = platform_accounts(self.target.platform)
        self._slugs = {account_label(slug): slug for slug in slugs}
        if self.target.account not in slugs:
            self.target.account = None
        self._platform_var.set(self.target.platform)
        if slugs:
            self._account_box.configure(
                values=list(self._slugs), state="readonly" if self._enabled else "disabled"
            )
            self._account_var.set(account_label(self.target.account) if self.target.account else "")
        else:
            self._account_box.configure(values=[], state="disabled")
            self._account_var.set(NO_ACCOUNTS_TEXT)
        self._platform_box.configure(state="readonly" if self._enabled else "disabled")
        self._manage_button.configure(state="normal" if self._enabled else "disabled")

    def _notify(self) -> None:
        self.refresh()
        if self._on_change is not None:
            self._on_change()

    def _select_platform(self) -> None:
        self.target.platform = self._platform_var.get()
        self.target.account = None
        self._notify()

    def _select_account(self) -> None:
        self.target.account = self._slugs.get(self._account_var.get())
        self._notify()

    def _manage(self) -> None:
        from john_video_package.gui.app import YouTubeAccountsDialog

        top = self.winfo_toplevel()
        dialog = YouTubeAccountsDialog(top, on_changed=self.refresh)
        top.wait_window(dialog)
        self._notify()


class CreateVideoDialog(EmbeddedPage):
    def __init__(self, master: tk.Misc):
        super().__init__(master)
        self._owner = master.winfo_toplevel()
        self._started = 0.0
        self._full_log: list[str] = []
        self._runner = ProcessRunner(self, self._append, self._on_exit)
        self._preview_path: Path | None = None
        self._preview_busy = False
        self._preview_pending: Path | None = None
        self._preview_after = None
        self._closed = threading.Event()

        self.title("Create New Video")
        self.transient(master)

        self._build()

        size_dialog(self, master, 1000, 860)

        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda _e: self._close())

        _grab(self)
        self.topic_entry.focus_set()

    def _build(self) -> None:
        frame = ttk.Frame(self, padding=20)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(4, weight=1)
        frame.rowconfigure(9, weight=2)

        ttk.Label(
            frame, text="Create New Video", font=theme.font("Heading")
        ).grid(row=0, column=0, sticky="w", pady=(0, 10))

        ttk.Label(frame, text="Topic *").grid(row=1, column=0, sticky="w")
        topic_box = ttk.Frame(frame)
        topic_box.grid(row=2, column=0, sticky="ew", pady=(2, 10))
        topic_box.columnconfigure(0, weight=1)
        self.topic_entry = ttk.Entry(topic_box)
        self.topic_entry.grid(row=0, column=0, sticky="ew", ipady=6)
        ttk.Label(topic_box, text="Own Title (optional)").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.own_title_entry = ttk.Entry(topic_box)
        self.own_title_entry.grid(row=2, column=0, sticky="ew", pady=(2, 0), ipady=6)

        ttk.Label(frame, text="Outline / What to work on (optional)").grid(
            row=3, column=0, sticky="w"
        )
        outline_frame = ttk.Frame(frame)
        outline_frame.grid(row=4, column=0, sticky="nsew", pady=(2, 10))
        outline_frame.columnconfigure(0, weight=1)
        outline_frame.rowconfigure(0, weight=1)
        self.outline = tk.Text(
            outline_frame, height=3, width=60, wrap="word", font="TkDefaultFont"
        )
        outline_scroll = ttk.Scrollbar(outline_frame, orient="vertical", command=self.outline.yview)
        self.outline.configure(yscrollcommand=outline_scroll.set)
        self.outline.grid(row=0, column=0, sticky="nsew")
        outline_scroll.grid(row=0, column=1, sticky="ns")

        options = ttk.Frame(frame)
        options.grid(row=5, column=0, sticky="ew", pady=(0, 6))
        options.columnconfigure(1, weight=1)
        options.columnconfigure(3, weight=1)

        self._combos: list[ttk.Combobox] = []

        def combo(row: int, col: int, label: str, values, default: str) -> tk.StringVar:
            ttk.Label(options, text=label).grid(
                row=row, column=col * 2, sticky="w",
                padx=(0 if col == 0 else 16, 8), pady=4
            )
            var = tk.StringVar(value=default)
            box = ttk.Combobox(
                options, textvariable=var, values=list(values),
                state="readonly", width=14
            )
            box.grid(row=row, column=col * 2 + 1, sticky="ew", ipady=3)
            self._combos.append(box)
            return var

        voices = voice_names()
        self.duration_var = combo(
            0, 0, "Duration", [d[0] for d in DURATIONS], "5 minutes"
        )
        self.voice_var = combo(0, 1, "Voice", voices, "Christopher")
        self.style_var = combo(
            1, 0, "Style", [s[0] for s in STYLES], "Educational"
        )
        self.audience_var = combo(1, 1, "Audience", AUDIENCES, "General")
        self.tone_var = combo(
            2, 0, "Tone",
            [t[0] for t in TONES],
            "Auto",
        )

        preview = ttk.LabelFrame(options, text="Voice Preview", padding=(10, 6))
        preview.grid(row=3, column=0, columnspan=4, sticky="ew", pady=(6, 0))
        preview.columnconfigure(0, weight=1)
        self.preview_text = ttk.Entry(preview)
        self.preview_text.insert(0, PREVIEW_TEXT)
        self.preview_text.grid(row=0, column=0, sticky="ew", padx=(0, 8), ipady=3)
        self.preview_generate_button = ttk.Button(
            preview, text="Generate Preview", command=self._generate_preview,
            style="Action.TButton",
        )
        self.preview_generate_button.grid(row=0, column=1, padx=(0, 8))
        self.preview_play_button = ttk.Button(
            preview, text="Play Preview", command=self._play_preview,
            style="Action.TButton", state="disabled",
        )
        self.preview_play_button.grid(row=0, column=2)
        self.preview_status_var = tk.StringVar(value="")
        ttk.Label(
            preview, textvariable=self.preview_status_var, foreground=theme.TEXT_SECONDARY
        ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 0))

        script_frame = ttk.LabelFrame(frame, text="Script Source", padding=(10, 8))
        script_frame.grid(row=6, column=0, sticky="ew", pady=(4, 6))
        script_frame.columnconfigure(0, weight=1)

        ttk.Label(
            script_frame,
            text="Choose how the narration script will be supplied.",
            foreground=theme.TEXT_SECONDARY,
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))

        self.script_source_var = tk.StringVar(value="ai")

        self.ai_script_radio = ttk.Radiobutton(
            script_frame,
            text="Generate script with AI",
            variable=self.script_source_var,
            value="ai",
            command=self._update_script_source,
        )
        self.ai_script_radio.grid(row=1, column=0, sticky="w", pady=2)

        ttk.Label(
            script_frame,
            text="Uses the Topic and optional Outline to create the narration.",
            foreground=theme.TEXT_SECONDARY,
        ).grid(row=2, column=0, columnspan=2, sticky="w", padx=(24, 0))

        self.upload_script_radio = ttk.Radiobutton(
            script_frame,
            text="Use my own script",
            variable=self.script_source_var,
            value="file",
            command=self._update_script_source,
        )
        self.upload_script_radio.grid(row=3, column=0, sticky="w", pady=(8, 2))

        self.script_path_var = tk.StringVar(value="No script selected")
        self.script_path_label = ttk.Label(
            script_frame,
            textvariable=self.script_path_var,
            foreground=theme.TEXT_SECONDARY,
        )
        self.script_path_label.grid(
            row=4, column=0, sticky="ew", padx=(24, 8), pady=(0, 2)
        )

        script_buttons = ttk.Frame(script_frame)
        script_buttons.grid(row=4, column=1, sticky="e")

        self.script_button = ttk.Button(
            script_buttons,
            text="Upload Script",
            command=self._choose_script,
            width=16,
        )
        self.script_button.pack(side="left")

        self.clear_script_button = ttk.Button(
            script_buttons,
            text="Clear",
            command=self._clear_script,
            width=10,
        )
        self.clear_script_button.pack(side="left", padx=(6, 0))

        self.script_path: Path | None = None
        self._update_script_source()

        self.upload_var = tk.BooleanVar(value=False)
        publishing = ttk.LabelFrame(frame, text="Publishing", padding=(10, 4))
        publishing.grid(row=7, column=0, sticky="ew", pady=(4, 6))
        self.upload_check = ttk.Checkbutton(
            publishing, text="Upload after creation", variable=self.upload_var,
            command=self._on_upload_toggle,
        )
        self.upload_check.pack(anchor="w")
        self.publish_target = PublishTarget()
        self.target_selector = PublishTargetSelector(publishing, self.publish_target)
        self.thumbnail_choice = ThumbnailChoice()
        self.thumbnail_selector = ThumbnailSelector(publishing, self.thumbnail_choice)
        self.thumbnail_selector.pack(anchor="w", fill="x", pady=(4, 0))
        self.thumbnail_selector.set_enabled(False)

        self.status_var = tk.StringVar(value="")
        ttk.Label(
            frame, textvariable=self.status_var, justify="left", wraplength=560, foreground=theme.TEXT_SECONDARY
        ).grid(row=8, column=0, sticky="ew", pady=(0, 6))

        output_frame = ttk.Frame(frame)
        output_frame.grid(row=9, column=0, sticky="nsew")
        output_frame.columnconfigure(0, weight=1)
        output_frame.rowconfigure(0, weight=1)
        self.output = tk.Text(output_frame, height=5, width=70, wrap="word", state="disabled")
        scroll = ttk.Scrollbar(output_frame, orient="vertical", command=self.output.yview)
        self.output.configure(yscrollcommand=scroll.set)
        self.output.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")

        buttons = ttk.Frame(frame)
        buttons.grid(row=10, column=0, sticky="ew", pady=(10, 0))
        self.close_button = ttk.Button(
            buttons, text="Close", command=self._close, width=14, style="Action.TButton"
        )
        self.close_button.pack(side="right")
        self.generate_button = ttk.Button(
            buttons, text="Generate Video", command=self._start, width=18, style="Action.TButton"
        )
        self.generate_button.pack(side="right", padx=(0, 8))

    def _on_upload_toggle(self) -> None:
        upload = self.upload_var.get()
        self.thumbnail_selector.set_enabled(upload)
        if upload:
            self.target_selector.refresh()
            self.target_selector.pack(
                anchor="w", fill="x", pady=(4, 0), before=self.thumbnail_selector
            )
        else:
            self.target_selector.pack_forget()

    def _set_running(self, running: bool) -> None:
        self.generate_button.configure(state="disabled" if running else "normal")
        self.close_button.configure(text="Cancel" if running else "Close")
        self.topic_entry.configure(state="disabled" if running else "normal")
        self.own_title_entry.configure(state="disabled" if running else "normal")
        self.outline.configure(state="disabled" if running else "normal")
        self.upload_check.configure(state="disabled" if running else "normal")
        self.thumbnail_selector.set_enabled(not running and self.upload_var.get())
        self.target_selector.set_enabled(not running)
        self.ai_script_radio.configure(state="disabled" if running else "normal")
        self.upload_script_radio.configure(state="disabled" if running else "normal")

        if running:
            self.script_button.configure(state="disabled")
            self.clear_script_button.configure(state="disabled")
        else:
            self._update_script_source()

        for box in self._combos:
            box.configure(state="disabled" if running else "readonly")

        self.preview_text.configure(state="disabled" if running else "normal")
        self._update_preview_controls()

    def _update_preview_controls(self) -> None:
        idle = not self._preview_busy and not self._runner.running
        self.preview_generate_button.configure(state="normal" if idle else "disabled")
        playable = not self._preview_busy and self._preview_path is not None
        self.preview_play_button.configure(state="normal" if playable else "disabled")

    def _generate_preview(self) -> None:
        if self._preview_busy or self._runner.running:
            return
        text = self.preview_text.get().strip()
        if not text:
            messagebox.showwarning("Voice Preview", "Enter some text to preview.", parent=self)
            return

        voice = self.voice_var.get()
        output = Path(tempfile.mkdtemp(prefix=PREVIEW_DIR_PREFIX)) / "preview.mp3"
        closed = self._closed
        results: queue.Queue = queue.Queue()

        def work() -> None:
            error = None
            try:
                generate_voice_preview(text, voice, str(output))
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
            if closed.is_set():
                _remove_preview_dir(output)
                return
            results.put(error)

        self._preview_busy = True
        self._preview_pending = output
        self.preview_status_var.set("Generating preview...")
        self._update_preview_controls()
        threading.Thread(target=work, name="voice-preview", daemon=True).start()
        self._preview_after = self.after(150, self._poll_preview, results, output, voice)

    def _poll_preview(self, results: queue.Queue, output: Path, voice: str) -> None:
        self._preview_after = None
        try:
            error = results.get_nowait()
        except queue.Empty:
            self._preview_after = self.after(150, self._poll_preview, results, output, voice)
            return

        self._preview_busy = False
        self._preview_pending = None
        if error is None:
            _remove_preview_dir(self._preview_path)
            self._preview_path = output
            self.preview_status_var.set(f"Preview ready ({voice}).")
        else:
            _remove_preview_dir(output)
            self.preview_status_var.set(
                "Preview failed. Previous preview kept." if self._preview_path
                else "Preview failed."
            )
        self._update_preview_controls()
        if error is not None:
            messagebox.showerror(
                "Voice Preview",
                f"Could not generate the preview.\n\n{error[:300]}",
                parent=self,
            )

    def _play_preview(self) -> None:
        path = self._preview_path
        if path is None:
            return
        if not path.is_file():
            _remove_preview_dir(path)
            self._preview_path = None
            self.preview_status_var.set("Preview file is missing. Generate it again.")
            self._update_preview_controls()
            return
        open_path(path, self)

    def _choose_script(self) -> None:
        path = filedialog.askopenfilename(
            parent=self,
            title="Select Script",
            filetypes=[
                ("Text files", "*.txt"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return

        self.script_path = Path(path)
        self.script_path_var.set(self.script_path.name)

    def _clear_script(self) -> None:
        self.script_path = None
        self.script_path_var.set("No script selected")
        self._update_script_source()

    def _update_script_source(self) -> None:
        use_file = self.script_source_var.get() == "file"

        if use_file:
            self.script_button.configure(state="normal")
            self.clear_script_button.configure(
                state="normal" if self.script_path is not None else "disabled"
            )
            if self.script_path is None:
                self.script_path_var.set("No script selected")
        else:
            self.script_button.configure(state="disabled")
            self.clear_script_button.configure(state="disabled")
            self.script_path_var.set(
                "AI will generate the narration from the Topic and optional Outline."
            )

    def _append(self, text: str) -> None:
        self._full_log.append(text)
        self.output.configure(state="normal")
        self.output.insert("end", text)
        extra = int(self.output.index("end-1c").split(".")[0]) - MAX_OUTPUT_LINES
        if extra > 0:
            self.output.delete("1.0", f"{extra + 1}.0")
        self.output.see("end")
        self.output.configure(state="disabled")

    def _command(self) -> list[str]:
        topic = self.topic_entry.get().strip()
        outline = self.outline.get("1.0", "end").strip()
        duration = dict(DURATIONS)[self.duration_var.get()]
        style = dict(STYLES)[self.style_var.get()]
        tone = dict(TONES)[self.tone_var.get()]

        cmd = [
            sys.executable,
            "-m",
            "john_video_package",
            f"--topic={topic}",
            f"--voice={self.voice_var.get()}",
            f"--style={style}",
            f"--duration={duration}",
            f"--audience={self.audience_var.get().lower()}",
        ]

        own_title = " ".join(self.own_title_entry.get().split())
        if own_title:
            cmd.append(f"--title={own_title}")

        if outline:
            cmd.append(f"--outline={outline}")

        if self.script_source_var.get() == "file":
            if self.script_path is None:
                raise ValueError(
                    "Choose a script file or select Generate script with AI."
                )
            cmd.append(f"--script-file={self.script_path}")

        if tone != "auto":
            cmd.append(f"--tone={tone}")

        return cmd

    def _start(self) -> None:
        if self._runner.running:
            return
        if not self.topic_entry.get().strip():
            messagebox.showwarning("Create New Video", "Enter a topic.", parent=self)
            return

        if self.script_source_var.get() == "file" and self.script_path is None:
            messagebox.showwarning(
                "Script Required",
                "Choose a script file, or select Generate script with AI.",
                parent=self,
            )
            return

        if self.upload_var.get():
            problem = self.thumbnail_choice.problem()
            if problem:
                messagebox.showerror("Thumbnail", problem, parent=self)
                return

        cmd = self._command()
        echo = [
            f"--outline=<{len(a) - len('--outline=')} characters>" if a.startswith("--outline=") else a
            for a in cmd[1:]
        ]
        self._started = time.time()
        try:
            self._runner.start(cmd)
        except OSError as exc:
            self.status_var.set(f"Could not start the process ({type(exc).__name__}).")
            return

        self._full_log.clear()
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.configure(state="disabled")
        self._append("$ python " + " ".join(echo) + "\n")
        self.status_var.set("Generating. This can take several minutes.")
        self._set_running(True)

    def _on_exit(self, returncode: int, cancelled: bool) -> None:
        self._set_running(False)
        if cancelled:
            self.status_var.set("Stopped.")
            return
        if returncode != 0:
            self.status_var.set(f"Generation failed (exit code {returncode}). See the output above.")
            return

        assets = publisher.find_new_project(PROJECTS_ROOT, self._started - 2)
        if assets is None:
            self.status_var.set(
                "Generation reported success, but the output video could not be located "
                f"under {PROJECTS_ROOT}."
            )
            return

        try:
            log_dir = assets.project_dir / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            (log_dir / "gui_run.log").write_text("".join(self._full_log), encoding="utf-8")
        except OSError:
            pass
        _prune_run_logs(PROJECTS_ROOT)

        owner = self._owner
        upload = self.upload_var.get()
        choice = self.thumbnail_choice if upload else ThumbnailChoice()
        target = self.publish_target if upload else PublishTarget()
        self.destroy()
        try:
            ReviewDialog(
                owner,
                assets,
                publish_intent=upload,
                thumbnail_choice=choice,
                publish_target=target,
                show_log=True,
            )
        except Exception as exc:
            messagebox.showerror("Review", f"Could not open the review screen: {exc}", parent=owner)

    def is_busy(self) -> bool:
        return self._runner.running

    def _close(self) -> None:
        if not self._runner.running:
            self.destroy()
            return
        if not messagebox.askokcancel(
            "Create New Video",
            "Stop the running process? Work in progress will be interrupted.",
            parent=self,
        ):
            return
        self.status_var.set("Stopping...")
        self._runner.cancel()

    def destroy(self) -> None:
        self._closed.set()
        if self._preview_after is not None:
            try:
                self.after_cancel(self._preview_after)
            except tk.TclError:
                pass
            self._preview_after = None
        _remove_preview_dir(self._preview_path)
        _remove_preview_dir(self._preview_pending)
        self._preview_path = None
        self._preview_pending = None
        self._runner.terminate()
        super().destroy()


def _prune_run_logs(root: Path) -> None:
    cutoff = time.time() - LOG_RETENTION_DAYS * 86400
    try:
        for log_file in root.glob("*/logs/gui_run.log"):
            try:
                if log_file.stat().st_mtime < cutoff:
                    log_file.unlink()
            except OSError:
                continue
    except OSError:
        pass


class ReviewDialog(tk.Toplevel):
    def __init__(
        self,
        master: tk.Misc,
        assets: publisher.ProjectAssets,
        publish_intent: bool = False,
        heading: str = "VIDEO CREATED",
        thumbnail_choice: ThumbnailChoice | None = None,
        publish_target: PublishTarget | None = None,
        show_log: bool = False,
    ):
        super().__init__(master)
        self.assets = assets
        self._show_log = show_log
        self.choice = thumbnail_choice if thumbnail_choice is not None else ThumbnailChoice()
        self.target = publish_target if publish_target is not None else PublishTarget()
        self._busy = False
        self._thumb_source = None
        self._thumb_message = "Thumbnail unavailable"
        self._thumb_photo = None
        self._thumb_size = (0, 0)
        self._thumb_dir: Path | None = None

        self.title("Video Review")
        self.transient(master.winfo_toplevel())

        self._build(heading, publish_intent)

        size_dialog(self, master, 1000, 720)

        self.protocol("WM_DELETE_WINDOW", self._done)
        self.bind("<Escape>", lambda _e: self._done())

        _grab(self)
        (self.publish_button if publish_intent else self.done_button).focus_set()

    @property
    def active_thumbnail(self) -> Path | None:
        return self.choice.resolve(self.assets.thumbnail)

    def _load_thumbnail(self, path: Path | None, empty_message: str = "Thumbnail unavailable") -> None:
        self._thumb_source = None
        self._thumb_message = empty_message
        if path is None:
            return
        try:
            from PIL import Image
        except ImportError:
            self._thumb_message = "Thumbnail preview needs Pillow (pip install pillow)."
            return
        try:
            with Image.open(path) as img:
                self._thumb_source = img.convert("RGB")
        except Exception:
            self._thumb_message = "Thumbnail could not be loaded"

    def _build(self, heading: str, publish_intent: bool) -> None:
        # Fixed action bar is packed first so it always keeps its space;
        # everything above it scrolls when the window is short.
        buttons = ttk.Frame(self, padding=(16, 8, 16, 16))
        buttons.pack(side="bottom", fill="x")

        body = ttk.Frame(self)
        body.pack(side="top", fill="both", expand=True)
        self._scroll_canvas = tk.Canvas(
            body, highlightthickness=0, background=theme.APP_BACKGROUND,
            height=int(self.winfo_fpixels("180p")),  # small request => small minimum height
        )
        scrollbar = ttk.Scrollbar(body, orient="vertical", command=self._scroll_canvas.yview)
        self._scroll_canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self._scroll_canvas.pack(side="left", fill="both", expand=True)

        frame = ttk.Frame(self._scroll_canvas, padding=16)
        self._scroll_window = self._scroll_canvas.create_window((0, 0), window=frame, anchor="nw")

        def sync(_event=None) -> None:
            canvas = self._scroll_canvas
            req_w, req_h = frame.winfo_reqwidth(), frame.winfo_reqheight()
            canvas_w = canvas.winfo_width()
            width = canvas_w if canvas_w > 1 else req_w
            height = max(canvas.winfo_height(), req_h)
            canvas.itemconfigure(self._scroll_window, width=width, height=height)
            canvas.configure(scrollregion=(0, 0, width, height), width=req_w)

        frame.bind("<Configure>", sync)
        self._scroll_canvas.bind("<Configure>", sync)
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind(seq, self._on_scroll_wheel)

        frame.columnconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(2, weight=1)

        ttk.Label(frame, text=heading, font=theme.font("Heading")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 6)
        )
        if publish_intent:
            ttk.Label(
                frame,
                text=(
                    "You chose to upload after creation. Review the video and thumbnail, "
                    "then choose Publish to YouTube."
                ),
                wraplength=640,
                justify="left",
                foreground=theme.TEXT_SECONDARY,
            ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 8))

        video_box = ttk.LabelFrame(frame, text="Video", padding=12)
        video_box.grid(row=2, column=0, sticky="nsew", padx=(0, 8))
        video_box.columnconfigure(0, weight=1)
        video_box.rowconfigure(0, weight=1)
        video_inner = ttk.Frame(video_box)
        video_inner.grid(row=0, column=0)
        try:
            size_mb = self.assets.video.stat().st_size / (1024 * 1024)
            size_text = f"{size_mb:.1f} MB"
        except OSError:
            size_text = ""
        ttk.Label(video_inner, text=self.assets.video.name, font=theme.font("BodyStrong")).pack(pady=(0, 2))
        if size_text:
            ttk.Label(video_inner, text=size_text, foreground=theme.TEXT_SECONDARY).pack()
        self.open_button = ttk.Button(
            video_inner, text="Open Video", command=self._open_video, style="Action.TButton", width=18
        )
        self.open_button.pack(pady=(12, 4), ipady=6)
        ttk.Label(video_inner, text="Opens in your default video player.", foreground=theme.TEXT_SECONDARY).pack()

        thumb_box = ttk.LabelFrame(frame, text="Thumbnail", padding=8)
        thumb_box.grid(row=2, column=1, sticky="nsew", padx=(8, 0))
        thumb_box.columnconfigure(0, weight=1)
        thumb_box.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(
            thumb_box, width=320, height=180, background="#1e1e1e", highlightthickness=0
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.canvas.bind("<Configure>", lambda _e: self._render_thumbnail())
        self.thumb_selector = ThumbnailSelector(
            thumb_box, self.choice, on_change=self._refresh_thumbnail
        )
        self.thumb_selector.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        self.thumb_open_button = ttk.Button(
            thumb_box, text="Open Thumbnail", command=self._open_thumbnail, style="Action.TButton"
        )
        self.thumb_open_button.grid(row=2, column=0, pady=(8, 0))

        info = ttk.Frame(frame)
        info.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        info.columnconfigure(1, weight=1)
        rows = [
            ("Project", str(self.assets.project_dir)),
            ("Video", str(self.assets.video)),
        ]
        for i, (label, value) in enumerate(rows):
            ttk.Label(info, text=label).grid(row=i, column=0, sticky="w", padx=(0, 8), pady=2)
            var = tk.StringVar(value=value)
            ttk.Entry(info, textvariable=var, state="readonly").grid(row=i, column=1, sticky="ew", pady=2)
        ttk.Label(info, text="Thumbnail").grid(row=len(rows), column=0, sticky="w", padx=(0, 8), pady=2)
        self.thumb_info_var = tk.StringVar()
        ttk.Entry(info, textvariable=self.thumb_info_var, state="readonly").grid(
            row=len(rows), column=1, sticky="ew", pady=2
        )

        publishing = ttk.LabelFrame(frame, text="Publishing", padding=(10, 6))
        publishing.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        publishing.columnconfigure(0, weight=1)
        self.target_selector = PublishTargetSelector(publishing, self.target)
        self.target_selector.grid(row=0, column=0, sticky="ew")
        self._build_title_selector(publishing)

        self.status_var = tk.StringVar(value="")
        ttk.Label(frame, textvariable=self.status_var, wraplength=640, justify="left").grid(
            row=5, column=0, columnspan=2, sticky="ew", pady=(8, 0)
        )

        log_path = self.assets.project_dir / "logs" / "gui_run.log"
        if self._show_log and log_path.is_file():
            log_box = ttk.LabelFrame(frame, text=f"Run log (kept {LOG_RETENTION_DAYS} days)", padding=6)
            log_box.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(10, 0))
            log_box.columnconfigure(0, weight=1)
            log_text = tk.Text(log_box, height=8, wrap="none")
            log_scroll = ttk.Scrollbar(log_box, orient="vertical", command=log_text.yview)
            log_text.configure(yscrollcommand=log_scroll.set)
            log_text.grid(row=0, column=0, sticky="ew")
            log_scroll.grid(row=0, column=1, sticky="ns")
            try:
                tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-MAX_OUTPUT_LINES:]
            except OSError:
                tail = []
            log_text.insert("1.0", "\n".join(tail))
            log_text.see("end")
            log_text.configure(state="disabled")

        # Action bar (created at the top of this method, outside the scroll area).
        self.done_button = ttk.Button(
            buttons, text="Done", command=self._done, width=14, style="Action.TButton"
        )
        self.done_button.pack(side="right")
        self.publish_button = ttk.Button(
            buttons, text="Publish to YouTube", command=self._publish, width=22, style="Action.TButton"
        )
        self.publish_button.pack(side="right", padx=(0, 8))
        self.log_button = ttk.Button(
            buttons, text="Open Run Log", command=self._open_run_log, width=16, style="Action.TButton"
        )
        self.log_button.pack(side="left")
        if not log_path.is_file():
            self.log_button.state(["disabled"])

        self._refresh_thumbnail()
        self.update_idletasks()
        sync()

    def _on_scroll_wheel(self, event) -> None:
        if isinstance(event.widget, (tk.Text, ttk.Combobox)):
            return  # the run-log box and dropdowns handle their own wheel
        canvas = self._scroll_canvas
        if canvas.yview() == (0.0, 1.0):
            return  # everything fits
        if getattr(event, "num", None) == 4:
            units = -1
        elif getattr(event, "num", None) == 5:
            units = 1
        elif sys.platform == "darwin":
            units = -int(event.delta)
        else:
            units = -int(event.delta / 120)
        if units:
            canvas.yview_scroll(units, "units")

    def _refresh_thumbnail(self) -> None:
        external = self.choice.mode == "external"
        active = self.active_thumbnail
        if external and active is None:
            self._load_thumbnail(None, "No external thumbnail selected")
        else:
            self._load_thumbnail(active)
        self._thumb_size = (0, 0)
        self._render_thumbnail()

        if active is not None:
            self.thumb_info_var.set(str(active))
        else:
            self.thumb_info_var.set("none selected" if external else "not generated")
        self.thumb_open_button.configure(state="normal" if active is not None else "disabled")

    def _render_thumbnail(self) -> None:
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if width < 20 or height < 20:
            return
        if self._thumb_source is None:
            if self._thumb_size != (-1, -1):
                self.canvas.delete("all")
                self.canvas.create_text(
                    width // 2, height // 2, text=self._thumb_message, fill="#dddddd",
                    width=max(width - 20, 40), justify="center",
                )
            return
        if (width, height) == self._thumb_size:
            return

        from PIL import Image

        src = self._thumb_source
        scale = min(width / src.width, height / src.height, 1.0)
        size = (max(int(src.width * scale), 1), max(int(src.height * scale), 1))
        resample = getattr(Image, "Resampling", Image).LANCZOS
        buffer = io.BytesIO()
        src.resize(size, resample).save(buffer, format="PNG")
        try:
            self._thumb_photo = tk.PhotoImage(data=base64.b64encode(buffer.getvalue()).decode("ascii"))
        except tk.TclError:
            self._thumb_source = None
            self._thumb_message = "Thumbnail could not be displayed"
            self._render_thumbnail()
            return
        self._thumb_size = (width, height)
        self.canvas.delete("all")
        self.canvas.create_image(width // 2, height // 2, image=self._thumb_photo)

    def _open_video(self) -> None:
        open_path(self.assets.video, self)

    def _open_run_log(self) -> None:
        open_path(self.assets.project_dir / "logs" / "gui_run.log", self)

    def _open_thumbnail(self) -> None:
        active = self.active_thumbnail
        if active is not None:
            open_path(active, self)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        self.publish_button.configure(state=state)
        self.done_button.configure(state=state)
        self.target_selector.set_enabled(not busy)

    def _build_title_selector(self, parent) -> None:
        meta = self.assets.metadata
        ai = [str(t).strip() for t in (meta.get("titles") or []) if str(t).strip()]
        if not ai and str(meta.get("title") or "").strip():
            ai = [str(meta["title"]).strip()]
        own = str(meta.get("own_title") or "").strip()
        self._ai_titles = ai
        box = ttk.Frame(parent)
        box.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        box.columnconfigure(1, weight=1)
        ttk.Label(box, text="Title selection").grid(row=0, column=0, columnspan=3, sticky="w")
        self.title_choice_var = tk.StringVar(value="own" if own or not ai else "0")
        for i, text in enumerate(ai):
            kind = "Recommended" if i == 0 else "Alternative"
            ttk.Radiobutton(
                box, text=f"AI — {kind}: {text}", variable=self.title_choice_var, value=str(i)
            ).grid(row=i + 1, column=0, columnspan=3, sticky="w")
        row = len(ai) + 1
        ttk.Radiobutton(
            box, text="Use my own title", variable=self.title_choice_var, value="own"
        ).grid(row=row, column=0, columnspan=3, sticky="w")
        self.own_title_var = tk.StringVar(value=own)
        self.own_title_entry = ttk.Entry(
            box, textvariable=self.own_title_var, state="readonly" if own else "normal"
        )
        self.own_title_entry.grid(row=row + 1, column=0, columnspan=2, sticky="ew", padx=(20, 6))
        self.own_title_entry.bind("<KeyRelease>", lambda _e: self.title_choice_var.set("own"))
        ttk.Button(box, text="Edit", command=self._edit_own_title).grid(row=row + 1, column=2)

    def _edit_own_title(self) -> None:
        self.title_choice_var.set("own")
        self.own_title_entry.configure(state="normal")
        self.own_title_entry.focus_set()
        self.own_title_entry.icursor("end")

    def _selected_title(self) -> str:
        choice = self.title_choice_var.get()
        if choice == "own":
            return " ".join(self.own_title_var.get().split())
        return self._ai_titles[int(choice)]

    def _publish(self) -> None:
        if self._busy:
            return
        problem = self.choice.problem()
        if problem:
            messagebox.showerror("Thumbnail", problem, parent=self)
            return
        problem = self.target.problem()
        if problem:
            messagebox.showerror(f"Publish to {self.target.platform}", problem, parent=self)
            return
        final_title = self._selected_title()
        if not final_title:
            messagebox.showerror("Title", "Enter a title or select an AI title.", parent=self)
            return
        if len(final_title) > 60 and not messagebox.askokcancel(
            "Title length",
            f"This title is {len(final_title)} characters. The uploader shortens titles "
            "over 60 characters to 57 plus '...'. Continue?",
            parent=self,
        ):
            return
        slug = self.target.account
        if not messagebox.askokcancel(
            f"Publish to {self.target.platform}",
            f"Publish '{final_title}' to {account_label(slug)} as a public video?",
            parent=self,
        ):
            return

        self._set_busy(True)
        self.status_var.set(
            f"Publishing to {account_label(slug)}. "
            "A browser window may open if authorisation is required."
        )
        assets = dataclasses.replace(
            self.assets, metadata={**self.assets.metadata, "title": final_title}
        )
        thumbnail = self.active_thumbnail
        external = self.choice.mode == "external"
        if external and self._thumb_dir is None:
            self._thumb_dir = Path(tempfile.mkdtemp(prefix="john_video_thumb_"))
        workdir = self._thumb_dir

        def job() -> publisher.PublishResult:
            upload_thumbnail = thumbnail
            if external:
                try:
                    upload_thumbnail = prepare_upload_thumbnail(thumbnail, workdir)
                except Exception as exc:
                    return publisher.PublishResult(False, f"Thumbnail problem: {exc}")
            return publisher.publish(dataclasses.replace(assets, thumbnail=upload_thumbnail), slug)

        results: queue.Queue = queue.Queue()
        threading.Thread(
            target=lambda: results.put(job()), name="youtube-publish", daemon=True
        ).start()
        self.after(200, self._poll_publish, results)

    def _poll_publish(self, results: queue.Queue) -> None:
        try:
            result = results.get_nowait()
        except queue.Empty:
            if self.winfo_exists():
                self.after(200, self._poll_publish, results)
            return

        self._set_busy(False)
        self.status_var.set(result.message)
        if result.ok:
            self.publish_button.configure(text="Published", state="disabled")
            if result.video_id:
                url = f"https://youtube.com/watch?v={result.video_id}"
                link = ttk.Label(
                    self.publish_button.master, text=url, foreground=theme.ACCENT_TEXT, cursor="hand2"
                )
                link.pack(side="left")
                link.bind("<Button-1>", lambda _e: webbrowser.open(url))
            messagebox.showinfo("Publish to YouTube", result.message, parent=self)
        else:
            messagebox.showerror("Publish to YouTube", result.message, parent=self)

    def _done(self) -> None:
        if self._busy:
            messagebox.showinfo("Publish to YouTube", "Publishing is still running.", parent=self)
            return
        self.destroy()

    def destroy(self) -> None:
        if self._thumb_dir is not None:
            shutil.rmtree(self._thumb_dir, ignore_errors=True)
            self._thumb_dir = None
        super().destroy()


class PublishExistingDialog(EmbeddedPage):
    def __init__(self, master: tk.Misc):
        super().__init__(master)
        self._projects: dict[str, publisher.ProjectAssets] = {}

        self.title("Publish Existing Video")
        self.transient(master)

        self._build()
        self.refresh()

        size_dialog(self, master, 920, 620)
        self.bind("<Escape>", lambda _e: self.destroy())
        _grab(self)
        self.tree.focus_set()

    def _build(self) -> None:
        frame = ttk.Frame(self, padding=20)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(1, weight=1)

        ttk.Label(
            frame, text="Publish Existing Video", font=theme.font("Heading")
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))

        tree_frame = ttk.Frame(frame)
        tree_frame.grid(row=1, column=0, sticky="nsew")
        tree_frame.columnconfigure(0, weight=1)
        tree_frame.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            tree_frame, columns=("created", "topic"), show="headings", selectmode="browse", height=10
        )
        self.tree.heading("created", text="Created")
        self.tree.heading("topic", text="Topic")
        self.tree.column("created", width=160, stretch=False)
        self.tree.column("topic", width=440, stretch=True)
        scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<Double-1>", lambda _e: self._review())
        self.tree.bind("<Return>", lambda _e: self._review())

        self.status_var = tk.StringVar(value="")
        ttk.Label(frame, textvariable=self.status_var, wraplength=600, justify="left", foreground=theme.TEXT_SECONDARY).grid(
            row=2, column=0, sticky="ew", pady=(6, 0)
        )

        buttons = ttk.Frame(frame)
        buttons.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        ttk.Button(buttons, text="Close", command=self.destroy, width=12, style="Action.TButton").pack(side="right")
        ttk.Button(
            buttons, text="Review and Publish", command=self._review, width=20, style="Action.TButton"
        ).pack(side="right", padx=(0, 8))
        ttk.Button(buttons, text="Browse...", command=self._browse, width=12, style="Action.TButton").pack(side="left")
        ttk.Button(buttons, text="Refresh", command=self.refresh, width=12, style="Action.TButton").pack(side="left", padx=(8, 0))

    @staticmethod
    def _created_text(assets: publisher.ProjectAssets) -> str:
        if assets.created_at:
            return assets.created_at[:19].replace("T", " ")
        try:
            return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(assets.video.stat().st_mtime))
        except OSError:
            return ""

    def _insert(self, assets: publisher.ProjectAssets, index="end") -> str:
        iid = self.tree.insert(
            "", index, values=(self._created_text(assets), assets.topic)
        )
        self._projects[iid] = assets
        return iid

    def refresh(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self._projects.clear()
        for assets in publisher.list_projects(PROJECTS_ROOT):
            self._insert(assets)
        if self._projects:
            self.status_var.set("Select a video, then choose Review and Publish.")
            first = self.tree.get_children()[0]
            self.tree.selection_set(first)
            self.tree.focus(first)
        else:
            self.status_var.set(
                f"No generated videos found under {PROJECTS_ROOT}. Use Browse... to pick a project folder."
            )

    def _browse(self) -> None:
        initial = PROJECTS_ROOT if PROJECTS_ROOT.is_dir() else PROJECT_ROOT
        chosen = filedialog.askdirectory(
            parent=self, initialdir=str(initial), title="Select a project folder"
        )
        if not chosen:
            return
        assets = publisher.load_project(chosen)
        if assets is None:
            messagebox.showwarning(
                "Publish Existing Video",
                "No output/final_video.mp4 was found in that folder.",
                parent=self,
            )
            return
        iid = self._insert(assets, index=0)
        self.tree.selection_set(iid)
        self.tree.focus(iid)
        self.tree.see(iid)

    def _review(self) -> None:
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("Publish Existing Video", "Select a video first.", parent=self)
            return
        assets = self._projects.get(selection[0])
        if assets is None:
            return
        review = ReviewDialog(self, assets, heading="REVIEW VIDEO")
        self.wait_window(review)
        try:
            self.grab_set()
        except tk.TclError:
            pass