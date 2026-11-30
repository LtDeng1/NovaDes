# -*- coding: utf-8 -*-
"""Loop-level regression: every provider request is re-projected."""
from __future__ import annotations

import copy
import threading

from cq_editor.agent.context_compact import message_cost
from cq_editor.agent.contracts import (
    AgentConfig,
    ApprovalMode,
    ProviderConfig,
    ToolCall,
    ToolContext,
)
from cq_editor.agent.events import EventLog, EventSink, EventType
from cq_editor.agent.loop import AgentLoop
from cq_editor.agent.policy import ApprovalPolicy
from cq_editor.agent.provider import (
    ProviderDelta,
    ProviderDone,
    ProviderError,
    ProviderToolCalls,
)
from cq_editor.agent.session import AgentSession
from cq_editor.agent.tools.registry import build_default_registry


class _Host:
    def __init__(self, root):
        self.root = str(root)
        self.code = "from build123d import *\nshow_object(Box(1, 1, 1))\n"

    def get_state(self):
        return {
            "filename": "model.py",
            "code": self.code,
            "line_count": len(self.code.splitlines()),
            "workspace_root": self.root,
            "error": None,
            "objects": [],
            "selected": [],
        }

    def get_code(self):
        return {"filename": "model.py", "code": self.code}

    def write_code(self, code, summary="", expected_revision=None, meta=None):
        self.code = code
        return {"ok": True, "changed": True, "filename": "model.py", "revision": "r"}

    def edit_code(
        self,
        old_string,
        new_string,
        replace_all=False,
        expected_revision=None,
        meta=None,
    ):
        self.code = self.code.replace(old_string, new_string, 1)
        return {"ok": True, "revision": "r"}

    def run_code(self, code=None, expected_revision=None, cancel=None, meta=None):
        if code is not None:
            self.code = code
        return {"ok": True, "objects": [], "duration_ms": 1, "revision": "r"}

    def get_runtime_error(self):
        return None

    def get_objects(self):
        return []

    def export_model(self, fmt, path=None):
        return {"ok": True, "path": "export." + fmt}

    def workspace_root(self):
        return self.root

    def focus_line(self, line):
        return None


class _CapturingProvider:
    def __init__(self, scripts):
        self.scripts = scripts
        self.calls = 0
        self.requests = []
        self.max_tokens = []

    def stream(self, messages, tools, config, cancel):
        self.requests.append(copy.deepcopy(messages))
        self.max_tokens.append(config.max_tokens)
        script = self.scripts[min(self.calls, len(self.scripts) - 1)]
        self.calls += 1
        for event in script:
            yield event


def test_loop_reprojects_before_every_request(tmp_path):
    (tmp_path / "big.txt").write_text("y" * 60_000, encoding="utf-8")
    call = ToolCall(
        id="read_1",
        name="read_file",
        arguments={"path": "big.txt", "max_chars": 50_000},
    )
    provider = _CapturingProvider(
        [
            [ProviderToolCalls([call]), ProviderDone("tool_calls")],
            [ProviderDelta("完成"), ProviderDone("stop")],
        ]
    )
    host = _Host(tmp_path)
    registry = build_default_registry()
    session = AgentSession(workspace=str(tmp_path))
    sink = EventSink(EventLog())
    events = []
    sink.listener = events.append
    config = AgentConfig(
        provider=ProviderConfig(
            base_url="http://fake", model="fake-model", max_tokens=4_096
        ),
        approval_mode=ApprovalMode.AUTO,
        max_steps=4,
        # The built-in tool set now includes drawing, document, reference,
        # extended acceptance (per-object size, centre offset and directional
        # clearance), optional FEA and optional SPH tools (run/show plus the
        # async start/status/cancel job family), so the fixed prompt needs
        # more headroom than the original 8,000-character probe.
        max_context_chars=25_000,
    )
    loop = AgentLoop(
        provider=provider,
        registry=registry,
        config=config,
        sink=sink,
        policy=ApprovalPolicy(ApprovalMode.AUTO),
        execute_tool=lambda call: registry.execute(
            call, ToolContext(host, str(tmp_path))
        ),
        request_approval=lambda run_id, call, spec: True,
        context_provider=host.get_state,
        cancel=threading.Event(),
    )

    result = loop.run(session, "读取大文件")
    assert result["status"] == "completed"
    assert len(provider.requests) == 2

    second = provider.requests[1]
    body_sent = sum(message_cost(message) for message in second[1:])
    compacted = [
        event
        for event in events
        if event.type == EventType.CONTEXT_COMPACTED
        and event.data["stats"]["compacted"]
    ]
    assert compacted
    stats = compacted[-1].data["stats"]
    assert stats["trigger"] in ("budget", "tool_results")
    assert stats["message_chars_after"] <= stats["message_budget_chars"]
    assert body_sent <= stats["message_budget_chars"]
    fixed = message_cost(second[0]) + stats["tool_chars"]
    # No floor may silently push the request past the configured window.
    assert fixed + body_sent <= (
        stats["budget_chars"] - stats["output_reserve_chars"]
    )
    assert stats["output_tokens"] > 0
    assert stats["output_reserve_chars"] == stats["output_tokens"] * 4
    # The request carries the cap the budget actually reserved, not the
    # configured 4,096 tokens (the fixed prompt leaves room for only 64).
    assert provider.max_tokens[0] == stats["output_tokens"]
    assert provider.max_tokens[0] < 4_096
    # The raw session still holds the full tool result for the UI/history.
    assert any(len(message.content) > 40_000 for message in session.messages)


