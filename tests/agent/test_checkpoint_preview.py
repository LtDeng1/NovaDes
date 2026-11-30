# -*- coding: utf-8 -*-
"""Checkpoint restore keeps the editor, object tree, canvas and version in sync.

A restore used to rewrite only the editor (and files), leaving the viewport and
``last_success_revision`` on the previous model.  These tests assert on the
whole host state, not just the restored text.
"""
from __future__ import annotations

import threading

from cq_editor.agent.checkpoints import CheckpointStore
from cq_editor.agent.revisions import code_revision
from cq_editor.widgets.ai_cad_host_checkpoints import CheckpointMixin
from cq_editor.widgets.ai_cad_host_editing import EditingMixin
from cq_editor.widgets.ai_cad_host_run import RunMixin
from cq_editor.widgets.ai_cad_host_versions import ModelVersionMixin

MAIN = "from build123d import *\nshow_object(Box(1, 1, 1))\n"
MAIN_NEW = "from build123d import *\nshow_object(Box(2, 2, 2))\n"


class _Editor:
    def __init__(self, text):
        self.text = text
        self.filename = "main.py"

    def toPlainText(self):
        return self.text

    def set_text(self, text):
        self.text = text


class _Signal:
    def __init__(self):
        self._slots = []

    def connect(self, slot):
        self._slots.append(slot)

    def emit(self, *args):
        for slot in tuple(self._slots):
            slot(*args)


class _Debugger:
    def __init__(self):
        self.sigRendered = _Signal()
        self.sigTraceback = _Signal()
        self.sigLocals = _Signal()
        self.scripts = []

    def set_script(self, script, filename=None):
        self.scripts.append(script)


class _Viewport:
    def __init__(self):
        self.objects = None

    def show(self, objects):
        self.objects = dict(objects)


class _Host(CheckpointMixin, ModelVersionMixin, RunMixin, EditingMixin):
    """Fake CAD host: real mixins, fake process/import/display seams."""

    def __init__(self, root, text=MAIN):
        self.root = str(root)
        self._editor_obj = _Editor(text)
        self.last_agent_revision = ""
        self.status = []
        self.file_revisions = {}
        self.rendered_script = ""
        self.fail_run = False
        self.debugger = _Debugger()
        self.viewport = _Viewport()
        self.debugger.sigRendered.connect(self.viewport.show)
        self._checkpoint_store = CheckpointStore(self.root + "/checkpoints")
        self._init_model_version()

    @property
    def _editor(self):
        return self._editor_obj

    def _component(self, name):
        return self.debugger if name == "debugger" else None

    def workspace_root(self):
        return self.root

    def _status(self, text):
        self.status.append(text)

    def _run_script_process(self, script, filename, workspace, cancel, timeout):
        self.rendered_script = script
        if self.fail_run:
            return {
                "ok": False,
                "error": {
                    "type": "RuntimeError",
                    "message": "boom",
                    "line": 1,
                    "text": "",
                    "traceback": "",
                },
            }
        return {"ok": True, "objects": [{"name": "Box", "brep": "unused"}]}

    def _import_objects(self, entries):
        return {"Box": object()}, []


class _PlainHost(CheckpointMixin, EditingMixin):
    """Host without model-version tracking; restore must not pretend to know."""

    def __init__(self, root, text=MAIN):
        self.root = str(root)
        self._editor_obj = _Editor(text)
        self.last_agent_revision = ""
        self.status = []
        self.file_revisions = {}
        self._checkpoint_store = CheckpointStore(self.root + "/checkpoints")

    @property
    def _editor(self):
        return self._editor_obj

    def workspace_root(self):
        return self.root

    def _status(self, text):
        self.status.append(text)


def _meta(run_id="r1", call_id="c1"):
    return {"session_id": "s1", "run_id": run_id, "call_id": call_id}


def _rendered_new(host):
    """Writes MAIN_NEW and pretends it was rendered before the restore."""
    written = host.write_code(MAIN_NEW, "新版本", meta=_meta())
    host.last_success_revision = code_revision(MAIN_NEW)
    host.successful_runs = 1
    return written["checkpoint"]["checkpoint_id"]


def _checkpoint_id(host, meta):
    anchors = [
        entry
        for entry in host.list_checkpoints(meta)["checkpoints"]
        if entry["anchor"]
    ]
    assert anchors
    return anchors[0]["checkpoint_id"]


