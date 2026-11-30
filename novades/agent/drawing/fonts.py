# -*- coding: utf-8 -*-
"""Bundled Noto Sans SC registration for the ReportLab drawing backend."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

FONT_NAME = "NotoSansSC"
FONT_FILE = "NotoSansSC-Regular.ttf"


@lru_cache(maxsize=1)
def font_path() -> Path | None:
    """Returns the bundled OFL font, or None when it was not packaged."""
    root = Path(__file__).resolve().parents[2]
    path = root / "assets" / "fonts" / FONT_FILE
    return path if path.is_file() else None


@lru_cache(maxsize=1)
def register_font() -> str:
    """Registers the bundled font with ReportLab; empty means unavailable."""
    path = font_path()
    if path is None:
        return ""
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
    except ImportError:
        return ""
    try:
        if FONT_NAME not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(FONT_NAME, str(path)))
    except Exception:  # noqa: BLE001 - an unreadable font falls back to ASCII
        return ""
    return FONT_NAME


def has_unicode_font() -> bool:
    return bool(register_font())


__all__ = [
    "FONT_FILE",
    "FONT_NAME",
    "font_path",
    "has_unicode_font",
    "register_font",
]