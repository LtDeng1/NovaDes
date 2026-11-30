# -*- coding: utf-8 -*-
"""Approval bridge between the agent worker and the Qt UI.

Split out of ``runtime`` so the worker file stays under the line limit.  The
mixin waits for the UI's decision without blocking the event loop; stop,
shutdown and timeout all release the waiting slot.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any

from .contracts import ToolCall, ToolSpec, new_id, spec_to_dict
from .events import EventSink, EventType

_APPROVAL_TIMEOUT = 600.0


@dataclass
class _ApprovalSlot:
    event: threading.Event = field(default_factory=threading.Event)
    approved: bool | None = None


class ApprovalBridgeMixin:
    # ------------------------------------------------------------------
    # Public command (called from the Qt main thread)
    # ------------------------------------------------------------------
    def resolve_approval(self, request_id: str, approved: bool) -> bool:
        with self._lock:
            slot = self._approvals.get(request_id)
        if slot is None:
            return False
        slot.approved = bool(approved)
        slot.event.set()
        return True

    # ------------------------------------------------------------------
    # Worker thread
    # ------------------------------------------------------------------
    def _request_approval(
        self, run_id: str, call: ToolCall, spec: ToolSpec | None
    ) -> bool:
        if self._cancel.is_set() or self._shutdown.is_set():
            return False
        request_id = new_id("approval")
        slot = _ApprovalSlot()
        with self._lock:
            self._approvals[request_id] = slot
        try:
            sink = self._sink()
            deadline = min(
                time.monotonic() + _APPROVAL_TIMEOUT, call.deadline or float("inf")
            )
            sink.emit(
                EventType.TOOL_APPROVAL_REQUESTED,
                run_id,
                request_id=request_id,
                call=call.to_dict(),
                spec=self._spec_dict(spec),
                expires_at=deadline,
            )
            while not slot.event.wait(min(0.25, max(0.0, deadline - time.monotonic()))):
                if (
                    self._shutdown.is_set()
                    or self._cancel.is_set()
                    or time.monotonic() >= deadline
                ):
                    return False
            return bool(slot.approved and time.monotonic() < deadline)
        finally:
            with self._lock:
                self._approvals.pop(request_id, None)

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------
    def _sink(self) -> EventSink:
        with self._lock:
            return EventSink(self._session.event_log, self._on_event)

    def _release_approvals(self, approved: bool) -> None:
        with self._lock:
            slots = list(self._approvals.values())
        for slot in slots:
            slot.approved = bool(approved)
            slot.event.set()

    @staticmethod
    def _spec_dict(spec: ToolSpec | None) -> dict[str, Any] | None:
        return spec_to_dict(spec)


__all__ = ["ApprovalBridgeMixin"]
