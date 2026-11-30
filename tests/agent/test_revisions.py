# -*- coding: utf-8 -*-
"""Revision guard, precise edit and checkpoint tests (readagent.md item 4)."""
from __future__ import annotations

from types import SimpleNamespace

from cq_editor.agent.checkpoints import CheckpointStore
from cq_editor.agent.contracts import AgentConfig, ToolCall, ToolContext
from cq_editor.agent.revisions import (
    code_revision,
    revision_from_result,
    revision_matches,
)
from cq_editor.agent.runtime import AgentRuntime
from cq_editor.agent.session import AgentSession
from cq_editor.agent.tools.registry import build_default_registry
from cq_editor.widgets.ai_cad_host_checkpoints import CheckpointMixin
from cq_editor.widgets.ai_cad_host_editing import EditingMixin
from cq_editor.widgets.ai_cad_host_run import RunMixin

CODE = "from build123d import *\nshow_object(Box(10, 20, 30))\n"


class _Editor:
    def __init__(self, text=""):
        self.text = text
        self.filename = "model.py"
        self.writes = 0

    def toPlainText(self):
        return self.text

    def set_text(self, text):
        self.text = text
        self.writes += 1


class _Host(CheckpointMixin, RunMixin, EditingMixin):
    def __init__(self, tmp_path, text=CODE):
        self._editor_obj = _Editor(text)
        self._root = str(tmp_path)
        self.last_agent_revision = ""
        self.last_success_revision = ""
        self._checkpoint_store = CheckpointStore(tmp_path / "checkpoints")
        self.status = []
        self.window = SimpleNamespace(
            render_code=lambda script, path: None,
            update_statusbar=self.status.append,
        )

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
        self.status.append(text)


def _meta(session="s1", call="c1"):
    return {"session_id": session, "run_id": "r1", "call_id": call}


def test_write_with_stale_revision_is_refused(tmp_path):
    host = _Host(tmp_path)
    old_revision = code_revision(CODE)
    host._editor_obj.text = CODE + "PART = 1\n"  # user edited manually

    result = host.write_code("Box(1, 1, 1)", expected_revision=old_revision, meta=_meta())

    assert result["ok"] is False
    assert result["error"] == "stale_revision"
    assert result["current_revision"] == code_revision(host._editor_obj.text)
    assert host._editor_obj.text.endswith("PART = 1\n")
    assert host._editor_obj.writes == 0


def test_write_records_the_previous_script_as_checkpoint(tmp_path):
    host = _Host(tmp_path)
    new_code = "from build123d import *\nshow_object(Box(1, 2, 3))\n"
    result = host.write_code(new_code, "改小盒子", expected_revision=code_revision(CODE), meta=_meta("s1", "c9"))

    assert result["ok"] is True
    assert result["changed"] is True
    assert result["revision"] == code_revision(new_code)
    assert host._editor_obj.text == new_code
    checkpoint = result["checkpoint"]
    assert checkpoint["call_id"] == "c9"
    assert checkpoint["tool"] == "write_code"
    stored = host.checkpoint_store.get("s1", checkpoint["checkpoint_id"])
    assert stored["code"] == CODE
    assert stored["revision"] == code_revision(CODE)


def test_write_of_identical_code_does_not_add_a_checkpoint(tmp_path):
    host = _Host(tmp_path)
    result = host.write_code(CODE, expected_revision=code_revision(CODE), meta=_meta())
    assert result["ok"] is True
    assert result["changed"] is False
    assert result["checkpoint"] is None
    assert host.list_checkpoints(_meta())["checkpoints"] == []


def test_edit_code_requires_a_unique_match(tmp_path):
    host = _Host(tmp_path, "show_object(Box(1,1,1))\nshow_object(Box(1,1,1))\n")
    result = host.edit_code("Box(1,1,1)", "Box(2,2,2)", meta=_meta())
    assert result["ok"] is False
    assert result["error"] == "old_string_not_unique"
    assert result["occurrences"] == 2
    assert host._editor_obj.text.count("Box(1,1,1)") == 2

    missing = host.edit_code("Cylinder(1)", "Cylinder(2)", meta=_meta())
    assert missing["ok"] is False
    assert missing["error"] == "old_string_not_found"


def test_edit_code_replaces_all_and_snapshots_once(tmp_path):
    host = _Host(tmp_path, "show_object(Box(1,1,1))\nshow_object(Box(1,1,1))\n")
    result = host.edit_code(
        "Box(1,1,1)", "Box(2,2,2)", replace_all=True, meta=_meta()
    )
    assert result["ok"] is True
    assert result["replacements"] == 2
    assert host._editor_obj.text.count("Box(2,2,2)") == 2
    entries = host.list_checkpoints(_meta())["checkpoints"]
    assert len(entries) == 1
    assert entries[0]["tool"] == "edit_code"


