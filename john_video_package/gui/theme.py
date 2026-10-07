"""Visual design system for the Three6teens Video Studio Tk GUI."""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

DEFAULT_THEME = "Black"  # = the existing palette, unchanged
_TOKENS = (
    "APP_BACKGROUND", "SIDEBAR_BACKGROUND", "SURFACE", "SURFACE_ELEVATED", "BORDER", "HOVER",
    "TEXT_PRIMARY", "TEXT_SECONDARY", "TEXT_MUTED", "SUCCESS", "WARNING", "ERROR",
    "ACCENT", "ACCENT_HOVER", "ACCENT_PRESSED", "ACCENT_TEXT", "ON_ACCENT",
    "SCROLL_THUMB", "SCROLL_ACTIVE", "DANGER_HOVER",
)
# To add a theme: add one row, in _TOKENS order.
_VALUES = {
    "Black": ("#111315", "#0D0F10", "#181B1E", "#202428", "#2B3035", "#2A2F34",
              "#F2F3F4", "#9DA3AA", "#7A8189", "#5DAA7A", "#D1A04B", "#E27D77",
              "#2F6FB0", "#3A7DC2", "#285F98", "#6FA8E0", "#FFFFFF", "#343A40", "#434A51", "#3A2426"),
    "Green": ("#101412", "#0B0F0D", "#171D1A", "#1F2723", "#2B3631", "#29342F",
              "#EEF2EF", "#9AA8A0", "#76847C", "#7CC096", "#D1A04B", "#E27D77",
              "#2E7D5B", "#38906B", "#256A4C", "#6CC49A", "#FFFFFF", "#34403A", "#44534B", "#3A2426"),
    "White": ("#F4F5F7", "#E9ECEF", "#FFFFFF", "#EEF0F3", "#D3D8DE", "#E2E6EA",
              "#1B1F23", "#555D66", "#6B737C", "#2E7D4F", "#9A6A12", "#B3382F",
              "#2F6FB0", "#285F98", "#214F80", "#245A94", "#FFFFFF", "#C3CAD1", "#A9B2BB", "#F7E1DF"),
    "Midnight Blue": ("#0C1220", "#090E1A", "#131B2D", "#1B2539", "#26324A", "#243049",
              "#EAEFF8", "#9AA7BD", "#76839A", "#5DAA8A", "#D1A04B", "#E27D77",
              "#3B64A8", "#4A74BA", "#315592", "#7FA6E0", "#FFFFFF", "#2D3A55", "#3C4C6D", "#3A2230"),
    "Slate": ("#1E2227", "#171A1E", "#252A30", "#2E343B", "#3A4149", "#383F47",
              "#ECEEF0", "#A3AAB2", "#818992", "#6BAE8A", "#D1A04B", "#E27D77",
              "#5A7590", "#6784A0", "#4D667F", "#9FB6CC", "#FFFFFF", "#444C55", "#566069", "#3A2A2C"),
}
PALETTES = {name: dict(zip(_TOKENS, vals)) for name, vals in _VALUES.items()}
_current = DEFAULT_THEME
_LABELS: dict = {}

# Static declarations so IDEs/linters can resolve the colour names. Order must
# match _TOKENS; set_palette() overwrites these at runtime.
(
    APP_BACKGROUND, SIDEBAR_BACKGROUND, SURFACE, SURFACE_ELEVATED, BORDER, HOVER,
    TEXT_PRIMARY, TEXT_SECONDARY, TEXT_MUTED, SUCCESS, WARNING, ERROR,
    ACCENT, ACCENT_HOVER, ACCENT_PRESSED, ACCENT_TEXT, ON_ACCENT,
    SCROLL_THUMB, SCROLL_ACTIVE, DANGER_HOVER,
) = _VALUES[DEFAULT_THEME]


def _build_labels() -> dict:
    return {
        "Brand": ("Brand", TEXT_PRIMARY), "Title": ("Title", TEXT_PRIMARY),
        "Heading": ("Heading", TEXT_PRIMARY), "Section": ("Section", TEXT_SECONDARY),
        "Body": ("Body", TEXT_PRIMARY), "Secondary": ("Secondary", TEXT_SECONDARY),
        "Muted": ("Secondary", TEXT_MUTED), "Status": ("Small", TEXT_SECONDARY),
        "Success": ("Body", SUCCESS), "Warning": ("Body", WARNING),
        "Error": ("Body", ERROR), "Link": ("Link", ACCENT_TEXT),
    }


