# -*- coding: utf-8 -*-
"""Shared loop fixtures for retry and stream-disconnect tests.

Kept out of ``test_retry`` so both that module and any future retry test stay
under the 300-line limit (the repo pattern is ``minimal_loop``).
"""
from __future__ import annotations

import json
import threading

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
from cq_editor.agent.events import EventLog, EventSink
from cq_editor.agent.loop import AgentLoop
from cq_editor.agent.policy import ApprovalPolicy
from cq_editor.agent.tools.base import FunctionTool, ToolRegistry

ERROR_PAYLOAD = json.dumps(
    {
        "ok": False,
        "error": "script_error",
        "summary": "ValueError: bad geometry",
        "line": 2,
        "revision": "abc123",
    }
)


class _Provider:
    def __init__(self, scripts):
        self.scripts = list(scripts)
        self.calls = 0
        self.prompts = []

    def stream(self, messages, tools, config, cancel):
        self.prompts.append(messages[0]["content"])
        script = self.scripts[min(self.calls, len(self.scripts) - 1)]
        self.calls += 1
        for item in script:
            if isinstance(item, BaseException):
                raise item
            yield item


def _failing_write(arguments, ctx):
    return ToolResult(
        call_id="", name="", content=ERROR_PAYLOAD, is_error=True
    )


def _registry():
    registry = ToolRegistry()
    registry.register(
        FunctionTool(
            ToolSpec(
                name="bad_write",
                description="always fails",
                parameters={
                    "type": "object",
                    "properties": {"code": {"type": "string"}},
                    "required": ["code"],
                    "additionalProperties": False,
                },
                risk=ToolRisk.WRITE,
            ),
            _failing_write,
        )
    )
    return registry


def _make_loop(provider, tmp_path, max_steps=6):
    registry = _registry()
    sink = EventSink(EventLog())
    events = []
    sink.listener = events.append
    loop = AgentLoop(
        provider=provider,
        registry=registry,
        config=AgentConfig(
            provider=ProviderConfig(base_url="http://fake", model="fake"),
            approval_mode=ApprovalMode.AUTO,
            max_steps=max_steps,
            retry_base_delay=0.0,
            provider_retries=2,
        ),
        sink=sink,
        policy=ApprovalPolicy(ApprovalMode.AUTO),
        execute_tool=lambda call: registry.execute(
            call, ToolContext(None, str(tmp_path))
        ),
        request_approval=lambda run_id, call, spec: True,
        context_provider=lambda: {
            "workspace_root": str(tmp_path),
            "document_id": "",
        },
        cancel=threading.Event(),
    )
    return loop, events


def _calls(count, expected_revision=""):
    return [
        ToolCall(
            id="c{}".format(index),
            name="bad_write",
            arguments={
                "code": "show_object(Box(1,1,1))",
                "expected_revision": expected_revision,
            },
        )
        for index in range(1, count + 1)
    ]