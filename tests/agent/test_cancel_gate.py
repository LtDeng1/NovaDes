# -*- coding: utf-8 -*-
"""Cancellation and generation gating at the UI boundary (item 5)."""
from __future__ import annotations

import threading
from types import SimpleNamespace

from cq_editor.agent.contracts import AgentConfig, ToolCall, ToolResult
from cq_editor.agent.runtime import AgentRuntime
from cq_editor.agent.session import AgentSession
from cq_editor.widgets import ai_agent_tool_dispatch as dispatch_module
from cq_editor.widgets.ai_agent_tool_dispatch import ToolDispatchMixin

CALL = ToolCall(id="c1", name="probe", arguments={})


class _Emitter:
    def __init__(self):
        self.handler = None
        self.box = None

    def emit(self, box):
        self.box = box
        if self.handler is not None:
            self.handler(box)


class _Runtime:
    def __init__(self):
        self.cancel_event = threading.Event()


class _Controller(ToolDispatchMixin):
    def __init__(self):
        self._init_tool_dispatch()
        self._shutting_down = False
        self._runtime = _Runtime()
        self._toolRequested = _Emitter()
        self.executed = []

    def thread(self):
        return "ui"

    def cancel(self):
        self._cancel_pending_tools()
        self._runtime.cancel_event.set()

    def _execute(self, call, generation=0):
        if generation != self._tool_generation or self._runtime.cancel_event.is_set():
            return self._cancelled(call)
        self.executed.append(call.id)
        return ToolResult(call_id=call.id, name=call.name, content="ok")


def _worker_thread(monkeypatch):
    monkeypatch.setattr(
        dispatch_module, "QThread", SimpleNamespace(currentThread=lambda: "worker")
    )


def test_queued_tool_that_has_not_started_is_cancelled(monkeypatch):
    _worker_thread(monkeypatch)
    controller = _Controller()
    controller._toolRequested.handler = lambda box: controller.cancel()

    result = controller.dispatch(CALL)

    assert result.cancelled is True
    assert controller.executed == []
    # The queued UI slot still runs later; it must not execute the tool.
    controller._run_tool_on_ui(controller._toolRequested.box)
    assert controller.executed == []
    assert controller._toolRequested.box["result"].cancelled is True


def test_a_tool_that_started_keeps_its_real_result(monkeypatch):
    _worker_thread(monkeypatch)
    controller = _Controller()

    def run_then_cancel(box):
        controller._run_tool_on_ui(box)
        controller.cancel()

    controller._toolRequested.handler = run_then_cancel
    result = controller.dispatch(CALL)

    assert controller.executed == ["c1"]
    assert result.cancelled is False
    assert result.content == "ok"


def test_normal_queued_execution_returns_the_result(monkeypatch):
    _worker_thread(monkeypatch)
    controller = _Controller()
    controller._toolRequested.handler = controller._run_tool_on_ui

    result = controller.dispatch(CALL)

    assert result.content == "ok"
    assert controller.executed == ["c1"]
    assert controller._pending_boxes == []


def test_timeout_marks_the_box_stale_so_a_late_slot_cannot_run(monkeypatch):
    _worker_thread(monkeypatch)
    monkeypatch.setattr(dispatch_module, "_TOOL_TIMEOUT", 0.05)
    controller = _Controller()

    result = controller.dispatch(CALL)

    assert result.is_error is True
    assert "超时" in result.content
    controller._run_tool_on_ui(controller._toolRequested.box)
    assert controller.executed == []


def test_runtime_does_not_dispatch_after_stop():
    class Dispatcher:
        def __init__(self):
            self.calls = []

        def dispatch(self, call):
            self.calls.append(call)
            return ToolResult(call_id=call.id, name=call.name, content="ok")

    dispatcher = Dispatcher()
    runtime = AgentRuntime(
        AgentConfig(), AgentSession(), dispatcher, provider=object()
    )
    runtime.cancel()

    result = runtime._execute_tool(CALL)

    assert result.cancelled is True
    assert dispatcher.calls == []


def test_tool_call_identity_survives_serialisation():
    call = ToolCall(id="c1", name="probe")
    call.run_id = "run_1"
    call.session_id = "sess_1"
    loaded = ToolCall.from_dict(call.to_dict())
    assert loaded.run_id == "run_1"
    assert loaded.session_id == "sess_1"