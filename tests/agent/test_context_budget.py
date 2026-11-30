# -*- coding: utf-8 -*-
"""Context-budget and auto-compaction tests (readagent.md priority 1)."""
from __future__ import annotations

import json

from cq_editor.agent.context_compact import (
    CLEARED_TOOL_RESULT,
    microcompact_tool_history,
)
import pytest

from cq_editor.agent.context_budget import (
    ContextBudgetError,
    project_request,
    split_budget,
)
from cq_editor.agent.contracts import ToolCall, ToolResult
from cq_editor.agent.plan import PlanStep
from cq_editor.agent.session import AgentSession
from cq_editor.agent.tools.registry import build_default_registry


def _body(session):
    return [message.to_openai() for message in session.messages]


def _round(session, index, code_size=5_000, traceback_size=300):
    session.append_user("第{}轮：尺寸 {}x20 mm，壁厚 3 mm".format(index, 10 + index))
    session.append_assistant(
        "尝试第{}版".format(index),
        [
            ToolCall(
                id="c{}".format(index),
                name="write_and_run",
                arguments={"code": "A" * code_size, "summary": "attempt"},
            )
        ],
    )
    traceback = "Traceback\n" + "frame\n" * traceback_size + "ValueError: bad geometry\n"
    session.append_tool_result(
        ToolResult(
            call_id="c{}".format(index),
            name="write_and_run",
            content=json.dumps(
                {
                    "ok": False,
                    "summary": "ValueError: bad geometry",
                    "line": 2,
                    "traceback": traceback,
                }
            ),
            is_error=True,
        )
    )


def _tool_arguments(message):
    return json.loads(message["tool_calls"][0]["function"]["arguments"])


def _assert_tool_pairing(messages):
    calls = set()
    for message in messages:
        if message.get("role") == "assistant":
            for call in message.get("tool_calls") or []:
                calls.add(call["id"])
        elif message.get("role") == "tool":
            assert message["tool_call_id"] in calls


# ----------------------------------------------------------------------
# Budget accounting
# ----------------------------------------------------------------------
def test_split_budget_counts_system_tools_and_output_reserve():
    split = split_budget(120_000, 4_096, 1_000, 4_000)
    assert split.total_chars == 120_000
    assert split.output_tokens == 4_096
    assert split.output_reserve_chars == 4_096 * 4
    assert split.message_budget_chars == (
        120_000 - split.output_reserve_chars - 1_000 - 4_000
    )

    # A tiny window shrinks the output reserve first; the fixed prompt, the
    # conversation and the reserve must still add up to the configured total.
    split = split_budget(8_000, 8_192, 950, 4_083)
    assert split.total_chars == 8_000
    assert split.output_tokens < 8_192
    assert split.message_budget_chars >= 2_000
    assert (
        950
        + 4_083
        + split.output_reserve_chars
        + split.message_budget_chars
        == split.total_chars
    )
    assert split.fits is True


def test_budget_links_the_request_cap_to_the_model_window():
    # A window smaller than the configured working set lowers the budget.
    split = split_budget(120_000, 256_000, 2_000, 6_000, 20_000)
    assert split.total_chars == 20_000 * 4
    assert split.output_tokens < 256_000
    assert split.output_reserve_chars == split.output_tokens * 4
    assert split.input_chars + split.output_reserve_chars == split.total_chars
    assert (
        split.fixed_chars
        + split.message_budget_chars
        + split.output_reserve_chars
        == split.total_chars
    )

    # A larger window never raises the configured prompt cap.  The output may
    # use the rest of the window, so the accounting total grows while the
    # input (system + tools + messages) stays at 120k characters.
    capped = split_budget(120_000, 256_000, 2_000, 6_000, 128_000)
    assert capped.input_chars == 120_000
    assert capped.output_tokens == 98_000
    assert capped.total_chars == 512_000
    assert capped.fits is True


def test_impossible_budget_raises_instead_of_overrunning():
    with pytest.raises(ContextBudgetError) as caught:
        split_budget(8_000, 256_000, 7_800, 0)
    assert "上下文预算不足" in str(caught.value)


def test_projection_accounts_for_the_model_window():
    session = AgentSession()
    session.append_user("画一个盒子")
    projection = project_request(
        session.messages,
        "系统提示",
        tools=build_default_registry().specs(),
        max_chars=120_000,
        max_output_tokens=256_000,
        context_window_tokens=128_000,
    )
    stats = projection.stats
    assert stats.context_window_tokens == 128_000
    # max_context_chars caps the prompt rather than yielding the whole window
    # as the request budget; the output reserve sits outside that cap.
    assert stats.input_chars == 120_000
    assert stats.output_tokens == 98_000
    assert stats.budget_chars == (
        stats.input_chars + stats.output_reserve_chars
    )
    assert stats.output_reserve_chars == stats.output_tokens * 4
    assert (
        stats.fixed_chars
        + stats.message_chars_after
        + stats.output_reserve_chars
        <= stats.budget_chars
    )


