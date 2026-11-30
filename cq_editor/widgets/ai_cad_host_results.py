# -*- coding: utf-8 -*-
"""Result shaping for :class:`NovadesCadHost` script runs.

Split from :mod:`ai_cad_host_run` to keep that module within the 300-line
budget.  ``RunMixin`` delegates here, so the payload shape and the sandbox
label stay in one place.
"""
from __future__ import annotations

from typing import Any

_MAX_DETAIL = 120


def sandbox_label(info: dict[str, Any] | None) -> str:
    """Short, honest label for the status line ("无隔离" is not hidden)."""
    if not info:
        return ""
    backend = str(info.get("backend") or "none")
    if backend == "none":
        return "无隔离"
    if info.get("file_isolation"):
        return "沙箱 " + backend
    return "{}（无文件隔离）".format(backend)


def script_error(
    host: Any,
    script: str,
    revision: str,
    error: dict[str, Any],
    duration: int,
    sandbox: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Builds the tool-visible failure payload and updates the debugger."""
    host._publish_error(script, error)
    line = int(error.get("line") or 0)
    type_name = str(error.get("type") or "RuntimeError")
    message = str(error.get("message") or "脚本执行失败。")
    summary = "{}: {}".format(type_name, message) if message else type_name
    recorder = getattr(host, "record_run_failure", None)
    if callable(recorder):
        try:
            recorder(revision, summary)
        except Exception:  # noqa: BLE001 - status tracking is best-effort
            pass
    detail = "第 {} 行".format(line) if line else "运行脚本时出错"
    text = " ".join(str(error.get("text") or "").split())
    if text:
        detail += " · " + text[:_MAX_DETAIL]
    payload: dict[str, Any] = {
        "ok": False,
        "error": "script_error",
        "summary": summary,
        "detail": detail,
        "line": line,
        "traceback": str(error.get("traceback") or ""),
        "revision": revision,
        "duration_ms": duration,
        "objects_note": "模型树仍显示上一次成功运行的对象。",
    }
    if sandbox:
        payload["sandbox"] = dict(sandbox)
    return payload


def cancelled_result(
    host: Any,
    revision: str,
    duration: int,
    sandbox: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Builds the payload for a user stop, including forced termination."""
    host._status("已停止脚本执行")
    payload: dict[str, Any] = {
        "ok": False,
        "cancelled": True,
        "error": "cancelled",
        "summary": "用户已停止脚本执行。",
        "detail": "执行进程已结束，本次结果不完整。",
        "line": 0,
        "traceback": "",
        "revision": revision,
        "duration_ms": duration,
    }
    if sandbox:
        payload["sandbox"] = dict(sandbox)
    return payload