"""About & Legal workspace page."""

from __future__ import annotations

import re
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import messagebox, ttk

from john_video_package.gui import theme
from john_video_package.gui.app import EmbeddedPage

CONTENT_DIR = Path(__file__).resolve().parent / "legal_content"
DOCUMENTS = (
    ("about", "About", "about.md"),
    ("privacy", "Privacy Policy", "privacy_policy.md"),
    ("terms", "Terms & Conditions", "terms_and_conditions.md"),
)
_BOLD = re.compile(r"\*\*(.+?)\*\*")


class LegalPage(EmbeddedPage):
    def __init__(self, master, document: str = "about") -> None:
        super().__init__(master, style="App.TFrame", padding=(32, 28, 32, 22))
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        header = ttk.Frame(self, style="App.TFrame")
        header.grid(row=0, column=0, sticky="ew")
        ttk.Label(header, text="About & Legal", style="Title.TLabel").pack(side="left")
        ttk.Button(
            header, text="Back", style="Secondary.TButton", command=self.destroy
        ).pack(side="right")

        tabs = ttk.Frame(self, style="App.TFrame")
        tabs.grid(row=1, column=0, sticky="w", pady=(16, 14))
        self._tabs: dict[str, ttk.Button] = {}
        for key, label, _filename in DOCUMENTS:
            button = ttk.Button(tabs, text=label, command=lambda k=key: self.show(k))
            button.pack(side="left", padx=(0, 8))
            self._tabs[key] = button

        card = ttk.Frame(self, style="Card.TFrame", padding=2)
        card.grid(row=2, column=0, sticky="nsew")
        card.columnconfigure(0, weight=1)
        card.rowconfigure(0, weight=1)
        self.text = tk.Text(
            card, wrap="word", cursor="arrow", padx=28, pady=22,
            highlightthickness=0, state="disabled", font=theme.font("Body"),
        )
        scrollbar = ttk.Scrollbar(card, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=scrollbar.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")

        self._configure_tags()
        self.text.bind("<Button-1>", lambda _e: self.text.focus_set())
        self.text.bind("<Configure>", lambda _e: self._set_indent(), add="+")
        self.show(document)

    def _configure_tags(self) -> None:
        t = self.text
        t.tag_configure("p", font=theme.font("Body"), spacing3=10)
        t.tag_configure("li", font=theme.font("Body"), spacing3=4)
        t.tag_configure("h1", font=theme.font("Heading"), spacing3=12)
        t.tag_configure("h2", font=theme.font("BodyStrong"), spacing1=18, spacing3=6)
        t.tag_configure("bold", font=theme.font("BodyStrong"))
        self._set_indent()

    def _set_indent(self) -> None:
        body = tkfont.nametofont(theme.font("Body"), root=self)
        first = body.measure("  ")
        t = self.text
        t.tag_configure("li", lmargin1=first, lmargin2=first + body.measure("\u2022  "))

    def _insert_inline(self, body: str, tag: str) -> None:
        pos = 0
        for match in _BOLD.finditer(body):
            self.text.insert("end", body[pos:match.start()], (tag,))
            self.text.insert("end", match.group(1), (tag, "bold"))
            pos = match.end()
        self.text.insert("end", body[pos:] + "\n", (tag,))

    def show(self, key: str) -> None:
        filename = next(name for k, _label, name in DOCUMENTS if k == key)
        try:
            source = (CONTENT_DIR / filename).read_text(encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("About & Legal", f"Could not load {filename}: {exc}", parent=self)
            return
        for k, button in self._tabs.items():
            button.configure(style="Primary.TButton" if k == key else "Secondary.TButton")
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        for raw in source.splitlines():
            line = raw.rstrip()
            if not line:
                continue
            if line.startswith("## "):
                self._insert_inline(line[3:], "h2")
            elif line.startswith("# "):
                self._insert_inline(line[2:], "h1")
            elif line.startswith("* "):
                self._insert_inline("\u2022  " + line[2:], "li")
            else:
                self._insert_inline(line, "p")
        t.configure(state="disabled")
        t.yview_moveto(0)
