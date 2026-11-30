# -*- coding: utf-8 -*-
"""Left rail of turn ticks: one bar per user question, click to jump.

ZCode's ``ConversationTurnNavigator`` is a thin column of short horizontal bars
along the left edge of the timeline.  The bar for the turn you are reading is
brighter and wider; the rest fade with distance.  It appears only once a
conversation has at least two turns, and it never takes layout space — it is an
overlay, so the message column keeps its full width.

NovaDes keeps that behaviour: the rail owns no conversation state, it is told
which rows are user turns and which one is currently in view.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from ..theme import tokens_for

_RAIL_WIDTH = 34
_BAR_HEIGHT = 2
_BAR_WIDTH = 12
_BAR_GAP = 8
_PADDING = 6


class TurnRail(QWidget):
    """Overlay column of turn ticks drawn on the left edge of the chat."""

    turnActivated = Signal(int)  # index into the turn list

    def __init__(self, view, parent=None):
        super(TurnRail, self).__init__(parent)
        self.view = view
        self._theme = "Dark"
        self._turns = []  # [(label, y_offset)]
        self._active = -1
        self._hover = -1
        self.setObjectName("chat_turn_rail")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedWidth(_RAIL_WIDTH)
        self.hide()

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def set_turns(self, labels):
        """``labels`` are the user prompts, oldest first."""
        self._turns = [str(label or "") for label in labels]
        self._active = min(self._active, len(self._turns) - 1)
        self._relayout()
        self.setVisible(len(self._turns) >= 2)
        self.raise_()
        self.update()

    def set_active(self, index):
        if index == self._active:
            return
        self._active = index
        self.update()

    @property
    def turns(self):
        return list(self._turns)

    # ------------------------------------------------------------------
    # Geometry
    # ------------------------------------------------------------------
    def _content_height(self):
        if not self._turns:
            return 0
        return len(self._turns) * (_BAR_HEIGHT + _BAR_GAP) - _BAR_GAP

    def _relayout(self):
        host = self.parentWidget()
        if host is None:
            return
        # ZCode caps the rail at ``100% - 6rem`` so it never runs under the
        # header or the composer.
        limit = max(24, host.height() - 96)
        height = min(limit, self._content_height() + _PADDING * 2)
        height = max(_BAR_HEIGHT + _PADDING * 2, height)
        top = max(0, (host.height() - height) // 2)
        self.setGeometry(2, top, _RAIL_WIDTH, height)

    def _bar_rect(self, index):
        y = _PADDING + index * (_BAR_HEIGHT + _BAR_GAP)
        # Keep the list vertically centred when it is shorter than the rail.
        spare = max(0, self.height() - _PADDING * 2 - self._content_height())
        y += spare // 2
        return QRectF(0, y, _BAR_WIDTH, _BAR_HEIGHT)

    def _index_at(self, pos):
        for index in range(len(self._turns)):
            rect = self._bar_rect(index)
            hit = QRectF(rect.x() - 2, rect.y() - _BAR_GAP / 2.0, 24, rect.height() + _BAR_GAP)
            if hit.contains(pos):
                return index
        return -1

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------
    def paintEvent(self, event):  # noqa: N802 - Qt override
        if not self._turns:
            return
        tokens = tokens_for(self._theme)
        muted = QColor(tokens["text_disabled"])
        focus = QColor(tokens["text"])
        # ZCode's "peak" shape: the bar under the focus is 2.6× wide and opaque,
        # neighbours taper to 1.7× / 1.25× / 1× with falling opacity.
        widths = (2.6, 1.7, 1.25, 1.0)
        alphas = (1.0, 0.86, 0.72, 0.58)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(Qt.PenStyle.NoPen))

        reference = self._hover if self._hover >= 0 else self._active
        for index in range(len(self._turns)):
            rect = self._bar_rect(index)
            if reference < 0:
                distance = 3
            else:
                distance = min(3, abs(index - reference))
            colour = QColor(focus if distance == 0 else muted)
            colour.setAlphaF(alphas[distance])
            rect.setWidth(min(_BAR_WIDTH * widths[distance], self.width() - 2))
            painter.setBrush(colour)
            painter.drawRoundedRect(rect, 1, 1)
        painter.end()

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def mouseMoveEvent(self, event):  # noqa: N802 - Qt override
        index = self._index_at(event.position())
        if index != self._hover:
            self._hover = index
            self.update()
            if index >= 0:
                QToolTip.showText(event.globalPosition().toPoint(), self._turns[index], self)
        super(TurnRail, self).mouseMoveEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        if self._hover != -1:
            self._hover = -1
            self.update()
        QToolTip.hideText()
        super(TurnRail, self).leaveEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            index = self._index_at(event.position())
            if index >= 0:
                self.turnActivated.emit(index)
                return
        super(TurnRail, self).mouseReleaseEvent(event)

    def apply_theme(self, theme_name):
        self._theme = theme_name
        self.update()
