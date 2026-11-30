# -*- coding: utf-8 -*-
"""Tests for the model-declared plan and the prompt queue."""
from __future__ import annotations

import threading
import time

import pytest

from cq_editor.agent.contracts import (
    AgentConfig,
    ApprovalMode,
    ProviderConfig,
    ToolCall,
    ToolResult,
)
from cq_editor.agent.events import EventType
from cq_editor.agent.plan import (
    PLAN_TOOL_NAME,
    format_plan_text,
    parse_plan_steps,
)
from cq_editor.agent.prompt_queue import PromptQueue
from cq_editor.agent.provider import ProviderDelta, ProviderDone, ProviderToolCalls
from cq_editor.agent.runtime import AgentRuntime
from cq_editor.agent.session import AgentSession
from cq_editor.agent.storage import SessionStore

TERMINAL = (EventType.RUN_COMPLETED, EventType.RUN_FAILED, EventType.RUN_CANCELLED)


# ----------------------------------------------------------------------
# Parser
# ----------------------------------------------------------------------
def test_parse_plan_accepts_object_steps():
    steps = parse_plan_steps(
        [
            {"title": "读取脚本", "status": "completed"},
            {"content": "生成法兰", "status": "in-progress"},
            {"step": "导出 STEP", "status": "pending"},
        ]
    )
    assert [step.status for step in steps] == ["completed", "in_progress", "pending"]
    assert steps[1].title == "生成法兰"


def test_parse_plan_accepts_string_shorthand():
    steps = parse_plan_steps(["先读脚本", "再改几何"])
    assert [step.status for step in steps] == ["in_progress", "pending"]
    assert steps[0].title == "先读脚本"


def test_parse_plan_accepts_json_string_and_keys():
    steps = parse_plan_steps('{"todos": [{"title": "A", "status": "pending"}]}')
    assert len(steps) == 1
    assert steps[0].title == "A"


def test_parse_plan_rejects_malformed_payload():
    assert parse_plan_steps("not json") is None
    assert parse_plan_steps([{"title": "A", "status": "unknown"}]) is None
    assert parse_plan_steps(42) is None


def test_format_plan_text_marks_states():
    steps = parse_plan_steps(
        [
            {"title": "读取", "status": "completed"},
            {"title": "建模", "status": "in_progress"},
            {"title": "导出", "status": "pending"},
        ]
    )
    assert format_plan_text(steps) == "✓ 读取\n▸ 建模\n○ 导出"


# ----------------------------------------------------------------------
# Queue
# ----------------------------------------------------------------------
def test_queue_orders_and_moves():
    queue = PromptQueue()
    first = queue.add("一")
    second = queue.add("二")
    third = queue.add("三")
    assert [item.text for item in queue.snapshot()] == ["一", "二", "三"]

    assert queue.move(third.id, first.id) is True
    assert [item.text for item in queue.snapshot()] == ["三", "一", "二"]

    assert queue.remove(second.id) is True
    assert [item.text for item in queue.snapshot()] == ["三", "一"]


def test_queue_pause_blocks_take_until_resumed():
    queue = PromptQueue()
    queue.add("等待中")
    queue.pause("stopped")
    assert queue.take(0.05) is None
    assert queue.auto_drain is False

    queue.resume()
    item = queue.take(0.5)
    assert item is not None and item.text == "等待中"
    assert item.status == "running"


def test_queue_promote_runs_next():
    queue = PromptQueue()
    queue.add("一")
    second = queue.add("二")
    assert queue.promote(second.id) is True
    assert [item.text for item in queue.snapshot()] == ["二", "一"]


# ----------------------------------------------------------------------
# Runtime integration
# ----------------------------------------------------------------------
class _PlanProvider:
    """Calls update_plan once, then answers."""

    def __init__(self):
        self.calls = 0

    def stream(self, messages, tools, config, cancel):
        self.calls += 1
        if self.calls == 1:
            call = ToolCall(
                id="p1",
                name=PLAN_TOOL_NAME,
                arguments={
                    "todos": [
                        {"title": "读取脚本", "status": "completed"},
                        {"title": "生成法兰", "status": "in_progress"},
                    ]
                },
            )
            yield ProviderToolCalls([call])
            yield ProviderDone("tool_calls")
            return
        yield ProviderDelta("完成")
        yield ProviderDone("stop")


class _Dispatcher:
    def dispatch(self, call):
        if call.name == PLAN_TOOL_NAME:
            return ToolResult(call_id=call.id, name=call.name, content='{"ok": true}')
        return ToolResult(call_id=call.id, name=call.name, content="{}")


class _BlockingProvider:
    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()

    def stream(self, messages, tools, config, cancel):
        self.started.set()
        self.release.wait(3)
        yield ProviderDelta("done")
        yield ProviderDone("stop")


def _runtime(tmp_path, provider, events):
    runtime = AgentRuntime(
        config=AgentConfig(
            provider=ProviderConfig(base_url="http://fake", model="m"),
            approval_mode=ApprovalMode.AUTO,
            max_steps=3,
        ),
        session=AgentSession(workspace=str(tmp_path)),
        dispatcher=_Dispatcher(),
        provider=provider,
        store=SessionStore(tmp_path / "store"),
        on_event=events.append,
    )
    runtime.start()
    return runtime


def _wait(predicate, timeout=8.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def test_runtime_applies_plan_and_persists_it(tmp_path):
    events = []
    runtime = _runtime(tmp_path, _PlanProvider(), events)
    try:
        runtime.submit_prompt("做一个法兰")
        assert _wait(lambda: any(e.type in TERMINAL for e in events))
        session = runtime.session
        assert [step.title for step in session.plan] == ["读取脚本", "生成法兰"]
        assert session.plan[1].status == "in_progress"

        updates = [e for e in events if e.type == EventType.PLAN_UPDATED]
        assert updates and updates[0].data["plan"][0]["status"] == "completed"

        loaded = SessionStore(tmp_path / "store").load(session.session_id)
        assert loaded is not None
        assert [step.title for step in loaded.plan] == ["读取脚本", "生成法兰"]
    finally:
        runtime.shutdown()


def test_stop_pauses_queue_instead_of_dropping(tmp_path):
    provider = _BlockingProvider()
    events = []
    runtime = _runtime(tmp_path, provider, events)
    try:
        assert runtime.submit_prompt("first") == "started"
        assert provider.started.wait(3)
        assert runtime.submit_prompt("second") == "queued"
        assert [item["text"] for item in runtime.queue_items()] == ["second"]

        runtime.cancel()
        provider.release.set()
        assert _wait(lambda: any(e.type in TERMINAL for e in events))
        assert _wait(lambda: not runtime.busy)

        # ZCode keeps the waiting item and offers 「继续」.
        assert runtime.queue_paused is True
        assert [item["text"] for item in runtime.queue_items()] == ["second"]
        assert runtime.resume_queue() is True
        assert runtime.queue_paused is False
        assert _wait(lambda: len(runtime.queue_items()) == 0)
    finally:
        provider.release.set()
        runtime.shutdown()


def test_queue_commands_are_noops_for_unknown_ids(tmp_path):
    events = []
    runtime = _runtime(tmp_path, _PlanProvider(), events)
    try:
        assert runtime.remove_queued("missing") is False
        assert runtime.move_queued("missing", None) is False
        assert runtime.send_queued_now("missing") is False
    finally:
        runtime.shutdown()
