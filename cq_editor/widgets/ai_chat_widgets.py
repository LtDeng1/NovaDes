# -*- coding: utf-8 -*-
"""Chat row widgets for tool calls and inline notices.

``ToolEventRow`` and ``TOOL_LABELS`` live in ``ai_chat_tool_row`` so both
modules stay small; they are re-exported here for existing imports.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
)
import qtawesome as qta

from ..theme import tokens_for
from .ai_chat_tool_row import TOOL_LABELS, ToolEventRow  # noqa: F401 - re-export

__all__ = ["TOOL_LABELS", "ToolEventRow", "NoticeRow"]


class NoticeRow(QFrame):
    """A non-conversational line: errors, cancellation, hints."""

    _ICONS = {
        "info": ("fa5s.info-circle", "info"),
        "warning": ("fa5s.exclamation-triangle", "warning"),
        "error": ("fa5s.times-circle", "danger"),
        "success": ("fa5s.check-circle", "success"),
    }

    def __init__(self, text: str, kind: str = "info", parent=None):
        super(NoticeRow, self).__init__(parent)
        self._theme = "Dark"
        self._kind = kind if kind in self._ICONS else "info"
        self.setObjectName("chat_notice")
        self.setProperty("kind", self._kind)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(8)
        self.icon_label = QLabel(self)
        self.icon_label.setFixedSize(14, 14)
        self.icon_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        layout.addWidget(self.icon_label, 0, Qt.AlignmentFlag.AlignTop)
        self.text_label = QLabel(text, self)
        self.text_label.setObjectName("chat_notice_text")
        self.text_label.setWordWrap(True)
        self.text_label.setTextFormat(Qt.TextFormat.PlainText)
        self.text_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        layout.addWidget(self.text_label, 1)
        self.apply_theme("Dark")

    def set_text(self, text: str) -> None:
        self.text_label.setText(text)

    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        icon_name, token = self._ICONS[self._kind]
        self.icon_label.setPixmap(
            qta.icon(icon_name, color=tokens_for(theme_name)[token]).pixmap(14, 14)
        )
