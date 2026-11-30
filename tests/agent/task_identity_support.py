# -*- coding: utf-8 -*-
"""Shared fakes for the submission-identity tests (item 2)."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from cq_editor.agent.checkpoints import CheckpointStore
from cq_editor.agent.contracts import (
    AgentConfig,
    ApprovalMode,
    ProviderConfig,
    ToolResult,
)
from cq_editor.agent.provider import ProviderDelta, ProviderDone
from cq_editor.widgets.ai_cad_host_checkpoints import CheckpointMixin
from cq_editor.widgets.ai_cad_host_editing import EditingMixin


class Editor:
    def __init__(self, filename, text="show_object(Box(1, 1, 1))"):
        self.filename = filename
        self.text = text

    def toPlainText(self):
        return self.text

    def set_text(self, text):
        self.text = text


class CheckpointHost(CheckpointMixin, EditingMixin):
    def __init__(self, filename, store_dir):
        self._editor_obj = Editor(filename)
        self.last_agent_revision = ""
        self.last_success_revision = ""
        self._checkpoint_store = CheckpointStore(store_dir)
        self.status = []

    @property
    def _editor(self):
        return self._editor_obj

    def _status(self, text):
        self.status.append(text)


class SubmitHost:
    def submission_snapshot(self):
        return {
            "workspace_id": "C:/Work",
            "document_id": "C:/Work/a.py",
            "revision": "rev-1",
        }


class GateProvider:
    """Blocks the first run so a second prompt can be queued behind it."""

    def __init__(self):
        self.calls = 0
        self.started = threading.Event()
        self.release = threading.Event()

    def stream(self, messages, tools, config, cancel):
        self.calls += 1
        if self.calls == 1:
            self.started.set()
            self.release.wait(3)
        yield ProviderDelta("完成")
        yield ProviderDone("stop")


class RecordingProvider:
    def __init__(self):
        self.prompts = []

    def stream(self, messages, tools, config, cancel):
        self.prompts.append(messages[-1].get("content") or "")
        yield ProviderDelta("恢复完成")
        yield ProviderDone("stop")


class ContextDispatcher:
    def __init__(self, root, document):
        self.root = str(root)
        self.document = document
        self.calls = []

    def dispatch(self, call):
        self.calls.append(call.name)
        if call.name == "get_workspace_state":
            payload = {
                "workspace_root": self.root,
                "document_id": str(Path(self.root) / self.document),
            }
        else:
            payload = {"ok": True}
        return ToolResult(
            call_id=call.id,
            name=call.name,
            content=json.dumps(payload),
        )


def config():
    return AgentConfig(
        provider=ProviderConfig(base_url="http://fake", model="m"),
        approval_mode=ApprovalMode.AUTO,
        max_steps=2,
    )


def wait(predicate, timeout=8.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


__all__ = [
    "CheckpointHost",
    "ContextDispatcher",
    "Editor",
    "GateProvider",
    "RecordingProvider",
    "SubmitHost",
    "config",
    "wait",
]