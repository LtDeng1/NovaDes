# -*- coding: utf-8 -*-
"""Single-thread execution service for non-UI tool work.

The dispatcher uses one service thread for heavy CAD computation/export and a
second, lazily created one for file I/O triggered from the UI lane.  A single
thread per service serialises the work and makes cancellation predictable:
callers wait on the returned future and can stop waiting without starting a
second operation.
"""
from __future__ import annotations

import logging
import queue
import threading
from concurrent.futures import Future
from typing import Any, Callable

LOG = logging.getLogger(__name__)

_STOP = object()


class ToolService:
    def __init__(self, name: str = "novades-tool-service"):
        self._queue: queue.Queue[Any] = queue.Queue()
        self._closed = False
        self._thread = threading.Thread(
            target=self._run, name=name, daemon=True
        )
        self._thread.start()

    @property
    def alive(self) -> bool:
        return self._thread.is_alive() and not self._closed

    def submit(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Future:
        future: Future = Future()
        if self._closed:
            future.set_exception(RuntimeError("工具执行服务已关闭。"))
            return future
        self._queue.put((future, fn, args, kwargs))
        return future

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            if item is _STOP:
                return
            future, fn, args, kwargs = item
            if not future.set_running_or_notify_cancel():
                continue
            try:
                future.set_result(fn(*args, **kwargs))
            except BaseException as exc:  # noqa: BLE001 - delivered to the waiter
                future.set_exception(exc)
                LOG.debug("Tool service call failed", exc_info=True)
            finally:
                self._queue.task_done()

    def shutdown(self, wait: float = 0.2) -> None:
        if self._closed:
            return
        self._closed = True
        self._queue.put(_STOP)
        self._thread.join(timeout=max(0.0, wait))


__all__ = ["ToolService"]