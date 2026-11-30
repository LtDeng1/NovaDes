# -*- coding: utf-8 -*-
"""Context readout arithmetic: projection, compaction and the raw fallback."""
from __future__ import annotations

from cq_editor.agent.contracts import ToolCall
from cq_editor.agent.events import EventType
from cq_editor.agent.session import AgentSession
from cq_editor.widgets.ai_context_projection import (
    build_readout,
    latest_projection_stats,
    projection_usage,
    session_usage,
)


def _stats(**overrides):
    payload = {
        "system_chars": 4_000,
        "tool_chars": 8_000,
        "message_chars_after": 20_000,
        "message_budget_chars": 60_000,
        "output_tokens": 4_096,
        "usage_prompt_tokens": 9_000,
        "compacted": False,
        "summarized_messages": 0,
        "cleared_tool_results": 0,
        "cleared_tool_snapshots": 0,
    }
    payload.update(overrides)
    return payload


def test_projection_usage_counts_system_tools_and_compacted_history():
    usage = projection_usage(_stats())

    assert usage["used"] == 8_000  # (4,000 + 8,000 + 20,000) / 4
    assert usage["system"] == 4_000
    assert usage["tools"] == 8_000
    assert usage["history"] == 20_000
    assert usage["budget"] == 60_000
    assert usage["actual"] == 9_000


def test_projection_usage_reports_both_compaction_layers():
    usage = projection_usage(
        _stats(
            compacted=True,
            summarized_messages=12,
            cleared_tool_results=3,
            cleared_tool_snapshots=2,
        )
    )

    assert usage["compacted"] is True
    assert usage["summarized"] == 12
    assert usage["cleared"] == 5


def test_session_usage_includes_tool_call_arguments():
    session = AgentSession()
    session.append_user("做一个板。")
    session.append_assistant(
        "", tool_calls=[ToolCall(id="c1", name="write_and_run", arguments={"code": "x" * 4_000})]
    )

    used, count = session_usage(session)

    assert count == 2
    assert used >= 1_000


def test_latest_projection_stats_returns_the_newest_event():
    session = AgentSession()
    session.event_log.append(
        EventType.CONTEXT_USAGE, "run", stats={"message_chars_after": 100}
    )
    session.event_log.append(
        EventType.CONTEXT_USAGE, "run", stats={"message_chars_after": 900}
    )

    assert latest_projection_stats(session)["message_chars_after"] == 900


def test_latest_projection_stats_ignores_events_without_stats():
    session = AgentSession()
    session.event_log.append(EventType.RUN_STARTED, "run", text="hi")

    assert latest_projection_stats(session) is None


def test_readout_labels_the_projection_and_shows_actual_usage():
    readout = build_readout(
        8_000, 500_000, 7, projection=projection_usage(_stats()), actual=9_000
    )

    assert readout.full_text == "8k / 500k"
    assert readout.compact_text == "1.6%"
    assert "请求投影" in readout.tooltip
    assert "系统 4,000 + 工具 8,000 + 历史 20,000 字符" in readout.tooltip
    assert "对话消息预算：60,000 字符" in readout.tooltip
    assert "输出预留：4,096 tokens" in readout.tooltip
    assert "上一条已完成请求实际输入：9,000 tokens" in readout.tooltip


def test_percentage_drops_when_compaction_shrinks_the_projection():
    before = build_readout(
        30_000, 500_000, 20, projection=projection_usage(_stats(message_chars_after=100_000))
    )
    after = build_readout(
        4_000, 500_000, 20, projection=projection_usage(_stats(message_chars_after=4_000))
    )

    assert before.compact_text == "6.0%"
    assert after.compact_text == "0.8%"


def test_request_without_usage_still_shows_image_and_compaction_pressure():
    stats = _stats(
        request_id="request", measured_input_tokens=0,
        image_count=1, image_tokens=1024, image_skipped_budget=1,
        compact_trigger_chars=45_000,
    )
    usage = projection_usage(stats)
    readout = build_readout(usage["used"], 500_000, 6, projection=usage)
    assert usage["used"] == 9_024
    assert "图片 1 张，约 1,024 tokens" in readout.tooltip
    assert "因预算未发送图片 1 张" in readout.tooltip
    assert "对话占用 24,096 / 压缩阈值 45,000" in readout.tooltip
    assert "服务商未返回可用的输入用量" in readout.tooltip


def test_raw_fallback_is_labelled_as_session_text():
    readout = build_readout(42_000, 500_000, 187)

    assert readout.full_text == "42k / 500k"
    assert "显示会话原文" in readout.tooltip
    assert "不含系统提示与工具定义" in readout.tooltip
