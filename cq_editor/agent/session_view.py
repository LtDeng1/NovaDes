# -*- coding: utf-8 -*-
"""Legacy provider message view and character-budget trimming.

Split out of :mod:`session`; ``AgentSession.provider_messages`` and
``AgentSession._trim`` delegate here so old imports keep working.
"""
from __future__ import annotations

import json
from typing import Any

from .contracts import Role


def message_cost(message: dict[str, Any]) -> int:
    text = message.get("content")
    cost = len(text) if isinstance(text, str) else 0
    for call in message.get("tool_calls") or []:
        cost += len(json.dumps(call, ensure_ascii=False))
    return cost


def trim_messages(
    messages: list[dict[str, Any]], max_chars: int
) -> list[dict[str, Any]]:
    total = sum(message_cost(message) for message in messages)
    if total <= max_chars:
        return messages

    system = [m for m in messages if m.get("role") == Role.SYSTEM.value]
    rest = [m for m in messages if m.get("role") != Role.SYSTEM.value]
    kept: list[dict[str, Any]] = []
    size = 0
    for message in reversed(rest):
        cost = message_cost(message)
        if kept and size + cost > max_chars:
            break
        kept.append(message)
        size += cost
    kept.reverse()

    # A tool result without its assistant tool_call is invalid for the
    # OpenAI-compatible APIs; drop leading orphan tool messages.
    while kept and kept[0].get("role") == Role.TOOL.value:
        kept.pop(0)

    if not kept and rest:
        # Never re-introduce an orphan tool message through the fallback.
        fallback = next(
            (
                m
                for m in reversed(rest)
                if m.get("role") != Role.TOOL.value and not m.get("tool_calls")
            ),
            None,
        )
        if fallback is not None:
            last = dict(fallback)
            content = last.get("content")
            if isinstance(content, str):
                last["content"] = content[:max_chars]
            kept = [last]
    return system + kept


def provider_messages(
    session: Any, system_prompt: str, max_chars: int = 120_000
) -> list[dict[str, Any]]:
    payload: list[dict[str, Any]] = [
        {"role": Role.SYSTEM.value, "content": system_prompt}
    ]
    for message in session.messages:
        if not message.content and not message.tool_calls:
            continue
        item = message.to_openai()
        # This legacy view is never passed through the image projector, so a
        # private marker must not leak into a raw provider payload.
        item.pop("_images", None)
        payload.append(item)
    return trim_messages(payload, max(8_000, int(max_chars)))