def test_restore_checkpoint_round_trip(tmp_path):
    host = _Host(tmp_path)
    first = host.write_code("Box(1, 1, 1)\n", "第一版", meta=_meta("s1", "c1"))
    second = host.write_code("Box(2, 2, 2)\n", "第二版", meta=_meta("s1", "c2"))
    checkpoint_id = first["checkpoint"]["checkpoint_id"]

    restored = host.restore_checkpoint(checkpoint_id, _meta("s1", "c3"))

    assert restored["ok"] is True
    assert host._editor_obj.text == CODE
    assert restored["revision"] == code_revision(CODE)
    assert restored["saved_before_restore"]["revision"] == code_revision("Box(2, 2, 2)\n")
    # Restoring the pre-second-write snapshot leaves first's snapshot and the
    # pre-restore save; second's own snapshot is still there too.
    ids = [entry["checkpoint_id"] for entry in host.list_checkpoints(_meta())["checkpoints"]]
    assert checkpoint_id in ids
    assert second["checkpoint"]["checkpoint_id"] in ids


def test_checkpoint_store_dedupes_consecutive_states_and_caps(tmp_path):
    store = CheckpointStore(tmp_path / "cp")
    assert store.record("s", "A") is not None
    duplicate = store.record("s", "A")
    assert duplicate is not None
    assert len(store.list("s", 100)) == 1

    for index in range(70):
        store.record("s", "code-{}".format(index))
    entries = store.list("s", 100)
    assert len(entries) == 50
    assert entries[0]["summary"] == ""


def test_session_persists_last_seen_revision():
    session = AgentSession(workspace="ws")
    session.last_seen_revision = code_revision(CODE)
    loaded = AgentSession.from_dict(session.to_dict())
    assert loaded.last_seen_revision == code_revision(CODE)


def test_revision_from_result_only_trusts_successful_revisions():
    assert revision_from_result('{"ok": true, "revision": "abc"}') == "abc"
    assert revision_from_result('{"revision": "abc"}') == "abc"
    assert revision_from_result('{"ok": false, "revision": "abc"}') == ""
    assert revision_from_result('{"ok": false, "current_revision": "abc"}') == ""
    assert revision_from_result('{"ok": false, "revision": "abc"}', is_error=True) == ""
    assert revision_from_result("not json") == ""
    assert revision_matches("", "any code") is True
    assert revision_matches(code_revision(CODE), CODE) is True
    assert revision_matches("stale", CODE) is False


def test_state_exposes_revision_and_success_difference(tmp_path):
    host = _Host(tmp_path)
    state = host.get_state()
    assert state["revision"] == code_revision(CODE)
    assert state["last_success_revision"] is None
    assert state["differs_from_last_success"] is False

    host.last_success_revision = code_revision(CODE)
    assert host.get_state()["differs_from_last_success"] is False
    host._editor_obj.text = CODE + "# tweak\n"
    assert host.get_state()["differs_from_last_success"] is True


def test_run_code_marks_success_revision(tmp_path):
    host = _Host(tmp_path)
    result = host.run_code(None, cancel=None, meta=_meta())
    assert result["ok"] is True
    assert host.last_success_revision == code_revision(CODE)
    assert host.get_state()["differs_from_last_success"] is False


def test_write_tool_uses_the_revision_the_model_read(tmp_path):
    host = _Host(tmp_path)
    old_revision = code_revision(CODE)
    host._editor_obj.text = CODE + "# manual edit\n"
    context = ToolContext(
        host, str(tmp_path), read_revision=old_revision, meta=_meta()
    )
    result = build_default_registry().execute(
        ToolCall(id="c1", name="write_code", arguments={"code": "Box(1,1,1)"}),
        context,
    )
    assert result.is_error
    assert "stale_revision" in result.content
    assert host._editor_obj.text.endswith("# manual edit\n")


def test_runtime_carries_the_new_revision_to_the_next_write(tmp_path):
    host = _Host(tmp_path)
    session = AgentSession(workspace=str(tmp_path))
    registry = build_default_registry()

    class Dispatcher:
        def dispatch(self, call):
            context = ToolContext(
                host,
                str(tmp_path),
                read_revision=session.last_seen_revision,
                meta=_meta(),
            )
            return registry.execute(call, context)

    runtime = AgentRuntime(AgentConfig(), session, Dispatcher(), provider=object())
    first = runtime._execute_tool(
        ToolCall(id="c1", name="write_code", arguments={"code": "Box(1,1,1)\n"})
    )
    assert first.is_error is False
    assert session.last_seen_revision == code_revision("Box(1,1,1)\n")

    # No explicit revision: the tool falls back to the runtime-updated one.
    second = runtime._execute_tool(
        ToolCall(id="c2", name="write_code", arguments={"code": "Box(2,2,2)\n"})
    )
    assert second.is_error is False
    assert host._editor_obj.text == "Box(2,2,2)\n"

def test_failed_geometry_transfer_keeps_last_successful_model(tmp_path, monkeypatch):
    host = _Host(tmp_path)
    host.last_success_revision = "previous"
    monkeypatch.setattr(host, "_run_script_process", lambda *args: {
        "ok": True, "objects": [{"name": "part", "error": "BREP export failed"}],
    })
    result = host.run_code(meta=_meta())
    assert result["script_executed"] is True
    assert result["model_loaded"] is False
    assert result["error"] == "model_load_failed"
    assert host.last_success_revision == "previous"
