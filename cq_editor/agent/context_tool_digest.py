# -*- coding: utf-8 -*-
"""Digest projection for old tool calls and tool results.

This is the first compaction layer: ``write_and_run`` carries a whole script
inside its arguments, and every failed run returns a traceback.  Only the
provider projection is changed; the session keeps the original messages.
"""
from __future__ import annotations

import json
import re
from typing import Any

CLEARED_TOOL_RESULT = "[已压缩旧工具结果]"
_SCRIPT_ARG_KEYS = ("code", "content", "text")
_PLAIN_KEYS = ("ok", "summary", "error", "line", "filename", "path", "format")
_ERROR_RE = re.compile(r"(Error|Exception|失败|错误|Traceback)")
_TAIL_CHARS = 500


def text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and isinstance(block.get("text"), str):
                parts.append(block["text"])
        return "\n".join(parts)
    return ""


def clip_text(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 18)] + " …[截断]"


def clip_tail(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return "…[截断] " + text[-max(1, limit - 10):]


def call_names(messages: list[dict[str, Any]]) -> dict[str, str]:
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


def _compact_call(call: Any, min_chars: int) -> dict[str, Any] | None:
    if not isinstance(call, dict):
        return None
    function = call.get("function") or {}
    raw = function.get("arguments")
    if not isinstance(raw, str) or len(raw) < min_chars:
        return None
    try:
        arguments = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(arguments, dict):
        return None
    changed = False
    for key in _SCRIPT_ARG_KEYS:
        value = arguments.get(key)
        if isinstance(value, str) and len(value) >= min_chars:
            arguments[key] = (
                "[旧脚本快照已压缩，原 {} 字符；"
                "当前脚本见工作区快照或 get_editor_code。]".format(len(value))
            )
            changed = True
    if not changed:
        return None
    new_call = dict(call)
    new_function = dict(function)
    new_function["arguments"] = json.dumps(arguments, ensure_ascii=False)
    new_call["function"] = new_function
    return new_call


def _compact_calls(calls: list[Any], min_chars: int) -> tuple[list[Any], int]:
    out = []
    changed = 0
    for call in calls:
        replacement = _compact_call(call, min_chars)
        if replacement is None:
            out.append(call)
        else:
            out.append(replacement)
            changed += 1
    return out, changed


def _rounds(messages: list[dict[str, Any]]) -> list[list[int]]:
    """Groups each assistant tool-call batch with the results it produced."""
    groups: list[list[int]] = []
    current: list[int] | None = None
    for index, message in enumerate(messages):
        role = message.get("role")
        if role == "assistant" and message.get("tool_calls"):
            current = [index]
            groups.append(current)
        elif role == "tool":
            if current is not None:
                current.append(index)
        elif role in ("user", "assistant"):
            current = None
    return groups


def error_signature(text: Any) -> str:
    if not isinstance(text, str) or not text.strip():
        return ""
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    if not lines:
        return ""
    last = lines[-1]
    if not _ERROR_RE.search(last) and "Traceback" not in text:
        return ""
    # Line numbers differ run to run; the message is what repeats.
    return re.sub(r"\d+", "#", last.lower())[:180]


def _digest(data: dict[str, Any]) -> tuple[dict[str, Any], str]:
    digest: dict[str, Any] = {}
    for key in _PLAIN_KEYS:
        value = data.get(key)
        if isinstance(value, (str, int, float, bool)):
            digest[key] = clip_text(str(value), 240)
    for key in ("objects", "files", "matches"):
        value = data.get(key)
        if isinstance(value, list):
            digest[key] = len(value)
            if key in ("files", "matches"):
                sample = []
                for item in value[:3]:
                    if isinstance(item, dict):
                        sample.append(item.get("path") or item.get("text"))
                if sample:
                    digest["sample"] = sample
    for key in ("content", "code"):
        value = data.get(key)
        if isinstance(value, str):
            digest[key + "_chars"] = len(value)
    artifact = data.get("artifact")
    if isinstance(artifact, dict):
        # The reference must survive compaction, or the full result becomes
        # unreachable once this round falls out of the verbatim window.
        digest["artifact"] = {
            key: artifact.get(key)
            for key in ("id", "chars", "complete")
            if artifact.get(key) is not None
        }
    traceback = data.get("traceback")
    signature = ""
    if isinstance(traceback, str):
        digest["traceback_tail"] = clip_tail(traceback, _TAIL_CHARS)
        signature = error_signature(traceback)
    if not signature:
        signature = error_signature(
            str(data.get("summary") or data.get("error") or "")
        )
    if not digest:
        digest = {
            "keys": sorted(data)[:10],
            "chars": len(json.dumps(data, ensure_ascii=False, default=str)),
        }
    return digest, signature


def compact_tool_content(content: str, tool_name: str) -> tuple[str, str]:
    data = None
    try:
        data = json.loads(content)
    except (TypeError, ValueError):
        pass
    hint = "原记录仍在本地，需要时重新调用工具"
    if isinstance(data, dict):
        digest, signature = _digest(data)
        rendered = json.dumps(digest, ensure_ascii=False)
        if isinstance(data.get("artifact"), dict):
            hint = "完整结果已落盘，需要时调用 read_artifact"
    else:
        rendered = clip_tail(content, 400)
        signature = error_signature(content) if "Traceback" in content else ""
    label = " {}".format(tool_name) if tool_name else ""
    return (
        "{}（原 {} 字符{}；{}）{}".format(
            CLEARED_TOOL_RESULT, len(content), label, hint, rendered
        ),
        signature,
    )


def microcompact_tool_history(
    messages: list[dict[str, Any]],
    keep_recent: int = 4,
    min_chars: int = 600,
) -> tuple[list[dict[str, Any]], int, int]:
    """Clears old script snapshots and tool results, keeping recent rounds.

    Returns ``(messages, cleared_results, cleared_snapshots)``.  Only message
    content is replaced, so assistant ``tool_calls`` and ``tool`` results stay
    paired and valid for the provider.
    """
    groups = _rounds(messages)
    keep = max(1, int(keep_recent or 1))
    if len(groups) <= keep:
        return [dict(message) for message in messages], 0, 0
    old = groups[:-keep]
    out = [dict(message) for message in messages]
    names = call_names(messages)
    cleared_results = 0
    cleared_snapshots = 0
    seen_errors: dict[str, int] = {}
    for group in old:
        for index in group:
            message = out[index]
            if message.get("role") == "assistant":
                new_calls, changed = _compact_calls(
                    message.get("tool_calls") or [], min_chars
                )
                if changed:
                    new_message = dict(message)
                    new_message["tool_calls"] = new_calls
                    out[index] = new_message
                    cleared_snapshots += changed
            elif message.get("role") == "tool":
                content = message.get("content")
                if not isinstance(content, str) or len(content) < min_chars:
                    continue
                call_id = str(message.get("tool_call_id") or "")
                name = names.get(call_id) or message.get("name") or ""
                rendered, signature = compact_tool_content(content, str(name))
                if signature:
                    if signature in seen_errors:
                        rendered = "{}（与更早记录相同的错误：{}）".format(
                            CLEARED_TOOL_RESULT, signature[:120]
                        )
                    else:
                        seen_errors[signature] = 1
                new_message = dict(message)
                new_message["content"] = rendered
                out[index] = new_message
                cleared_results += 1
    return out, cleared_results, cleared_snapshots