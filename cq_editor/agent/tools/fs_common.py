# -*- coding: utf-8 -*-
"""Shared helpers for the workspace file tools."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..contracts import ToolResult

TEXT_SUFFIXES = {
    ".py",
    ".md",
    ".txt",
    ".json",
    ".toml",
    ".yaml",
    ".yml",
    ".csv",
    ".ini",
    ".cfg",
    ".svg",
    ".dxf",
}
MAX_READ = 2 * 1024 * 1024


def json_text(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, default=str)


def ok(payload: Any) -> ToolResult:
    return ToolResult(call_id="", name="", content=json_text(payload))


def fail(error: str, **fields: Any) -> ToolResult:
    payload = {"ok": False, "error": error}
    payload.update(fields)
    return ToolResult(
        call_id="", name="", content=json_text(payload), is_error=True
    )


def cancelled() -> ToolResult:
    return ToolResult(
        call_id="", name="", content="工具执行已取消。", is_error=True, cancelled=True
    )


def resolve(root_text: str, user_path: str) -> Path | None:
    root = Path(root_text or ".").resolve()
    try:
        candidate = Path(user_path)
        if not candidate.is_absolute():
            candidate = root / candidate
        candidate = candidate.resolve()
        candidate.relative_to(root)
        return candidate
    except (OSError, ValueError):
        return None