from __future__ import annotations

import json
import os
import queue
import signal
import subprocess
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk

from john_video_package.config.app_paths import data_root, is_frozen, use_data_root
from john_video_package.config.provider_registry import (
    ProviderDefinition,
    get_provider,
)
from john_video_package.config.provider_status import get_provider_status
from john_video_package.gui import theme
from john_video_package.gui.credentials import (
    credential_file,
    credential_is_set,
    save_credentials,
)
# Registered providers not shown in the Credentials MVP. Remove a name to show it again.
HIDDEN_PROVIDERS = {"Hugging Face", "Rumble", "Discord", "Email"}

# Providers that must be configured before first-run setup counts as complete.
# Empty means: at least one visible provider that takes credentials.
REQUIRED_PROVIDERS: set[str] = set()

# Project website shown by "Visit Website" (interim: the YouTube channel).
WEBSITE_URL = "https://www.youtube.com/channel/UCrkSX51PwkEGex-YERB6RPA"

# Base font size for the theme (theme.apply_theme). Ctrl +/- zoom scales from here.
BASE_FONT_SIZE = 18

# Max content width in points (scaled by zoom); wider windows get side margins.
MAX_CONTENT_WIDTH_PT = 800

# Directory that contains the john_video_package folder (gui/app.py -> root).
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def apply_large_fonts(root: tk.Misc, size: int = BASE_FONT_SIZE) -> tkfont.Font:
    """
    Size the shared named Tk fonts.

    Widget colours and ttk fonts now come from theme.apply_theme(); this only
    keeps classic-Tk defaults (dialogs, Text, Listbox, menus) in step with
    BASE_FONT_SIZE. It no longer touches ttk styles, which would override the
    theme.
    """
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        try:
            tkfont.nametofont(name, root=root).configure(size=size)
        except tk.TclError:
            pass
    try:
        tkfont.nametofont("TkFixedFont", root=root).configure(size=max(size - 1, 8))
    except tk.TclError:
        pass
    return tkfont.nametofont("TkDefaultFont", root=root)


DEFAULT_ZOOM = 1.25
ZOOM_STEP = 0.1
ZOOM_RANGE = (0.8, 2.2)


def _toplevels(widget: tk.Misc):
    for child in widget.winfo_children():
        if isinstance(child, tk.Toplevel):
            yield child
        yield from _toplevels(child)


def _fit_window(win: tk.Misc, update_min: bool) -> None:
    win.update_idletasks()
    max_w, max_h = win.winfo_screenwidth() - 80, win.winfo_screenheight() - 140
    req_w, req_h = min(win.winfo_reqwidth(), max_w), min(win.winfo_reqheight(), max_h)
    if update_min:
        win.minsize(req_w, req_h)
    width, height = win.winfo_width(), win.winfo_height()
    if width < req_w or height < req_h:
        win.geometry(f"{max(width, req_w)}x{max(height, req_h)}")


def set_zoom(root: tk.Tk, factor: float) -> None:
    if not hasattr(root, "_base_scaling"):
        root._base_scaling = float(root.tk.call("tk", "scaling"))
    root._zoom = round(max(ZOOM_RANGE[0], min(ZOOM_RANGE[1], factor)), 2)
    root.tk.call("tk", "scaling", root._base_scaling * root._zoom)
    theme.refresh_metrics(root)
    _fit_window(root, update_min=False)
    app = getattr(root, "_app", None)
    if app is not None:
        app._apply_width()
    for win in list(_toplevels(root)):
        _fit_window(win, update_min=True)


def _toggle_maximize(event) -> None:
    win = event.widget.winfo_toplevel()
    try:
        win.attributes("-zoomed", not win.attributes("-zoomed"))
    except tk.TclError:
        try:
            win.attributes("-fullscreen", not win.attributes("-fullscreen"))
        except tk.TclError:
            pass


def bind_window_keys(root: tk.Tk) -> None:
    def adjust(delta: float) -> None:
        set_zoom(root, getattr(root, "_zoom", 1.0) + delta)

    for seq in ("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"):
        root.bind_all(seq, lambda _e: adjust(ZOOM_STEP))
    for seq in ("<Control-minus>", "<Control-KP_Subtract>"):
        root.bind_all(seq, lambda _e: adjust(-ZOOM_STEP))
    root.bind_all("<Control-Key-0>", lambda _e: set_zoom(root, DEFAULT_ZOOM))
    root.bind_all("<F11>", _toggle_maximize)


class EmbeddedPage(ttk.Frame):
    """
    A workspace page that reuses dialog code written for tk.Toplevel.

    Window-manager calls the dialogs make (title, transient, geometry, grab...)
    are inert here; destroy() hands control back through `on_close`.
    """

    on_close = None

    def title(self, *_a, **_k): return ""
    def transient(self, *_a, **_k): return None
    def protocol(self, *_a, **_k): return None
    def minsize(self, *_a, **_k): return None
    def resizable(self, *_a, **_k): return None
    def geometry(self, *_a, **_k): return ""
    def grab_set(self): return None
    def wait_visibility(self, window=None): return None

    def destroy(self) -> None:
        callback, self.on_close = self.on_close, None
        super().destroy()
        if callback is not None:
            callback()


