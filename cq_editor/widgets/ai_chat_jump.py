# -*- coding: utf-8 -*-
"""Floating "back to bottom" button for the conversation scroller.

ZCode pins a round outline button to the bottom-right of the timeline and only
shows it once the reader has scrolled away from the live end of the stream.
NovaDes keeps the same rule: follow the stream while the reader is at the
bottom, stop following once they scroll up, and offer one click back.
"""

from PySide6.QtCore import QEvent, QPoint, QSize, Qt
from PySide6.QtWidgets import QToolButton
import qtawesome as qta

from ..theme import tokens_for

_MARGIN = 14
_STICKY_PX = 60


class ScrollToBottomButton(QToolButton):
    """Round overlay button; hidden while the view already sits at the bottom."""

    def __init__(self, view, parent=None):
        super(ScrollToBottomButton, self).__init__(parent)
        self.view = view
        self._theme = "Dark"
        self.setObjectName("chat_jump_bottom")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(30, 30)
        self.setIconSize(QSize(14, 14))
        self.setToolTip("滚动到底部")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.clicked.connect(self._jump)
        self.hide()
        self.apply_theme(self._theme)

    def _jump(self):
        bar = self.view.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())
        self.hide()

    def sync(self):
        """Shows the button only when the reader is away from the stream end."""
        bar = self.view.scroll.verticalScrollBar()
        away = (bar.maximum() - bar.value()) > _STICKY_PX
        self.setVisible(away)
        if away:
            self.reposition()
            self.raise_()

    def reposition(self):
        host = self.parentWidget()
        if host is None:
            return
        self.move(
            QPoint(
                max(0, host.width() - self.width() - _MARGIN),
                max(0, host.height() - self.height() - _MARGIN),
            )
        )

    def apply_theme(self, theme_name):
        self._theme = theme_name
        tokens = tokens_for(theme_name)
        self.setIcon(qta.icon("fa5s.arrow-down", color=tokens["text_secondary"]))


def attach_scroll_tracking(view, button):
    """Keeps the button in sync with the scrollbar and the host resize."""
    bar = view.scroll.verticalScrollBar()
    bar.valueChanged.connect(lambda _value: button.sync())
    bar.rangeChanged.connect(lambda _min, _max: button.sync())
    bar.valueChanged.connect(lambda _value: _sync_rail(view))
    view.installEventFilter(view)
    view.scroll.viewport().installEventFilter(view)
    button.sync()


def _sync_rail(view):
    rail = getattr(view, "turn_rail", None)
    update = getattr(view, "_update_active_turn", None)
    if rail is not None and callable(update):
        update()


def handle_scroll_event(view, obj, event):
    """Repositions overlays on host/viewport resizes."""
    button = getattr(view, "jump_button", None)
    rail = getattr(view, "turn_rail", None)
    if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
        if obj is view or obj is view.scroll.viewport():
            if button is not None:
                button.reposition()
            if rail is not None:
                # Relayout even while hidden: ``set_turns`` runs before the
                # panel has its final height, so the first geometry is stale.
                rail._relayout()
                if rail.isVisible():
                    rail.raise_()
