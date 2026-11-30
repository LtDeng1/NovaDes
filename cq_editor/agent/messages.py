# -*- coding: utf-8 -*-
"""Chat/tool message contracts.

Split from :mod:`contracts` so the provider-facing shapes stay in one small
module.  Existing imports from ``contracts`` keep working through re-exports.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


def new_id(prefix: str) -> str:
    """Returns a short, human-readable unique identifier."""
    from uuid import uuid4

    return "{}_{}".format(prefix, uuid4().hex[:12])


class Role(str, Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class ToolCallState(str, Enum):
    """Lifecycle of one model tool call.

    ``RECEIVING`` exists only while argument deltas are still streaming.
    ``COMPLETE`` means the stream ended and the arguments were parsed (they may
    still fail schema validation).  ``EXECUTING`` and ``SETTLED`` belong to the
    executor; a settled call is never executed twice.
    """

    RECEIVING = "receiving"
    COMPLETE = "complete"
    EXECUTING = "executing"
    SETTLED = "settled"


def parse_tool_arguments(raw: Any) -> tuple[dict[str, Any], str]:
    """Parses a provider ``arguments`` field.

    Returns ``(arguments, error)``.  An error is never turned into an empty
    object silently: the registry refuses to execute a call whose arguments
    could not be parsed.  Empty input means "no arguments", which is valid for
    no-parameter tools.
    """
    if raw is None:
        return {}, ""
    if isinstance(raw, dict):
        return dict(raw), ""
    if not isinstance(raw, str):
        return {}, "工具参数必须是 JSON 对象，实际是 {}".format(
            type(raw).__name__
        )
    text = raw
    if not text.strip():
        return {}, ""
    try:
        parsed = json.loads(text)
    except (TypeError, ValueError) as exc:
        snippet = " ".join(text.split())[:200]
        return {}, "工具参数不是有效的 JSON（{}）：{}".format(exc, snippet)
    if not isinstance(parsed, dict):
        return {}, "工具参数必须是 JSON 对象，实际是 {}".format(
            type(parsed).__name__
        )
    return parsed, ""


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    raw_arguments: str = ""
    # Set by the loop before execution so the UI dispatcher can tag tool
    # requests with their session/run and reject stale generations.
    run_id: str = ""
    session_id: str = ""
    # Submission identity (set with the loop's TaskIdentity).  The dispatcher
    # binds editor/workspace operations to these instead of re-reading the
    # live document at execution time.
    command_id: str = ""
    target_document: str = ""
    workspace_id: str = ""
    # Lifecycle state shared by the provider, executor and UI event stream.
    state: str = ToolCallState.COMPLETE.value
    # Non-empty when the stream ended with arguments that could not be parsed.
    arguments_error: str = ""
    deadline: float = 0.0  # Live monotonic clock, deliberately not serialized.

    @classmethod
    def from_openai(cls, payload: dict[str, Any]) -> "ToolCall":
        function = payload.get("function") or {}
        raw = function.get("arguments") or "{}"
        arguments, error = parse_tool_arguments(raw)
        return cls(
            id=str(payload.get("id") or new_id("call")),
            name=str(function.get("name") or ""),
            arguments=arguments,
            raw_arguments=raw if isinstance(raw, str) else json.dumps(raw),
            arguments_error=error,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "arguments": self.arguments,
            "raw_arguments": self.raw_arguments,
            "run_id": self.run_id,
            "session_id": self.session_id,
            "command_id": self.command_id,
            "target_document": self.target_document,
            "workspace_id": self.workspace_id,
            "state": self.state,
            "arguments_error": self.arguments_error,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ToolCall":
        return cls(
            id=data["id"],
            name=data["name"],
            arguments=data.get("arguments") or {},
            raw_arguments=data.get("raw_arguments") or "",
            run_id=str(data.get("run_id") or ""),
            session_id=str(data.get("session_id") or ""),
            command_id=str(data.get("command_id") or ""),
            target_document=str(data.get("target_document") or ""),
            workspace_id=str(data.get("workspace_id") or ""),
            state=str(data.get("state") or ToolCallState.COMPLETE.value),
            arguments_error=str(data.get("arguments_error") or ""),
        )

    def to_openai(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": "function",
            "function": {
                "name": self.name,
                "arguments": json.dumps(self.arguments, ensure_ascii=False),
            },
        }


@dataclass
class ToolResult:
    call_id: str
    name: str
    content: str
    is_error: bool = False
    # True when the call was deliberately not executed (user stop, stale
    # generation, restore repair).  The loop uses this to settle the whole
    # declared batch instead of leaving later calls without a result.
    cancelled: bool = False
    # Local image paths produced by the tool (viewport capture).  The loop
    # publishes them as one synthetic user image message after the batch; a
    # ``tool`` message itself cannot carry images in the wire protocol.
    images: list[str] = field(default_factory=list)

    def to_message(self) -> "ChatMessage":
        return ChatMessage(
            role=Role.TOOL.value,
            content=self.content,
            tool_call_id=self.call_id,
            name=self.name,
        )

    def to_openai(self) -> dict[str, Any]:
        return self.to_message().to_openai()


@dataclass
class ChatMessage:
    role: str
    content: str = ""
    message_id: str = field(default_factory=lambda: new_id("msg"))
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str | None = None
    name: str | None = None
    created_at: float = field(default_factory=time.time)
    meta: dict[str, Any] = field(default_factory=dict)
    # Local image paths attached by the user.  Only a vision-capable provider
    # receives them as content parts; the session stores paths, never base64.
    images: list[str] = field(default_factory=list)

    def to_openai(self) -> dict[str, Any]:
        if self.role == Role.TOOL.value:
            return {
                "role": Role.TOOL.value,
                "tool_call_id": self.tool_call_id,
                "content": self.content,
            }

        payload: dict[str, Any] = {"role": self.role}
        if self.role == Role.ASSISTANT and self.tool_calls:
            payload["content"] = self.content or None
            payload["tool_calls"] = [call.to_openai() for call in self.tool_calls]
            return payload

        payload["content"] = self.content
        if self.images:
            # Consumed by images.attach_images right before the request; kept
            # out of normal payloads so a non-vision request never sees paths.
            payload["_images"] = list(self.images)
        return payload

    def to_dict(self) -> dict[str, Any]:
        return {
            "role": self.role,
            "content": self.content,
            "message_id": self.message_id,
            "tool_calls": [call.to_dict() for call in self.tool_calls],
            "tool_call_id": self.tool_call_id,
            "name": self.name,
            "created_at": self.created_at,
            "meta": self.meta,
            "images": list(self.images),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ChatMessage":
        return cls(
            role=data["role"],
            content=data.get("content") or "",
            message_id=data.get("message_id") or new_id("msg"),
            tool_calls=[ToolCall.from_dict(c) for c in data.get("tool_calls") or []],
            tool_call_id=data.get("tool_call_id"),
            name=data.get("name"),
            created_at=float(data.get("created_at") or time.time()),
            meta=data.get("meta") or {},
            images=[str(item) for item in data.get("images") or []],
        )
