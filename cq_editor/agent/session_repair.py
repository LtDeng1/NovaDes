# -*- coding: utf-8 -*-
"""Session history repair and interrupted-run classification.

Split out of :mod:`session` so the dataclass stays under the file-size limit.
The functions are duck-typed on ``session.messages`` and never touch Qt.
"""
from __future__ import annotations

from typing import Any

from .messages import ChatMessage, Role, ToolCall

# Calls whose outcome changes the workspace.  A missing result for one of them
# means the user/agent must verify before retrying (readagent.md item 6).
SIDE_EFFECT_TOOLS = {
    "write_code",
    "edit_code",
    "write_and_run",
    "run_current_script",
    "restore_checkpoint",
    "export_model",
    "write_text_file",
    "edit_text_file",
}


def missing_tool_message(call: ToolCall) -> ChatMessage:
    """Result placeholder for a call that never got a persisted result."""
    return ChatMessage(
        role=Role.TOOL.value,
        content=(
            "会话恢复：这次工具调用没有保存结果，可能未执行或执行结果未知。"
            "如果它可能写入/运行/导出，请先重新读取工作区状态并比较 revision，"
            "再决定是否重试；不要假设它已经成功。"
        ),
        tool_call_id=call.id,
        name=call.name,
        meta={"is_error": True, "cancelled": True, "missing_result": True},
    )


def repair_tool_results(session: Any) -> int:
    """Repairs history so every declared call has exactly one result.

    Missing results get a placeholder, duplicates and orphan tool messages are
    dropped.  Returns the number of changed messages.
    """
    repaired = 0
    out: list[ChatMessage] = []
    pending: dict[str, ToolCall] = {}
    settled: set[str] = set()

    def flush() -> None:
        nonlocal repaired
        for call_id, call in pending.items():
            if call_id not in settled:
                out.append(missing_tool_message(call))
                repaired += 1
        pending.clear()
        settled.clear()

    for message in session.messages:
        if message.role == Role.ASSISTANT.value:
            flush()
            out.append(message)
            if message.tool_calls:
                pending = {call.id: call for call in message.tool_calls}
                settled = set()
        elif message.role == Role.TOOL.value:
            call_id = message.tool_call_id or ""
            if call_id in pending and call_id not in settled:
                out.append(message)
                settled.add(call_id)
            else:
                repaired += 1
        else:
            flush()
            out.append(message)
    flush()
    if repaired:
        session.messages = out
    return repaired


def collect_unknown_effects(messages: list[ChatMessage]) -> list[dict[str, Any]]:
    """Lists interrupted calls whose result was never recorded.

    ``side_effect`` marks writes/runs/exports; the prompt tells the model to
    verify those before retrying, so a crash during a write cannot silently
    produce a duplicate modification.
    """
    effects: list[dict[str, Any]] = []
    for message in messages:
        if message.role != Role.TOOL.value:
            continue
        if not message.meta.get("missing_result"):
            continue
        name = message.name or ""
        effects.append(
            {
                "call_id": message.tool_call_id or "",
                "tool": name,
                "side_effect": name in SIDE_EFFECT_TOOLS,
                "reason": "结果未知（运行中断或会话未保存结果）",
            }
        )
    return effects