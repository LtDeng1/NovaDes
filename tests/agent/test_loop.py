# -*- coding: utf-8 -*-
from __future__ import annotations

import json

from cq_editor.agent.contracts import ApprovalMode, ToolCall
from cq_editor.agent.events import EventType
from cq_editor.agent.provider import (
    ProviderDelta,
    ProviderDone,
    ProviderError,
    ProviderReasoningDelta,
    ProviderToolCalls,
)
from loop_support import CODE, make_loop


def test_plain_answer_completes(tmp_path):
    loop, host, session, events, provider = make_loop(
        tmp_path,
        [[ProviderDelta("你好"), ProviderDelta("！"), ProviderDone("stop")]],
    )
    result = loop.run(session, "你好")
    assert result["status"] == "completed"
    assert result["message"] == "你好！"
    assert result["completion"]["required"] is False
    assert [m.role for m in session.messages] == ["user", "assistant"]
    types = [event.type for event in events]
    assert EventType.RUN_STARTED in types
    assert types.count(EventType.ASSISTANT_DELTA) == 2
    assert EventType.ASSISTANT_MESSAGE in types
    assert EventType.RUN_COMPLETED in types
    assert "write_and_run" in provider.seen_tools
    assert [e.seq for e in events] == sorted(e.seq for e in events)


def test_tool_call_writes_and_runs(tmp_path):
    call = ToolCall(
        id="call_1",
        name="write_and_run",
        arguments={"code": CODE, "summary": "box"},
    )
    loop, host, session, events, provider = make_loop(
        tmp_path,
        [
            [ProviderDelta("修改脚本。"), ProviderToolCalls([call]), ProviderDone("tool_calls")],
            [ProviderDelta("完成了。"), ProviderDone("stop")],
        ],
    )
    result = loop.run(session, "画一个 10x20x30 的盒子")
    # The model stopped, but it only ran the script: geometry and the user's
    # dimensions were never independently verified, so this is not complete.
    assert result["status"] == "incomplete"
    assert host.code == CODE
    assert host.runs == 1
    assert [m.role for m in session.messages] == [
        "user", "assistant", "tool", "assistant", "user", "assistant"
    ]
    hidden = session.messages[4]
    assert hidden.meta["hidden"] is True
    assert "完成契约检查" in hidden.content
    tool_message = session.messages[2]
    assert tool_message.name == "write_and_run"
    assert json.loads(tool_message.content)["ok"] is True
    completion = result["completion"]
    assert completion["required"] is True
    assert completion["generation"]["state"] == "passed"
    assert completion["geometry"]["state"] == "not_checked"
    assert completion["constraints"]["state"] == "not_checked"
    assert completion["missing"] == ["geometry", "constraints"]
    types = [event.type for event in events]
    assert EventType.TOOL_CALL in types
    assert EventType.TOOL_STARTED in types
    assert EventType.TOOL_RESULT in types
    assert EventType.COMPLETION_INCOMPLETE in types
    assert EventType.RUN_INCOMPLETE in types
    assert EventType.RUN_COMPLETED not in types
    assert any(
        "完成契约检查" in str(message.get("content"))
        for message in provider.requests[2]
    )


def test_runtime_error_is_returned_to_model(tmp_path):
    bad_code = "from build123d import *\nBAD = 1\n"
    call = ToolCall(id="call_bad", name="write_and_run", arguments={"code": bad_code})
    loop, host, session, events, _ = make_loop(
        tmp_path,
        [
            [ProviderToolCalls([call]), ProviderDone("tool_calls")],
            [ProviderDelta("错误原因是 BAD 标记。"), ProviderDone("stop")],
        ],
    )
    result = loop.run(session, "运行一下")
    assert result["status"] == "incomplete"
    assert result["completion"]["generation"]["state"] == "failed"
    tool_message = session.messages[2]
    payload = json.loads(tool_message.content)
    assert payload["ok"] is False
    assert "bad geometry" in payload["summary"]
    assert payload["line"] == 2
    assert any(event.type == EventType.RUN_INCOMPLETE for event in events)


def test_user_denial_does_not_execute(tmp_path):
    call = ToolCall(id="call_1", name="write_and_run", arguments={"code": CODE})
    loop, host, session, events, _ = make_loop(
        tmp_path,
        [
            [ProviderToolCalls([call]), ProviderDone("tool_calls")],
            [ProviderDelta("已取消。"), ProviderDone("stop")],
        ],
        mode=ApprovalMode.ASK,
        approve=False,
    )
    result = loop.run(session, "改一下")
    # A denied write never changed the model, so it is not a completion task.
    assert result["status"] == "completed"
    assert result["completion"]["required"] is False
    assert host.runs == 0
    assert host.code != CODE
    tool_message = session.messages[2]
    assert "拒绝" in tool_message.content
    resolved = [e for e in events if e.type == EventType.TOOL_APPROVAL_RESOLVED]
    assert resolved and resolved[0].data["approved"] is False


def test_provider_failure_emits_run_failed(tmp_path):
    loop, _, session, events, _ = make_loop(
        tmp_path, [ProviderError("boom", status_code=500, retryable=True)]
    )
    result = loop.run(session, "hello")
    assert result["status"] == "failed"
    assert "boom" in result["error"]
    assert any(event.type == EventType.RUN_FAILED for event in events)


def test_step_limit(tmp_path):
    call = ToolCall(id="call_1", name="get_workspace_state", arguments={})
    loop, _, session, events, _ = make_loop(
        tmp_path,
        [[ProviderToolCalls([call]), ProviderDone("tool_calls")]],
        max_steps=1,
    )
    result = loop.run(session, "loop")
    assert result["status"] == "failed"
    assert "最大工具步数" in result["error"]


def test_cancel_before_run(tmp_path):
    loop, _, session, events, _ = make_loop(
        tmp_path, [[ProviderDelta("never"), ProviderDone("stop")]]
    )
    loop.cancel.set()
    result = loop.run(session, "hello")
    assert result["status"] == "cancelled"
    assert any(event.type == EventType.RUN_CANCELLED for event in events)


def test_reasoning_is_streamed_as_its_own_row(tmp_path):
    loop, host, session, events, provider = make_loop(
        tmp_path,
        [
            [
                ProviderReasoningDelta("先看脚本。\n"),
                ProviderReasoningDelta("再决定改法。"),
                ProviderDelta("好的"),
                ProviderDone("stop"),
            ]
        ],
    )
    loop.run(session, "帮我看看")

    types = [event.type for event in events]
    assert types.count(EventType.REASONING_STARTED) == 1
    assert types.count(EventType.REASONING_DELTA) == 2
    assert types.count(EventType.REASONING_DONE) == 1
    # 思考必须发生在正文之前，UI 才能把它放在答案上方。
    assert types.index(EventType.REASONING_DONE) < types.index(EventType.ASSISTANT_MESSAGE)

    done = [e for e in events if e.type == EventType.REASONING_DONE][0]
    assert done.data["text"] == "先看脚本。\n再决定改法。"
    assistant = [e for e in events if e.type == EventType.ASSISTANT_MESSAGE][0]
    assert assistant.data["message"]["meta"]["reasoning"] == "先看脚本。\n再决定改法。"


def test_no_reasoning_events_when_provider_sends_none(tmp_path):
    loop, host, session, events, provider = make_loop(
        tmp_path, [[ProviderDelta("直接回答"), ProviderDone("stop")]]
    )
    loop.run(session, "你好")
    types = [event.type for event in events]
    assert EventType.REASONING_STARTED not in types
    assert EventType.REASONING_DONE not in types