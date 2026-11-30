# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import threading
import time

from cq_editor.agent.contracts import (
    AgentConfig,
    ApprovalMode,
    ChatMessage,
    ProviderConfig,
    Role,
    ToolCall,
    ToolResult,
)
from cq_editor.agent.events import EventType
from cq_editor.agent.provider import ProviderDelta, ProviderDone, ProviderToolCalls
from cq_editor.agent.runtime import AgentRuntime
from cq_editor.agent.session import AgentSession
from cq_editor.agent.storage import SessionStore

TERMINAL = (
    EventType.RUN_COMPLETED,
    EventType.RUN_INCOMPLETE,
    EventType.RUN_FAILED,
    EventType.RUN_CANCELLED,
)


class ScriptedProvider:
    def __init__(self, scripts):
        self.scripts = scripts
        self.calls = 0

    def stream(self, messages, tools, config, cancel):
        index = min(self.calls, len(self.scripts) - 1)
        self.calls += 1
        for event in self.scripts[index]:
            yield event


class BlockingProvider:
    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()

    def stream(self, messages, tools, config, cancel):
        self.started.set()
        self.release.wait(3)
        yield ProviderDelta("done")
        yield ProviderDone("stop")


class Dispatcher:
    def __init__(self, root):
        self.root = root
        self.calls = []

    def dispatch(self, call: ToolCall) -> ToolResult:
        self.calls.append(call.name)
        if call.name == "get_workspace_state":
            payload = {"workspace_root": self.root, "objects": []}
        elif call.name == "write_code":
            payload = {"ok": True, "changed": True}
        else:
            return ToolResult(
                call_id=call.id,
                name=call.name,
                content="unknown tool",
                is_error=True,
            )
        return ToolResult(
            call_id=call.id,
            name=call.name,
            content=json.dumps(payload),
        )


def build(tmp_path, scripts, mode=ApprovalMode.ASK, approve=True):
    events = []

    def on_event(event):
        events.append(event)
        if event.type == EventType.TOOL_APPROVAL_REQUESTED:
            runtime.resolve_approval(event.data["request_id"], approve)

    dispatcher = Dispatcher(str(tmp_path))
    session = AgentSession(workspace=str(tmp_path))
    config = AgentConfig(
        provider=ProviderConfig(base_url="http://fake", model="model"),
        approval_mode=mode,
        max_steps=4,
    )
    runtime = AgentRuntime(
        config=config,
        session=session,
        dispatcher=dispatcher,
        provider=ScriptedProvider(scripts),
        store=SessionStore(tmp_path / "store"),
        on_event=on_event,
    )
    runtime.start()
    return runtime, dispatcher, session, events