def current_theme() -> str:
    return _current


def set_palette(name: str) -> bool:
    """Swap the module colour constants; call apply_theme() afterwards."""
    global _current, _LABELS
    if name not in PALETTES:
        return False
    globals().update(PALETTES[name])
    _current, _LABELS = name, _build_labels()
    return True


def recolor_classic(root: tk.Misc, old_bg: str) -> None:
    """Re-colour existing classic Tk widgets (option_add only affects new ones)."""
    def walk(w: tk.Misc) -> None:
        try:
            if isinstance(w, tk.Text):
                w.configure(
                    background=SURFACE, foreground=TEXT_PRIMARY, insertbackground=TEXT_PRIMARY,
                    selectbackground=ACCENT, selectforeground=ON_ACCENT,
                    highlightbackground=BORDER, highlightcolor=ACCENT_TEXT,
                )
            elif isinstance(w, ttk.Combobox):
                w.tk.call(
                    f"{w}.popdown.f.l", "configure", "-background", SURFACE,
                    "-foreground", TEXT_PRIMARY, "-selectbackground", ACCENT,
                    "-selectforeground", ON_ACCENT,
                )
            elif isinstance(w, tk.Canvas):
                if str(w.cget("background")).lower() == old_bg.lower():
                    w.configure(background=APP_BACKGROUND)
            elif isinstance(w, tk.Toplevel):
                w.configure(background=APP_BACKGROUND)
        except tk.TclError:
            pass
        for child in w.winfo_children():
            walk(child)

    walk(root)
    root.configure(background=APP_BACKGROUND)


set_palette(DEFAULT_THEME)

# role -> (size delta from base, weight, underline)
_FONT_ROLES = {
    "Brand": (4, "bold", False),
    "Title": (8, "bold", False),
    "Heading": (4, "bold", False),
    "Section": (-2, "bold", False),
    "Body": (0, "normal", False),
    "BodyStrong": (0, "bold", False),
    "Secondary": (-1, "normal", False),
    "Small": (-2, "normal", False),
    "Link": (0, "normal", True),
}


# Strong refs keep the named Tk fonts alive (see _build_fonts).
_FONT_REFS: dict[str, tkfont.Font] = {}


def font(name: str) -> str:
    return f"Studio.{name}"


def _build_fonts(root: tk.Misc, base_size: int) -> None:
    family = tkfont.nametofont("TkDefaultFont").actual("family")
    existing = set(tkfont.names(root))
    for role, (delta, weight, underline) in _FONT_ROLES.items():
        name = font(role)
        opts = dict(
            family=family, size=base_size + delta, weight=weight, underline=underline
        )
        if name in existing:
            tkfont.nametofont(name, root=root).configure(**opts)
        else:
            # Keep a reference: tkfont.Font.__del__ deletes the named Tk font,
            # so an unreferenced Font vanishes as soon as it is garbage collected.
            _FONT_REFS[name] = tkfont.Font(root=root, name=name, **opts)


def _button_style(
    style: ttk.Style, names, *, bg, fg, border, hover, pressed, bold=False,
    padding=(18, 10), anchor="center", hover_fg=None,
) -> None:
    disabled_bg = SURFACE
    bg_map = [("disabled", disabled_bg), ("pressed", pressed), ("active", hover)]
    for name in names:
        style.configure(
            name,
            background=bg, foreground=fg, bordercolor=border,
            lightcolor=bg, darkcolor=bg, focuscolor=bg,
            relief="flat", borderwidth=1, padding=padding, anchor=anchor,
            font=font("BodyStrong" if bold else "Body"),
        )
        style.map(
            name,
            background=bg_map,
            lightcolor=bg_map,
            darkcolor=bg_map,
            foreground=[("disabled", TEXT_MUTED)]
            + ([("active", hover_fg)] if hover_fg else []),
            bordercolor=[("disabled", BORDER), ("focus", ACCENT_TEXT)],
        )


