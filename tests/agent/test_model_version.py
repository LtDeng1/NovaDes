# -*- coding: utf-8 -*-
"""Model-version binding for inspection, acceptance and export (item 8)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from build123d import Box

from cq_editor.agent.model_version import (
    export_version_error,
    version_info,
    version_note,
)
from cq_editor.agent.revisions import code_revision
from cq_editor.widgets import ai_cad_host as host_module
from cq_editor.widgets.ai_agent_execution import CadToolService


class _Signal:
    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def emit(self, *objects):
        for slot in self.slots:
            slot(*objects)


class _Debugger:
    def __init__(self):
        self.sigRendered = _Signal()


class _Editor:
    def __init__(self, code="", filename="model.py"):
        self.code = code
        self.filename = filename

    def toPlainText(self):
        return self.code


class _Node:
    def __init__(self, name, shape=None, children=()):
        self._name = name
        self.shape = shape
        self.properties = {"Name": name}
        self._children = list(children)

    def childCount(self):
        return len(self._children)

    def child(self, index):
        return self._children[index]

    def text(self, _column):
        return self._name

    def parent(self):
        return None


def _host(code="from build123d import *\nbox = Box(10, 20, 30)\n"):
    editor = _Editor(code)
    debugger = _Debugger()
    tree = SimpleNamespace(
        CQ=_Node("root", children=[_Node("box", Box(10, 20, 30))])
    )
    window = SimpleNamespace(
        components={
            "editor": editor,
            "object_tree": tree,
            "debugger": debugger,
        }
    )
    return host_module.NovadesCadHost(window), editor, debugger


# ----------------------------------------------------------------------
# Pure version comparison
# ----------------------------------------------------------------------
def test_version_info_distinguishes_unknown_and_stale_models():
    unknown = version_info("r1", "")
    assert unknown["version_verified"] is False
    assert unknown["model_current"] is False

    current = version_info("r1", "r1", successful_runs=2, successful_at=12.5)
    assert current["version_verified"] is True
    assert current["model_current"] is True
    assert current["successful_runs"] == 2
    assert current["successful_at"] == 12.5

    stale = version_info("r2", "r1")
    assert stale["version_verified"] is True
    assert stale["model_current"] is False

    imported = version_info("", "r1")
    assert imported["model_current"] is True


def test_export_error_only_blocks_a_known_mismatch():
    assert export_version_error(version_info("r2", "r1"))["error"] == "model_stale"
    assert export_version_error(version_info("r1", "r1")) is None
    # No render recorded: staleness cannot be proven, export is allowed.
    assert export_version_error(version_info("r1", "")) is None
    assert export_version_error(version_info("", "r1")) is None


def test_version_note_explains_the_three_states():
    assert "无法绑定" in version_note(version_info("r1", ""))
    assert "旧模型" in version_note(version_info("r2", "r1"))
    assert "最近一次成功运行" in version_note(version_info("r1", "r1"))


# ----------------------------------------------------------------------
# Host tracking
# ----------------------------------------------------------------------
def test_successful_render_records_the_script_revision():
    host, editor, debugger = _host()
    assert host.model_version()["version_verified"] is False

    debugger.sigRendered.emit([])
    revision = code_revision(editor.code)
    version = host.model_version()
    assert version["model_revision"] == revision
    assert version["model_current"] is True
    assert host.successful_runs == 1
    assert host.last_success_at > 0

    editor.code = editor.code + "# 修改\n"
    stale = host.model_version()
    assert stale["script_revision"] == code_revision(editor.code)
    assert stale["model_current"] is False
    assert host.export_version_error()["error"] == "model_stale"
    state = host.get_state()
    assert state["last_success_revision"] == revision
    assert state["differs_from_last_success"] is True


def test_render_without_an_editor_does_not_count():
    debugger = _Debugger()
    window = SimpleNamespace(
        components={
            "editor": None,
            "object_tree": SimpleNamespace(CQ=None),
            "debugger": debugger,
        }
    )
    host = host_module.NovadesCadHost(window)
    debugger.sigRendered.emit([])
    assert host.successful_runs == 0
    assert host.model_version()["model_revision"] == ""


def test_export_blocks_after_the_script_changed(tmp_path, monkeypatch):
    written = []

    def fake_export(shapes, fmt, path, precision=0.1):
        written.append((fmt, path))
        Path(path).write_text("solid", encoding="utf-8")

    monkeypatch.setattr(host_module, "export", fake_export)
    host, editor, debugger = _host()
    meta = {"workspace_id": str(tmp_path)}

    # No successful render yet: version unknown, export still works and says so.
    prepared = host.export_input("stl", "unknown.stl", meta)
    assert prepared["ok"] is True
    assert prepared["model_version"]["version_verified"] is False
    done = host.finish_export(prepared)
    assert done["ok"] is True
    assert done["model_version"]["version_verified"] is False

    debugger.sigRendered.emit([])
    prepared = host.export_input("stl", "current.stl", meta)
    assert prepared["ok"] is True
    assert prepared["model_version"]["model_current"] is True
    done = host.finish_export(prepared)
    assert done["model_version"]["model_revision"] == code_revision(editor.code)

    editor.code += "# 用户手动修改\n"
    blocked = host.export_input("stl", "blocked.stl", meta)
    assert blocked["ok"] is False
    assert blocked["error"] == "model_stale"
    assert blocked["hint"] == "run_current_script"
    assert blocked["script_revision"] == code_revision(editor.code)
    assert not (tmp_path / "blocked.stl").exists()
    assert [entry[1].rsplit("\\", 1)[-1] for entry in written] == [
        "unknown.stl",
        "current.stl",
    ]

    debugger.sigRendered.emit([])
    assert host.export_input("stl", "rerun.stl", meta)["ok"] is True


def test_service_inspection_carries_the_bound_version(tmp_path):
    host, editor, debugger = _host()
    debugger.sigRendered.emit([])
    service = CadToolService(lambda fn: fn())

    report = service.inspect_geometry(host, None, {}, None)

    assert report["ok"] is True
    assert report["model_version"]["model_revision"] == code_revision(editor.code)
    assert report["model_version"]["model_current"] is True

def test_face_annotations_can_require_the_referenced_model_revision():
    from cq_editor.agent.model_version import reference_version_error

    version = version_info("new", "new")
    assert reference_version_error(version, "new") is None
    assert reference_version_error(version, "old")["error"] == "reference_model_changed"
    assert reference_version_error(version_info("new", "old"), "old")["error"] == "model_stale"
