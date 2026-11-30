# -*- coding: utf-8 -*-
"""Shared fakes for the unified tool-contract tests."""
from __future__ import annotations

from cq_editor.agent.contracts import ToolCall, ToolContext, ToolResult


class FakeHost:
    def __init__(self, root):
        self.root = str(root)
        self.runs = []
        self.writes = []

    def get_state(self):
        return {"workspace_root": self.root, "objects": []}

    def get_code(self):
        return {"filename": "m.py", "code": "Box(1,1,1)"}

    def write_code(self, code, summary="", expected_revision=None, meta=None):
        self.writes.append(code)
        return {"ok": True, "revision": "r"}

    def run_code(self, code=None, expected_revision=None, cancel=None, meta=None):
        self.runs.append(code)
        return {"ok": True, "objects": []}

    def inspect_geometry(self, names=None, meta=None):
        return {"ok": True, "objects": names or []}

    def get_runtime_error(self):
        return None

    def get_objects(self):
        return []

    def export_model(self, fmt, path=None, meta=None):
        return {"ok": True, "format": fmt, "path": path or "export." + fmt}

    def workspace_root(self):
        return self.root

    def list_checkpoints(self, meta=None, limit=20):
        return {"ok": True, "checkpoints": []}

    def restore_checkpoint(self, checkpoint_id, meta=None, rerun=False, cancel=None):
        return {"ok": True}


def make_ctx(tmp_path, cancel=None, artifacts=None):
    return ToolContext(
        FakeHost(tmp_path),
        str(tmp_path),
        cancel=cancel,
        artifact_store=artifacts,
    )


def make_call(name, **arguments):
    return ToolCall(id="c1", name=name, arguments=arguments)


def text_result(content):
    return ToolResult(call_id="", name="", content=content)