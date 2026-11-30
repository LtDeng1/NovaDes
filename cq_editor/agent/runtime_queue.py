# -*- coding: utf-8 -*-
"""Queue commands for the agent runtime.

Split out of ``runtime`` so both modules stay under the 300-line limit.  The
runtime owns the worker; this mixin owns the operations the queue panel calls
(remove, reorder, send now, resume) and the projection it renders.
"""
from __future__ import annotations

from .events import EventType


class QueueCommandsMixin:
    """Public queue operations plus the projection event."""

    # ------------------------------------------------------------------
    # Projection
    # ------------------------------------------------------------------
    def queue_items(self) -> list[dict]:
        return [item.to_dict() for item in self._queue.snapshot()]

    @property
    def queue_paused(self) -> bool:
        return not self._queue.auto_drain

    @property
    def queue_pause_reason(self) -> str:
        return self._queue.pause_reason

    def _emit_queue(self) -> None:
        self._sink().emit(
            EventType.QUEUE_UPDATED,
            "queue",
            items=self.queue_items(),
            auto_drain=self._queue.auto_drain,
            pause_reason=self._queue.pause_reason,
        )

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def remove_queued(self, item_id: str) -> bool:
        item = next((item for item in self._queue.snapshot() if item.id == item_id), None)
        removed = self._queue.remove(item_id)
        if removed:
            if item is not None and item.identity is not None:
                self._sink().emit(
                    EventType.QUEUE_REMOVED, "queue", command_id=item.identity.command_id
                )
            self._emit_queue()
        return removed

    def move_queued(self, item_id: str, before_id: str | None) -> bool:
        moved = self._queue.move(item_id, before_id)
        if moved:
            self._emit_queue()
        return moved

    def send_queued_now(self, item_id: str) -> bool:
        """Stops the current run and runs this item next (ZCode's 立即发送)."""
        if not self._queue.promote(item_id):
            return False
        self._cancel.set()
        self._release_approvals(False)
        # Unlike stop, this is not a pause: the promoted item must run as soon
        # as the worker returns from the cancelled run.
        self._queue.resume()
        self._emit_queue()
        return True

    def resume_queue(self) -> bool:
        if self._queue.auto_drain:
            return False
        self._queue.resume()
        self._emit_queue()
        return True
