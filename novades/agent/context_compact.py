# -*- coding: utf-8 -*-
"""Character accounting and last-resort fitting for provider requests.

The digest projection lives in :mod:`context_tool_digest`; this module owns
the cost model and the final fit that must never orphan a tool result.
"""
from __future__ import annotations

import json
from typing import Any

from .context_tool_digest import (
    CLEARED_TOOL_RESULT,
    call_names,
    clip_text,
    clip_tail,
    compact_tool_content,
    microcompact_tool_history,
    text_of,
)

CHARS_PER_TOKEN = 4
PROJECTION_MISSING_RESULT = (
    "该工具调用没有对应的结果（历史不完整）；请先重新读取状态，"
    "不要假设它已经成功。"
)
__all__ = [
    "CHARS_PER_TOKEN",
    "CLEARED_TOOL_RESULT",
    "PROJECTION_MISSING_RESULT",
    "clip_middle",
    "clip_tail",
    "clip_text",
    "drop_orphan_tool_messages",
    "estimate_tools_chars",
    "fit_messages",
    "message_cost",
    "messages_cost",
    "microcompact_tool_history",
    "normalize_tool_messages",
]


def normalize_tool_messages(
    messages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Makes the provider history valid: one result per declared call.

    Missing results get a placeholder, duplicates and orphan tool messages are
    dropped.  This is a projection-only safety net; the session keeps its own
    history (``repair_tool_results`` fixes persisted copies on load).
    """
    out: list[dict[str, Any]] = []
    pending: dict[str, str] = {}

    def flush() -> None:
        for call_id, name in pending.items():
            out.append(
                {
                    "role": "tool",
                    "tool_call_id": call_id,
                    "name": name,
                    "content": PROJECTION_MISSING_RESULT,
                }
            )
        pending.clear()

    for message in messages:
        role = message.get("role")
        if role == "assistant":
            flush()
            out.append(message)
            pending = {
                str(call.get("id")): (call.get("function") or {}).get("name") or ""
                for call in message.get("tool_calls") or []
                if isinstance(call, dict) and call.get("id")
            }
        elif role == "tool":
            call_id = str(message.get("tool_call_id") or "")
            if call_id in pending:
                out.append(message)
                del pending[call_id]
        elif role == "user":
            flush()
            out.append(message)
        else:
            out.append(message)
    flush()
    return out


def drop_orphan_tool_messages(
    messages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Drops tool messages that do not answer a preceding assistant call."""
    call_ids: set[str] = set()
    out: list[dict[str, Any]] = []
    for message in messages:
        role = message.get("role")
        if role == "assistant":
            call_ids = {
                str(call.get("id"))
                for call in message.get("tool_calls") or []
                if isinstance(call, dict) and call.get("id")
            }
            out.append(message)
        elif role == "tool":
            call_id = str(message.get("tool_call_id") or "")
            if call_id in call_ids:
                out.append(message)
                call_ids.discard(call_id)
        else:
            if role == "user":
                call_ids = set()
            out.append(message)
    return out


# ----------------------------------------------------------------------
# Cost estimation
# ----------------------------------------------------------------------
def message_cost(message: dict[str, Any]) -> int:
    cost = len(text_of(message.get("content")))
    calls = message.get("tool_calls") or []
    if calls:
        try:
            cost += len(json.dumps(calls, ensure_ascii=False))
        except (TypeError, ValueError):
            cost += sum(len(str(call)) for call in calls)
    return cost + 8


def messages_cost(messages: list[dict[str, Any]]) -> int:
    return sum(message_cost(message) for message in messages)


def estimate_tools_chars(tools: Any) -> int:
    if not tools:
        return 0
    payload = []
    for tool in tools:
        to_openai = getattr(tool, "to_openai", None)
        try:
            payload.append(to_openai() if callable(to_openai) else tool)
        except Exception:  # noqa: BLE001 - estimation is best-effort
            payload.append({"name": getattr(tool, "name", "tool")})
    try:
        return len(json.dumps(payload, ensure_ascii=False)) + 32
    except (TypeError, ValueError):
        return sum(len(str(item)) for item in payload)


def clip_middle(text: str, target: int) -> str:
    if len(text) <= target:
        return text
    target = max(80, int(target))
    marker = "\n…[已压缩 {} 字符]…\n".format(len(text) - target)
    head = max(1, int((target - len(marker)) * 0.65))
    tail = max(0, target - len(marker) - head - 1)
    if tail:
        return text[:head] + marker + text[-tail:]
    return text[:head] + marker


# ----------------------------------------------------------------------
# Last-resort fitting: never break tool-call pairing
# ----------------------------------------------------------------------
def _with_content(message: dict[str, Any], content: str) -> dict[str, Any]:
    new_message = dict(message)
    new_message["content"] = content
    return new_message


def _largest_text(messages: list[dict[str, Any]]) -> int:
    """Picks the largest tool/assistant text before any user message.

    User messages carry the latest request and the history summary, so a large
    tool result must be clipped first; otherwise the summary loses constraints
    and pending steps while the result keeps its full size.
    """
    best: dict[bool, tuple[int, int]] = {False: (-1, 0), True: (-1, 0)}
    for index, message in enumerate(messages):
        content = message.get("content")
        if not isinstance(content, str):
            continue
        is_user = message.get("role") == "user"
        if len(content) > best[is_user][1]:
            best[is_user] = (index, len(content))
    for is_user in (False, True):
        index, size = best[is_user]
        if index >= 0 and size > 0:
            return index
    return -1


def _digest_tool_messages(messages: list[dict[str, Any]]) -> None:
    """Replaces oversized tool results with a structured digest, in place."""
    names = call_names(messages)
    for index, message in enumerate(messages):
        if message.get("role") != "tool":
            continue
        content = message.get("content")
        if not isinstance(content, str) or len(content) < 600:
            continue
        call_id = str(message.get("tool_call_id") or "")
        name = names.get(call_id) or message.get("name") or ""
        rendered, _ = compact_tool_content(content, str(name))
        messages[index] = _with_content(message, rendered)


def _shrink_tool_calls(messages: list[dict[str, Any]]) -> bool:
    """Replaces oversized historical tool-call arguments with valid JSON.

    Code arguments can dwarf every text field.  Dropping the whole turn would
    lose the user's request and the tool result, so the argument is truncated
    with an explicit marker instead; the tool already ran, so these arguments
    are context, not something to replay.
    """
    changed = False
    for index, message in enumerate(messages):
        calls = message.get("tool_calls")
        if not isinstance(calls, list):
            continue
        new_calls = []
        message_changed = False
        for call in calls:
            if not isinstance(call, dict):
                new_calls.append(call)
                continue
            function = call.get("function")
            arguments = function.get("arguments") if isinstance(function, dict) else None
            if not isinstance(arguments, str) or len(arguments) < 400:
                new_calls.append(call)
                continue
            compact = {
                "_truncated": True,
                "_chars": len(arguments),
                "preview": arguments[:160],
            }
            copy = dict(call)
            copy["function"] = {
                **function,
                "arguments": json.dumps(compact, ensure_ascii=False),
            }
            new_calls.append(copy)
            message_changed = True
        if message_changed:
            messages[index] = {**message, "tool_calls": new_calls}
            changed = True
    return changed


def fit_messages(
    messages: list[dict[str, Any]], budget: int
) -> list[dict[str, Any]]:
    """Shrinks a projection to ``budget`` characters without orphaning tools."""
    out = [dict(message) for message in messages]
    budget = max(0, int(budget))
    tool_indices = [
        index for index, message in enumerate(out) if message.get("role") == "tool"
    ]
    if messages_cost(out) > budget:
        for index in tool_indices[:-1]:
            out[index] = _with_content(out[index], CLEARED_TOOL_RESULT)
    if messages_cost(out) > budget:
        _digest_tool_messages(out)
    if messages_cost(out) > budget:
        _shrink_tool_calls(out)
    for _ in range(64):
        if messages_cost(out) <= budget:
            break
        index = _largest_text(out)
        if index < 0:
            break
        content = out[index]["content"]
        reduced = clip_middle(content, max(120, len(content) // 2))
        if len(reduced) >= len(content):
            reduced = content[: max(40, len(content) // 2)]
        out[index] = _with_content(out[index], reduced)
    while len(out) > 1 and messages_cost(out) > budget:
        out.pop(0)
        while out and out[0].get("role") == "tool":
            out.pop(0)
    if out and messages_cost(out) > budget:
        index = len(out) - 1 if out[-1].get("role") != "tool" else 0
        content = out[index].get("content")
        if isinstance(content, str):
            out[index] = _with_content(
                out[index], clip_middle(content, max(80, budget))
            )
    return out