# -*- coding: utf-8 -*-
"""Repeated no-progress detection for mutating tool calls.

Split out of :mod:`retry` so the retry policy and this guard each stay under
the 300-line limit.  ``retry.RepeatGuard`` remains the public import path.

A repeated identical call with the same error signature is warned about and
eventually stops the run, so writes/exports cannot be duplicated by a blind
retry loop.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from .contracts import ToolCall, ToolResult, ToolRisk
from .revisions import code_revision


@dataclass
class RepeatVerdict:
    warn: bool = False
    stop: bool = False
    progress: bool = False
    count: int = 0
    signature: str = ""
    message: str = ""


def _json_payload(content: str) -> dict[str, Any] | None:
    try:
        payload = json.loads(content or "")
    except (TypeError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _error_key(payload: dict[str, Any] | None, content: str) -> str:
    if payload:
        parts: list[str] = []
        for key in ("summary", "error", "detail", "message"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                parts.append(value.strip()[:240])
        line = payload.get("line")
        if line:
            parts.append("line={}".format(line))
        if parts:
            return " · ".join(parts)[:500]
    return " ".join((content or "").split())[:500]


def _signature(call: ToolCall, payload: dict[str, Any] | None, content: str) -> str:
    arguments = dict(call.arguments or {})
    # A re-read before retrying changes expected_revision; it must not make
    # an identical, equally failing edit look like progress.
    arguments.pop("expected_revision", None)
    code = arguments.get("code")
    if isinstance(code, str):
        fingerprint = code_revision(code)
    elif "old_string" in arguments or "new_string" in arguments:
        fingerprint = code_revision(
            json.dumps(
                [arguments.get("old_string"), arguments.get("new_string")],
                ensure_ascii=False,
            )
        )
    else:
        fingerprint = ""
    normalized = json.dumps(
        arguments, sort_keys=True, ensure_ascii=False, default=str
    )[:4000]
    revision = ""
    if payload:
        revision = str(payload.get("revision") or payload.get("current_revision") or "")
    raw = "|".join(
        [call.name or "", normalized, fingerprint, _error_key(payload, content), revision]
    )
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


class RepeatGuard:
    """Warns/stops when a mutating call repeats without any progress."""

    def __init__(self, warn_at: int = 2, stop_at: int = 3):
        self.warn_at = max(2, int(warn_at))
        self.stop_at = max(self.warn_at, int(stop_at))
        self._signature = ""
        self._count = 0
        self._key = ""
        self._revision = ""
        self.last_warning = ""

    def reset(self) -> None:
        self._signature = ""
        self._count = 0
        self._key = ""
        self._revision = ""
        self.last_warning = ""

    def observe(
        self, call: ToolCall, result: ToolResult | None, risk: ToolRisk | None
    ) -> RepeatVerdict:
        if result is None or result.cancelled:
            return RepeatVerdict()
        if risk not in (ToolRisk.WRITE, ToolRisk.EXECUTE, ToolRisk.DESTRUCTIVE):
            return RepeatVerdict()
        content = result.content or ""
        # Approval denial and plan-mode refusal are user decisions, not
        # evidence that the model is stuck.
        if "用户拒绝" in content or "计划模式" in content:
            return RepeatVerdict()
        if not result.is_error:
            # A successful write/run is real progress; later failures start
            # from a clean count.
            self.reset()
            return RepeatVerdict(progress=True)
        payload = _json_payload(content)
        signature = _signature(call, payload, content)
        if signature == self._signature:
            self._count += 1
        else:
            self._signature = signature
            self._count = 1
            self._key = _error_key(payload, content)
            self._revision = (
                str(payload.get("revision") or payload.get("current_revision") or "")
                if payload
                else ""
            )
            # A different failure is a new attempt, not a repeat of the old
            # warning; only advertise it again if it starts repeating.
            self.last_warning = ""
        if self._count < self.warn_at:
            return RepeatVerdict(count=self._count, signature=signature)
        stop = self._count >= self.stop_at
        message = self._message(call.name, stop)
        self.last_warning = message
        return RepeatVerdict(
            warn=True, stop=stop, count=self._count, signature=signature, message=message
        )

    def _message(self, tool: str, stop: bool) -> str:
        action = "已停止本次运行" if stop else "检测到无效重复"
        tail = "后续工具调用未执行。" if stop else "请先读取当前状态，再换一种方案。"
        return (
            "{}：工具 {} 使用相同参数和相同错误连续失败 {} 次"
            "（错误：{}；脚本 revision：{}）。继续重复不会产生进展；{}"
        ).format(
            action,
            tool or "?",
            self._count,
            self._key[:200] or "未知",
            self._revision or "未知",
            tail,
        )