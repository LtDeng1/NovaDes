# -*- coding: utf-8 -*-
"""Run-duration clock for the composer ("工作中 1 分 20 秒").

ZCode shows a live duration in the composer instead of a static "thinking"
label: for a long tool round that number is the only evidence the run is still
moving.  The clock is a mixin so the panel file stays under the 300-line limit
while the timing logic remains one owner.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QTimer

from .ai_duration import format_duration


class WorkingClockMixin:
    """Adds ``begin_working`` / ``end_working`` to the assistant panel."""

    def _init_working_clock(self):
        self._work_started = None
        self._work_timer = QTimer(self)
        self._work_timer.setInterval(1000)
        self._work_timer.timeout.connect(self._tick_working)

    def begin_working(self):
        self._work_started = time.monotonic()
        if not self._work_timer.isActive():
            self._work_timer.start()
        self._tick_working()

    def end_working(self):
        self._work_timer.stop()
        self._work_started = None
        self.card.set_working_text("")

    def working_seconds(self):
        if self._work_started is None:
            return 0
        return max(1, int(time.monotonic() - self._work_started))

    def _tick_working(self):
        if self._work_started is None:
            self._work_timer.stop()
            return
        self.card.set_working_text(
            "工作中 {}".format(format_duration(self.working_seconds()))
        )
