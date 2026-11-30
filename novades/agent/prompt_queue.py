# -*- coding: utf-8 -*-
"""Queued prompts: the runtime-owned list behind the queue panel.

ZCode treats the queue as authoritative runtime state, not a renderer-local
list: ``sendText`` while a turn runs appends to it, the panel reads the
projection, and stop *pauses* the queue instead of dropping it.  NovaDes keeps
the same ownership — this object is the only writer, and the UI receives
snapshots through events.

Each item also carries the submission-time :class:`TaskIdentity`, so a prompt
queued in document A is never silently rebound to document B.  The runtime
persists the waiting list with the session, and ``take`` marks the item as
in-flight so a session switch cannot slip between pickup and execution.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from .contracts import new_id
from .task_identity import TaskIdentity

QUEUED = "queued"
RUNNING = "running"
PAUSE_STOPPED = "stopped"
PAUSE_ERROR = "error"
PAUSE_RESTORED = "restored"
PAUSE_IDENTITY = "identity_mismatch"


@dataclass
class QueueItem:
    """One waiting prompt with the identity captured at submission time."""

    text: str
    id: str = field(default_factory=lambda: new_id("queue"))
    status: str = QUEUED
    created_at: float = field(default_factory=time.time)
    identity: TaskIdentity | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "text": self.text,
            "status": self.status,
            "created_at": self.created_at,
            "identity": self.identity.to_dict() if self.identity else None,
        }

    @classmethod
    def from_dict(cls, payload: Any) -> "QueueItem | None":
        if not isinstance(payload, dict):
            return None
        text = payload.get("text")
        if not isinstance(text, str) or not text.strip():
            return None
        identity = TaskIdentity.from_dict(payload.get("identity"))
        item_id = (
            identity.command_id
            if identity is not None
            else str(payload.get("id") or new_id("queue"))
        )
        try:
            created_at = float(payload.get("created_at") or time.time())
        except (TypeError, ValueError):
            created_at = time.time()
        # Restored items are always waiting: a half-run item from a crash is
        # re-runnable, never treated as if its result had been settled.
        return cls(
            text=text,
            id=item_id,
            created_at=created_at,
            identity=identity,
        )


class PromptQueue:
    """Thread-safe ordered prompt list with a pause gate."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._ready = threading.Condition(self._lock)
        self._items: list[QueueItem] = []
        self._auto_drain = True
        self._pause_reason = ""
        self._closed = False
        self._in_flight: QueueItem | None = None
        # Set by the runtime: persists the waiting list after every change.
        self.on_change: Callable[[], None] | None = None

    # ------------------------------------------------------------------
    # Projection
    # ------------------------------------------------------------------
    def snapshot(self) -> list[QueueItem]:
        with self._lock:
            return list(self._items)

    @property
    def auto_drain(self) -> bool:
        with self._lock:
            return self._auto_drain

    @property
    def pause_reason(self) -> str:
        with self._lock:
            return self._pause_reason

    @property
    def is_idle(self) -> bool:
        """No waiting items and no worker claim, read under one lock."""
        with self._lock:
            return self._in_flight is None and not self._items

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)

    def _notify(self) -> None:
        callback = self.on_change
        if callback is None:
            return
        try:
            callback()
        except Exception:  # noqa: BLE001 - persistence must not block the queue
            pass

    # ------------------------------------------------------------------
    # Mutation
    # ------------------------------------------------------------------
    def add(
        self, text: str, identity: TaskIdentity | None = None
    ) -> QueueItem:
        item = QueueItem(
            text=text,
            id=identity.command_id if identity is not None else new_id("queue"),
            identity=identity,
        )
        with self._lock:
            self._items.append(item)
            self._ready.notify_all()
        self._notify()
        return item

    def restore(self, payloads: list[dict]) -> int:
        """Loads persisted waiting tasks; returns how many were restored."""
        restored: list[QueueItem] = []
        with self._lock:
            seen = {item.id for item in self._items}
        for payload in payloads or []:
            item = QueueItem.from_dict(payload)
            if item is None or item.id in seen:
                continue
            seen.add(item.id)
            restored.append(item)
        if not restored:
            return 0
        with self._lock:
            self._items = restored + self._items
        # No notify: the session file already contains these items.
        return len(restored)

    def requeue(self, item: QueueItem) -> None:
        """Puts a refused item back at the front, still waiting."""
        with self._lock:
            item.status = QUEUED
            self._items.insert(0, item)
        self._notify()

    def remove(self, item_id: str) -> bool:
        removed = False
        with self._lock:
            for index, item in enumerate(self._items):
                if item.id == item_id and item.status == QUEUED:
                    del self._items[index]
                    removed = True
                    break
        if removed:
            self._notify()
        return removed

    def move(self, item_id: str, before_id: str | None) -> bool:
        """Moves one waiting item before ``before_id`` (``None`` = to the end)."""
        moved = False
        with self._lock:
            source = next(
                (i for i, item in enumerate(self._items) if item.id == item_id),
                None,
            )
            if source is None or self._items[source].status != QUEUED:
                return False
            if before_id == item_id:
                return False
            if before_id is None:
                self._items.append(self._items.pop(source))
                moved = True
            else:
                item = self._items.pop(source)
                target = next(
                    (
                        i
                        for i, other in enumerate(self._items)
                        if other.id == before_id
                    ),
                    None,
                )
                if target is None:
                    self._items.insert(source, item)
                else:
                    self._items.insert(target, item)
                    moved = True
        if moved:
            self._notify()
        return moved

    def promote(self, item_id: str) -> bool:
        """Moves an item to the front so it runs as soon as the worker frees."""
        moved = False
        with self._lock:
            source = next(
                (i for i, item in enumerate(self._items) if item.id == item_id),
                None,
            )
            if source is not None and self._items[source].status == QUEUED:
                self._items.insert(0, self._items.pop(source))
                moved = True
        if moved:
            self._notify()
        return moved

    def clear(self) -> None:
        with self._lock:
            changed = bool(self._items)
            self._items = []
        if changed:
            self._notify()

    # ------------------------------------------------------------------
    # Pause gate
    # ------------------------------------------------------------------
    def pause(self, reason: str = PAUSE_STOPPED) -> None:
        with self._lock:
            self._auto_drain = False
            self._pause_reason = reason

    def resume(self) -> None:
        with self._lock:
            self._auto_drain = True
            self._pause_reason = ""
            self._ready.notify_all()

    def close(self) -> None:
        # Deliberately does not notify: the persisted waiting list must survive
        # shutdown so the tasks can be recovered on the next start.
        with self._lock:
            self._closed = True
            self._items = []
            self._ready.notify_all()

    # ------------------------------------------------------------------
    # Worker side
    # ------------------------------------------------------------------
    def take(self, timeout: float = 0.2) -> QueueItem | None:
        """Blocks for the next runnable item; returns ``None`` while paused."""
        deadline = time.monotonic() + timeout
        item: QueueItem | None = None
        with self._lock:
            while True:
                if self._closed:
                    return None
                if self._auto_drain and self._items:
                    item = self._items.pop(0)
                    item.status = RUNNING
                    self._in_flight = item
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                self._ready.wait(remaining)
        self._notify()
        return item

    def settle(self, item: QueueItem | None = None) -> None:
        """Releases the in-flight marker once the worker is done with it."""
        with self._lock:
            if item is None or self._in_flight is item:
                self._in_flight = None


__all__ = [
    "PAUSE_ERROR",
    "PAUSE_IDENTITY",
    "PAUSE_RESTORED",
    "PAUSE_STOPPED",
    "QUEUED",
    "RUNNING",
    "PromptQueue",
    "QueueItem",
]