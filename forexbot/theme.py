"""Visual identity for the desktop app: palette, bundled fonts and ttk styles.

Direction: banknote/ledger rather than "hacker terminal". A deep petrol sidebar and
console, a white working surface separated by hairlines (not boxed cards), and one
brass accent reserved for things that matter: the selected page, the trading-session
window and primary actions' focus. Type is IBM Plex Sans, bundled so the app looks the
same on every computer; its figures line up in columns of prices.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import sys
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont
from tkinter import ttk

FONT_DIR = Path(__file__).parent / "fonts"

# -- palette ------------------------------------------------------------------
PETROL = "#0E2F3D"        # sidebar, console, primary buttons
PETROL_2 = "#164456"      # hover / selected row on petrol
PETROL_TEXT = "#C9D8DF"   # text on petrol
PETROL_MUTED = "#86A3B0"
PAPER = "#FFFFFF"         # working surface
WASH = "#F3F6F8"          # inputs, zebra rows, chart wash
HAIRLINE = "#DCE3E8"
INK = "#18262F"
MUTED = "#5E6E79"
BRASS = "#B98A2F"
BRASS_TINT = "#F4EAD3"
PROFIT = "#1D7A58"
PROFIT_TINT = "#E3F2EB"
LOSS = "#B83A32"
LOSS_TINT = "#F8E4E2"
CAUTION = "#8A6414"
CAUTION_TINT = "#FBF1DC"


def blend(c1: str, c2: str, t: float) -> str:
    """Mix two hex colours; t=0 -> c1, t=1 -> c2 (Tk canvas has no alpha)."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


# -- fonts --------------------------------------------------------------------
def register_bundled_fonts() -> None:
    """Make the bundled Plex fonts available to this process only. Call before tk.Tk()."""
    files = [str(p) for p in sorted(FONT_DIR.glob("*.ttf"))]
    if not files:
        return
    try:
        if sys.platform.startswith("win"):
            fr_private = 0x10
            for f in files:
                ctypes.windll.gdi32.AddFontResourceExW(f, fr_private, 0)
        elif sys.platform == "darwin":
            cf = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
            ct = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreText.framework/CoreText")
            cf.CFURLCreateFromFileSystemRepresentation.restype = ctypes.c_void_p
            cf.CFURLCreateFromFileSystemRepresentation.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                                                   ctypes.c_long, ctypes.c_bool]
            ct.CTFontManagerRegisterFontsForURL.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
            for f in files:
                raw = f.encode()
                url = cf.CFURLCreateFromFileSystemRepresentation(None, raw, len(raw), False)
                ct.CTFontManagerRegisterFontsForURL(url, 1, None)   # 1 = process scope
        else:
            lib = ctypes.util.find_library("fontconfig")
            if lib:
                fc = ctypes.CDLL(lib)
                fc.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
                for f in files:
                    fc.FcConfigAppFontAddFile(None, f.encode())
    except Exception:
        pass  # fall back to system fonts below


def _pick(root: tk.Misc, preferred: list[str]) -> str:
    available = {f.lower(): f for f in tkfont.families(root)}
    for name in preferred:
        if name.lower() in available:
            return available[name.lower()]
    return "TkDefaultFont"


class Fonts:
    """Type scale (points): 9 / 10 / 12 / 16 / 22, roughly a 1.25 ratio."""

    def __init__(self, root: tk.Misc):
        sans = _pick(root, ["IBM Plex Sans", "Segoe UI", "SF Pro Text", "Helvetica Neue", "Inter",
                            "Noto Sans", "DejaVu Sans"])
        semi = _pick(root, ["IBM Plex Sans SmBld", "IBM Plex Sans SemiBold"])
        mono = _pick(root, ["IBM Plex Mono", "Cascadia Mono", "Consolas", "Menlo", "DejaVu Sans Mono"])
        strong = (semi, "normal") if semi != "TkDefaultFont" else (sans, "bold")
        self.family = sans
        self.small = (sans, 9)
        self.body = (sans, 10)
        self.body_strong = (strong[0], 10, strong[1])
        self.section = (strong[0], 12, strong[1])
        self.title = (strong[0], 16, strong[1])
        self.figure = (sans, 22)
        self.figure_small = (sans, 13)
        self.mono = (mono, 9)
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            try:
                tkfont.nametofont(name).configure(family=sans, size=10)
            except tk.TclError:
                pass