def wait_for(predicate, timeout=8.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def terminal(events):
    return any(event.type in TERMINAL for event in events)


def tool_scripts():
    call = ToolCall(id="c1", name="write_code", arguments={"code": "x = 1"})
    return [
        [ProviderToolCalls([call]), ProviderDone("tool_calls")],
        [ProviderDelta("ok"), ProviderDone("stop")],
    ]


def test_running_task_keeps_its_config_and_queued_task_uses_the_latest(tmp_path):
    started = threading.Event()
    release = threading.Event()
    calls = []
    tool_configs = []
    events = []

    class Provider:
        def stream(self, messages, tools, config, cancel):
            calls.append((config.model, config.base_url, config.reasoning))
            if len(calls) == 1:
                started.set()
                release.wait(5)
                yield ProviderToolCalls([ToolCall(id="read", name="get_workspace_state")])
                yield ProviderDone("tool_calls")
            else:
                yield ProviderDelta("完成")
                yield ProviderDone("stop")

    class ConfigDispatcher(Dispatcher):
        def dispatch(self, call):
            if call.run_id:
                active = runtime.active_config
                tool_configs.append((active.approval_mode, active.script_sandbox))
            return super().dispatch(call)

    config = AgentConfig(
        provider=ProviderConfig(base_url="http://old", model="old", reasoning="high"),
        approval_mode=ApprovalMode.ASK,
        script_sandbox="required",
    )
    session = AgentSession(workspace=str(tmp_path))
    runtime = AgentRuntime(
        config, session, ConfigDispatcher(str(tmp_path)), provider=Provider(),
        store=SessionStore(tmp_path / "store"), on_event=events.append,
    )
    runtime.start()
    try:
        assert runtime.submit_prompt("first") == "started"
        assert started.wait(3)
        assert runtime.submit_prompt("already queued") == "queued"
        config.provider.model = "new"
        config.provider.base_url = "http://new"
        config.provider.reasoning = "low"
        config.approval_mode = ApprovalMode.AUTO
        config.script_sandbox = "off"
        runtime.set_config(config)
        assert session.model == runtime.active_config.provider.model == "old"
        release.set()
        assert wait_for(lambda: sum(event.type == EventType.RUN_COMPLETED for event in events) == 2)
        assert calls == [("old", "http://old", "high")] * 2 + [("new", "http://new", "low")]
        assert tool_configs == [(ApprovalMode.ASK, "required")]
        assert session.model == "new"
    finally:
        release.set()
        runtime.shutdown()


def test_runtime_approval_allow(tmp_path):
    runtime, dispatcher, session, events = build(tmp_path, tool_scripts(), approve=True)
    try:
        assert runtime.submit_prompt("改脚本") == "started"
        assert wait_for(lambda: terminal(events))
        assert "write_code" in dispatcher.calls
        resolved = [
            event
            for event in events
            if event.type == EventType.TOOL_APPROVAL_RESOLVED
        ]
        assert resolved and resolved[0].data["approved"] is True
        # The write succeeded, but nothing verified the model: the completion
        # contract ends this run as "incomplete" after one repair nudge.
        visible = [m for m in session.messages if not m.meta.get("hidden")]
        assert [m.role for m in visible] == [
            "user",
            "assistant",
            "tool",
            "assistant",
            "assistant",
        ]
        assert any(m.meta.get("hidden") for m in session.messages)
        assert EventType.RUN_INCOMPLETE in [e.type for e in events]
        assert Role.USER.value in [m.role for m in session.messages]
    finally:
        runtime.shutdown()


def test_runtime_approval_denial(tmp_path):
    runtime, dispatcher, session, events = build(tmp_path, tool_scripts(), approve=False)
    try:
        runtime.submit_prompt("改脚本")
        assert wait_for(lambda: terminal(events))
        assert "write_code" not in dispatcher.calls
        tool_message = next(
            m for m in session.messages if m.role == Role.TOOL.value
        )
        assert "拒绝" in tool_message.content
        assert tool_message.meta["is_error"] is True
    finally:
        runtime.shutdown()


def test_unconfigured_runtime_rejects_prompt(tmp_path):
    runtime, _, _, _ = build(tmp_path, [[ProviderDelta("x"), ProviderDone("stop")]])
    runtime._config = AgentConfig()
    try:
        assert runtime.submit_prompt("hello") == "unconfigured"
    finally:
        runtime.shutdown()


def test_cancel_drops_queued_prompts(tmp_path):
    provider = BlockingProvider()
    events = []
    dispatcher = Dispatcher(str(tmp_path))
    session = AgentSession(workspace=str(tmp_path))
    runtime = AgentRuntime(
        config=AgentConfig(
            provider=ProviderConfig(base_url="http://fake", model="m"),
            approval_mode=ApprovalMode.AUTO,
        ),
        session=session,
        dispatcher=dispatcher,
        provider=provider,
        store=SessionStore(tmp_path / "store"),
        on_event=events.append,
    )
    runtime.start()
    try:
        assert runtime.submit_prompt("first") == "started"
        assert provider.started.wait(3)
        assert runtime.submit_prompt("second") == "queued"
        runtime.cancel()
        provider.release.set()
        assert wait_for(lambda: terminal(events))
        assert wait_for(lambda: not runtime.busy)
        contents = [m.content for m in session.messages if m.role == Role.USER.value]
        assert contents == ["first"]
    finally:
        provider.release.set()
        runtime.shutdown()


def test_runtime_session_is_persisted(tmp_path):
    runtime, _, session, events = build(
        tmp_path, [[ProviderDelta("hi"), ProviderDone("stop")]]
    )
    try:
        runtime.submit_prompt("hello")
        assert wait_for(lambda: terminal(events))
        assert wait_for(
            lambda: (tmp_path / "store" / "sessions" / (session.session_id + ".json")).is_file()
        )
        loaded = SessionStore(tmp_path / "store").load(session.session_id)
        assert loaded is not None
        assert isinstance(loaded.messages[0], ChatMessage)
        assert loaded.messages[0].meta["display"] == "hello"
    finally:
        runtime.shutdown()


def test_runtime_emits_a_trace_summary_with_phase_totals(tmp_path):
    runtime, _, _, events = build(
        tmp_path,
        [[ProviderDelta("hi"), ProviderDone("stop", {"total_tokens": 5})]],
    )
    try:
        runtime.submit_prompt("hello")
        assert wait_for(lambda: terminal(events))
        assert wait_for(
            lambda: any(e.type == EventType.TRACE_SUMMARY for e in events)
        )
        event = next(e for e in events if e.type == EventType.TRACE_SUMMARY)
        summary = event.data["trace"]
        assert summary["phase_counts"]["provider"] == 1
        assert summary["phase_counts"]["storage"] >= 1
        assert summary["span_count"] >= 2
    finally:
        runtime.shutdown()
