# -*- coding: utf-8 -*-
"""Shared scripted-provider harness for AgentLoop tests."""
from __future__ import annotations

import threading

from cq_editor.agent.contracts import (
    AgentConfig,
    ApprovalMode,
    ProviderConfig,
    ToolContext,
)
from cq_editor.agent.events import EventLog, EventSink
from cq_editor.agent.loop import AgentLoop
from cq_editor.agent.policy import ApprovalPolicy
from cq_editor.agent.revisions import code_revision
from cq_editor.agent.session import AgentSession
from cq_editor.agent.tools.registry import build_default_registry

CODE = """from build123d import *

with BuildPart() as part:
    Box(10, 20, 30)

show_object(part)
"""


class FakeCadHost:
    def __init__(self, workspace):
        self.workspace = str(workspace)
        self.code = "from build123d import *\nshow_object(Box(1, 1, 1))\n"
        self.filename = "model.py"
        self.error = None
        self.objects = [{"name": "part", "type": "Part", "depth": 0}]
        self.runs = 0
        self.writes = []
        self.last_success_revision = ""

    def get_state(self):
        return {
            "filename": self.filename,
            "code": self.code,
            "line_count": len(self.code.splitlines()),
            "workspace_root": self.workspace,
            "error": self.error,
            "objects": self.objects,
            "selected": [],
            "revision": code_revision(self.code),
            "last_success_revision": self.last_success_revision or None,
        }

    def get_code(self):
        return {"filename": self.filename, "code": self.code}

    def write_code(self, code, summary="", expected_revision=None, meta=None):
        self.writes.append((code, summary))
        old = self.code
        self.code = code
        return {
            "ok": True,
            "changed": old != code,
            "filename": self.filename,
            "revision": code_revision(code),
        }

    def edit_code(
        self,
        old_string,
        new_string,
        replace_all=False,
        expected_revision=None,
        meta=None,
    ):
        old = self.code
        self.code = self.code.replace(old_string, new_string, -1 if replace_all else 1)
        return {"ok": True, "revision": code_revision(self.code), "previous": old}

    def run_code(self, code=None, expected_revision=None, cancel=None, meta=None):
        self.runs += 1
        if code is not None:
            self.write_code(code, "agent")
        self.error = None
        if "BAD" in self.code:
            self.error = {
                "summary": "ValueError: bad geometry",
                "detail": "第 2 行",
                "line": 2,
                "traceback": "Traceback ...\nValueError: bad geometry",
            }
            return {
                "ok": False,
                **self.error,
                "objects": [],
                "revision": code_revision(self.code),
            }
        self.objects = [{"name": "part", "type": "Part", "depth": 0}]
        self.last_success_revision = code_revision(self.code)
        return {
            "ok": True,
            "objects": self.objects,
            "duration_ms": 3,
            "revision": code_revision(self.code),
        }

    def get_runtime_error(self):
        return self.error

    def get_objects(self):
        return self.objects

    def export_model(self, fmt, path=None):
        return {"ok": True, "path": path or "export." + fmt, "format": fmt}

    def workspace_root(self):
        return self.workspace

    def focus_line(self, line):
        return None


class ScriptedProvider:
    def __init__(self, scripts):
        self.scripts = scripts
        self.calls = 0
        self.seen_tools = []
        self.requests = []

    def stream(self, messages, tools, config, cancel):
        self.seen_tools = [tool.name for tool in tools]
        self.requests.append(messages)
        index = min(self.calls, len(self.scripts) - 1)
        self.calls += 1
        script = self.scripts[index]
        if isinstance(script, Exception):
            raise script
        for event in script:
            yield event


def make_loop(
    tmp_path,
    scripts,
    mode=ApprovalMode.AUTO,
    approve=True,
    max_steps=8,
    registry=None,
    context_provider=None,
):
    host = FakeCadHost(tmp_path)
    session = AgentSession(workspace=str(tmp_path))
    sink = EventSink(EventLog())
    events = []
    sink.listener = events.append
    registry = registry or build_default_registry()
    config = AgentConfig(
        provider=ProviderConfig(base_url="http://fake", model="fake-model"),
        approval_mode=mode,
        max_steps=max_steps,
    )
    provider = ScriptedProvider(scripts)
    loop = AgentLoop(
        provider=provider,
        registry=registry,
        config=config,
        sink=sink,
        policy=ApprovalPolicy(mode),
        execute_tool=lambda call: registry.execute(
            call, ToolContext(host, str(tmp_path))
        ),
        request_approval=lambda run_id, call, spec: approve,
        context_provider=context_provider or host.get_state,
        cancel=threading.Event(),
    )
    return loop, host, session, events, provider


__all__ = ["CODE", "FakeCadHost", "ScriptedProvider", "make_loop"]