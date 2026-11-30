# -*- coding: utf-8 -*-
"""Reasoning-block handling for the chat view.

Split out of ``ai_chat_view`` so both files stay under the 300-line limit.
The view owns the layout; this mixin owns the lifecycle of the single open
thinking block, which must close whenever the answer starts.
"""

from PySide6.QtCore import QTimer

from .ai_chat_row_host import RowHost
from .ai_reasoning_row import ReasoningRow

REASONING_GAP = 8


class ReasoningMixin:
    """``begin_reasoning`` / ``append_reasoning_delta`` / ``end_reasoning``."""

    def begin_reasoning(self):
        """Starts the collapsible thinking block that precedes the answer."""
        if self._stream_view is not None:
            # Providers may interleave a reasoning delta after the answer has
            # started.  Starting a second block here would finalise the
            # partial answer, and the final assistant message would then be
            # appended as a duplicate.  Keep the late text in the block that
            # preceded the answer; drop it only when there was no such block.
            return self._answer_reasoning_row
        self._hide_empty()
        # Reasoning never continues across a completed assistant row; the
        # next tool round opens its own block.
        self._answer_reasoning_row = None
        self.end_reasoning()
        self.end_assistant()
        row = ReasoningRow(self.chat_area)
        row.apply_theme(self._theme)
        self._reasoning_row = row
        self._insert(RowHost(row, REASONING_GAP, self.chat_area))
        return row

    def append_reasoning_delta(self, text):
        row = self._reasoning_row or self._answer_reasoning_row
        if row is None:
            row = self.begin_reasoning()
        if row is None or not text:
            return row
        follow = self._near_bottom()
        row.append_text(text)
        if follow:
            QTimer.singleShot(0, self._scroll_to_bottom)
        return row

    def end_reasoning(self, text=None):
        """Closes the thinking block; ``text`` replaces the streamed content."""
        row = self._reasoning_row
        self._reasoning_row = None
        if row is None:
            return None
        row.finish(text)
        return row