class CredentialDialog(tk.Toplevel):
    """
    Edit the credentials of one provider.

    - One entry per required variable, built from provider.fields().
    - Secret fields are masked; non-secret settings (host, port, addresses)
      are shown as typed.
    - Existing values are NEVER read back into the form. A blank field means
      "keep the current value"; only non-blank fields are written.
    """

    def __init__(self, master: tk.Misc, provider: ProviderDefinition, on_saved=None):
        super().__init__(master)
        self.provider = provider
        self.on_saved = on_saved
        self.entries: dict[str, ttk.Entry] = {}
        self._wrapping: list[ttk.Label] = []

        self.title(f"Configure {provider.name}")
        self.transient(master)

        self._build()

        self.update_idletasks()
        self.minsize(self.winfo_reqwidth(), self.winfo_reqheight())
        self.resizable(True, False)  # width only: height follows content
        self._center_over(master)

        self.bind("<Return>", lambda _e: self.save())
        self.bind("<Escape>", lambda _e: self.destroy())

        try:
            self.wait_visibility()  # grab_set fails on X11 if not yet viewable
            self.grab_set()
        except tk.TclError:
            pass

        first = next(iter(self.entries.values()), None)
        if first is not None:
            first.focus_set()

    # ---- construction -------------------------------------------------

    def _intro_text(self) -> str:
        provider = self.provider
        keep = "Existing values are never displayed. Leave a field blank to keep its current value."
        if provider.any_credential:
            return f"Provide at least one of the credentials below; any one is enough. {keep}"
        if provider.credential_type == "local":
            return f"These are local settings, not an API key. {keep}"
        return f"Enter the credential values. {keep}"

    def _wrapped(self, parent, text: str, **kwargs) -> ttk.Label:
        label = ttk.Label(parent, text=text, justify="left", wraplength=520, **kwargs)
        self._wrapping.append(label)
        return label

    def _build(self) -> None:
        provider = self.provider

        frame = ttk.Frame(self, padding=20)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.bind("<Configure>", self._on_frame_configure)

        row = 0
        ttk.Label(
            frame,
            text=provider.name,
            style="Heading.TLabel",
        ).grid(row=row, column=0, sticky="w")
        row += 1

        self._wrapped(frame, self._intro_text(), style="Secondary.TLabel").grid(
            row=row, column=0, sticky="ew", pady=(5, 8)
        )
        row += 1

        if provider.credential_url:
            link = ttk.Label(
                frame,
                text=provider.credential_url_label or "Get credentials",
                style="Link.TLabel",
                cursor="hand2",
                padding=(0, 8),
                takefocus=True,
            )
            link.grid(row=row, column=0, sticky="w", pady=(0, 6))
            link.bind("<Button-1>", lambda _e: self.open_link())
            link.bind("<Return>", lambda _e: (self.open_link(), "break")[1])
            link.bind("<space>", lambda _e: self.open_link())
            self.link_label = link
            row += 1

        for field in provider.fields():
            title = (
                field.label
                if field.label == field.env_var
                else f"{field.label}  ({field.env_var})"
            )
            ttk.Label(frame, text=title).grid(row=row, column=0, sticky="w")
            row += 1

            entry = ttk.Entry(frame, show="*" if field.secret else "")
            entry.grid(row=row, column=0, sticky="ew", pady=(2, 2), ipady=2)
            self.entries[field.env_var] = entry
            row += 1

            state = "Currently set" if credential_is_set(field.env_var) else "Not set"
            note = f"{state}." + (f" {field.hint}" if field.hint else "")
            self._wrapped(frame, note, style="Secondary.TLabel").grid(
                row=row, column=0, sticky="ew", pady=(0, 10)
            )
            row += 1

        buttons = ttk.Frame(frame)
        buttons.grid(row=row, column=0, sticky="ew", pady=(8, 0))

        ttk.Button(
            buttons,
            text="Cancel",
            command=self.destroy,
            width=10,
            style="Secondary.TButton",
        ).pack(side="right")
        ttk.Button(
            buttons,
            text="Save",
            command=self.save,
            width=10,
            style="Primary.TButton",
        ).pack(side="right", padx=(0, 8))

    def _on_frame_configure(self, event) -> None:
        wrap = max(200, event.width - 40)  # 20px padding on each side
        for label in self._wrapping:
            label.configure(wraplength=wrap)

    def _center_over(self, master: tk.Misc) -> None:
        try:
            width, height = self.winfo_reqwidth(), self.winfo_reqheight()
            x = master.winfo_rootx() + (master.winfo_width() - width) // 2
            y = master.winfo_rooty() + (master.winfo_height() - height) // 3
            self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        except tk.TclError:
            pass

    # ---- actions ------------------------------------------------------

    def open_link(self) -> None:
        url = self.provider.credential_url
        if not url or not url.startswith("https://"):
            return
        try:
            opened = webbrowser.open(url)
        except Exception:
            opened = False
        if not opened:
            messagebox.showinfo(
                "Open in browser",
                f"Could not open a browser automatically.\n\nOpen this page manually:\n{url}",
                parent=self,
            )

    def _validate(self, values: dict[str, str]) -> str | None:
        for field in self.provider.fields():
            value = values.get(field.env_var)
            if value is None:
                continue
            if field.kind == "port":
                if not value.isdigit() or not (1 <= int(value) <= 65535):
                    return f"{field.label} must be a number between 1 and 65535."
        return None

    def save(self) -> None:
        values = {
            name: entry.get().strip()
            for name, entry in self.entries.items()
            if entry.get().strip()
        }

        if not values:
            messagebox.showwarning(
                "No value entered",
                "Enter at least one credential value.",
                parent=self,
            )
            return

        problem = self._validate(values)
        if problem:
            messagebox.showwarning("Invalid value", problem, parent=self)
            return

        try:
            path = save_credentials(values)
        except Exception as exc:
            messagebox.showerror("Save failed", str(exc), parent=self)
            return

        self.destroy()
        if self.on_saved:
            self.on_saved(self.provider, path)