def test_projection_reports_fixed_costs():
    session = AgentSession()
    session.append_user("画一个盒子")
    registry = build_default_registry()
    projection = project_request(
        session.messages,
        "系统提示",
        tools=registry.specs(),
        max_chars=120_000,
        max_output_tokens=4_096,
    )
    stats = projection.stats
    assert stats.tool_chars >= 3_000
    assert stats.output_reserve_chars == 16_384
    assert stats.message_budget_chars == (
        120_000 - 16_384 - stats.system_chars - stats.tool_chars
    )
    assert projection.messages[0]["role"] == "system"


# ----------------------------------------------------------------------
# Micro-compaction
# ----------------------------------------------------------------------
def test_old_script_snapshots_and_results_are_compacted():
    session = AgentSession()
    for index in range(6):
        _round(session, index)
    messages, cleared_results, cleared_snapshots = microcompact_tool_history(
        _body(session), keep_recent=2
    )

    assert cleared_snapshots == 4
    assert cleared_results == 4
    first_call = _tool_arguments(messages[1])
    assert "旧脚本快照已压缩" in first_call["code"]
    assert first_call["summary"] == "attempt"
    assert messages[2]["content"].startswith(CLEARED_TOOL_RESULT)
    assert "traceback_tail" in messages[2]["content"]
    # The two most recent rounds stay verbatim.
    assistants = [
        message for message in messages if message.get("role") == "assistant"
    ]
    assert _tool_arguments(assistants[-2])["code"] == "A" * 5_000
    assert "bad geometry" in messages[-1]["content"]
    assert "traceback_tail" not in messages[-1]["content"]
    _assert_tool_pairing(messages)


def test_repeated_tracebacks_collapse_to_one_signature():
    session = AgentSession()
    for index in range(5):
        _round(session, index)
    messages, _, _ = microcompact_tool_history(_body(session), keep_recent=1)
    rendered = [
        message["content"]
        for message in messages
        if message.get("role") == "tool"
    ]
    assert sum("与更早记录相同的错误" in text for text in rendered) >= 2
    # The signature ignores line numbers, so the same failure is recognised.
    digests = [
        text
        for text in rendered
        if text.startswith(CLEARED_TOOL_RESULT) and "{" in text
    ]
    assert digests and all("bad geometry" in text for text in digests)


# ----------------------------------------------------------------------
# Summary compaction
# ----------------------------------------------------------------------
def test_summary_keeps_constraints_script_version_and_pending_steps():
    session = AgentSession()
    for index in range(8):
        _round(session, index, code_size=3_000, traceback_size=100)
    raw_count = len(session.messages)
    plan = [
        PlanStep(id="1", title="读取脚本", status="completed"),
        PlanStep(id="2", title="修复孔阵列", status="in_progress"),
    ]
    projection = project_request(
        session.messages,
        "系统提示",
        tools=build_default_registry().specs(),
        max_chars=24_000,
        max_output_tokens=4_096,
        plan=plan,
        context={
            "filename": "model.py",
            "line_count": 120,
            "code": "from build123d import *\n" + "x = 1\n" * 500,
        },
    )
    stats = projection.stats
    assert stats.compacted
    assert stats.summarized_messages > 0
    assert stats.message_chars_after <= stats.message_budget_chars
    # Compaction leaves headroom so the next turns do not re-summarize the
    # same history on the very next request.
    assert stats.compact_trigger_chars < stats.message_budget_chars
    assert stats.message_chars_after <= stats.compact_trigger_chars
    assert len(session.messages) == raw_count  # raw history is untouched

    summary = projection.messages[1]["content"]
    assert "历史上下文摘要" in summary
    assert "壁厚 3 mm" in summary
    assert "修复孔阵列" in summary
    assert "版本" in summary and "model.py" in summary
    assert projection.messages[2]["role"] in ("user", "assistant")
    assert "第7轮" in projection.messages[2]["content"]
    _assert_tool_pairing(projection.messages[1:])


def test_usage_anchor_triggers_compaction_below_local_threshold():
    session = AgentSession()
    for index in range(6):
        _round(session, index)
    quiet = project_request(
        session.messages,
        "系统提示",
        tools=build_default_registry().specs(),
        max_chars=120_000,
        keep_recent_tool_results=2,
    )
    assert quiet.stats.cleared_tool_results == 0
    assert quiet.stats.usage_pressure is False

    pressured = project_request(
        session.messages,
        "系统提示",
        tools=build_default_registry().specs(),
        max_chars=120_000,
        keep_recent_tool_results=2,
        usage={"prompt_tokens": 40_000, "completion_tokens": 200},
    )
    assert pressured.stats.usage_pressure is True
    assert pressured.stats.cleared_tool_results > 0
    assert pressured.stats.compacted