class _OverflowProvider:
    """Fails ``failures`` requests with an explicit context-overflow error."""

    def __init__(self, failures):
        self.failures = failures
        self.calls = 0
        self.requests = []
        self.max_tokens = []

    def stream(self, messages, tools, config, cancel):
        self.requests.append(copy.deepcopy(messages))
        self.max_tokens.append(config.max_tokens)
        self.calls += 1
        if self.calls <= self.failures:
            raise ProviderError(
                "maximum context length exceeded: 300000 tokens",
                status_code=400,
            )
        yield ProviderDelta("已恢复")
        yield ProviderDone("stop")


def _overflow_setup(tmp_path, provider, retries=2):
    host = _Host(tmp_path)
    registry = build_default_registry()
    session = AgentSession(workspace=str(tmp_path))
    session.append_user("旧任务：" + "尺寸说明。" * 5_000)
    session.append_assistant("旧回复：" + "x" * 30_000)
    events = []
    sink = EventSink(EventLog())
    sink.listener = events.append
    config = AgentConfig(
        provider=ProviderConfig(
            base_url="http://fake", model="fake-model", max_tokens=8_192
        ),
        approval_mode=ApprovalMode.AUTO,
        max_steps=4,
        max_context_chars=120_000,
        context_overflow_retries=retries,
    )
    loop = AgentLoop(
        provider=provider,
        registry=registry,
        config=config,
        sink=sink,
        policy=ApprovalPolicy(ApprovalMode.AUTO),
        execute_tool=lambda call: registry.execute(
            call, ToolContext(host, str(tmp_path))
        ),
        request_approval=lambda run_id, call, spec: True,
        context_provider=host.get_state,
        cancel=threading.Event(),
    )
    return loop, session, events


def test_context_overflow_compacts_and_retries_with_a_smaller_request(tmp_path):
    provider = _OverflowProvider(failures=1)
    loop, session, events = _overflow_setup(tmp_path, provider)

    result = loop.run(session, "继续")

    assert result["status"] == "completed"
    assert provider.calls == 2
    first_cost = sum(message_cost(message) for message in provider.requests[0])
    second_cost = sum(message_cost(message) for message in provider.requests[1])
    assert second_cost < first_cost
    assert provider.max_tokens[1] < provider.max_tokens[0]
    overflow_stats = [
        event.data["stats"]
        for event in events
        if event.type == EventType.CONTEXT_COMPACTED
        and event.data["stats"]["force_compact_level"]
    ]
    assert overflow_stats
    assert overflow_stats[-1]["trigger"] == "overflow"


def test_context_overflow_retries_are_bounded(tmp_path):
    provider = _OverflowProvider(failures=99)
    loop, session, _events = _overflow_setup(tmp_path, provider, retries=2)

    result = loop.run(session, "继续")

    assert result["status"] == "failed"
    assert provider.calls == 3
    assert "已自动压缩并重试 2 次仍失败" in result["error"]