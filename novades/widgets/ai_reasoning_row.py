# -*- coding: utf-8 -*-
"""ZCode-style reasoning block: one collapsible line for the model's thinking.

ZCode renders reasoning as its own row, not as part of the assistant message:

* while streaming the row shows ``思考中`` plus the last non-empty line of the
  reasoning as a single-line, left-scrolling summary;
* once finished it collapses to ``思考 · N 秒`` and the full text sits behind
  the chevron, inside a left-ruled, height-capped editor.

Two details keep a long stream responsive.  Token deltas only append to
``_text`` and update the one-line summary; the full body is written at most a
few times per second (adaptive throttle) and only while the block is open.
The body is a read-only text editor with its own scrollbar, so its size never
follows the document height -- resizing a wrapped label to the full text was
what froze the UI on multi-hundred-kilobyte reasoning.

The block never auto-opens: a long reasoning stream would otherwise push the
tool rows and the answer off screen.  A user who opens it keeps it open, which
is why the completion collapse only applies before any interaction.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QTextOption
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta

from ..theme import tokens_for
from .ai_duration import format_duration
from .ai_reasoning_body import ReasoningBodyMixin
from .ai_reasoning_fit import CONTENT_MIN_HEIGHT
from .elided_label import ElidedLabel

# The streaming summary is elided to one line; only its tail can be visible,
# so the full reasoning is never measured again just to update it.
SUMMARY_TAIL_CHARS = 320


def last_line(text: str) -> str:
    """Returns the last non-empty line, the part ZCode shows while streaming."""
    stripped = (text or "").replace("\r\n", "\n").rstrip()
    return stripped.rsplit("\n", 1)[-1].strip() if stripped else ""


class ReasoningRow(ReasoningBodyMixin, QWidget):
    """A single thinking block: summary line on top, text behind the chevron."""

    def __init__(self, parent=None):
        super(ReasoningRow, self).__init__(parent)
        self.setObjectName("chat_reasoning")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)

        self._theme = "Dark"
        self._text = ""
        self._streaming = True
        self._user_interacted = False
        self._started_at = time.monotonic()
        self._elapsed = 0
        self._body_text = ""
        self._fit_width = -1
        self._fitting = False
        self._sync_cost = 0.0

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 2, 0, 2)
        outer.setSpacing(0)

        self.header = QWidget(self)
        self.header.setObjectName("chat_reasoning_header")
        self.header.setCursor(Qt.CursorShape.PointingHandCursor)
        # The header is one text line; without a fixed height the outer layout
        # gave it all the surplus and pushed the thinking text out of view.
        self.header.setFixedHeight(22)
        self.header.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        row = QHBoxLayout(self.header)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        self.icon_label = QLabel(self.header)
        self.icon_label.setFixedSize(16, 16)
        self.icon_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        row.addWidget(self.icon_label, 0, Qt.AlignmentFlag.AlignVCenter)

        self.label = QLabel(self.header)
        self.label.setObjectName("chat_reasoning_label")
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        # ZCode's label is shrink-0: it keeps its own width so the chevron sits
        # right after it instead of being pushed to the panel edge.
        self.label.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred
        )
        row.addWidget(self.label, 0, Qt.AlignmentFlag.AlignVCenter)

        self.summary_label = ElidedLabel("", self.header)
        self.summary_label.setObjectName("chat_reasoning_summary")
        self.summary_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.summary_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        # ZCode keeps the trigger inline: the chevron follows the label, and
        # only the streaming summary (which is the expanding item) pushes it to
        # the far edge.  A hidden summary is skipped by the layout, so the
        # stretch below never pins the chevron to the right when it is empty.
        row.addWidget(self.summary_label, stretch=1)

        self.btn_toggle = QToolButton(self.header)
        self.btn_toggle.setObjectName("chat_reasoning_toggle")
        self.btn_toggle.setCheckable(True)
        self.btn_toggle.setFixedSize(20, 20)
        self.btn_toggle.setIconSize(QSize(12, 12))
        self.btn_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle.setToolTip("展开思考过程")
        self.btn_toggle.toggled.connect(self._on_toggled)
        row.addWidget(self.btn_toggle, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)

        self.header.installEventFilter(self)
        outer.addWidget(self.header)

        # ZCode draws the thinking text behind a hairline rule indented from
        # the icon.  The rule is its own 1px frame so it stays visible while
        # the text area scrolls inside it.
        self.content = QWidget(self)
        content_row = QHBoxLayout(self.content)
        content_row.setContentsMargins(7, 0, 0, 0)
        content_row.setSpacing(0)

        self.rule = QFrame(self.content)
        self.rule.setObjectName("chat_reasoning_rule")
        self.rule.setFixedWidth(1)
        self.rule.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        content_row.addWidget(self.rule)

        # The editor scrolls its own text.  It must never be resized to the
        # full document height: doing that to a wrapped QLabel on every token
        # delta was the freeze this widget used to suffer from.
        self.body = QPlainTextEdit(self.content)
        self.body.setObjectName("chat_reasoning_body")
        self.body.setReadOnly(True)
        self.body.setFrameShape(QFrame.Shape.NoFrame)
        self.body.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.body.setUndoRedoEnabled(False)
        self.body.setTabChangesFocus(True)
        self.body.document().setDocumentMargin(0)
        self.body.setFixedHeight(CONTENT_MIN_HEIGHT)
        self.body.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.body.viewport().installEventFilter(self)
        content_row.addWidget(self.body, stretch=1)
        self.content.hide()
        outer.addWidget(self.content)
        # Nothing inside this row grows: a parent that hands it surplus height
        # must not push the header away from the top edge.
        outer.addStretch(1)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)
        self._sync_timer = QTimer(self)
        self._sync_timer.setSingleShot(True)
        self._sync_timer.timeout.connect(self._sync_body)
        self.apply_theme(self._theme)
        self._refresh()

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------
    def append_text(self, text):
        if not text:
            return
        self._text += text
        self._refresh()

    def set_text(self, text):
        self._text = text or ""
        self._refresh()

    def finish(self, text=None):
        if text is not None:
            self._text = text or ""
        self._elapsed = max(1, int(time.monotonic() - self._started_at))
        self._streaming = False
        self._timer.stop()
        # ZCode: completion collapses the block only while the user has not
        # touched it, so an opened block is never yanked shut.
        if not self._user_interacted:
            self.btn_toggle.blockSignals(True)
            self.btn_toggle.setChecked(False)
            self.btn_toggle.blockSignals(False)
            self.content.hide()
        self._refresh()

    @property
    def text(self):
        return self._text

    def _on_toggled(self, checked):
        self._user_interacted = True
        self.content.setVisible(bool(checked))
        if checked:
            self._schedule_sync(0)
        self._sync_chevron()
        self.btn_toggle.setToolTip(
            "收起思考过程" if checked else "展开思考过程"
        )

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------
    def _refresh(self):
        if self._streaming:
            self.label.setText("思考中")
            self.summary_label.show()
            tail = last_line(self._text)[-SUMMARY_TAIL_CHARS:]
            self.summary_label.setText(tail)
            self._timer.start()
            self._schedule_sync()
        else:
            suffix = format_duration(self._elapsed) if self._elapsed else "几秒"
            self.label.setText("思考 · {}".format(suffix))
            self.summary_label.hide()
            self._timer.stop()
            self._sync_body()
        self._sync_chevron()

    def _tick(self):
        if not self._streaming:
            self._timer.stop()

    def _sync_chevron(self):
        expanded = self.btn_toggle.isChecked()
        name = "fa5s.chevron-down" if expanded else "fa5s.chevron-right"
        self.btn_toggle.setIcon(
            qta.icon(name, color=tokens_for(self._theme)["text_disabled"])
        )

    # ------------------------------------------------------------------
    # Interaction / theme
    # ------------------------------------------------------------------
    def enterEvent(self, event):  # noqa: N802 - Qt override
        self.header.setProperty("hover", True)
        self._repolish(self.header)
        super(ReasoningRow, self).enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        self.header.setProperty("hover", False)
        self._repolish(self.header)
        super(ReasoningRow, self).leaveEvent(event)

    def eventFilter(self, obj, event):
        if obj is self.header and event.type() == QEvent.Type.MouseButtonRelease:
            if event.button() == Qt.MouseButton.LeftButton:
                self.btn_toggle.toggle()
                return True
        if obj is self.body.viewport() and event.type() == QEvent.Type.Resize:
            self._fit_body_height()
        return super(ReasoningRow, self).eventFilter(obj, event)

    def resizeEvent(self, event):  # noqa: N802 - Qt override
        super(ReasoningRow, self).resizeEvent(event)
        self._fit_body_height()

    @staticmethod
    def _repolish(widget):
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def apply_theme(self, theme_name):
        self._theme = theme_name
        tokens = tokens_for(theme_name)
        self.icon_label.setPixmap(
            qta.icon("fa5s.brain", color=tokens["text_muted"]).pixmap(14, 14)
        )
        self._sync_chevron()