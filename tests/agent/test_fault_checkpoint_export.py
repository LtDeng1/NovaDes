# -*- coding: utf-8 -*-
"""Checkpoint restore -> real rerun -> independent geometry -> export.

This composes the real checkpoint/editor mixins with ``EvalCadHost`` so the
restored script is executed by the actual CAD subprocess, measured from the
imported BREP, and exported only while the script/model revisions agree.
"""
from __future__ import annotations

from pathlib import Path

from cq_editor.agent.revisions import code_revision
from fault_support import CheckpointEvalHost

START = (
    "from build123d import Box\n"
    "part = Box(10, 20, 5)\n"
    "show_object(part, name='part')\n"
)
NEW = (
    "from build123d import Box\n"
    "part = Box(20, 20, 5)\n"
    "show_object(part, name='part')\n"
)


def _size(axis, value):
    return {"kind": "size", "axis": axis, "value": value, "tolerance": 0.05}


def _meta(run_id, call_id):
    return {"session_id": "s1", "run_id": run_id, "call_id": call_id}


def test_restore_rerun_measure_and_export_form_one_consistent_chain(tmp_path):
    host = CheckpointEvalHost(tmp_path, START)
    assert host.run_code(meta=_meta("r1", "initial"))["ok"] is True
    initial_version = host.model_version()
    assert initial_version["model_current"] is True

    written = host.write_code(
        NEW,
        "改大一倍",
        expected_revision=code_revision(START),
        meta=_meta("r1", "write"),
    )
    assert written["ok"] is True
    assert written["checkpoint"] is not None
    assert host.run_code(meta=_meta("r1", "run"))["ok"] is True

    current = host.measure([_size("x", 20), _size("z", 5)], deep=False)
    assert current["ok"] is True, current
    assert current["version_ok"] is True
    assert host.last_success_revision == code_revision(NEW)

    # Restoring the pre-write checkpoint reruns the old script for real.
    restored = host.restore_checkpoint(
        written["checkpoint"]["checkpoint_id"],
        _meta("r2", "restore"),
        rerun=True,
    )

    assert restored["ok"] is True, restored
    assert restored["editor_restored"] is True
    assert restored["rerun_ok"] is True
    assert restored["model_stale"] is False
    assert host.code == START
    assert host.last_success_revision == code_revision(START)
    assert restored["model_version"]["model_current"] is True
    assert restored["run"]["ok"] is True
    assert restored["run"]["object_count"] == 1

    # Independent acceptance now measures the restored BREP, not the newer
    # preview or the model's prose.
    acceptance = host.measure([_size("x", 10), _size("z", 5)], deep=False)
    assert acceptance["ok"] is True, acceptance
    assert acceptance["version_ok"] is True
    assert acceptance["acceptance"]["ok"] is True
    assert acceptance["model_version"]["script_revision"] == code_revision(START)
    rejected = host.measure([_size("x", 20)], deep=False)
    assert rejected["acceptance"]["ok"] is False

    exported = host.export_model("brep", "out/restored.brep")
    assert exported["ok"] is True, exported
    target = Path(tmp_path / exported["path"])
    assert target.is_file() and target.stat().st_size > 0
    assert exported["model_version"]["script_revision"] == code_revision(START)
    assert exported["model_version"]["model_current"] is True
    assert exported["object_count"] == 1