class _YouTubeAccountsUI:
    """List YouTube accounts, add one through the existing OAuth flow, or remove one."""

    def __init__(self, master: tk.Misc, on_changed=None):
        from john_video_package.services.publishing import accounts

        super().__init__(master)
        self.svc = accounts
        self.on_changed = on_changed
        self._results: queue.Queue = queue.Queue()
        self._busy = False
        self._poll_id = None
        self._remove_buttons: list[ttk.Button] = []

        self.title("YouTube Accounts")
        self.transient(master)

        self._build()
        self.refresh()
        self._set_busy(self.svc.is_connecting())

        self.update_idletasks()
        self.minsize(self.winfo_reqwidth(), self.winfo_reqheight())
        self.resizable(True, False)
        CredentialDialog._center_over(self, master)

        self.bind("<Escape>", lambda _e: self.destroy())

        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass

        self.add_button.focus_set()
        self._poll_id = self.after(300, self._poll)

    def _build(self) -> None:
        frame = ttk.Frame(self, padding=20)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)

        ttk.Label(
            frame,
            text="YouTube Accounts",
            style="Heading.TLabel",
        ).grid(row=0, column=0, sticky="w")

        ttk.Label(
            frame,
            text="Adding an account opens Google sign-in in your browser.",
            justify="left",
            wraplength=460,
            style="Secondary.TLabel",
        ).grid(row=1, column=0, sticky="ew", pady=(5, 8))

        self.list_frame = ttk.Frame(frame)
        self.list_frame.grid(row=2, column=0, sticky="ew", pady=(4, 8))
        self.list_frame.columnconfigure(0, weight=1)

        self.hint = ttk.Label(
            frame, text="", justify="left", wraplength=460, style="Secondary.TLabel"
        )
        self.hint.grid(row=3, column=0, sticky="ew")

        buttons = ttk.Frame(frame)
        buttons.grid(row=4, column=0, sticky="ew", pady=(8, 0))

        ttk.Button(
            buttons,
            text="Close",
            command=self.destroy,
            width=10,
            style="Secondary.TButton",
        ).pack(side="right")
        self.add_button = ttk.Button(
            buttons,
            text="+ Add YouTube Account",
            command=self._add,
            width=22,
            style="Primary.TButton",
        )
        self.add_button.pack(side="right", padx=(0, 8))

    def refresh(self) -> None:
        for child in self.list_frame.winfo_children():
            child.destroy()
        self._remove_buttons = []

        try:
            rows = self.svc.list_status()
        except Exception:
            ttk.Label(
                self.list_frame,
                text="Could not read the account list.",
                style="Error.TLabel",
            ).grid(
                row=0, column=0, sticky="w"
            )
            return

        for index, (slug, connected) in enumerate(rows):
            ttk.Label(self.list_frame, text=slug).grid(
                row=index, column=0, sticky="w", pady=4
            )
            ttk.Label(
                self.list_frame,
                text="connected" if connected else "not connected",
                style="Success.TLabel" if connected else "Muted.TLabel",
            ).grid(row=index, column=1, sticky="e", padx=(16, 0), pady=4)
            if connected:
                button = ttk.Button(
                    self.list_frame,
                    text="Remove",
                    command=lambda s=slug: self._remove(s),
                    width=10,
                    style="Danger.TButton",
                    state="disabled" if self._busy else "normal",
                )
                button.grid(row=index, column=2, padx=(12, 0), pady=2)
                self._remove_buttons.append(button)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.add_button.configure(state="disabled" if busy else "normal")
        for button in self._remove_buttons:
            button.configure(state="disabled" if busy else "normal")
        self.hint.configure(
            text="Waiting for Google sign-in in your browser..." if busy else ""
        )

    def _add(self) -> None:
        if self._busy:
            return

        name = simpledialog.askstring(
            "Add YouTube Account",
            "Local account name (for example: Easy Medics Daily):",
            parent=self,
        )
        if not name or not name.strip():
            return

        try:
            slug = self.svc.normalize_account_name(name)
        except ValueError as exc:
            messagebox.showwarning("Invalid name", str(exc), parent=self)
            return

        if slug in self.svc.connected_accounts():
            messagebox.showinfo(
                "YouTube Accounts", f"'{slug}' is already connected.", parent=self
            )
            return

        if not messagebox.askokcancel(
            "Add YouTube Account",
            f"Account name: {slug}\n\nGoogle sign-in will open in your browser.",
            parent=self,
        ):
            return

        if not self.svc.connect_account_async(slug, self._results.put):
            messagebox.showinfo(
                "YouTube Accounts",
                "Another YouTube sign-in is already in progress.",
                parent=self,
            )
        self._set_busy(True)

    def _remove(self, slug: str) -> None:
        if self._busy:
            return

        if not messagebox.askokcancel(
            "Remove YouTube Account",
            f"Remove '{slug}'?\n\n"
            "This will remove this account from john_video and delete its "
            "locally stored credentials.\n\n"
            "Your YouTube channel will NOT be deleted.",
            icon="warning",
            default="cancel",
            parent=self,
        ):
            return

        result = self.svc.remove_account(slug)
        self.refresh()
        if self.on_changed:
            self.on_changed()
        if result.ok:
            messagebox.showinfo("YouTube Accounts", result.message, parent=self)
        else:
            messagebox.showerror("YouTube Accounts", result.message, parent=self)

    def _poll(self) -> None:
        try:
            result = self._results.get_nowait()
        except queue.Empty:
            result = None

        if result is not None:
            self._set_busy(False)
            self.refresh()
            if result.ok:
                messagebox.showinfo("YouTube Accounts", result.message, parent=self)
                if self.on_changed:
                    self.on_changed()
            else:
                messagebox.showerror("YouTube Accounts", result.message, parent=self)
        elif self._busy != self.svc.is_connecting():
            self._set_busy(self.svc.is_connecting())
            self.refresh()

        if self.winfo_exists():
            self._poll_id = self.after(300, self._poll)

    def destroy(self) -> None:
        if self._poll_id is not None:
            try:
                self.after_cancel(self._poll_id)
            except tk.TclError:
                pass
        super().destroy()


class YouTubeAccountsDialog(_YouTubeAccountsUI, tk.Toplevel):
    """Dialog form (used from inside other dialogs)."""


class YouTubeAccountsPage(_YouTubeAccountsUI, EmbeddedPage):
    """Same screen, embedded in the studio workspace."""


