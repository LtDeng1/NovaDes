# -*- coding: utf-8 -*-
"""Applies the NovaDes theme and exposes the currently active tokens."""

from PySide6.QtGui import QPalette, QColor
from PySide6.QtWidgets import QApplication
import qtawesome as qta

from .qss import build_qss
from .tokens import DARK, LIGHT, tokens_for

_current_theme = "Dark"


def get_palette(tokens):
    """Builds a QPalette for widgets that are not covered by QSS."""
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(tokens["bg_window"]))
    palette.setColor(QPalette.WindowText, QColor(tokens["text"]))
    palette.setColor(QPalette.Base, QColor(tokens["editor_bg"]))
    palette.setColor(QPalette.AlternateBase, QColor(tokens["bg_panel_alt"]))
    palette.setColor(QPalette.ToolTipBase, QColor(tokens["bg_card"]))
    palette.setColor(QPalette.ToolTipText, QColor(tokens["text"]))
    palette.setColor(QPalette.Text, QColor(tokens["text"]))
    palette.setColor(QPalette.Button, QColor(tokens["bg_card"]))
    palette.setColor(QPalette.ButtonText, QColor(tokens["text"]))
    palette.setColor(QPalette.BrightText, QColor(tokens["danger"]))
    palette.setColor(QPalette.Link, QColor(tokens["accent"]))
    palette.setColor(QPalette.Highlight, QColor(tokens["selection"]))
    palette.setColor(QPalette.HighlightedText, QColor(tokens["selection_text"]))
    palette.setColor(QPalette.PlaceholderText, QColor(tokens["text_muted"]))
    palette.setColor(QPalette.Mid, QColor(tokens["border"]))
    palette.setColor(QPalette.Dark, QColor(tokens["border_strong"]))
    palette.setColor(QPalette.Shadow, QColor(tokens["bg_window"]))
    palette.setColor(QPalette.Light, QColor(tokens["bg_card"]))

    palette.setColor(QPalette.Disabled, QPalette.WindowText, QColor(tokens["text_disabled"]))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor(tokens["text_disabled"]))
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(tokens["text_disabled"]))
    return palette


def apply_theme(app=None, theme_name="Dark"):
    """Applies the palette, stylesheet and icon defaults for ``theme_name``."""
    global _current_theme

    if app is None:
        app = QApplication.instance()
    if not app:
        return

    theme_name = "Light" if theme_name == "Light" else "Dark"
    tokens = tokens_for(theme_name)

    app.setStyle("Fusion")
    app.setPalette(get_palette(tokens))
    app.setStyleSheet(build_qss(tokens))

    try:
        qta.set_defaults(
            color=tokens["text_secondary"],
            color_active=tokens["accent_hover"],
        )
    except Exception:
        pass

    _current_theme = theme_name


def current_theme():
    return _current_theme


def current_tokens():
    return tokens_for(_current_theme)
