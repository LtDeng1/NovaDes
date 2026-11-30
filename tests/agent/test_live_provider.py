# -*- coding: utf-8 -*-
"""Opt-in smoke tests against a real OpenAI-compatible endpoint.

Skipped unless ``NOVADES_LIVE_TEST=1`` and a model is configured through
``AgentConfigStore`` or the ``NOVADES_AGENT_*`` environment variables.  These
tests send real prompts and consume tokens; CI must never enable them.
"""
from __future__ import annotations

import os
import threading
from dataclasses import replace

import pytest

from cq_editor.agent.config import AgentConfigStore
from cq_editor.agent.contracts import (
    AgentConfig,
    ApprovalMode,
    ToolResult,
    ToolSpec,
)
from cq_editor.agent.events import EventLog, EventSink
from cq_editor.agent.loop import AgentLoop
from cq_editor.agent.policy import ApprovalPolicy
from cq_editor.agent.provider_turn import read_turn
from cq_editor.agent.providers.openai_compat import OpenAICompatibleProvider
from cq_editor.agent.run_budget import usage_tokens
from cq_editor.agent.session import AgentSession

pytestmark = pytest.mark.live

ECHO = ToolSpec(
    name="live_echo",
    description="Echo the given text back as the tool result.",
    parameters={
        "type": "object",
        "properties": {"text": {"type": "string"}},
        "required": ["text"],
    },
)


def _config_or_skip():
    if os.environ.get("NOVADES_LIVE_TEST") != "1":
        pytest.skip("set NOVADES_LIVE_TEST=1 to call a real model service")
    config = AgentConfigStore().load()
    if not config.provider.is_configured:
        pytest.skip("configure a real model endpoint or set NOVADES_AGENT_*")
    return config


def _turn(config, stream, tools=(), prompt="Reply with exactly: pong"):
    provider = OpenAICompatibleProvider()
    provider_config = replace(
        config.provider, stream=stream, max_tokens=64, temperature=0.0
    )
    messages = [
        {"role": "system", "content": "You are a terse connectivity probe."},
        {"role": "user", "content": prompt},
    ]
    return read_turn(
        provider,
        messages,
        list(tools),
        provider_config,
        threading.Event(),
        max_retries=0,
    )


def _assert_usage(turn):
    if turn.usage:
        assert usage_tokens(turn.usage) > 0


def test_live_non_stream_completion():
    turn = _turn(_config_or_skip(), stream=False)
    assert turn.status == "ok", turn.error
    assert turn.text.strip()
    _assert_usage(turn)


def test_live_stream_completion():
    turn = _turn(_config_or_skip(), stream=True)
    assert turn.status == "ok", turn.error
    assert turn.text.strip()
    assert turn.finish_reason is not None
    _assert_usage(turn)


def test_live_tool_call():
    turn = _turn(
        _config_or_skip(),
        stream=True,
        tools=[ECHO],
        prompt="Call live_echo exactly once with text='ping'. Do not answer in text.",
    )
    assert turn.status == "ok", turn.error
    assert [call.name for call in turn.calls] == ["live_echo"]
    assert turn.calls[0].arguments.get("text") == "ping"


class _EchoTool:
    spec = ECHO


class _EchoRegistry:
    def __init__(self):
        self.tool = _EchoTool()

    def specs(self):
        return [self.tool.spec]

    def get(self, name):
        return self.tool if name == self.tool.spec.name else None


def test_live_agent_loop_calls_one_tool(tmp_path):
    base = _config_or_skip()
    config = AgentConfig(
        provider=replace(
            base.provider, stream=True, max_tokens=512, temperature=0.0
        ),
        approval_mode=ApprovalMode.AUTO,
        max_steps=4,
        max_context_chars=60_000,
        max_run_tokens=300_000,
        max_run_seconds=120.0,
    )
    registry = _EchoRegistry()
    executed = []
    events = []
    sink = EventSink(EventLog())
    sink.listener = events.append
    loop = AgentLoop(
        provider=OpenAICompatibleProvider(),
        registry=registry,
        config=config,
        sink=sink,
        policy=ApprovalPolicy(ApprovalMode.AUTO),
        execute_tool=lambda call: (
            executed.append(call.name)
            or ToolResult(call.id, call.name, '{"ok": true, "echo": "ping"}')
        ),
        request_approval=lambda run_id, call, spec: True,
        context_provider=lambda: {},
        cancel=threading.Event(),
    )

    result = loop.run(
        AgentSession(workspace=str(tmp_path)),
        "Call live_echo once with text='ping', then reply with exactly DONE.",
    )

    assert result["status"] == "completed", result
    assert executed == ["live_echo"]