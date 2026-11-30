# -*- coding: utf-8 -*-
"""Scrollable conversation area with streaming bubbles, tool rows and notices."""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QScrollArea,
    QSizePolicy,
    QSpacerItem,
    QVBoxLayout,
    QWidget,
)

from .ai_chat_empty import SUGGESTIONS, ChatEmptyState
from .ai_chat_jump import ScrollToBottomButton, attach_scroll_tracking, handle_scroll_event
from .ai_chat_message import AssistantMessageView, UserMessageBubble
from .ai_chat_reasoning import ReasoningMixin
from .ai_chat_row_host import RowHost
from .ai_chat_tool_row import ToolEventRow
from .ai_chat_turns import TurnRailMixin
from .ai_chat_widgets import NoticeRow
from .ai_turn_rail import TurnRail

__all__ = ["SUGGESTIONS", "ChatView"]

_USER_GAP = 14
_ASSISTANT_GAP = 10
_TOOL_GAP = 2
_NOTICE_GAP = 10
# The reader counts as "at the live end" while the gap to the maximum stays
# within this many pixels.
_BOTTOM_SLOP = 60


class ChatView(ReasoningMixin, TurnRailMixin, QWidget):
    """Conversation history with a ZCode-style empty state and prompt chips."""

    suggestionSelected = Signal(str)
    editRequested = Signal(str)  # user asked to edit and resend a message

    def __init__(self, parent=None):
        super(ChatView, self).__init__(parent)
        self.setObjectName("chat_view")
        self._theme = "Dark"
        self._stream_host = None
        self._stream_view = None
        self._stream_text = ""
        self._tool_rows = {}
        self._reasoning_row = None
        self._answer_reasoning_row = None
        self._user_rows = []
        # Sticky-bottom: a zero-delay scroll request can run before Qt has
        # laid out the rows that were just inserted, leaving the view short of
        # the new maximum.  Remember whether the reader was following the live
        # end so a later range change can finish the scroll.
        self._follow_bottom = True

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.scroll = QScrollArea(self)
        self.scroll.setObjectName("chat_scroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self.chat_area = QWidget(self.scroll)
        self.chat_area.setObjectName("chat_area")
        self.messages_layout = QVBoxLayout(self.chat_area)
        self.messages_layout.setContentsMargins(2, 2, 2, 4)
        self.messages_layout.setSpacing(0)

        self.empty_state = ChatEmptyState(self.chat_area)
        self.empty_state.suggestionSelected.connect(self.suggestionSelected.emit)
        self.messages_layout.addWidget(self.empty_state)

        # Every row is fixed-height (Maximum), so nothing would absorb the
        # surplus of a short conversation.  Without this trailing stretch the
        # layout distributes that space between the rows instead, which spread
        # a four-row chat across the whole panel.  It is dropped again while
        # the welcome state is up, because that state centres itself.
        self._trailing_stretch = QSpacerItem(
            0, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding
        )
        self.messages_layout.addItem(self._trailing_stretch)

        self.scroll.setWidget(self.chat_area)
        outer.addWidget(self.scroll)

        # ZCode pins a round "back to bottom" button to the timeline corner.
        # It lives on this widget (not on the scroll area) so it can float over
        # the scrollbar without being clipped by the viewport.
        self.jump_button = ScrollToBottomButton(self, self)
        attach_scroll_tracking(self, self.jump_button)

        # Streaming text and the plan panel change the scroll range after the
        # deferred scroll has already run, so follow the bottom here too while
        # the reader has not scrolled away.
        bar = self.scroll.verticalScrollBar()
        bar.valueChanged.connect(self._on_scroll_value_changed)
        bar.rangeChanged.connect(self._on_scroll_range_changed)

        # ZCode's turn navigator: one tick per user question on the left edge.
        # It is an overlay, so it never narrows the message column.
        self.turn_rail = TurnRail(self, self)
        self.turn_rail.turnActivated.connect(self.scroll_to_turn)

        self._timer = QTimer(self)
        self._timer.setInterval(60000)
        self._timer.timeout.connect(self.empty_state.update_greeting)
        self._timer.start()

    # ------------------------------------------------------------------
    # Messages
    # ------------------------------------------------------------------
    def append_message(self, text, is_user=True, created_at=None):
        """Appends one complete message bubble."""
        self._hide_empty()
        if is_user:
            row = UserMessageBubble(text, self.chat_area, created_at=created_at)
            row.editRequested.connect(self.editRequested.emit)
            host = RowHost(row, _USER_GAP, self.chat_area)
            self._user_rows.append(row)
            self._sync_turn_rail()
        else:
            row = AssistantMessageView(text, self.chat_area, created_at=created_at)
            row.set_complete(True)
            host = RowHost(row, _ASSISTANT_GAP, self.chat_area)
        row.apply_theme(self._theme)
        self._insert(host)
        self._scroll_to_bottom()
        return row

    def begin_assistant(self):
        """Starts an empty assistant row that will be filled by deltas."""
        if self._stream_view is not None:
            return self._stream_view
        self._hide_empty()
        # The reasoning block belongs to the same turn and sits above the
        # answer.  Remember it so a reasoning delta interleaved after the
        # answer starts is appended there instead of opening a second block.
        self._answer_reasoning_row = self._reasoning_row
        self.end_reasoning()
        row = AssistantMessageView("", self.chat_area)
        row.set_complete(False)
        row.apply_theme(self._theme)
        host = RowHost(row, _ASSISTANT_GAP, self.chat_area)
        self._insert(host)
        self._stream_host = host
        self._stream_view = row
        self._stream_text = ""
        return row

    def append_assistant_delta(self, text):
        row = self._stream_view or self.begin_assistant()
        if not text:
            return
        follow = self._near_bottom()
        self._stream_text += text
        row.setText(self._stream_text)
        if follow:
            QTimer.singleShot(0, self._scroll_to_bottom)

    def end_assistant(self, text=None):
        """Finishes the streaming row, optionally replacing its text."""
        row = self._stream_view
        host = self._stream_host
        final = text if text is not None else self._stream_text
        self._stream_view = None
        self._stream_host = None
        self._stream_text = ""
        self._answer_reasoning_row = None
        if row is None:
            if final and final.strip():
                self.append_message(final, False)
            return
        if final and final.strip():
            if row.text() != final:
                row.setText(final)
            row.set_complete(True)
            self._scroll_to_bottom()
        elif host is not None:
            host.deleteLater()

    def append_tool_event(self, call_id, name, state, content="", headline=""):
        """Adds or updates a compact tool-call row."""
        self._hide_empty()
        row = self._tool_rows.get(call_id)
        if row is None:
            row = ToolEventRow(call_id, name, self.chat_area)
            row.apply_theme(self._theme)
            self._tool_rows[call_id] = row
            self._insert(RowHost(row, _TOOL_GAP, self.chat_area))
        # An empty payload before completion is not a result: keep the row a
        # single summary line instead of showing "（没有返回内容）".
        finished = state in ("done", "error", "denied", "history")
        payload = content if (content or finished) else None
        row.set_state(state, payload, headline)
        self._scroll_to_bottom()
        return row

    def append_notice(self, text, kind="info"):
        self._hide_empty()
        row = NoticeRow(text, kind, self.chat_area)
        row.apply_theme(self._theme)
        self._insert(RowHost(row, _NOTICE_GAP, self.chat_area))
        self._scroll_to_bottom()
        return row

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    def _insert(self, host):
        # Keep the trailing spacer last: rows are appended before it so the
        # conversation always grows downward from the top of the view.
        self.messages_layout.insertWidget(self.messages_layout.count() - 1, host)

    def _hide_empty(self):
        # Hide explicitly: ``isVisible()`` is false before the panel is shown,
        # which used to leave the empty state above the first message.
        self.empty_state.hide()
        self._set_trailing_stretch(True)

    def _set_trailing_stretch(self, expanding):
        """The welcome state centres itself, so both cannot absorb the surplus."""
        policy = (
            QSizePolicy.Policy.Expanding if expanding else QSizePolicy.Policy.Minimum
        )
        self._trailing_stretch.changeSize(0, 0, QSizePolicy.Policy.Minimum, policy)
        self.messages_layout.invalidate()

    def _on_scroll_value_changed(self, value):
        bar = self.scroll.verticalScrollBar()
        self._follow_bottom = (bar.maximum() - value) <= _BOTTOM_SLOP

    def _on_scroll_range_changed(self, minimum, maximum):
        # Rows are laid out asynchronously, so the range often grows after the
        # zero-delay scroll has run.  Stay pinned to the live end instead of
        # drifting some pixels behind on every stage transition.
        if self._follow_bottom:
            self.scroll.verticalScrollBar().setValue(maximum)

    def _near_bottom(self):
        bar = self.scroll.verticalScrollBar()
        return bar.maximum() - bar.value() <= _BOTTOM_SLOP

    def _scroll_to_bottom(self):
        self._follow_bottom = True
        QTimer.singleShot(0, self._do_scroll_to_bottom)

    def _do_scroll_to_bottom(self):
        # The reader may have scrolled up while this request was queued.
        if not self._follow_bottom:
            return
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def clear_messages(self):
        """Removes every message and shows the welcome state again."""
        # Index 0 is the welcome state and the last item is the trailing
        # spacer; every row lives between them.
        while self.messages_layout.count() > 2:
            item = self.messages_layout.takeAt(1)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        self._stream_host = None
        self._stream_view = None
        self._stream_text = ""
        self._tool_rows.clear()
        self._reasoning_row = None
        self._answer_reasoning_row = None
        self._user_rows = []
        self._follow_bottom = True
        self.turn_rail.set_turns([])
        self.empty_state.show()
        self.empty_state.update_greeting()
        self._set_trailing_stretch(False)
        self.jump_button.hide()

    def apply_theme(self, theme_name):
        self._theme = theme_name
        self.turn_rail.apply_theme(theme_name)
        self.empty_state.apply_theme(theme_name)
        self.jump_button.apply_theme(theme_name)
        for index in range(self.messages_layout.count()):
            widget = self.messages_layout.itemAt(index).widget()
            applier = getattr(widget, "apply_theme", None)
            if callable(applier):
                applier(theme_name)

    def eventFilter(self, obj, event):
        handle_scroll_event(self, obj, event)
        return super(ChatView, self).eventFilter(obj, event)
