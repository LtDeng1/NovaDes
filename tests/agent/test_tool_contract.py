# -*- coding: utf-8 -*-
"""Unified tool execution contract: schema, stream, lifecycle (item 1)."""
from __future__ import annotations

import json
import threading

from cq_editor.agent.contracts import (
    ApprovalMode,
    ProviderConfig,
    ToolCall,
    ToolCallState,
    ToolResult,
    ToolSpec,
)
from cq_editor.agent.events import EventLog, EventSink, EventType
from cq_editor.agent.policy import ApprovalPolicy
from cq_editor.agent.provider import (
    ProviderDone,
    ProviderToolCallDelta,
    ProviderToolCalls,
)
from cq_editor.agent.provider_turn import read_turn
from cq_editor.agent.providers.openai_compat import OpenAICompatibleProvider
from cq_editor.agent.providers.tool_arguments import finish_tool_calls
from cq_editor.agent.session import AgentSession
from cq_editor.agent.tool_runner import handle_call
from cq_editor.agent.tools.base import FunctionTool, registry_with
from cq_editor.agent.tools.registry import build_default_registry
from tool_contract_support import make_call, make_ctx


# ----------------------------------------------------------------------
# Schema enforcement
# ----------------------------------------------------------------------
def test_none_is_not_a_string_and_write_never_runs(tmp_path):
    context = make_ctx(tmp_path)
    result = build_default_registry().execute(
        make_call("write_code", code=None), context
    )
    assert result.is_error
    assert "code" in result.content and "字符串" in result.content
    assert context.cad.writes == []


def test_max_items_is_enforced(tmp_path):
    names = ["part{}".format(index) for index in range(21)]
    result = build_default_registry().execute(
        make_call("inspect_geometry", names=names), make_ctx(tmp_path)
    )
    assert result.is_error
    assert "最多允许 20 项" in result.content


def test_nested_required_and_type_are_enforced(tmp_path):
    result = build_default_registry().execute(
        make_call("update_plan", todos=[{"title": 1}]), make_ctx(tmp_path)
    )
    assert result.is_error
    assert "todos[0].title" in result.content
    assert "todos[0]" in result.content and "status" in result.content


def test_numeric_bounds_are_enforced(tmp_path):
    result = build_default_registry().execute(
        make_call("list_checkpoints", limit=0), make_ctx(tmp_path)
    )
    assert result.is_error
    assert "不能小于 1" in result.content


# ----------------------------------------------------------------------
# Broken argument streams
# ----------------------------------------------------------------------
def test_broken_stream_keeps_an_explicit_error():
    calls = finish_tool_calls(
        {0: {"id": "c1", "name": "run_current_script", "arguments": '{"path":'}}
    )
    call = calls[0]
    assert call.arguments == {}
    assert call.arguments_error
    assert call.state == ToolCallState.COMPLETE.value


def test_broken_arguments_never_execute_a_no_argument_tool(tmp_path):
    call = ToolCall(
        id="c1",
        name="run_current_script",
        arguments={},
        arguments_error="工具参数不是有效的 JSON",
    )
    context = make_ctx(tmp_path)
    result = build_default_registry().execute(call, context)
    assert result.is_error
    assert "参数无效" in result.content
    assert context.cad.runs == []
    assert call.state == ToolCallState.SETTLED.value


def test_streaming_provider_reports_receiving_state():
    class FakeResponse:
        status_code = 200

        def iter_lines(self, decode_unicode=False):
            payload = {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "id": "call_1",
                                    "function": {
                                        "name": "run_current_script",
                                        "arguments": '{"path":',
                                    },
                                }
                            ]
                        }
                    }
                ]
            }
            yield ("data: " + json.dumps(payload)).encode("utf-8")
            yield b"data: [DONE]"

        def close(self):
            pass

    class FakeSession:
        def post(self, url, **kwargs):
            return FakeResponse()

    provider = OpenAICompatibleProvider(FakeSession())
    config = ProviderConfig(
        base_url="https://example.test/v1", model="m", stream=True
    )
    events = list(provider.stream([], [], config, None))
    receiving = [e for e in events if isinstance(e, ProviderToolCallDelta)]
    calls = [e for e in events if isinstance(e, ProviderToolCalls)][0].calls
    assert receiving and receiving[0].name == "run_current_script"
    assert calls[0].arguments_error


