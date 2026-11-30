# -*- coding: utf-8 -*-
"""Wires the persistent model-state badge to the editor and agent host.

The host pushes state changes; the editor's ``textChanged`` signal covers
manual edits that never reach a tool.  Failures from an F5 run are recorded
here too, so the badge distinguishes "script modified" from "run failed" even
when the run was started outside the Agent.
"""
from __future__ import annotations

from typing import Any

from .agent.revisions import code_revision


def prepare(win) -> None:
    host = _host(win)
    bind = getattr(host, "bind_model_events", None)
    if callable(bind):
        bind()
    editor = win.components.get("editor")
    signal = getattr(editor, "textChanged", None)
    connect = getattr(signal, "connect", None)
    if callable(connect):
        try:
            connect(lambda *_: refresh(win))
        except Exception:  # noqa: BLE001 - status display is best-effort
            pass
    refresh(win)


def refresh(win) -> None:
    host = _host(win)
    if host is None:
        return
    getter = getattr(host, "model_status", None)
    if not callable(getter):
        return
    try:
        update(win, getter())
    except Exception:  # noqa: BLE001 - status display must never crash
        pass


def update(win, status: dict[str, Any] | None) -> None:
    for name in ("model_status_badge", "delivery_status_badge"):
        badge = getattr(win, name, None)
        setter = getattr(badge, "set_status", None)
        if callable(setter):
            setter(status)


def record_run_error(win, exc_info: Any, code: Any) -> None:
    """Records an editor-triggered failure so the badge can show it."""
    if not exc_info or not code:
        return
    host = _host(win)
    recorder = getattr(host, "record_run_failure", None)
    if not callable(recorder):
        return
    try:
        error = exc_info[1]
        message = "{}: {}".format(type(error).__name__, error)
        recorder(code_revision(str(code)), message)
    except Exception:  # noqa: BLE001 - status display is best-effort
        pass


def _host(win) -> Any:
    panel = getattr(win, "area_bottom_right", None)
    presenter = getattr(panel, "presenter", None)
    controller = getattr(presenter, "controller", None)
    return getattr(controller, "host", None)


__all__ = ["prepare", "record_run_error", "refresh", "update"]