# -- ttk styles ----------------------------------------------------------------
def apply(root: tk.Tk) -> Fonts:
    f = Fonts(root)
    root.configure(background=PAPER)
    root.option_add("*TCombobox*Listbox.font", f.body)
    root.option_add("*TCombobox*Listbox.background", PAPER)
    root.option_add("*TCombobox*Listbox.selectBackground", PETROL)
    s = ttk.Style(root)
    s.theme_use("clam")

    s.configure(".", background=PAPER, foreground=INK, font=f.body, bordercolor=HAIRLINE,
                lightcolor=PAPER, darkcolor=PAPER, troughcolor=WASH, focuscolor=BRASS,
                selectbackground=PETROL, selectforeground=PAPER, insertcolor=INK)

    # Surfaces
    s.configure("TFrame", background=PAPER)
    s.configure("Side.TFrame", background=PETROL)
    s.configure("Wash.TFrame", background=WASH)
    s.configure("Rule.TFrame", background=HAIRLINE)

    # Text
    s.configure("TLabel", background=PAPER, foreground=INK, font=f.body)
    s.configure("Muted.TLabel", foreground=MUTED, font=f.small)
    s.configure("Strong.TLabel", font=f.body_strong)
    s.configure("Section.TLabel", font=f.section)
    s.configure("Title.TLabel", font=f.title)
    s.configure("Figure.TLabel", font=f.figure)
    s.configure("FigureSmall.TLabel", font=f.figure_small)
    s.configure("Profit.Figure.TLabel", font=f.figure, foreground=PROFIT)
    s.configure("Loss.Figure.TLabel", font=f.figure, foreground=LOSS)
    s.configure("Wash.TLabel", background=WASH)
    s.configure("Side.TLabel", background=PETROL, foreground=PETROL_TEXT)
    s.configure("SideMuted.TLabel", background=PETROL, foreground=PETROL_MUTED, font=f.small)
    s.configure("Brand.TLabel", background=PETROL, foreground=PAPER, font=f.section)

    # Sidebar navigation: plain text rows; the selected one gets a brass bar (drawn in gui).
    s.configure("Nav.TLabel", background=PETROL, foreground=PETROL_TEXT, font=f.body, padding=(18, 9))
    s.configure("NavActive.TLabel", background=PETROL_2, foreground=PAPER, font=f.body_strong, padding=(18, 9))

    # Buttons
    s.configure("TButton", background=WASH, foreground=INK, bordercolor=HAIRLINE, lightcolor=WASH,
                darkcolor=WASH, padding=(14, 7), font=f.body, relief="flat", focusthickness=1)
    s.map("TButton", background=[("disabled", WASH), ("pressed", "#DDE5EA"), ("active", "#E7EDF1")],
          lightcolor=[("active", "#E7EDF1")], darkcolor=[("active", "#E7EDF1")],
          foreground=[("disabled", "#A9B4BB")],
          bordercolor=[("focus", BRASS), ("active", "#C3CDD3")])
    s.configure("Primary.TButton", background=PETROL, foreground=PAPER, bordercolor=PETROL,
                lightcolor=PETROL, darkcolor=PETROL, font=f.body_strong, padding=(16, 7))
    s.map("Primary.TButton", background=[("disabled", "#9DB0B9"), ("pressed", PETROL_2), ("active", PETROL_2)],
          foreground=[("disabled", "#E6ECEF")], bordercolor=[("focus", BRASS)],
          lightcolor=[("active", PETROL_2)], darkcolor=[("active", PETROL_2)])
    s.configure("Danger.TButton", background="#FBEFED", foreground=LOSS, bordercolor="#EBC9C5",
                lightcolor="#FBEFED", darkcolor="#FBEFED")
    s.map("Danger.TButton", background=[("active", LOSS_TINT)], lightcolor=[("active", LOSS_TINT)],
          darkcolor=[("active", LOSS_TINT)], bordercolor=[("focus", LOSS)])
    s.configure("Link.TButton", background=PAPER, foreground=PETROL, bordercolor=PAPER, lightcolor=PAPER,
                darkcolor=PAPER, padding=(6, 7))
    s.map("Link.TButton", background=[("active", PAPER)], lightcolor=[("active", PAPER)],
          darkcolor=[("active", PAPER)], foreground=[("active", BRASS)], bordercolor=[("focus", BRASS)])

    # Segmented choice (mode): radio buttons drawn as toggles
    s.configure("Segment.TRadiobutton", background=WASH, foreground=MUTED, padding=(14, 7),
                indicatorsize=0, indicatormargin=0, indicatorrelief="flat", font=f.body,
                bordercolor=HAIRLINE, focuscolor=WASH)
    s.layout("Segment.TRadiobutton", [("Radiobutton.padding", {"sticky": "nswe", "children": [
        ("Radiobutton.label", {"sticky": "nswe"})]})])
    s.map("Segment.TRadiobutton",
          background=[("selected", PAPER), ("active", "#E9EEF1")],
          foreground=[("selected", INK)], font=[("selected", f.body_strong)])

    s.configure("TCheckbutton", background=PAPER, foreground=INK, indicatorbackground=PAPER,
                indicatorforeground=PETROL, focuscolor=PAPER)
    s.map("TCheckbutton", indicatorbackground=[("selected", PAPER)], background=[("active", PAPER)])

    # Inputs
    field = dict(fieldbackground=WASH, background=WASH, bordercolor=HAIRLINE, lightcolor=WASH,
                 darkcolor=WASH, padding=(7, 5), foreground=INK)
    s.configure("TEntry", **field)
    s.map("TEntry", bordercolor=[("focus", BRASS)], lightcolor=[("focus", BRASS)],
          fieldbackground=[("focus", PAPER), ("readonly", WASH)])
    s.configure("TCombobox", **field, arrowcolor=MUTED, arrowsize=12)
    s.map("TCombobox", bordercolor=[("focus", BRASS)], fieldbackground=[("readonly", WASH)],
          selectbackground=[("readonly", WASH)], selectforeground=[("readonly", INK)],
          background=[("active", WASH)])

    # Tables
    s.configure("Treeview", background=PAPER, fieldbackground=PAPER, foreground=INK, bordercolor=HAIRLINE,
                lightcolor=PAPER, darkcolor=PAPER, rowheight=26, font=f.body)
    s.map("Treeview", background=[("selected", PETROL)], foreground=[("selected", PAPER)])
    s.configure("Treeview.Heading", background=PAPER, foreground=MUTED, font=f.small, relief="flat",
                bordercolor=HAIRLINE, lightcolor=PAPER, darkcolor=HAIRLINE, padding=(6, 6))
    s.map("Treeview.Heading", background=[("active", WASH)])

    # Scrollbars, progress, panes
    for orient in ("Vertical", "Horizontal"):
        s.configure(f"{orient}.TScrollbar", background="#C9D2D8", troughcolor=PAPER, bordercolor=PAPER,
                    lightcolor="#C9D2D8", darkcolor="#C9D2D8", arrowcolor=MUTED, gripcount=0, arrowsize=11)
        s.map(f"{orient}.TScrollbar", background=[("active", "#AEB9C0")])
    s.configure("Horizontal.TProgressbar", background=BRASS, troughcolor=WASH, bordercolor=WASH,
                lightcolor=BRASS, darkcolor=BRASS, thickness=4)
    s.configure("TPanedwindow", background=PAPER)
    s.configure("Sash", sashthickness=8, background=PAPER, gripcount=0)
    return f
