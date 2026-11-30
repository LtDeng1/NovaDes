# -*- coding: utf-8 -*-
"""Turn-navigation behaviour for the chat view.

Split out of ``ai_chat_view`` so both files stay under the 300-line limit.  The
view keeps the widgets; this mixin keeps the list of user turns, jumps to one,
and reports which turn currently fills the top of the viewport.
"""

from PySide6.QtCore import QPoint


class TurnRailMixin:
    """User-turn tracking for ``TurnRail``."""

    def _sync_turn_rail(self):
        self.turn_rail.set_turns([row.text() for row in self._user_rows])
        self.turn_rail.set_active(len(self._user_rows) - 1)

    def scroll_to_turn(self, index):
        """Jumps so the chosen question sits at the top of the viewport."""
        if not (0 <= index < len(self._user_rows)):
            return
        row = self._user_rows[index]
        offset = row.mapTo(self.chat_area, QPoint(0, 0)).y()
        bar = self.scroll.verticalScrollBar()
        bar.setValue(max(0, min(bar.maximum(), offset - 8)))
        self.turn_rail.set_active(index)

    def _update_active_turn(self):
        """Marks the question whose turn currently fills the viewport top."""
        if not self._user_rows:
            return
        top = self.scroll.verticalScrollBar().value()
        active = 0
        for index, row in enumerate(self._user_rows):
            offset = row.mapTo(self.chat_area, QPoint(0, 0)).y()
            if offset <= top + 24:
                active = index
        self.turn_rail.set_active(active)
