# -*- coding: utf-8 -*-
"""Run checkpoints cover the main script and every project file it changed."""
from __future__ import annotations

import json

from cq_editor.agent.checkpoints import CheckpointStore
from cq_editor.agent.contracts import ToolCall, ToolContext
from cq_editor.agent.tools.registry import build_default_registry
from cq_editor.widgets.ai_cad_host_checkpoints import CheckpointMixin
from cq_editor.widgets.ai_cad_host_editing import EditingMixin

MAIN = "from build123d import *\nshow_object(Box(1, 1, 1))\n"
MAIN_NEW = "from build123d import *\nshow_object(Box(2, 2, 2))\n"
HELPER = "PLATE = 1\n"


class _Editor:
    def __init__(self, text):
        self.text = text
        self.filename = "main.py"

    def toPlainText(self):
        return self.text

    def set_text(self, text):
        self.text = text


class _Host(CheckpointMixin, EditingMixin):
    def __init__(self, root, text=MAIN):
        self.root = str(root)
        self._editor_obj = _Editor(text)
        self.last_agent_revision = ""
        self.last_success_revision = ""
        self._checkpoint_store = CheckpointStore(
            self.root + "/checkpoints"
        )
        self.status = []
        self.file_revisions = {}

    @property
    def _editor(self):
        return self._editor_obj

    def workspace_root(self):
        return self.root

    def _status(self, text):
        self.status.append(text)


def _meta(run_id="r1", call_id="c1"):
    return {"session_id": "s1", "run_id": run_id, "call_id": call_id}


def _context(host, meta):
    return ToolContext(
        host,
        host.workspace_root(),
        file_revisions=host.file_revisions,
        meta=meta,
    )


def _call(name, **arguments):
    return ToolCall(id="call_{}".format(name), name=name, arguments=arguments)


def _payload(result):
    return json.loads(result.content)


def _anchor(host, meta):
    entries = host.list_checkpoints(meta)["checkpoints"]
    anchors = [entry for entry in entries if entry["anchor"]]
    assert anchors
    return anchors[0]


def _edit_helper(host, meta, old="PLATE = 1", new="PLATE = 2"):
    registry = build_default_registry()
    context = _context(host, meta)
    read = registry.execute(_call("read_file", path="helper.py"), context)
    assert read.is_error is False
    result = registry.execute(
        _call(
            "edit_text_file",
            path="helper.py",
            old_string=old,
            new_string=new,
        ),
        context,
    )
    assert result.is_error is False, result.content
    return result


def test_a_run_restores_the_script_and_helper_files(tmp_path):
    helper = tmp_path / "helper.py"
    helper.write_text(HELPER, encoding="utf-8")
    host = _Host(tmp_path)
    meta = _meta()
    host.write_code(MAIN_NEW, "改主脚本", meta=meta)
    _edit_helper(host, meta)

    assert host._editor_obj.text == MAIN_NEW
    assert helper.read_text(encoding="utf-8") == "PLATE = 2\n"
    checkpoint_id = _anchor(host, meta)["checkpoint_id"]

    restored = host.restore_checkpoint(
        checkpoint_id, _meta(run_id="r2", call_id="c2")
    )

    assert restored["ok"] is True
    assert host._editor_obj.text == MAIN
    assert helper.read_text(encoding="utf-8") == HELPER
    assert restored["files_restored"] == [{"path": "helper.py"}]
    assert restored["checkpoint"]["file_count"] == 1


def test_a_file_write_can_open_the_run_checkpoint(tmp_path):
    helper = tmp_path / "helper.py"
    helper.write_text(HELPER, encoding="utf-8")
    host = _Host(tmp_path)
    meta = _meta()
    _edit_helper(host, meta)  # the run starts with a project file
    anchor = _anchor(host, meta)
    assert anchor["editor_included"] is True
    host.write_code(MAIN_NEW, "随后改主脚本", meta=meta)

    restored = host.restore_checkpoint(
        anchor["checkpoint_id"], _meta(run_id="r2", call_id="c2")
    )

    assert restored["ok"] is True
    assert host._editor_obj.text == MAIN
    assert helper.read_text(encoding="utf-8") == HELPER


def test_restore_keeps_a_user_modified_file_and_reports_a_conflict(tmp_path):
    helper = tmp_path / "helper.py"
    helper.write_text(HELPER, encoding="utf-8")
    host = _Host(tmp_path)
    meta = _meta()
    _edit_helper(host, meta)
    checkpoint_id = _anchor(host, meta)["checkpoint_id"]

    helper.write_text("PLATE = 99\n", encoding="utf-8")  # user edit after the run
    restored = host.restore_checkpoint(
        checkpoint_id, _meta(run_id="r2", call_id="c2")
    )

    assert restored["ok"] is True
    assert host._editor_obj.text == MAIN
    assert helper.read_text(encoding="utf-8") == "PLATE = 99\n"
    assert restored["file_conflicts"][0]["path"] == "helper.py"


def test_restore_refuses_a_checkpoint_from_another_workspace(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    (first / "helper.py").write_text(HELPER, encoding="utf-8")
    host = _Host(first)
    meta = _meta()
    _edit_helper(host, meta)
    checkpoint_id = _anchor(host, meta)["checkpoint_id"]

    host.root = str(second)
    refused = host.restore_checkpoint(
        checkpoint_id, _meta(run_id="r2", call_id="c2")
    )

    assert refused["ok"] is False
    assert refused["error"] == "workspace_changed"
    assert host._editor_obj.text == MAIN
    assert (first / "helper.py").read_text(encoding="utf-8") == "PLATE = 2\n"


def test_restore_of_a_run_without_files_still_works(tmp_path):
    host = _Host(tmp_path)
    meta = _meta()
    host.write_code(MAIN_NEW, "只改脚本", meta=meta)
    checkpoint_id = _anchor(host, meta)["checkpoint_id"]

    restored = host.restore_checkpoint(
        checkpoint_id, _meta(run_id="r2", call_id="c2")
    )

    assert restored["ok"] is True
    assert restored["files_restored"] == []
    assert host._editor_obj.text == MAIN