class PublishDialog(tk.Toplevel):
    """Run the existing CLI (--topic --upload --account) as a subprocess."""

    _MAX_LINES = 2000

    def __init__(self, master: tk.Misc):
        from john_video_package.services.publishing import accounts

        super().__init__(master)
        self.svc = accounts
        self._lines: queue.Queue = queue.Queue()
        self._proc: subprocess.Popen | None = None
        self._cancelled = False
        self._poll_id = None
        self._kill_id = None

        self.title("Publish to YouTube")
        self.transient(master)

        self._build()
        self._load_accounts()

        self.update_idletasks()
        self.minsize(self.winfo_reqwidth(), self.winfo_reqheight())
        CredentialDialog._center_over(self, master)

        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda _e: self._cancel())

        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass

        self.topic_entry.focus_set()
        self._poll_id = self.after(100, self._poll)

    def _build(self) -> None:
        frame = ttk.Frame(self, padding=20)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(6, weight=1)

        ttk.Label(
            frame,
            text="Publish to YouTube",
            style="Heading.TLabel",
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))

        ttk.Label(frame, text="Topic").grid(row=1, column=0, sticky="w")
        self.topic_entry = ttk.Entry(frame)
        self.topic_entry.grid(row=2, column=0, sticky="ew", pady=(2, 10), ipady=2)

        ttk.Label(frame, text="YouTube account").grid(row=3, column=0, sticky="w")
        self.account_var = tk.StringVar()
        self.account_box = ttk.Combobox(
            frame, textvariable=self.account_var, state="readonly"
        )
        self.account_box.grid(row=4, column=0, sticky="ew", pady=(2, 10), ipady=2)

        self.status_var = tk.StringVar(value="")
        ttk.Label(
            frame,
            textvariable=self.status_var,
            justify="left",
            wraplength=560,
            style="Secondary.TLabel",
        ).grid(row=5, column=0, sticky="ew", pady=(0, 6))

        output_frame = ttk.Frame(frame)
        output_frame.grid(row=6, column=0, sticky="nsew")
        output_frame.columnconfigure(0, weight=1)
        output_frame.rowconfigure(0, weight=1)

        self.output = tk.Text(
            output_frame, height=12, width=70, wrap="word", state="disabled",
            font="TkFixedFont",
        )
        scroll = ttk.Scrollbar(output_frame, orient="vertical", command=self.output.yview)
        self.output.configure(yscrollcommand=scroll.set)
        self.output.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")

        buttons = ttk.Frame(frame)
        buttons.grid(row=7, column=0, sticky="ew", pady=(10, 0))

        ttk.Button(
            buttons,
            text="Cancel",
            command=self._cancel,
            width=10,
            style="Secondary.TButton",
        ).pack(side="right")
        self.start_button = ttk.Button(
            buttons,
            text="Start",
            command=self._start,
            width=10,
            style="Primary.TButton",
        )
        self.start_button.pack(side="right", padx=(0, 8))

    def _load_accounts(self) -> None:
        try:
            slugs = self.svc.connected_accounts()
        except Exception:
            slugs = []

        self.account_box.configure(values=slugs)
        self.account_var.set("")  # no default: the channel must be chosen explicitly
        if not slugs:
            self.start_button.configure(state="disabled")
            self.status_var.set(
                "No connected YouTube accounts. Add one under YouTube > Manage first."
            )

    def _set_running(self, running: bool) -> None:
        self.start_button.configure(state="disabled" if running else "normal")
        self.topic_entry.configure(state="disabled" if running else "normal")
        self.account_box.configure(state="disabled" if running else "readonly")

    def _append(self, text: str) -> None:
        self.output.configure(state="normal")
        self.output.insert("end", text)
        extra = int(self.output.index("end-1c").split(".")[0]) - self._MAX_LINES
        if extra > 0:
            self.output.delete("1.0", f"{extra + 1}.0")
        self.output.see("end")
        self.output.configure(state="disabled")

    def _start(self) -> None:
        if self._proc is not None:
            return

        topic = self.topic_entry.get().strip()
        slug = self.account_var.get().strip()

        if not topic:
            messagebox.showwarning("Publish", "Enter a topic.", parent=self)
            return
        if topic.startswith("-"):
            messagebox.showwarning(
                "Publish", "The topic cannot start with '-'.", parent=self
            )
            return
        if not slug:
            messagebox.showwarning("Publish", "Select a YouTube account.", parent=self)
            return
        if slug not in self.svc.connected_accounts():
            messagebox.showwarning(
                "Publish", f"'{slug}' is no longer connected.", parent=self
            )
            self._load_accounts()
            return

        if not messagebox.askokcancel(
            "Publish to YouTube",
            f"Generate a video and upload it to '{slug}'?\n\nTopic: {topic}",
            parent=self,
        ):
            return

        cmd = [
            sys.executable,
            "-m",
            "john_video_package",
            "--topic",
            topic,
            "--upload",
            "--account",
            slug,
        ]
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
            extra["start_new_session"] = True  # lets Cancel signal the whole group

        try:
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
        except OSError as exc:
            self.status_var.set(f"Could not start the process ({type(exc).__name__}).")
            return

        self._proc = proc
        self._cancelled = False
        self._lines = queue.Queue()
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.configure(state="disabled")
        self._append(f"$ {' '.join(cmd[1:])}\n")
        self.status_var.set(f"Running for '{slug}'...")
        self._set_running(True)

        threading.Thread(
            target=self._read, args=(proc, self._lines), name="publish-reader", daemon=True
        ).start()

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
            self._append("".join(chunk))
        if done is not None:
            self._finish(done)

        if self.winfo_exists():
            self._poll_id = self.after(100, self._poll)

    def _finish(self, returncode: int) -> None:
        self._proc = None
        if self._kill_id is not None:
            try:
                self.after_cancel(self._kill_id)
            except tk.TclError:
                pass
            self._kill_id = None

        if self._cancelled:
            self.status_var.set("Stopped.")
        elif returncode == 0:
            self.status_var.set("Process finished (exit code 0). See the output for the result.")
        else:
            self.status_var.set(f"Failed (exit code {returncode}). See the output above.")
        self._set_running(False)

    def _signal(self, force: bool) -> None:
        proc = self._proc
        if proc is None or proc.poll() is not None:
            return
        try:
            if os.name == "nt":
                proc.kill() if force else proc.terminate()
            else:
                os.killpg(proc.pid, signal.SIGKILL if force else signal.SIGTERM)
        except OSError:
            pass

    def _cancel(self) -> None:
        if self._proc is None:
            self.destroy()
            return

        if not messagebox.askokcancel(
            "Publish to YouTube",
            "Stop the running process? Work in progress will be interrupted.",
            parent=self,
        ):
            return

        self._cancelled = True
        self.status_var.set("Stopping...")
        self._signal(force=False)
        self._kill_id = self.after(5000, lambda: self._signal(force=True))

    def destroy(self) -> None:
        for after_id in (self._poll_id, self._kill_id):
            if after_id is not None:
                try:
                    self.after_cancel(after_id)
                except tk.TclError:
                    pass
        self._signal(force=True)
        super().destroy()


def _style_classic_widgets(root: tk.Misc) -> None:
    """
    Colours for classic (non-ttk) widgets that Tk creates itself, chiefly
    simpledialog.askstring. ttk widgets and messagebox use the ttk theme.
    """
    for pattern, value in (
        ("*Frame.background", theme.APP_BACKGROUND),
        ("*Label.background", theme.APP_BACKGROUND),
        ("*Label.foreground", theme.TEXT_PRIMARY),
        ("*Entry.background", theme.SURFACE),
        ("*Entry.foreground", theme.TEXT_PRIMARY),
        ("*Entry.insertBackground", theme.TEXT_PRIMARY),
        ("*Entry.selectBackground", theme.ACCENT),
        ("*Entry.selectForeground", theme.ON_ACCENT),
        ("*Entry.relief", "flat"),
        ("*Entry.highlightThickness", 1),
        ("*Entry.highlightBackground", theme.BORDER),
        ("*Entry.highlightColor", theme.ACCENT_TEXT),
        ("*Button.background", theme.SURFACE_ELEVATED),
        ("*Button.foreground", theme.TEXT_PRIMARY),
        ("*Button.activeBackground", theme.HOVER),
        ("*Button.activeForeground", theme.TEXT_PRIMARY),
        ("*Button.relief", "flat"),
        ("*Button.borderWidth", 1),
        ("*Button.highlightBackground", theme.APP_BACKGROUND),
        ("*Button.padX", 12),
        ("*Button.padY", 4),
    ):
        root.option_add(pattern, value)