def test_restore_with_rerun_updates_editor_tree_canvas_and_version(tmp_path):
    host = _Host(tmp_path)
    checkpoint_id = _rendered_new(host)
    host.rendered_script = ""
    host.viewport.objects = {"Old": "old"}

    restored = host.restore_checkpoint(
        checkpoint_id, _meta(run_id="r2", call_id="c2"), rerun=True
    )

    assert restored["ok"] is True
    assert restored["editor_restored"] is True
    assert host._editor_obj.text == MAIN
    # The restored script was actually executed and pushed to the object tree.
    assert host.rendered_script == MAIN
    assert list((host.viewport.objects or {}).keys()) == ["Box"]
    assert host.debugger.scripts[-1] == MAIN
    # Version tracking follows the re-render, not the old preview.
    assert host.last_success_revision == code_revision(MAIN)
    assert host.model_version()["model_current"] is True
    assert host.successful_runs == 2
    assert restored["rerun_ok"] is True
    assert restored["model_stale"] is False
    assert restored["model_version"]["model_current"] is True
    assert restored["run"]["object_count"] == 1


def test_restore_without_rerun_reports_the_old_preview(tmp_path):
    host = _Host(tmp_path)
    checkpoint_id = _rendered_new(host)
    host.rendered_script = ""
    host.debugger.scripts = []
    host.viewport.objects = {"Old": "old"}

    restored = host.restore_checkpoint(
        checkpoint_id, _meta(run_id="r2", call_id="c2"), rerun=False
    )

    assert restored["ok"] is True
    assert host._editor_obj.text == MAIN
    # Nothing ran: tree/canvas still show the previous model, and the version
    # record still points at MAIN_NEW.
    assert host.rendered_script == ""
    assert host.debugger.scripts == []
    assert host.viewport.objects == {"Old": "old"}
    assert host.last_success_revision == code_revision(MAIN_NEW)
    assert restored["rerun_requested"] is False
    assert restored["rerun_ok"] is None
    assert "run" not in restored
    assert restored["model_stale"] is True
    assert restored["hint"] == "run_current_script"
    assert restored["model_version"]["version_verified"] is True
    assert restored["model_version"]["model_current"] is False
    assert restored["model_version"]["script_revision"] == code_revision(MAIN)
    assert restored["model_version"]["model_revision"] == code_revision(MAIN_NEW)
    assert any("旧版本" in text for text in host.status)


def test_failed_rerun_keeps_the_old_preview_and_asks_for_a_fix(tmp_path):
    host = _Host(tmp_path)
    checkpoint_id = _rendered_new(host)
    host.fail_run = True
    host.viewport.objects = {"Old": "old"}

    restored = host.restore_checkpoint(
        checkpoint_id, _meta(run_id="r2", call_id="c2"), rerun=True
    )

    assert restored["ok"] is False
    assert restored["error"] == "rerun_failed"
    assert restored["restored"] is True
    assert host._editor_obj.text == MAIN
    assert host.rendered_script == MAIN
    assert host.viewport.objects == {"Old": "old"}
    assert host.last_success_revision == code_revision(MAIN_NEW)
    assert restored["rerun_ok"] is False
    assert restored["run"]["ok"] is False
    assert restored["run"]["summary"] == "RuntimeError: boom"
    assert restored["model_stale"] is True
    assert restored["hint"] == "fix_script_then_run"
    assert any("重新运行失败" in text for text in host.status)


def test_cancelled_rerun_keeps_the_old_preview_and_asks_to_run(tmp_path):
    host = _Host(tmp_path)
    checkpoint_id = _rendered_new(host)
    host.viewport.objects = {"Old": "old"}
    cancel = threading.Event()
    cancel.set()

    restored = host.restore_checkpoint(
        checkpoint_id, _meta(run_id="r2", call_id="c2"), rerun=True, cancel=cancel
    )

    assert restored["ok"] is False
    assert restored["error"] == "cancelled"
    assert restored["hint"] == "run_current_script"
    assert restored["model_stale"] is True
    assert host.rendered_script == ""
    assert host.viewport.objects == {"Old": "old"}
    assert host.last_success_revision == code_revision(MAIN_NEW)
    assert any("被停止" in text for text in host.status)


def test_restore_without_version_tracking_does_not_claim_staleness(tmp_path):
    host = _PlainHost(tmp_path)
    host.write_code(MAIN_NEW, "新版本", meta=_meta())
    checkpoint_id = _checkpoint_id(host, _meta())

    restored = host.restore_checkpoint(
        checkpoint_id, _meta(run_id="r2", call_id="c2"), rerun=False
    )

    assert restored["ok"] is True
    assert host._editor_obj.text == MAIN
    assert restored["model_version"]["version_verified"] is False
    assert restored["model_stale"] is False
    assert "hint" not in restored