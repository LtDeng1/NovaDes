# -*- coding: utf-8 -*-
"""Tool-call argument accumulation shared by provider adapters.

Split from ``openai_compat`` because a broken argument stream is a contract
boundary, not an adapter detail: the call keeps the raw payload and an
explicit error, and the registry refuses to execute it.
"""
from __future__ import annotations

from typing import Any, Iterable

from ..messages import (
    ToolCall,
    ToolCallState,
    new_id,
    parse_tool_arguments,
)


def accumulate_tool_calls(
    buffers: dict[int, dict[str, str]], chunks: Iterable[Any]
) -> list[int]:
    """Merges one delta batch; returns indexes that had no buffer before."""
    started: list[int] = []
    for position, chunk in enumerate(chunks):
        if not isinstance(chunk, dict):
            continue
        index = chunk.get("index", position)
        try:
            index = int(index)
        except (TypeError, ValueError):
            index = position
        if index not in buffers:
            buffers[index] = {"id": "", "name": "", "arguments": ""}
            started.append(index)
        buffer = buffers[index]
        if chunk.get("id"):
            buffer["id"] = str(chunk["id"])
        function = chunk.get("function") or {}
        if function.get("name"):
            buffer["name"] = str(function["name"])
        if function.get("arguments"):
            buffer["arguments"] += str(function["arguments"])
    return started


def finish_tool_calls(buffers: dict[int, dict[str, str]]) -> list[ToolCall]:
    """Turns complete buffers into calls; parse failures stay explicit."""
    calls: list[ToolCall] = []
    for index in sorted(buffers):
        buffer = buffers[index]
        raw = buffer.get("arguments") or "{}"
        arguments, error = parse_tool_arguments(raw)
        calls.append(
            ToolCall(
                id=buffer.get("id") or new_id("call"),
                name=buffer.get("name") or "",
                arguments=arguments,
                raw_arguments=raw,
                state=ToolCallState.COMPLETE.value,
                arguments_error=error,
            )
        )
    return calls