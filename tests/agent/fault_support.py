# -*- coding: utf-8 -*-
"""Shared fixtures for cross-module fault-injection tests.

These helpers keep the composed scenarios (retry -> settlement -> recovery,
manual edit -> stale write -> re-read, checkpoint -> rerun -> export) on the
real loop, registry and host paths instead of mocking each module separately.
"""
from __future__ import annotations

import copy
from pathlib import Path

from cq_editor.agent.checkpoints import CheckpointStore
from cq_editor.agent.contracts import ToolCall, ToolContext
from cq_editor.agent.provider import (
    ProviderDelta,
    ProviderDone,
    ProviderToolCalls,
)
from cq_editor.widgets.ai_cad_host_checkpoints import CheckpointMixin
from cq_editor.widgets.ai_cad_host_editing import EditingMixin
from evals.agent_host import EvalCadHost


class ScriptedProvider:
    """Yields one canned stream per request and records what was sent."""

    def __init__(self, scripts, before=None):
        self.scripts = list(scripts)
        self.before = before
        self.calls = 0
        self.requests = []

    def stream(self, messages, tools, config, cancel):
        index = min(self.calls, len(self.scripts) - 1)
        self.requests.append(copy.deepcopy(messages))
        self.calls += 1
        if self.before is not None:
            self.before(index)
        yield from self.scripts[index]


def calls(*items):
    return [ProviderToolCalls(list(items)), ProviderDone("tool_calls")]


def done(text="完成"):
    return [ProviderDelta(text), ProviderDone("stop")]


def call(call_id, name, **arguments):
    return ToolCall(id=call_id, name=name, arguments=arguments)


class _EditorView:
    """Exposes ``EvalCadHost.code`` through the editor methods mixins use."""

    def __init__(self, host):
        self.host = host

    @property
    def filename(self):
        return str(self.host.path)

    def toPlainText(self):
        return self.host.code

    def set_text(self, text):
        self.host.code = str(text)
        self.host._persist()


class CheckpointEvalHost(CheckpointMixin, EditingMixin, EvalCadHost):
    """Eval host with real editor writes, checkpoints and subprocess runs."""

    def __init__(self, workspace, code="", filename="model.py", timeout=300.0):
        super().__init__(workspace, code=code, filename=filename, timeout=timeout)
        self._checkpoint_store = CheckpointStore(Path(workspace) / ".checkpoints")
        self.last_agent_revision = ""
        self.status = []
        self._editor_obj = _EditorView(self)

    @property
    def _editor(self):
        return self._editor_obj

    def _selected_names(self):
        return []

    def _status(self, text):
        self.status.append(str(text))


class HostDispatcher:
    """Builds per-call tool contexts from the session's last read revision."""

    def __init__(self, host, registry, session, meta=None):
        self.host = host
        self.registry = registry
        self.session = session
        self.meta = dict(meta or {})

    def dispatch(self, call):
        context = ToolContext(
            self.host,
            self.host.workspace_root(),
            read_revision=self.session.last_seen_revision,
            meta=dict(self.meta),
        )
        return self.registry.execute(call, context)


__all__ = [
    "CheckpointEvalHost",
    "HostDispatcher",
    "ScriptedProvider",
    "call",
    "calls",
    "done",
]