def _configure_shell_styles(root: tk.Misc) -> None:
    """Small shell-only styles that theme.py does not define."""
    style = ttk.Style(root)
    style.configure("Divider.TFrame", background=theme.BORDER)
    style.configure("NavIndicator.TFrame", background=theme.SIDEBAR_BACKGROUND)
    style.configure("NavIndicatorActive.TFrame", background=theme.ACCENT)

    # The shared button map greys disabled buttons with SURFACE, which shows as
    # a lighter block on the darker sidebar. Keep sidebar items flat instead.
    sidebar_map = [
        ("disabled", theme.SIDEBAR_BACKGROUND),
        ("pressed", theme.SURFACE_ELEVATED),
        ("active", theme.SURFACE),
    ]
    style.map(
        "Nav.TButton",
        background=sidebar_map, lightcolor=sidebar_map, darkcolor=sidebar_map,
    )


def _theme_file() -> Path:
    return Path(str(credential_file())).parent / "gui_theme.json"


def _load_theme() -> str:
    try:
        name = json.loads(_theme_file().read_text(encoding="utf-8")).get("theme")
    except (OSError, ValueError, AttributeError):
        return theme.DEFAULT_THEME
    return name if name in theme.PALETTES else theme.DEFAULT_THEME


def _save_theme(name: str) -> None:
    try:
        path = _theme_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"theme": name}), encoding="utf-8")
    except OSError:
        pass


