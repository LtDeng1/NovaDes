# -*- coding: utf-8 -*-
"""Body-update throttling for the reasoning block.

Split out of ``ai_reasoning_row`` so both files stay under the 300-line limit.
The row owns the widgets; this mixin owns the rule that token deltas must not
re-lay out a long document on every event.

The mixin expects the host to provide ``content`` (the collapsible container),
``body`` (the read-only editor), ``_text`` (the accumulated reasoning),
``_body_text`` (what the editor currently shows), ``_sync_timer``,
``_sync_cost`` (seconds the last refresh took), ``_fit_width`` and
``_fitting`` (re-entrancy guard).
"""

from __future__ import annotations

import time

from .ai_reasoning_fit import fit_body

SYNC_MIN_MS = 120
SYNC_MAX_MS = 1000
# While tokens are still arriving, only the tail is rendered: the user watches
# the live end, and re-laying out a megabyte of text every throttled tick
# would still cost more than a frame.  ``finish`` renders the whole text once.
STREAM_TAIL_CHARS = 40_000
TRUNCATED_NOTICE = "…（更早的思考内容将在思考结束后完整显示）\n"


class ReasoningBodyMixin:
    """Coalesced, measured updates of the reasoning body."""

    def _schedule_sync(self, delay=None):
        """Coalesces body updates; a long text costs more than one frame."""
        if self.content.isHidden():
            return
        if delay is None:
            if self._sync_timer.isActive():
                return
            delay = max(
                SYNC_MIN_MS, min(SYNC_MAX_MS, int(self._sync_cost * 4000))
            )
        self._sync_timer.start(delay)

    def _sync_body(self):
        self._sync_timer.stop()
        if self.content.isHidden():
            return
        started = time.monotonic()
        shown = self._text
        if self._streaming and len(shown) > STREAM_TAIL_CHARS:
            shown = TRUNCATED_NOTICE + shown[-STREAM_TAIL_CHARS:]
        if self._body_text != shown:
            self.body.setPlainText(shown)
            self._body_text = shown
        self._fit_body_height(force=True)
        self._scroll_body_to_bottom()
        self._sync_cost = time.monotonic() - started

    def _fit_body_height(self, force=False):
        if self.content.isHidden() or self._fitting:
            return
        width = self.body.viewport().width()
        if not force and width == self._fit_width:
            return
        self._fitting = True
        try:
            fit_body(self.body)
        finally:
            self._fitting = False
        self._fit_width = width

    def _scroll_body_to_bottom(self):
        bar = self.body.verticalScrollBar()
        bar.setValue(bar.maximum())