def test_read_turn_emits_the_receiving_event():
    class _Provider:
        def stream(self, messages, tools, config, cancel):
            yield ProviderToolCallDelta(
                index=0, call_id="c1", name="get_workspace_state"
            )
            yield ProviderToolCalls(
                [ToolCall(id="c1", name="get_workspace_state")]
            )
            yield ProviderDone("tool_calls")

    events = []
    outcome = read_turn(
        _Provider(),
        [],
        [],
        object(),
        None,
        max_retries=0,
        emit=lambda event_type, **data: events.append((event_type, data)),
    )
    assert outcome.calls
    assert events[0][0] == EventType.TOOL_CALL_RECEIVING
    assert events[0][1]["call_id"] == "c1"


# ----------------------------------------------------------------------
# Lifecycle and cancellation
# ----------------------------------------------------------------------
def test_lifecycle_events_complete_executing_settled(tmp_path):
    registry = build_default_registry()
    context = make_ctx(tmp_path)
    session = AgentSession(workspace=str(tmp_path))
    messages = []
    events = []
    sink = EventSink(EventLog())
    sink.listener = lambda event: events.append(event)
    call = make_call("get_workspace_state")

    handle_call(
        call,
        session,
        messages,
        "run_1",
        registry,
        ApprovalPolicy(ApprovalMode.AUTO),
        sink,
        lambda item: registry.execute(item, context),
        lambda run_id, item, spec: True,
    )

    call_event = [e for e in events if e.type == EventType.TOOL_CALL][0]
    started = [e for e in events if e.type == EventType.TOOL_STARTED][0]
    settled = [e for e in events if e.type == EventType.TOOL_RESULT][0]
    assert call_event.data["state"] == ToolCallState.COMPLETE.value
    assert started.data["state"] == ToolCallState.EXECUTING.value
    assert settled.data["state"] == ToolCallState.SETTLED.value
    assert call.state == ToolCallState.SETTLED.value


def test_invalid_arguments_never_reach_approval(tmp_path):
    registry = build_default_registry()
    session = AgentSession(workspace=str(tmp_path))
    messages = []
    events = []
    sink = EventSink(EventLog())
    sink.listener = lambda event: events.append(event)
    approvals = []
    call = ToolCall(id="c1", name="write_code", arguments={"code": None})

    result = handle_call(
        call,
        session,
        messages,
        "run_1",
        registry,
        ApprovalPolicy(ApprovalMode.ASK),
        sink,
        lambda item: registry.execute(item, make_ctx(tmp_path)),
        lambda run_id, item, spec: approvals.append(item) or True,
    )

    assert result is not None and result.is_error
    assert approvals == []
    assert "字符串" in result.content
    settled = [e for e in events if e.type == EventType.TOOL_RESULT][0]
    assert settled.data["state"] == ToolCallState.SETTLED.value


def test_settled_call_is_never_executed_twice(tmp_path):
    executed = []

    def probe(arguments, context):
        executed.append(1)
        return ToolResult(call_id="", name="", content="ok")

    registry = registry_with(
        FunctionTool(
            ToolSpec(name="probe", description="d", parameters={}),
            probe,
        )
    )
    call = make_call("probe")
    assert registry.execute(call, make_ctx(tmp_path)).is_error is False
    second = registry.execute(call, make_ctx(tmp_path))
    assert second.is_error
    assert "已结算" in second.content
    assert executed == [1]


def test_cancel_before_start_returns_a_cancelled_result(tmp_path):
    cancel = threading.Event()
    cancel.set()
    result = build_default_registry().execute(
        make_call("get_workspace_state"), make_ctx(tmp_path, cancel=cancel)
    )
    assert result.cancelled is True
    assert result.is_error is True