# -*- coding: utf-8 -*-
"""Tool-call settlement tests (readagent.md priority 3)."""
from __future__ import annotations

import threading

from cq_editor.agent.context_budget import project_request
from cq_editor.agent.context_compact import (
    PROJECTION_MISSING_RESULT,
    normalize_tool_messages,
)
from cq_editor.agent.contracts import (
    AgentConfig,
    ApprovalMode,
    ProviderConfig,
    ToolCall,
    ToolContext,
    ToolResult,
    ToolRisk,
    ToolSpec,
)
from cq_editor.agent.events import EventLog, EventSink, EventType
from cq_editor.agent.loop import AgentLoop
from cq_editor.agent.policy import ApprovalPolicy
from cq_editor.agent.provider import ProviderDone, ProviderToolCalls
from cq_editor.agent.session import AgentSession
from cq_editor.agent.tool_runner import settle_unexecuted
from cq_editor.agent.tools.base import FunctionTool, ToolRegistry


def _probe(arguments, ctx):
    return ToolResult(call_id="", name="", content='{"ok": true}')


def _registry():
    registry = ToolRegistry()
    registry.register(
        FunctionTool(
            ToolSpec(
                name="probe",
                description="test probe",
                parameters={
                    "type": "object",
                    "properties": {},
                    "additionalProperties": False,
                },
                risk=ToolRisk.READ,
            ),
            _probe,
        )
    )
    return registry


class _Provider:
    def __init__(self, calls):
        self.calls = calls
        self.called = False

    def stream(self, messages, tools, config, cancel):
        if self.called:
            yield ProviderDone("stop")
            return
        self.called = True
        yield ProviderToolCalls(self.calls)
        yield ProviderDone("tool_calls")


def _loop(tmp_path, calls, cancel, execute):
    sink = EventSink(EventLog())
    events = []
    sink.listener = events.append
    config = AgentConfig(
        provider=ProviderConfig(base_url="http://fake", model="fake"),
        approval_mode=ApprovalMode.AUTO,
        max_steps=4,
    )
    loop = AgentLoop(
        provider=_Provider(calls),
        registry=_registry(),
        config=config,
        sink=sink,
        policy=ApprovalPolicy(ApprovalMode.AUTO),
        execute_tool=execute,
        request_approval=lambda run_id, call, spec: True,
        cancel=cancel,
    )
    return loop, events


def _calls():
    return [
        ToolCall(id="c1", name="probe", arguments={}),
        ToolCall(id="c2", name="probe", arguments={}),
        ToolCall(id="c3", name="probe", arguments={}),
    ]


def test_cancel_after_first_call_settles_the_whole_batch(tmp_path):
    cancel = threading.Event()
    registry = _registry()

    def execute(call):
        result = registry.execute(call, ToolContext(None, str(tmp_path)))
        cancel.set()  # user presses stop while c1 is finishing
        return result

    loop, events = _loop(tmp_path, _calls(), cancel, execute)
    session = AgentSession(workspace=str(tmp_path))
    result = loop.run(session, "run probes")

    assert result["status"] == "cancelled"
    assert [message.role for message in session.messages] == [
        "user",
        "assistant",
        "tool",
        "tool",
        "tool",
    ]
    assert [message.tool_call_id for message in session.messages[2:]] == [
        "c1",
        "c2",
        "c3",
    ]
    assert '{"ok": true}' in session.messages[2].content
    for message in session.messages[3:]:
        assert message.meta["cancelled"] is True
        assert "停止" in message.content
    cancelled = [
        event
        for event in events
        if event.type == EventType.TOOL_RESULT and event.data.get("cancelled")
    ]
    assert {event.data["call_id"] for event in cancelled} == {"c2", "c3"}


def test_none_result_still_settles_the_current_call(tmp_path):
    def execute(call):
        return None

    loop, events = _loop(tmp_path, _calls(), threading.Event(), execute)
    session = AgentSession(workspace=str(tmp_path))
    result = loop.run(session, "run probes")

    assert result["status"] == "cancelled"
    tool_messages = [m for m in session.messages if m.role == "tool"]
    assert [message.tool_call_id for message in tool_messages] == [
        "c1",
        "c2",
        "c3",
    ]
    assert all(message.meta["cancelled"] for message in tool_messages)


def test_settle_unexecuted_can_record_a_batch_before_any_call_runs(tmp_path):
    session = AgentSession()
    session.append_user("go")
    session.append_assistant("", _calls())
    sink = EventSink(EventLog())
    results = settle_unexecuted(
        _calls(), session, "run_1", _registry(), sink
    )
    assert len(results) == 3
    assert all(result.cancelled for result in results)
    assert [message.tool_call_id for message in session.messages[2:]] == [
        "c1",
        "c2",
        "c3",
    ]


def test_restore_repairs_missing_results_and_drops_invalid_tool_messages():
    session = AgentSession()
    session.append_user("画一个盒子")
    session.append_assistant("", _calls())
    session.append_tool_result(
        ToolResult(call_id="c1", name="probe", content="first")
    )
    session.append_tool_result(
        ToolResult(call_id="c1", name="probe", content="duplicate")
    )
    session.append_tool_result(
        ToolResult(call_id="orphan", name="probe", content="orphan")
    )

    loaded = AgentSession.from_dict(session.to_dict())
    assert [message.role for message in loaded.messages] == [
        "user",
        "assistant",
        "tool",
        "tool",
        "tool",
    ]
    assert [message.tool_call_id for message in loaded.messages[2:]] == [
        "c1",
        "c2",
        "c3",
    ]
    assert loaded.messages[2].content == "first"
    for message in loaded.messages[3:]:
        assert message.meta["missing_result"] is True


def test_projection_never_sends_a_partial_tool_batch():
    session = AgentSession()
    session.append_user("画一个盒子")
    session.append_assistant("", _calls())
    session.append_tool_result(
        ToolResult(call_id="c1", name="probe", content="first")
    )
    projection = project_request(session.messages, "system")
    tool_messages = [
        message for message in projection.messages if message.get("role") == "tool"
    ]
    assert [message["tool_call_id"] for message in tool_messages] == [
        "c1",
        "c2",
        "c3",
    ]
    assert PROJECTION_MISSING_RESULT in tool_messages[1]["content"]


def test_normalize_drops_orphan_tool_messages():
    body = [
        {"role": "user", "content": "hi"},
        {"role": "tool", "tool_call_id": "ghost", "content": "orphan"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"id": "call_1", "type": "function", "function": {"name": "probe", "arguments": "{}"}}
            ],
        },
        {"role": "tool", "tool_call_id": "call_1", "content": "ok"},
    ]
    normalized = normalize_tool_messages(body)
    assert [message["role"] for message in normalized] == [
        "user",
        "assistant",
        "tool",
    ]
    assert normalized[2]["tool_call_id"] == "call_1"