def apply_theme(root: tk.Tk, base_size: int) -> None:
    style = ttk.Style(root)
    style.theme_use("clam")
    _build_fonts(root, base_size)

    root.configure(background=APP_BACKGROUND)

    style.configure(
        ".",
        background=APP_BACKGROUND, foreground=TEXT_PRIMARY,
        bordercolor=BORDER, darkcolor=APP_BACKGROUND, lightcolor=APP_BACKGROUND,
        troughcolor=APP_BACKGROUND, focuscolor=ACCENT_TEXT,
        selectbackground=ACCENT, selectforeground=ON_ACCENT,
        insertcolor=TEXT_PRIMARY, font=font("Body"),
    )
    style.map(".", foreground=[("disabled", TEXT_MUTED)])

    for name, bg in (
        ("TFrame", APP_BACKGROUND), ("App.TFrame", APP_BACKGROUND),
        ("Sidebar.TFrame", SIDEBAR_BACKGROUND), ("Surface.TFrame", SURFACE),
    ):
        style.configure(name, background=bg)
    style.configure(
        "Card.TFrame", background=SURFACE, relief="solid", borderwidth=1,
        bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER,
    )

    style.configure("TLabel", background=APP_BACKGROUND, foreground=TEXT_PRIMARY)
    for prefix, bg in (
        ("", APP_BACKGROUND), ("Surface.", SURFACE), ("Sidebar.", SIDEBAR_BACKGROUND),
    ):
        for role, (font_role, fg) in _LABELS.items():
            style.configure(
                f"{prefix}{role}.TLabel",
                background=bg, foreground=fg, font=font(font_role),
            )

    style.configure(
        "TLabelframe", background=APP_BACKGROUND, bordercolor=BORDER,
        lightcolor=BORDER, darkcolor=BORDER, relief="solid", borderwidth=1,
    )
    style.configure(
        "TLabelframe.Label", background=APP_BACKGROUND,
        foreground=TEXT_SECONDARY, font=font("Section"),
    )

    secondary = dict(
        bg=SURFACE_ELEVATED, fg=TEXT_PRIMARY, border=BORDER,
        hover=HOVER, pressed=SURFACE,
    )
    _button_style(style, ("TButton", "Secondary.TButton", "Action.TButton"), **secondary)
    _button_style(
        style, ("Primary.TButton",),
        bg=ACCENT, fg=ON_ACCENT, border=ACCENT, hover=ACCENT_HOVER,
        pressed=ACCENT_PRESSED, bold=True,
    )
    _button_style(
        style, ("Tertiary.TButton",),
        bg=APP_BACKGROUND, fg=TEXT_SECONDARY, border=APP_BACKGROUND,
        hover=SURFACE_ELEVATED, pressed=SURFACE, hover_fg=TEXT_PRIMARY,
    )
    _button_style(
        style, ("Danger.TButton",),
        bg=SURFACE_ELEVATED, fg=ERROR, border=BORDER,
        hover=DANGER_HOVER, pressed=SURFACE,
    )
    _button_style(
        style, ("Nav.TButton",),
        bg=SIDEBAR_BACKGROUND, fg=TEXT_SECONDARY, border=SIDEBAR_BACKGROUND,
        hover=SURFACE, pressed=SURFACE_ELEVATED, hover_fg=TEXT_PRIMARY,
        padding=(14, 10), anchor="w",
    )
    _button_style(
        style, ("NavActive.TButton",),
        bg=SURFACE_ELEVATED, fg=TEXT_PRIMARY, border=SURFACE_ELEVATED,
        hover=SURFACE_ELEVATED, pressed=SURFACE_ELEVATED, bold=True,
        padding=(14, 10), anchor="w",
    )

    field_map = dict(
        fieldbackground=[("disabled", APP_BACKGROUND), ("readonly", SURFACE)],
        foreground=[("disabled", TEXT_MUTED)],
        bordercolor=[("focus", ACCENT_TEXT), ("disabled", BORDER)],
        lightcolor=[("focus", ACCENT_TEXT)],
        darkcolor=[("focus", ACCENT_TEXT)],
    )
    style.configure(
        "TEntry", fieldbackground=SURFACE, foreground=TEXT_PRIMARY,
        bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER,
        insertcolor=TEXT_PRIMARY, padding=(8, 6),
    )
    style.map("TEntry", **field_map)
    style.configure(
        "TCombobox", fieldbackground=SURFACE, background=SURFACE_ELEVATED,
        foreground=TEXT_PRIMARY, arrowcolor=TEXT_SECONDARY,
        bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER,
        selectbackground=SURFACE, selectforeground=TEXT_PRIMARY, padding=(8, 6),
    )
    style.map(
        "TCombobox", **field_map,
        selectbackground=[("readonly", SURFACE)],
        selectforeground=[("readonly", TEXT_PRIMARY)],
        background=[("active", HOVER)],
        arrowcolor=[("disabled", TEXT_MUTED)],
    )

    for name in ("TCheckbutton", "TRadiobutton"):
        style.configure(
            name, background=APP_BACKGROUND, foreground=TEXT_PRIMARY,
            indicatorbackground=SURFACE, indicatorforeground=ON_ACCENT,
            upperbordercolor=BORDER, lowerbordercolor=BORDER,
            focuscolor=ACCENT_TEXT, padding=(2, 3),
        )
        style.map(
            name,
            background=[("active", APP_BACKGROUND)],
            foreground=[("disabled", TEXT_MUTED)],
            indicatorbackground=[
                ("disabled", APP_BACKGROUND), ("selected", ACCENT), ("pressed", SURFACE_ELEVATED),
            ],
            indicatorforeground=[("disabled", TEXT_MUTED)],
            upperbordercolor=[("focus", ACCENT_TEXT)],
            lowerbordercolor=[("focus", ACCENT_TEXT)],
        )

    style.configure(
        "TScrollbar", background=SCROLL_THUMB, troughcolor=APP_BACKGROUND,
        bordercolor=APP_BACKGROUND, lightcolor=SCROLL_THUMB, darkcolor=SCROLL_THUMB,
        arrowcolor=TEXT_SECONDARY, relief="flat",
    )
    style.map(
        "TScrollbar",
        background=[("active", SCROLL_ACTIVE), ("pressed", SCROLL_ACTIVE)],
        lightcolor=[("active", SCROLL_ACTIVE)], darkcolor=[("active", SCROLL_ACTIVE)],
    )

    style.configure("TSeparator", background=BORDER)

    style.configure(
        "Studio.Horizontal.TProgressbar", troughcolor=SURFACE_ELEVATED,
        background=ACCENT, bordercolor=BORDER, lightcolor=ACCENT, darkcolor=ACCENT,
        thickness=8,
    )

    style.configure(
        "Treeview", background=SURFACE, fieldbackground=SURFACE,
        foreground=TEXT_PRIMARY, bordercolor=BORDER, lightcolor=SURFACE,
        darkcolor=SURFACE, relief="flat",
    )
    style.map(
        "Treeview",
        background=[("selected", ACCENT)],
        foreground=[("selected", ON_ACCENT)],
    )
    style.configure(
        "Treeview.Heading", background=SURFACE_ELEVATED, foreground=TEXT_SECONDARY,
        bordercolor=BORDER, lightcolor=SURFACE_ELEVATED, darkcolor=SURFACE_ELEVATED,
        relief="flat", font=font("Section"), padding=(8, 6),
    )
    style.map("Treeview.Heading", background=[("active", HOVER)])

    # Classic Tk widgets are governed by the option database, not ttk styles.
    for pattern, value in (
        ("*Toplevel.background", APP_BACKGROUND),
        ("*Canvas.background", APP_BACKGROUND),
        ("*Text.background", SURFACE),
        ("*Text.foreground", TEXT_PRIMARY),
        ("*Text.insertBackground", TEXT_PRIMARY),
        ("*Text.selectBackground", ACCENT),
        ("*Text.selectForeground", ON_ACCENT),
        ("*Text.relief", "flat"),
        ("*Text.borderWidth", 0),
        ("*Text.highlightThickness", 1),
        ("*Text.highlightBackground", BORDER),
        ("*Text.highlightColor", ACCENT_TEXT),
        ("*Text.padX", 8),
        ("*Text.padY", 6),
        ("*TCombobox*Listbox.background", SURFACE),
        ("*TCombobox*Listbox.foreground", TEXT_PRIMARY),
        ("*TCombobox*Listbox.selectBackground", ACCENT),
        ("*TCombobox*Listbox.selectForeground", ON_ACCENT),
        ("*TCombobox*Listbox.borderWidth", 0),
        ("*TCombobox*Listbox.highlightThickness", 0),
    ):
        root.option_add(pattern, value)

    refresh_metrics(root)


def refresh_metrics(root: tk.Misc) -> None:
    """Pixel metrics that do not follow `tk scaling`; call after a zoom change."""
    linespace = tkfont.nametofont(font("Body"), root=root).metrics("linespace")
    ttk.Style(root).configure("Treeview", rowheight=linespace + 12)