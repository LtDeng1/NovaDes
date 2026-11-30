# -*- coding: utf-8 -*-
"""Shared rows for the composer popups (model menu, thinking picker).

ZCode's dropdown items are a glyph, a label and an optional trailing badge in a
32px rounded row.  ``MenuRow`` is that row as a plain ``QFrame`` so the popups
can use it outside a ``QMenu``; ``divider`` and ``heading`` are the two
separators every page in the model menu uses.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy
import qtawesome as qta

from ..theme import tokens_for


class MenuRow(QFrame):
    """A clickable menu line: leading glyph, label and trailing slot."""

    clicked = Signal()

    def __init__(self, text, icon="", parent=None):
        super(MenuRow, self).__init__(parent)
        self.setObjectName("model_menu_row")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFixedHeight(30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._theme = "Dark"
        self._icon_name = icon
        self._icon_color = ""

        row = QHBoxLayout(self)
        row.setContentsMargins(8, 0, 8, 0)
        row.setSpacing(8)
        self.icon = QLabel(self)
        self.icon.setFixedSize(12, 12)
        self.icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        row.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignVCenter)
        self.label = QLabel(text, self)
        self.label.setObjectName("model_menu_row_label")
        self.label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        row.addWidget(self.label, 1)
        self.trailing = QLabel("", self)
        self.trailing.setObjectName("model_menu_row_trailing")
        # Minimum, not Preferred: the name label stretches and would otherwise
        # squeeze the trailing text (「已停用」 / ✓) down to zero width.
        self.trailing.setSizePolicy(
            QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Preferred
        )
        self.trailing.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        row.addWidget(self.trailing, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", bool(selected))
        self.style().unpolish(self)
        self.style().polish(self)
        self._sync_icon()

    def set_icon(self, name: str, color: str = "") -> None:
        """Swaps the leading glyph; ``color`` overrides the theme colour."""
        self._icon_name = name
        self._icon_color = color
        self._sync_icon()

    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        self._sync_icon()

    def _sync_icon(self) -> None:
        if not self._icon_name:
            self.icon.clear()
            return
        tokens = tokens_for(self._theme)
        color = self._icon_color or (
            tokens["accent"] if self.property("selected") else tokens["text_muted"]
        )
        self.icon.setPixmap(qta.icon(self._icon_name, color=color).pixmap(12, 12))

    def mouseReleaseEvent(self, event):  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            self.clicked.emit()
        super(MenuRow, self).mouseReleaseEvent(event)


def divider(parent=None):
    line = QFrame(parent)
    line.setObjectName("model_menu_divider")
    line.setFixedHeight(1)
    line.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    return line


def heading(text, parent=None):
    label = QLabel(text, parent)
    label.setObjectName("model_menu_heading")
    return label


__all__ = ["MenuRow", "divider", "heading"]
