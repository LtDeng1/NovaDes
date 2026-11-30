# -*- coding: utf-8 -*-
"""Deterministic summary of the history dropped by context compaction.

The full conversation stays in the session file.  When the request budget is
exceeded, older rounds are replaced by this projection so the model still
sees the user's constraints, the current script version, the attempts already
made and the unfinished plan steps.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Iterable

from .design_constraints import render_constraints

SUMMARY_TITLE = "【历史上下文摘要（自动压缩）】"
_SUMMARY_NOTE = (
    "这不是新的用户指令；原始消息仍保存在本地会话中，"
    "需要细节时请重新调用工具读取。"
)
_MAX_CONSTRAINT = 1_200
_MAX_ATTEMPT = 400
_MAX_TOOL_DETAIL = 260
_SECTION_WEIGHTS = {
    "constraints": 0.38,
    "steps": 0.14,
    "script": 0.14,
    "attempts": 0.18,
    "tools": 0.16,
}


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and isinstance(block.get("text"), str):
                parts.append(block["text"])
        return "\n".join(parts)
    return ""


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 18)] + " …[截断]"


def _fit_lines(lines: list[str], budget: int, prefer_recent: bool = False) -> str:
    if prefer_recent and lines:
        kept: list[str] = []
        used = 0
        for line in reversed(lines):
            cost = len(line) + 1
            if used + cost > budget:
                break
            kept.append(line)
            used += cost
        if kept:
            kept.reverse()
            return "\n".join(kept)
        return _clip(lines[-1], max(60, budget - 1))
    kept = []
    used = 0
    for line in lines:
        cost = len(line) + 1
        if used + cost > budget:
            if not kept:
                kept.append(_clip(line, max(60, budget - 1)))
            break
        kept.append(line)
        used += cost
    return "\n".join(kept)


def _section(
    title: str, lines: list[str], budget: int, prefer_recent: bool = False
) -> str:
    if not lines or budget <= 0:
        return ""
    header = "## {}\n".format(title)
    body = _fit_lines(lines, max(80, budget - len(header)), prefer_recent)
    if not body:
        return ""
    return header + body + "\n"


def _call_names(messages: Iterable[dict[str, Any]]) -> dict[str, str]:
    names: dict[str, str] = {}
    for message in messages:
        for call in message.get("tool_calls") or []:
            if not isinstance(call, dict):
                continue
            call_id = call.get("id")
            name = (call.get("function") or {}).get("name")
            if call_id and name:
                names[str(call_id)] = str(name)
    return names


def _tool_line(
    message: dict[str, Any], names: dict[str, str], seen: dict[str, int]
) -> str | None:
    name = (
        names.get(str(message.get("tool_call_id") or ""))
        or message.get("name")
        or "tool"
    )
    content = _text(message.get("content"))
    data = None
    try:
        data = json.loads(content)
    except (TypeError, ValueError):
        pass
    if isinstance(data, dict):
        if data.get("ok") is False:
            detail = "失败：" + _clip(
                str(data.get("summary") or data.get("error") or content),
                _MAX_TOOL_DETAIL,
            )
            if data.get("line") is not None:
                detail += "（第 {} 行）".format(data["line"])
        elif data.get("ok") is True:
            detail = "成功"
            if isinstance(data.get("objects"), list):
                detail += "，{} 个对象".format(len(data["objects"]))
            if isinstance(data.get("path"), str):
                detail += "，{}".format(_clip(data["path"], 120))
        else:
            detail = _clip(content, _MAX_TOOL_DETAIL)
    else:
        detail = _clip(content, _MAX_TOOL_DETAIL)
    artifact = data.get("artifact") if isinstance(data, dict) else None
    if isinstance(artifact, dict) and artifact.get("id"):
        detail += "（完整结果 {}）".format(artifact["id"])
    if message.get("is_error") and not detail.startswith("失败"):
        detail = "失败：" + detail
    key = re.sub(r"\d+", "#", detail.lower())
    if key in seen:
        seen[key] += 1
        return None
    seen[key] = 1
    return "- {}：{}".format(name, detail)


def build_history_summary(
    messages: Iterable[dict[str, Any]],
    limit: int,
    plan: list[Any] | None = None,
    context: dict[str, Any] | None = None,
) -> str:
    """Builds the text projection that replaces dropped conversation rounds."""
    messages = list(messages)
    limit = max(400, int(limit))
    header = "{}\n{}\n已压缩 {} 条较早消息。\n".format(
        SUMMARY_TITLE, _SUMMARY_NOTE, len(messages)
    )
    remaining = max(200, limit - len(header))
    names = _call_names(messages)

    constraints: list[str] = []
    attempts: list[str] = []
    tools: list[str] = []
    seen_errors: dict[str, int] = {}
    for message in messages:
        role = message.get("role")
        if role == "user":
            text = _clip(_text(message.get("content")), _MAX_CONSTRAINT)
            if text:
                constraints.append("- " + text)
        elif role == "assistant":
            text = _clip(_text(message.get("content")), _MAX_ATTEMPT)
            if text:
                attempts.append("- 模型说明：" + text)
            called = []
            for call in message.get("tool_calls") or []:
                if isinstance(call, dict):
                    name = (call.get("function") or {}).get("name")
                    if name and name not in called:
                        called.append(name)
            if called:
                attempts.append("- 调用工具：" + ", ".join(called))
        elif role == "tool":
            line = _tool_line(message, names, seen_errors)
            if line:
                tools.append(line)

    steps: list[str] = []
    for step in plan or []:
        status = getattr(step, "status", "pending")
        if status == "completed":
            continue
        title = getattr(step, "title", "")
        if title:
            steps.append("- [{}] {}".format(status, title))

    structured = render_constraints(
        (context or {}).get("design_constraints")
    )
    script: list[str] = []
    if context:
        filename = str(context.get("filename") or "未保存脚本")
        line = "- 文件：{}".format(filename)
        line_count = context.get("line_count")
        if line_count:
            line += "，{} 行".format(line_count)
        code = context.get("code")
        if isinstance(code, str) and code:
            digest = hashlib.sha1(code.encode("utf-8")).hexdigest()[:8]
            line += "，{} 字符（版本 {}）".format(len(code), digest)
        script = [
            line,
            "- 完整脚本以系统提示中的「当前工作区快照」为准；"
            "被截断时调用 get_editor_code。",
        ]

    constraint_budget = int(remaining * _SECTION_WEIGHTS["constraints"])
    structured_budget = (
        int(constraint_budget * 0.55) if structured else 0
    )
    sections = [
        _section("结构化设计约束", structured, structured_budget),
        _section(
            "用户约束与关键尺寸",
            constraints,
            constraint_budget - structured_budget,
            prefer_recent=True,
        ),
        _section("未完成步骤", steps, int(remaining * _SECTION_WEIGHTS["steps"])),
        _section(
            "当前脚本版本", script, int(remaining * _SECTION_WEIGHTS["script"])
        ),
        _section(
            "已尝试方案",
            attempts,
            int(remaining * _SECTION_WEIGHTS["attempts"]),
            prefer_recent=True,
        ),
        _section(
            "较早工具结果",
            tools,
            int(remaining * _SECTION_WEIGHTS["tools"]),
            prefer_recent=True,
        ),
    ]
    return header + "".join(section for section in sections if section)