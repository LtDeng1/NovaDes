# -*- coding: utf-8 -*-
"""ZCode-style message rows: right-aligned user bubble, open assistant text."""

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .ai_markdown import render_markdown
from .ai_message_actions import MessageActions, format_message_time
from ..theme import tokens_for

__all__ = ["MessageActions", "UserMessageBubble", "AssistantMessageView"]


class _HoverMessageRow(QWidget):
    """Reveals copy actions while the pointer is anywhere over the row."""

    def __init__(self, parent=None):
        super(_HoverMessageRow, self).__init__(parent)
        self.setObjectName("chat_message_row")

    def watch_hover(self, widgets):
        for widget in widgets:
            widget.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Enter:
            self.actions.reveal(True)
        elif event.type() == QEvent.Type.Leave and not self.underMouse():
            self.actions.reveal(False)
        return super(_HoverMessageRow, self).eventFilter(obj, event)


class UserMessageBubble(_HoverMessageRow):
    """Right-aligned rounded bubble with hover copy/edit actions and a time."""

    editRequested = Signal(str)  # original text

    def __init__(self, text="", parent=None, created_at=None):
        super(UserMessageBubble, self).__init__(parent)
        self._created_at = created_at
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addStretch(1)

        column = QVBoxLayout()
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)

        self.bubble = QLabel(self)
        self.bubble.setObjectName("chat_bubble")
        self.bubble.setProperty("role", "user")
        # Set the size in code so width checks do not run against the pre-QSS
        # default font before the stylesheet is polished.
        font = self.bubble.font()
        font.setPixelSize(14)
        self.bubble.setFont(font)
        self.bubble.setWordWrap(True)
        self.bubble.setTextFormat(Qt.TextFormat.PlainText)
        self.bubble.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.bubble.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Minimum)
        column.addWidget(self.bubble, 0, Qt.AlignmentFlag.AlignRight)

        self.actions = MessageActions(align_right=True, parent=self, editable=True)
        self.actions.editRequested.connect(self._emit_edit)
        column.addWidget(self.actions, 0, Qt.AlignmentFlag.AlignRight)
        row.addLayout(column)

        self.setText(text)
        self.actions.set_complete(True)
        self.actions.set_time(format_message_time(self._created_at))
        self.watch_hover(
            [self, self.bubble, self.actions, self.actions.btn_copy, self.actions.btn_edit]
        )

    def _emit_edit(self):
        self.editRequested.emit(self.bubble.text())

    def text(self):
        return self.bubble.text()

    def setText(self, text):
        self.bubble.setText(text or "")
        self.actions.set_text(text)
        self._sync_width()

    def resizeEvent(self, event):
        super(UserMessageBubble, self).resizeEvent(event)
        self._sync_width()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super(UserMessageBubble, self).showEvent(event)
        self._sync_width()

    def changeEvent(self, event):  # noqa: N802 - Qt override
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._sync_width()
        super(UserMessageBubble, self).changeEvent(event)

    def _sync_width(self):
        bubble = getattr(self, "bubble", None)
        if bubble is None:
            return
        width = self.width() if self.width() > 0 else 300
        max_width = max(200, int(width * 0.86))
        self.bubble.setMaximumWidth(max_width)
        metrics = self.bubble.fontMetrics()
        lines = self.bubble.text().splitlines() or [""]
        # 32px QSS padding + border + QLabel's internal document margin.
        natural = max(metrics.horizontalAdvance(line) for line in lines) + 52
        self.bubble.setMinimumWidth(min(max_width, max(0, natural)))

    def apply_theme(self, theme_name):
        self.actions.apply_theme(theme_name)


class AssistantMessageView(_HoverMessageRow):
    """Full-width assistant text with a hover copy action, no bubble chrome.

    The answer is rendered as Markdown while it streams and after it settles:
    ZCode shows headings, lists, inline code and fenced blocks rather than the
    raw markers, and NovaDes matches that reading hierarchy.
    """

    def __init__(self, text="", parent=None, created_at=None):
        super(AssistantMessageView, self).__init__(parent)
        self._text = ""
        self._theme = "Dark"
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.label = QLabel(self)
        self.label.setObjectName("chat_text")
        self.label.setProperty("role", "assistant")
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.TextFormat.RichText)
        self.label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.LinksAccessibleByMouse
        )
        self.label.setOpenExternalLinks(True)
        self.label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        layout.addWidget(self.label)

        self.actions = MessageActions(align_right=False, parent=self)
        self.actions.set_time(format_message_time(created_at))
        layout.addWidget(self.actions)

        self.setText(text)
        self.watch_hover([self, self.label, self.actions, self.actions.btn_copy])

    def text(self):
        return self._text

    def setText(self, text):
        self._text = text or ""
        self.label.setText(render_markdown(self._text, tokens_for(self._theme)))
        self.actions.set_text(self._text)

    def set_complete(self, complete):
        self.actions.set_complete(complete)
        self.actions.setVisible(bool(complete))

    def apply_theme(self, theme_name):
        self._theme = theme_name
        self.actions.apply_theme(theme_name)
        if self._text:
            self.label.setText(render_markdown(self._text, tokens_for(theme_name)))
