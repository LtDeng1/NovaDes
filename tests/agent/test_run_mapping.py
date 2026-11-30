# -*- coding: utf-8 -*-
"""Host-side mapping of child-process outcomes (item 5)."""
from __future__ import annotations

from types import SimpleNamespace

from build123d import Box, export_brep

from cq_editor.agent.revisions import code_revision
from cq_editor.widgets.ai_cad_host import NovadesCadHost
from cq_editor.widgets.ai_cad_host_checkpoints import CheckpointMixin
from cq_editor.widgets.ai_cad_host_editing import EditingMixin
from cq_editor.widgets.ai_cad_host_run import RunMixin

CODE = "from build123d import *\nshow_object(Box(1, 1, 1))\n"


class _Editor:
    filename = "model.py"

    def __init__(self, text=CODE):
        self.text = text

    def toPlainText(self):
        return self.text

    def set_text(self, text):
        self.text = text


class _Host(CheckpointMixin, RunMixin, EditingMixin):
    def __init__(self, tmp_path):
        self._editor_obj = _Editor()
        self._root = str(tmp_path)
        self.last_agent_revision = ""
        self.last_success_revision = ""
        self._checkpoint_store = None
        self.window = SimpleNamespace()

    @property
    def _editor(self):
        return self._editor_obj

    def _component(self, name):
        return object() if name == "debugger" else None

    def workspace_root(self):
        return self._root

    def get_runtime_error(self):
        return None

    def get_objects(self):
        return []

    def _selected_names(self):
        return []

    def _status(self, text):
        pass


def test_cancelled_child_maps_to_a_cancelled_tool_payload(tmp_path):
    host = _Host(tmp_path)
    host._run_script_process = lambda *args, **kwargs: {
        "ok": False,
        "cancelled": True,
        "duration_ms": 12,
        "error": {"type": "Cancelled", "message": "stopped", "line": 0},
    }

    result = host.run_code(None, cancel=None, meta={})

    assert result["ok"] is False
    assert result["cancelled"] is True
    assert result["revision"] == code_revision(CODE)
    assert result["duration_ms"] == 12


def test_child_error_maps_to_the_existing_error_shape(tmp_path):
    host = _Host(tmp_path)
    host._run_script_process = lambda *args, **kwargs: {
        "ok": False,
        "duration_ms": 7,
        "error": {
            "type": "ValueError",
            "message": "bad geometry",
            "line": 2,
            "text": "raise ValueError('bad geometry')",
            "traceback": "Traceback ...\nValueError: bad geometry",
        },
    }

    result = host.run_code(None, cancel=None, meta={})

    assert result["ok"] is False
    assert result["summary"] == "ValueError: bad geometry"
    assert result["line"] == 2
    assert result["detail"].startswith("第 2 行")
    assert "bad geometry" in result["traceback"]
    assert result["revision"] == code_revision(CODE)
    assert host.last_success_revision == ""


class _Signal:
    def __init__(self):
        self.payload = None

    def emit(self, *args):
        self.payload = args


class _Debugger:
    def __init__(self):
        self.sigRendered = _Signal()
        self.sigTraceback = _Signal()
        self.sigLocals = _Signal()
        self.script = None

    def set_script(self, script, path=None):
        self.script = (script, path)


class _Window:
    def __init__(self, editor, debugger):
        self.components = {"editor": editor, "debugger": debugger}

    def update_statusbar(self, text):
        pass


def test_real_host_imports_brep_and_publishes_the_render(tmp_path):
    editor = _Editor()
    debugger = _Debugger()
    host = NovadesCadHost(_Window(editor, debugger))
    brep = tmp_path / "box.brep"
    export_brep(Box(2, 2, 2), str(brep))
    host._run_script_process = lambda *args, **kwargs: {
        "ok": True,
        "duration_ms": 4,
        "objects": [
            {"name": "box", "brep": str(brep), "options": {"color": "red"}}
        ],
        "locals": {"part": "Box(2, 2, 2)"},
    }

    result = host.run_code(None, meta={"session_id": "s1"})

    assert result["ok"] is True
    assert result["objects"] == ["box"]
    rendered = debugger.sigRendered.payload[0]
    assert abs(rendered["box"].shape.volume - 8.0) < 1e-6
    assert rendered["box"].options == {"color": "red"}
    assert debugger.sigLocals.payload == ({"part": "Box(2, 2, 2)"},)
    assert debugger.script[0] == CODE
    assert host.last_success_revision == code_revision(CODE)


def test_real_host_publishes_a_synthetic_traceback(tmp_path):
    editor = _Editor()
    debugger = _Debugger()
    host = NovadesCadHost(_Window(editor, debugger))
    host._run_script_process = lambda *args, **kwargs: {
        "ok": False,
        "duration_ms": 3,
        "error": {
            "type": "ValueError",
            "message": "bad geometry",
            "line": 2,
            "text": "show_object(Box(1, 1, 1))",
            "traceback": "ValueError: bad geometry",
        },
    }

    result = host.run_code(None, meta={"session_id": "s1"})

    assert result["ok"] is False
    exc_info, script = debugger.sigTraceback.payload
    assert exc_info[0].__name__ == "ValueError"
    assert str(exc_info[1]) == "bad geometry"
    assert exc_info[1].lineno == 2
    assert script == CODE