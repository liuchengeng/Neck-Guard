from __future__ import annotations

import os
from pathlib import Path
from tkinter import ttk

from PIL import ImageFont

CANVAS = "#090C10"
SURFACE = "#0F141A"
SURFACE_ELEVATED = "#151B22"
SURFACE_ACTIVE = "#151B22"
BORDER = "#28323D"
BORDER_STRONG = "#3A4653"
TEXT = "#F3F6F8"
TEXT_BODY = "#C8D0D8"
TEXT_MUTED = "#8793A0"
TEXT_DISABLED = "#62707E"
ACTION = "#FFFFFF"
ACTION_TEXT = "#06090D"
STABLE = "#55D69B"
WARNING = "#F4BC43"
ALERT = "#FF6161"
ACTIVE = "#62B8FF"
INACTIVE = "#62707E"
ACTIVE_SOFT = "#10283A"
STABLE_SOFT = "#10271F"

FONT_FAMILY = "Segoe UI"
FONT_FALLBACK = "Microsoft YaHei UI"


def pillow_font(size: int, *, bold: bool = False) -> ImageFont.ImageFont:
    for candidate in _font_candidates(bold=bold):
        if candidate.exists():
            try:
                return ImageFont.truetype(str(candidate), size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def configure_ttk_style(root: object) -> ttk.Style:
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass

    style.configure("NG.TFrame", background=CANVAS)
    style.configure("NG.Surface.TFrame", background=SURFACE)
    style.configure("NG.TLabel", background=CANVAS, foreground=TEXT_BODY, font=(FONT_FAMILY, 10))
    style.configure(
        "NG.Title.TLabel",
        background=CANVAS,
        foreground=TEXT,
        font=(FONT_FAMILY, 20, "bold"),
    )
    style.configure(
        "NG.Section.TLabel",
        background=CANVAS,
        foreground=TEXT,
        font=(FONT_FAMILY, 10, "bold"),
    )
    style.configure(
        "NG.Caption.TLabel",
        background=CANVAS,
        foreground=TEXT_MUTED,
        font=(FONT_FAMILY, 10),
    )
    style.configure(
        "NG.TCheckbutton",
        background=CANVAS,
        foreground=TEXT_BODY,
        font=(FONT_FAMILY, 10),
        focuscolor=ACTIVE,
    )
    style.map(
        "NG.TCheckbutton",
        background=[("active", CANVAS)],
        foreground=[("disabled", TEXT_DISABLED), ("active", TEXT)],
        indicatorcolor=[("selected", ACTION), ("!selected", SURFACE_ACTIVE)],
    )
    style.configure(
        "NG.TEntry",
        fieldbackground=SURFACE_ACTIVE,
        foreground=TEXT,
        insertcolor=TEXT,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        padding=8,
    )
    style.map(
        "NG.TEntry",
        bordercolor=[("focus", BORDER_STRONG)],
        lightcolor=[("focus", BORDER_STRONG)],
        darkcolor=[("focus", BORDER_STRONG)],
    )
    style.configure(
        "NG.TCombobox",
        fieldbackground=SURFACE_ACTIVE,
        background=SURFACE_ACTIVE,
        foreground=TEXT,
        arrowcolor=TEXT_BODY,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        padding=7,
    )
    style.map(
        "NG.TCombobox",
        fieldbackground=[("readonly", SURFACE_ACTIVE)],
        foreground=[("readonly", TEXT)],
        bordercolor=[("focus", BORDER_STRONG)],
        arrowcolor=[("active", TEXT)],
    )
    style.configure(
        "NG.Primary.TButton",
        background=ACTION,
        foreground=ACTION_TEXT,
        bordercolor=ACTION,
        lightcolor=ACTION,
        darkcolor=ACTION,
        font=(FONT_FAMILY, 10, "bold"),
        padding=(16, 9),
    )
    style.map(
        "NG.Primary.TButton",
        background=[("pressed", "#E8E8E8"), ("active", "#F4F4F4")],
        foreground=[("disabled", TEXT_DISABLED)],
    )
    style.configure(
        "NG.Secondary.TButton",
        background=SURFACE_ACTIVE,
        foreground=TEXT,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        font=(FONT_FAMILY, 10),
        padding=(14, 9),
    )
    style.map(
        "NG.Secondary.TButton",
        background=[("pressed", SURFACE), ("active", "#202224")],
        bordercolor=[("focus", BORDER_STRONG)],
    )
    style.configure(
        "NG.Horizontal.TProgressbar",
        troughcolor=SURFACE_ACTIVE,
        background=ACTIVE,
        bordercolor=SURFACE_ACTIVE,
        lightcolor=ACTIVE,
        darkcolor=ACTIVE,
        thickness=6,
    )
    style.configure(
        "NG.Vertical.TScrollbar",
        background=SURFACE_ACTIVE,
        troughcolor=CANVAS,
        bordercolor=CANVAS,
        lightcolor=SURFACE_ACTIVE,
        darkcolor=SURFACE_ACTIVE,
        arrowcolor=TEXT_MUTED,
        width=12,
    )
    style.map(
        "NG.Vertical.TScrollbar",
        background=[("active", BORDER_STRONG), ("pressed", BORDER_STRONG)],
        arrowcolor=[("active", TEXT)],
    )
    return style


def _font_candidates(*, bold: bool) -> tuple[Path, ...]:
    windir = Path(os.environ.get("WINDIR", "C:\\Windows"))
    fonts_dir = windir / "Fonts"
    if bold:
        return (
            fonts_dir / "segoeuib.ttf",
            fonts_dir / "msyhbd.ttc",
            fonts_dir / "msyh.ttc",
        )
    return (
        fonts_dir / "segoeui.ttf",
        fonts_dir / "msyhui.ttc",
        fonts_dir / "msyh.ttc",
    )
