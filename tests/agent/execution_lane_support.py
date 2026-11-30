# -*- coding: utf-8 -*-
"""Shared harness for execution-lane tests (item 6)."""
from __future__ import annotations

import threading
from types import SimpleNamespace

from cq_editor.agent.contracts import (
    ToolCall,
    ToolRisk,
    ToolSpec,
)
from cq_editor.agent.tools.base import FunctionTool, registry_with
from cq_editor.widgets import ai_agent_tool_dispatch as dispatch_module
from cq_editor.widgets.ai_agent_tool_dispatch import ToolDispatchMixin

WORKSPACE = "D:/ws"


class Emitter:
    def __init__(self):
        self.handler = None
        self.box = None

    def emit(self, box):
        self.box = box
        if self.handler is not None:
            self.handler(box)


class Runtime:
    def __init__(self):
        self.cancel_event = threading.Event()


class Host:
    def workspace_root(self):
        return WORKSPACE


class LaneController(ToolDispatchMixin):
    def __init__(self, *tools):
        self._init_tool_dispatch()
        self._registry = registry_with(*tools)
        self._shutting_down = False
        self._runtime = Runtime()
        self._toolRequested = Emitter()
        self._callRequested = Emitter()
        self._callRequested.handler = self._run_ui_call
        self.host = Host()
        self.session = SimpleNamespace(
            session_id="s1",
            workspace=WORKSPACE,
            target_document="",
            last_seen_revision="",
            file_revisions={},
        )

    def thread(self):
        return "ui"

    def cancel(self):
        self._cancel_pending_tools()
        self._runtime.cancel_event.set()


def tool(name, mode, run, risk=ToolRisk.READ):
    spec = ToolSpec(
        name=name,
        description="d",
        parameters={},
        risk=risk,
        execution=mode,
    )
    return FunctionTool(spec, run)


def call(name, **arguments):
    return ToolCall(
        id="c1", name=name, arguments=arguments, workspace_id=WORKSPACE
    )


def worker_thread(monkeypatch):
    monkeypatch.setattr(
        dispatch_module, "QThread", SimpleNamespace(currentThread=lambda: "worker")
    )