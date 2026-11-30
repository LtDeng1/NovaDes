# -*- coding: utf-8 -*-
"""Small helpers shared by the CAD read and write tool modules."""
from __future__ import annotations

import json
from typing import Any

from ..contracts import ToolContext, ToolResult


def json_text(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, default=str)


def result(
    payload: Any, is_error: bool = False, cancelled: bool = False
) -> ToolResult:
    return ToolResult(
        call_id="",
        name="",
        content=json_text(payload),
        is_error=is_error,
        cancelled=cancelled,
    )


def expected_revision(arguments: dict[str, Any], ctx: ToolContext) -> str | None:
    """The model's explicit revision wins; otherwise the last read revision."""
    return arguments.get("expected_revision") or ctx.read_revision or None


__all__ = ["expected_revision", "json_text", "result"]