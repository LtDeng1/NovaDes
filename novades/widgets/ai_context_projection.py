# -*- coding: utf-8 -*-
"""Pure context-readout helpers for the composer chip.

Kept apart from the Qt widget so the projection arithmetic, the event-log
lookup and the raw-session fallback can be tested without a QApplication.
The readout follows the request the agent is about to send: system prompt +
tool declarations + compacted history, never the unbounded session file.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..agent.context_compact import CHARS_PER_TOKEN, message_cost
from ..agent.events import EventType

_PROJECTION_EVENTS = {EventType.CONTEXT_USAGE, EventType.CONTEXT_COMPACTED}


@dataclass(frozen=True)
class ContextReadout:
    full_text: str
    compact_text: str
    tooltip: str


def _short_tokens(value: int) -> str:
    value = max(0, int(value))
    if value >= 1_000_000:
        return "{:g}M".format(round(value / 1_000_000.0, 1))
    if value >= 1_000:
        return "{:g}k".format(round(value / 1_000.0, 1))
    return str(value)


def latest_projection_stats(session: Any) -> dict[str, Any] | None:
    """Returns the newest projection stats recorded on the session, if any."""
    try:
        log = getattr(session, "event_log", None)
        events = log.snapshot() if log is not None else []
    except Exception:  # noqa: BLE001 - a readout must never break the composer
        return None
    measured = {}
    for event in reversed(events):
        kind = getattr(event, "type", "")
        data = getattr(event, "data", None) or {}
        if kind == EventType.CONTEXT_MEASURED:
            measured.setdefault(data.get("request_id"), data.get("input_tokens"))
        if kind not in _PROJECTION_EVENTS:
            continue
        stats = data.get("stats")
        if isinstance(stats, dict):
            request_id = stats.get("request_id")
            if request_id and request_id in measured:
                return {**stats, "measured_input_tokens": measured[request_id]}
            return dict(stats)
    return None


def projection_usage(stats: dict[str, Any]) -> dict[str, Any]:
    """Turns one ``ContextStats`` payload into the chip's display fields."""
    system = max(0, int(stats.get("system_chars") or 0))
    tools = max(0, int(stats.get("tool_chars") or 0))
    history = max(0, int(stats.get("message_chars_after") or 0))
    images = max(0, int(stats.get("image_tokens") or 0))
    chars = system + tools + history
    return {
        "used": (chars + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN + images,
        "system": system,
        "tools": tools,
        "history": history,
        "images": images,
        "image_count": int(stats.get("image_count") or 0),
        "image_skipped_budget": int(stats.get("image_skipped_budget") or 0),
        "budget": max(0, int(stats.get("message_budget_chars") or 0)),
        "compact_trigger_chars": max(0, int(stats.get("compact_trigger_chars") or 0)),
        "measured": max(0, int(stats.get("measured_input_tokens") or 0)),
        "request_ended": "measured_input_tokens" in stats,
        "request_bound": bool(stats.get("request_id")),
        "output_tokens": max(0, int(stats.get("output_tokens") or 0)),
        "actual": max(0, int(stats.get("usage_prompt_tokens") or 0)),
        "compacted": bool(stats.get("compacted")),
        "summarized": max(0, int(stats.get("summarized_messages") or 0)),
        "cleared": max(
            0,
            int(stats.get("cleared_tool_results") or 0)
            + int(stats.get("cleared_tool_snapshots") or 0),
        ),
    }


def session_usage(session: Any) -> tuple[int, int]:
    """Raw-session fallback: ``(tokens, message_count)`` before first request."""
    try:
        messages = list(getattr(session, "messages", []) or [])
    except Exception:  # noqa: BLE001 - a readout must never break the composer
        return 0, 0
    chars = 0
    for message in messages:
        to_openai = getattr(message, "to_openai", None)
        if callable(to_openai):
            try:
                payload = to_openai()
            except Exception:  # noqa: BLE001 - skip one malformed message
                continue
            if isinstance(payload, dict):
                chars += message_cost(payload)
    return (chars + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN, len(messages)


def build_readout(
    used: int,
    window: int,
    count: int,
    projection: dict[str, Any] | None = None,
    actual: int = 0,
) -> ContextReadout:
    """Builds the button label and tooltip for one readout."""
    used = max(0, int(used or 0))
    window = max(0, int(window or 0))
    count = max(0, int(count or 0))
    measured = int(projection.get("measured") or 0) if projection else 0
    shown = measured or used
    used_text = _short_tokens(shown)
    window_text = _short_tokens(window)
    percent = shown * 100.0 / window if window else 0.0
    lines = [
        "上下文统计（请求投影） · 最近一次准备的请求" if projection else "上下文统计"
    ]
    label = "本次请求实际输入" if measured else ("预计输入" if projection else "会话原文估算")
    if window:
        full_text = "{} / {}".format(used_text, window_text)
        compact_text = "{:.1f}%".format(percent)
        lines.append(
            "{}：{:,} / {:,} tokens（{:.1f}%）".format(
                label, shown, window, percent
            )
        )
    else:
        full_text = used_text
        compact_text = used_text
        lines.append("{}：{:,} tokens".format(label, shown))
        if projection:
            lines.append("模型未声明上下文窗口")
    if projection:
        lines.append(
            "投影：系统 {:,} + 工具 {:,} + 历史 {:,} 字符".format(
                projection.get("system", 0),
                projection.get("tools", 0),
                projection.get("history", 0),
            )
        )
        if projection.get("image_count"):
            lines.append("图片 {} 张，约 {:,} tokens".format(
                projection["image_count"], projection["images"]
            ))
        if projection.get("image_skipped_budget"):
            lines.append("因预算未发送图片 {} 张".format(projection["image_skipped_budget"]))
        if projection.get("budget"):
            lines.append(
                "对话消息预算：{:,} 字符当量".format(projection["budget"])
            )
        if trigger := projection.get("compact_trigger_chars"):
            conversation = projection["history"] + projection["images"] * CHARS_PER_TOKEN
            lines.append("对话占用 {:,} / 压缩阈值 {:,} 字符当量（{:.1f}%）".format(
                conversation, trigger, 100 * conversation / trigger
            ))
        if projection.get("output_tokens"):
            lines.append(
                "输出预留：{:,} tokens".format(projection["output_tokens"])
            )
            if window:
                reserved = shown + projection["output_tokens"]
                lines.append("{}加输出预留：{:.1f}% 模型窗口".format(
                    "实测输入" if measured else "输入估算", reserved * 100 / window
                ))
        if measured:
            lines.append("本次请求输入估算：{:,} tokens".format(used))
        elif actual and not projection.get("request_bound"):
            lines.append(
                "上一条已完成请求实际输入：{:,} tokens".format(int(actual))
            )
        elif projection.get("request_ended"):
            lines.append("本次请求结束，服务商未返回可用的输入用量")
        else:
            lines.append("本次请求实测输入尚未返回")
        if projection.get("compacted"):
            parts = []
            if projection.get("summarized"):
                parts.append("{} 条消息".format(projection["summarized"]))
            if projection.get("cleared"):
                parts.append(
                    "{} 个旧工具结果/脚本".format(projection["cleared"])
                )
            if parts:
                lines.append("已压缩：" + "、".join(parts))
    else:
        lines.append("当前模型暂无可用请求统计：显示会话原文")
        lines.append("不含系统提示与工具定义")
    lines.append("会话消息：{} 条".format(count))
    lines.append(
        "文本按约 {} 字符 = 1 token 估算。请求统计不含当前草稿及本次回复。".format(CHARS_PER_TOKEN)
    )
    return ContextReadout(full_text, compact_text, "\n".join(lines))


__all__ = [
    "ContextReadout",
    "build_readout",
    "latest_projection_stats",
    "projection_usage",
    "session_usage",
]
