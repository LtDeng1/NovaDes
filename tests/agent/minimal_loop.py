# -*- coding: utf-8 -*-
"""Minimal loop harness for budget, instruction and trace tests (item 7)."""
from __future__ import annotations

import threading

from cq_editor.agent.contracts import (
    AgentConfig,
    ApprovalMode,
    ProviderConfig,
    ToolCall,
    ToolResult,
    ToolSpec,
)
from cq_editor.agent.events import EventLog, EventSink
from cq_editor.agent.loop import AgentLoop
from cq_editor.agent.policy import ApprovalPolicy
from cq_editor.agent.provider import (
    ProviderDelta,
    ProviderDone,
    ProviderToolCalls,
)
from cq_editor.agent.session import AgentSession


class ScriptedProvider:
    def __init__(self, scripts):
        self.scripts = scripts
        self.calls = 0
        self.requests = []

    def stream(self, messages, tools, config, cancel):
        self.requests.append(messages)
        index = min(self.calls, len(self.scripts) - 1)
        self.calls += 1
        for event in self.scripts[index]:
            yield event


class ProbeTool:
    spec = ToolSpec(
        name="probe",
        description="probe",
        parameters={"type": "object", "properties": {}},
    )


class Registry:
    def __init__(self):
        self.tool = ProbeTool()

    def specs(self):
        return [self.tool.spec]

    def get(self, name):
        return self.tool if name == self.tool.spec.name else None


def tool_script(usage=None, call_id="c1"):
    call = ToolCall(id=call_id, name="probe", arguments={})
    return [ProviderToolCalls([call]), ProviderDone("tool_calls", usage)]


def text_script(text="ok", usage=None):
    return [ProviderDelta(text), ProviderDone("stop", usage)]


def make_loop(tmp_path, scripts, max_steps=6, execute_tool=None, **config_kwargs):
    events = []
    sink = EventSink(EventLog())
    sink.listener = events.append
    session = AgentSession(workspace=str(tmp_path))
    config = AgentConfig(
        provider=ProviderConfig(base_url="http://fake", model="fake"),
        approval_mode=ApprovalMode.AUTO,
        max_steps=max_steps,
        **config_kwargs,
    )
    provider = ScriptedProvider(scripts)
    registry = Registry()
    loop = AgentLoop(
        provider=provider,
        registry=registry,
        config=config,
        sink=sink,
        policy=ApprovalPolicy(ApprovalMode.AUTO),
        execute_tool=execute_tool
        or (lambda call: ToolResult(call.id, call.name, '{"ok": true}')),
        request_approval=lambda run_id, call, spec: True,
        context_provider=lambda: {},
        cancel=threading.Event(),
    )
    return loop, session, provider, events


__all__ = [
    "Registry",
    "ScriptedProvider",
    "make_loop",
    "text_script",
    "tool_script",
]