class JohnVideoApp:
    APP_NAME = "Three6teens Video Studio"

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(self.APP_NAME)
        screen_w, screen_h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.root.geometry(f"{min(1120, screen_w - 80)}x{min(720, screen_h - 140)}")
        self.root.minsize(min(900, screen_w - 80), min(600, screen_h - 140))

        # Named-font sizes first, then the visual theme (colours, ttk fonts).
        apply_large_fonts(self.root)
        theme.set_palette(_load_theme())
        theme.apply_theme(self.root, BASE_FONT_SIZE)
        self.root.option_add("*Font", theme.font("Body"))
        _style_classic_widgets(self.root)
        _configure_shell_styles(self.root)

        self.status_rows: dict[str, tuple[ttk.Label, ttk.Button]] = {}
        self.text_labels: list[tuple[ttk.Label, float]] = []
        self._nav: dict[str, tuple[ttk.Frame, ttk.Frame, ttk.Button]] = {}
        self._setup_visible = True
        self._page: EmbeddedPage | None = None
        self._page_prev = "home"

        self.mode = "setup"
        self._ready = False

        self.root._app = self
        self._build_shell()
        self._build_page_host()
        self.main.bind("<Configure>", self._apply_width)
        self._build_ui()
        self._build_home()
        self.refresh_status()
        if self._ready:
            self.show_home()
        else:
            self.show_setup()

    # ---- application shell --------------------------------------------

    def _build_shell(self) -> None:
        """Persistent sidebar on the left; screens are packed into self.main."""
        sidebar = ttk.Frame(self.root, style="Sidebar.TFrame", padding=(14, 22, 14, 16))
        sidebar.pack(side="left", fill="y")
        ttk.Frame(self.root, style="Divider.TFrame", width=1).pack(side="left", fill="y")
        self.main = ttk.Frame(self.root, style="App.TFrame")
        self.main.pack(side="left", fill="both", expand=True)

        brand = ttk.Frame(sidebar, style="Sidebar.TFrame")
        brand.pack(fill="x", padx=(17, 0), pady=(0, 18))
        ttk.Label(brand, text="Three6teens", style="Sidebar.Brand.TLabel").pack(anchor="w")
        ttk.Label(brand, text="Video Studio", style="Sidebar.Secondary.TLabel").pack(anchor="w")

        self._nav_group(sidebar, "Workspace")
        self._nav_item(sidebar, "home", "Home", self.show_home)
        self._nav_item(sidebar, "create", "Create Video", self.create_new_video)
        self._nav_item(sidebar, "publish", "Publish Video", self.publish_existing_video)

        self._nav_group(sidebar, "System")
        self._nav_item(sidebar, "accounts", "Publishing Accounts", self.manage_youtube)
        self._nav_item(sidebar, "settings", "Settings", self.show_settings)
        self._nav_item(sidebar, "setup", "Setup", self.show_setup)
        self._nav_item(sidebar, "legal", "About & Legal", self.show_legal)

        # Bottom of the sidebar (packed bottom-up: hint first, link above it).
        ttk.Label(
            sidebar,
            text="Zoom  Ctrl +/-\nFull screen  F11",
            style="Sidebar.Status.TLabel",
            justify="left",
        ).pack(side="bottom", anchor="w", padx=(17, 0), pady=(10, 0))
        self._nav_item(sidebar, "website", "Visit Website", self.open_website, side="bottom")

    def _build_page_host(self) -> None:
        """Scrollable host for embedded pages: content scrolls when the window is short."""
        host = ttk.Frame(self.main, style="App.TFrame")
        canvas = tk.Canvas(
            host, highlightthickness=0, background=theme.APP_BACKGROUND,
            height=int(self.root.winfo_fpixels("120p")),  # small request => window may shrink
        )
        scrollbar = ttk.Scrollbar(host, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        body = ttk.Frame(canvas, style="App.TFrame")
        window = canvas.create_window((0, 0), window=body, anchor="nw")

        def sync(_event=None) -> None:
            req_w, req_h = body.winfo_reqwidth(), body.winfo_reqheight()
            canvas_w = canvas.winfo_width()
            width = canvas_w if canvas_w > 1 else req_w
            height = max(canvas.winfo_height(), req_h)
            canvas.itemconfigure(window, width=width, height=height)
            canvas.configure(scrollregion=(0, 0, width, height), width=req_w)

        body.bind("<Configure>", sync)
        canvas.bind("<Configure>", sync)
        self.page_host, self.page_canvas, self.page_body = host, canvas, body

    def _nav_group(self, parent: ttk.Frame, title: str) -> None:
        ttk.Label(parent, text=title.upper(), style="Sidebar.Section.TLabel").pack(
            anchor="w", padx=(17, 0), pady=(14, 6)
        )

    def _nav_item(self, parent, key: str, text: str, command, side: str = "top") -> None:
        row = ttk.Frame(parent, style="Sidebar.TFrame")
        bar = ttk.Frame(row, style="NavIndicator.TFrame", width=3)
        bar.pack(side="left", fill="y")
        button = ttk.Button(row, text=text, command=command, style="Nav.TButton")
        button.pack(side="left", fill="x", expand=True)
        row.pack(side=side, fill="x", pady=1)
        self._nav[key] = (row, bar, button)

    def _refresh_shell(self) -> None:
        """Highlight the current screen; lock navigation during first-run setup."""
        if not self._nav:
            return

        # Before setup is complete only Setup and account management are
        # reachable, exactly as before the sidebar existed.
        locked = self.mode == "setup" and not self._ready
        for key, (_row, bar, button) in self._nav.items():
            active = key == self.mode
            bar.configure(
                style="NavIndicatorActive.TFrame" if active else "NavIndicator.TFrame"
            )
            button.configure(style="NavActive.TButton" if active else "Nav.TButton")
            reachable = (not locked) or key in ("setup", "accounts")
            button.configure(state="normal" if reachable else "disabled")

        # The Setup entry only matters until first-run setup is finished.
        want_setup = self.mode == "setup" or not self._ready
        if want_setup != self._setup_visible:
            setup_row = self._nav["setup"][0]
            if want_setup:
                setup_row.pack(fill="x", pady=1, after=self._nav["settings"][0])
            else:
                setup_row.pack_forget()
            self._setup_visible = want_setup

    # ---- credentials screen -------------------------------------------

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.main, style="App.TFrame", padding=(32, 28, 32, 20))
        self.credentials_screen = outer

        self.section_var = tk.StringVar()
        self.section_hint_var = tk.StringVar()

        header = ttk.Frame(outer, style="App.TFrame")
        header.pack(fill="x", pady=(0, 18))

        titles = ttk.Frame(header, style="App.TFrame")
        titles.pack(side="left")
        ttk.Label(titles, textvariable=self.section_var, style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            titles, textvariable=self.section_hint_var, style="Secondary.TLabel"
        ).pack(anchor="w", pady=(2, 0))

        ttk.Button(
            header,
            text="Refresh",
            command=self.refresh_status,
            style="Secondary.TButton",
        ).pack(side="right", anchor="n")
        self._build_theme_selector(header)

        container = ttk.Frame(outer, style="App.TFrame")
        container.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(container, highlightthickness=0)
        scrollbar = ttk.Scrollbar(
            container,
            orient="vertical",
            command=self.canvas.yview,
        )
        self.content = ttk.Frame(self.canvas)

        # Rows are laid out on one grid so name / status / button columns line
        # up across all providers. Column 0 and 1 share the spare width; the
        # button column keeps its natural size.
        self.content.columnconfigure(0, weight=3)
        self.content.columnconfigure(1, weight=2)
        self.content.columnconfigure(2, weight=0, minsize=170)

        self.content.bind(
            "<Configure>",
            lambda _: self.canvas.configure(
                scrollregion=self.canvas.bbox("all")
            ),
        )

        self._content_window = self.canvas.create_window(
            (0, 0),
            window=self.content,
            anchor="nw",
        )
        # Make the content frame track the canvas width, otherwise the rows
        # stay at their natural width when the window is enlarged.
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Windows/macOS use <MouseWheel>; X11 delivers Button-4/5.
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind_all("<Button-4>", self._on_mousewheel)
        self.canvas.bind_all("<Button-5>", self._on_mousewheel)

        ttk.Separator(outer, orient="horizontal").pack(fill="x", pady=(12, 0))
        footer = ttk.Frame(outer, style="App.TFrame")
        footer.pack(fill="x", pady=(12, 0))

        self.path_label = ttk.Label(footer, text="", style="Muted.TLabel")
        self.path_label.pack(side="left")

        self.nav_button = ttk.Button(
            footer, text="Continue", width=12, style="Primary.TButton"
        )
        self.nav_button.pack(side="right")

    def _build_theme_selector(self, parent: ttk.Frame) -> None:
        box = ttk.Frame(parent, style="App.TFrame")
        box.pack(side="right", anchor="n", padx=(0, 12))
        ttk.Label(box, text="Theme", style="Secondary.TLabel").pack(side="left", padx=(0, 8))
        self.theme_var = tk.StringVar(value=theme.current_theme())
        combo = ttk.Combobox(
            box, textvariable=self.theme_var, values=list(theme.PALETTES),
            state="readonly", width=15,
        )
        combo.pack(side="left")
        combo.bind(
            "<<ComboboxSelected>>",
            lambda _e: (self._set_theme(self.theme_var.get()), combo.selection_clear()),
        )

    def _set_theme(self, name: str) -> None:
        old_bg = theme.APP_BACKGROUND
        if not theme.set_palette(name):
            return
        theme.apply_theme(self.root, BASE_FONT_SIZE)
        _style_classic_widgets(self.root)
        _configure_shell_styles(self.root)
        theme.recolor_classic(self.root, old_bg)
        self._refresh_shell()
        _save_theme(name)

    def _on_canvas_configure(self, event) -> None:
        self.canvas.itemconfigure(self._content_window, width=event.width)
        self._update_wrap(event.width)

    def _update_wrap(self, width: int) -> None:
        spare = max(200, width - 170 - 30)
        for label, share in self.text_labels:
            label.configure(wraplength=max(60, int(spare * share) - 16))

    def _on_mousewheel(self, event) -> None:
        # bind_all is application-wide; ignore wheel events from dialogs.
        try:
            if event.widget.winfo_toplevel() is not self.root:
                return
        except (AttributeError, tk.TclError, KeyError):
            return

        if isinstance(event.widget, (tk.Text, ttk.Combobox, ttk.Treeview)):
            return  # these scroll themselves
        canvas = self.page_canvas if self.page_canvas.winfo_ismapped() else self.canvas
        if not canvas.winfo_ismapped() or canvas.yview() == (0.0, 1.0):
            return  # hidden, or everything fits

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

    def refresh_status(self) -> None:
        for child in self.content.winfo_children():
            child.destroy()

        self.status_rows.clear()
        self.text_labels.clear()

        statuses = [
            item
            for item in get_provider_status()
            if item["name"] not in HIDDEN_PROVIDERS
        ]
        current_category = None
        grid_row = 0

        for item in statuses:
            category = item["category"]

            if category != current_category:
                ttk.Label(
                    self.content,
                    text=category.upper(),
                    style="Section.TLabel",
                ).grid(row=grid_row, column=0, columnspan=3, sticky="w", pady=(20, 6))
                grid_row += 1

                current_category = category

            name_label = ttk.Label(
                self.content,
                text=item["name"],
                justify="left",
            )
            name_label.grid(row=grid_row, column=0, sticky="w", pady=8)

            status_label = ttk.Label(
                self.content,
                text=item["status"],
                justify="left",
                style="Success.TLabel" if item["configured"] else "Muted.TLabel",
            )
            status_label.grid(row=grid_row, column=1, sticky="w", padx=(12, 12), pady=8)
            self.text_labels += [(name_label, 0.6), (status_label, 0.4)]

            state = "normal"
            if item["name"] == "Wikimedia":
                button_text = "Available"
                command = None
                state = "disabled"
            elif item["name"] == "YouTube":
                button_text = "Manage"
                command = self.manage_youtube
            else:
                button_text = "Edit" if item["configured"] else "Configure"
                command = lambda name=item["name"]: self.configure_provider(name)

            button = ttk.Button(
                self.content,
                text=button_text,
                command=command,
                state=state,
                width=12,
                style="Secondary.TButton",
            )
            button.grid(row=grid_row, column=2, sticky="ew", padx=(0, 6), pady=6)

            self.status_rows[item["name"]] = (status_label, button)
            grid_row += 1

            ttk.Separator(self.content, orient="horizontal").grid(
                row=grid_row, column=0, columnspan=3, sticky="ew"
            )
            grid_row += 1

        self.path_label.configure(
            text=f"Credential store: {credential_file()}"
        )
        self._update_wrap(self.canvas.winfo_width())

        self._ready = self._ready_from(statuses)
        self._update_nav()

    def configure_provider(self, provider_name: str) -> None:
        provider = get_provider(provider_name)

        if not provider.credential_env_vars:
            return

        CredentialDialog(self.root, provider, on_saved=self._on_credentials_saved)

    def _on_credentials_saved(self, provider: ProviderDefinition, path) -> None:
        self.refresh_status()

        message = (
            f"{provider.name} credentials were saved locally.\n\n"
            f"Credential store:\n{path}"
        )

        missing = [
            field.env_var
            for field in provider.fields()
            if not credential_is_set(field.env_var)
        ]
        if missing and not provider.any_credential:
            message += (
                f"\n\nStill missing: {', '.join(missing)}.\n"
                f"{provider.name} stays 'not configured' until all are set."
            )

        messagebox.showinfo("Saved", message, parent=self.root)

    def manage_youtube(self) -> None:
        def build(parent):
            return YouTubeAccountsPage(parent, on_changed=self.refresh_status)

        self._open_page("accounts", build, "YouTube")

    # ---- embedded pages -----------------------------------------------

    def _apply_width(self, _event=None) -> None:
        """Centre the current screen and cap its width."""
        scaling = float(self.root.tk.call("tk", "scaling"))
        pad = max(0, (self.main.winfo_width() - int(MAX_CONTENT_WIDTH_PT * scaling)) // 2)
        for child in self.main.pack_slaves():
            child.pack_configure(padx=pad)

    def _dismiss_page(self) -> bool:
        """Remove the current embedded page. False if it is busy and must stay."""
        page = self._page
        if page is None:
            return True
        is_busy = getattr(page, "is_busy", None)
        if callable(is_busy) and is_busy():
            messagebox.showinfo(
                self.APP_NAME,
                "A process is running. Stop it or wait for it to finish before leaving this page.",
                parent=self.root,
            )
            return False
        page.on_close = None
        self._page = None
        page.destroy()
        return True

    def _page_closed(self) -> None:
        self._page = None
        target = {"setup": self.show_setup, "settings": self.show_settings}.get(
            self._page_prev, self.show_home
        )
        target()

    def _open_page(self, key: str, build, error_title: str) -> None:
        if self._page is not None and self.mode == key:
            return
        prev = self.mode
        if not self._dismiss_page():
            return
        self.credentials_screen.pack_forget()
        self.home_screen.pack_forget()
        try:
            page = build(self.page_body)
        except Exception as exc:
            messagebox.showerror(error_title, str(exc), parent=self.root)
            self.mode = prev
            self._show(self.credentials_screen if prev in ("setup", "settings") else self.home_screen)
            return
        self._page_prev = prev if prev in ("home", "setup", "settings") else "home"
        page.on_close = self._page_closed
        self.page_host.pack(fill="both", expand=True)
        self.page_canvas.yview_moveto(0)
        page.pack(fill="both", expand=True)
        self._page = page
        self.mode = key
        self._refresh_shell()
        self.root.after_idle(lambda: _fit_window(self.root, update_min=False))

    def publish_youtube(self) -> None:
        try:
            PublishDialog(self.root)
        except Exception as exc:
            messagebox.showerror("Publish", str(exc), parent=self.root)

    # ---- screens ------------------------------------------------------

    def _ready_from(self, statuses) -> bool:
        """
        Setup is complete when the existing provider status reports the
        required providers as configured. YouTube is excluded (publishing
        accounts are not provider credentials), as are providers that take
        no credentials.
        """
        counted: dict[str, bool] = {}
        for item in statuses:
            name = item["name"]
            if name == "YouTube":
                continue
            try:
                if not get_provider(name).credential_env_vars:
                    continue
            except Exception:
                continue
            counted[name] = bool(item["configured"])

        if REQUIRED_PROVIDERS:
            return all(counted.get(name, False) for name in REQUIRED_PROVIDERS)
        return any(counted.values())

    def _update_nav(self) -> None:
        if self.mode == "setup":
            self.nav_button.configure(state="normal" if self._ready else "disabled")
        self._refresh_shell()
        self._update_home_status()

    def _update_home_status(self) -> None:
        if not hasattr(self, "home_setup_label"):
            return
        if self._ready:
            self.home_setup_label.configure(
                text="Providers configured", style="Success.TLabel"
            )
        else:
            self.home_setup_label.configure(
                text="Setup incomplete", style="Warning.TLabel"
            )
        self.home_path_label.configure(text=f"Credential store: {credential_file()}")

    def _show(self, screen: ttk.Frame) -> None:
        self.credentials_screen.pack_forget()
        self.home_screen.pack_forget()
        self.page_host.pack_forget()
        screen.pack(fill="both", expand=True)
        self._refresh_shell()

    def show_setup(self) -> None:
        if not self._dismiss_page():
            return
        self.mode = "setup"
        self.section_var.set("Setup")
        self.section_hint_var.set(
            "Add API / provider credentials. Configure at least one provider to continue."
        )
        self.nav_button.configure(
            text="Continue", command=self._finish_setup, style="Primary.TButton"
        )
        self._update_nav()
        self._show(self.credentials_screen)

    def show_settings(self) -> None:
        if not self._dismiss_page():
            return
        self.mode = "settings"
        self.section_var.set("Settings")
        self.section_hint_var.set(
            "API / provider credentials. Existing values are never displayed."
        )
        self.nav_button.configure(
            text="Back", command=self.show_home, state="normal", style="Secondary.TButton"
        )
        self.refresh_status()
        self._show(self.credentials_screen)

    def show_home(self) -> None:
        if not self._dismiss_page():
            return
        self.mode = "home"
        self._show(self.home_screen)

    def create_new_video(self) -> None:
        from john_video_package.gui.create_video import CreateVideoDialog

        self._open_page("create", CreateVideoDialog, "Create New Video")

    def show_legal(self) -> None:
        from john_video_package.gui.legal_page import LegalPage

        self._open_page("legal", LegalPage, "About & Legal")

    def publish_existing_video(self) -> None:
        from john_video_package.gui.create_video import PublishExistingDialog

        self._open_page("publish", PublishExistingDialog, "Publish Existing Video")

    def _finish_setup(self) -> None:
        if self._ready:
            self.show_home()
            return
        messagebox.showinfo(
            "Setup",
            "Configure the required providers before continuing.",
            parent=self.root,
        )

    @staticmethod
    def _wrap_with(label: ttk.Label, container: ttk.Frame, button: ttk.Button, margin: int = 32) -> None:
        """Keep a description label wrapped to the space left of its button."""

        def update(_event=None) -> None:
            width = container.winfo_width() - button.winfo_reqwidth() - margin
            if width > 120:
                label.configure(wraplength=width)

        container.bind("<Configure>", update, add="+")

    def _build_home(self) -> None:
        home = ttk.Frame(self.main, style="App.TFrame", padding=(32, 28, 32, 22))
        self.home_screen = home
        home.columnconfigure(0, weight=1)
        home.rowconfigure(5, weight=1)

        ttk.Label(home, text=self.APP_NAME, style="Title.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            home, text="Create, review and publish narrated videos.", style="Secondary.TLabel"
        ).grid(row=1, column=0, sticky="w", pady=(2, 22))

        # Primary task.
        hero = ttk.Frame(home, style="Card.TFrame", padding=20)
        hero.grid(row=2, column=0, sticky="ew")
        hero.columnconfigure(0, weight=1)
        ttk.Label(hero, text="Create New Video", style="Surface.Heading.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        hero_text = ttk.Label(
            hero,
            text="Generate a narrated video from a topic and optional outline, "
            "or from your own script.",
            style="Surface.Secondary.TLabel",
            justify="left",
        )
        hero_text.grid(row=1, column=0, sticky="w", pady=(4, 0))
        hero_button = ttk.Button(
            hero, text="Create Video", command=self.create_new_video, style="Primary.TButton"
        )
        hero_button.grid(row=0, column=1, rowspan=2, sticky="e", padx=(20, 0))
        self._wrap_with(hero_text, hero, hero_button, margin=64)

        # Secondary tasks as a ruled list.
        ttk.Label(home, text="TASKS", style="Section.TLabel").grid(
            row=3, column=0, sticky="w", pady=(24, 8)
        )
        tasks = ttk.Frame(home, style="Card.TFrame", padding=(20, 6))
        tasks.grid(row=4, column=0, sticky="ew")
        tasks.columnconfigure(0, weight=1)

        rows = [
            (
                "Publish Existing Video",
                "Review a finished project and publish it to YouTube.",
                "Open",
                self.publish_existing_video,
            ),
            (
                "Publishing Accounts",
                "Connect or remove the YouTube accounts used for publishing.",
                "Manage",
                self.manage_youtube,
            ),
            (
                "API / Provider Credentials",
                "Review and edit the credentials the studio uses.",
                "Settings",
                self.show_settings,
            ),
            (
                "Project Website",
                "Open the project website in your browser.",
                "Visit",
                self.open_website,
            ),
        ]
        for index, (title, text, label, command) in enumerate(rows):
            if index:
                ttk.Separator(tasks, orient="horizontal").grid(
                    row=index * 2 - 1, column=0, sticky="ew"
                )
            line = ttk.Frame(tasks, style="Surface.TFrame")
            line.grid(row=index * 2, column=0, sticky="ew", pady=10)
            line.columnconfigure(0, weight=1)
            ttk.Label(
                line, text=title, style="Surface.Body.TLabel", font=theme.font("BodyStrong")
            ).grid(row=0, column=0, sticky="w")
            description = ttk.Label(
                line, text=text, style="Surface.Secondary.TLabel", justify="left"
            )
            description.grid(row=1, column=0, sticky="w", pady=(2, 0))
            button = ttk.Button(
                line, text=label, command=command, style="Secondary.TButton", width=10
            )
            button.grid(row=0, column=1, rowspan=2, sticky="e", padx=(20, 0))
            self._wrap_with(description, line, button)

        # Status strip.
        ttk.Separator(home, orient="horizontal").grid(
            row=6, column=0, sticky="ew", pady=(0, 10)
        )
        status = ttk.Frame(home, style="App.TFrame")
        status.grid(row=7, column=0, sticky="ew")
        self.home_setup_label = ttk.Label(status, text="", style="Status.TLabel")
        self.home_setup_label.pack(side="left")
        self.home_path_label = ttk.Label(status, text="", style="Muted.TLabel")
        self.home_path_label.pack(side="left", padx=(16, 0))

    def open_website(self) -> None:
        url = WEBSITE_URL
        try:
            opened = webbrowser.open(url)
        except Exception:
            opened = False
        if not opened:
            messagebox.showinfo(
                "Open in browser",
                f"Could not open a browser automatically.\n\nOpen this page manually:\n{url}",
                parent=self.root,
            )


def main() -> None:
    root = tk.Tk()
    JohnVideoApp(root)
    bind_window_keys(root)
    set_zoom(root, DEFAULT_ZOOM)
    root.mainloop()


if __name__ == "__main__":
    main()