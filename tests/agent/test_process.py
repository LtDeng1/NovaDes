# -*- coding: utf-8 -*-
"""Process-boundary tests (readagent.md item 5)."""
from __future__ import annotations

import shutil
import threading
import time

from build123d import import_brep

from cq_editor.agent.cad_process import run_script_process


def _cleanup(outcome):
    path = str(outcome.get("temp_dir") or "")
    if "novades-run-" in path:
        shutil.rmtree(path, ignore_errors=True)


def test_plain_script_runs_in_the_child_process(tmp_path, monkeypatch):
    monkeypatch.setenv("NOVADES_AGENT_API_KEY", "sentinel")
    (tmp_path / "helper.py").write_text("VALUE = 41\n", encoding="utf-8")
    outcome = run_script_process(
        "import os\nfrom helper import VALUE\nassert VALUE == 41\n"
        "assert 'NOVADES_AGENT_API_KEY' not in os.environ\n",
        workspace=str(tmp_path),
        timeout=90,
    )
    try:
        assert outcome["ok"] is True
        assert outcome["objects"] == []
        assert outcome["duration_ms"] >= 0
    finally:
        _cleanup(outcome)


def test_box_is_exported_as_brep_and_round_trips(tmp_path):
    outcome = run_script_process(
        "from build123d import *\nshow_object(Box(2, 3, 4), name='box')\n",
        workspace=str(tmp_path),
        timeout=90,
    )
    try:
        assert outcome["ok"] is True
        assert [entry["name"] for entry in outcome["objects"]] == ["box"]
        shape = import_brep(outcome["objects"][0]["brep"])
        assert abs(shape.volume - 24.0) < 1e-6
    finally:
        _cleanup(outcome)


def test_top_level_shapes_are_found_without_show_object(tmp_path):
    outcome = run_script_process(
        "from build123d import *\npart = Box(1, 1, 1)\n",
        workspace=str(tmp_path),
        timeout=90,
    )
    try:
        assert outcome["ok"] is True
        assert [entry["name"] for entry in outcome["objects"]] == ["part"]
        assert "brep" in outcome["objects"][0]
    finally:
        _cleanup(outcome)


def test_script_error_reports_line_and_traceback(tmp_path):
    outcome = run_script_process(
        "from build123d import *\nraise ValueError('bad geometry')\n",
        workspace=str(tmp_path),
        timeout=90,
    )
    try:
        assert outcome["ok"] is False
        error = outcome["error"]
        assert error["type"] == "ValueError"
        assert error["line"] == 2
        assert "bad geometry" in error["message"]
        assert "raise ValueError" in (error["text"] or "")
        assert "ValueError: bad geometry" in error["traceback"]
    finally:
        _cleanup(outcome)


def test_syntax_error_reports_the_user_line(tmp_path):
    outcome = run_script_process(
        "def broken(:\n    pass\n", workspace=str(tmp_path), timeout=90
    )
    try:
        error = outcome["error"]
        assert outcome["ok"] is False
        assert error["type"] == "SyntaxError"
        assert error["line"] == 1
    finally:
        _cleanup(outcome)


def test_cancel_stops_a_sleeping_script(tmp_path):
    cancel = threading.Event()
    threading.Timer(0.8, cancel.set).start()
    started = time.monotonic()
    outcome = run_script_process(
        "import time\ntime.sleep(30)\n",
        workspace=str(tmp_path),
        cancel=cancel,
        timeout=90,
    )
    elapsed = time.monotonic() - started
    assert outcome["ok"] is False
    assert outcome["cancelled"] is True
    assert elapsed < 15.0


def test_timeout_terminates_the_process(tmp_path):
    started = time.monotonic()
    outcome = run_script_process(
        "import time\ntime.sleep(30)\n",
        workspace=str(tmp_path),
        timeout=1.5,
    )
    elapsed = time.monotonic() - started
    assert outcome["ok"] is False
    assert outcome.get("timed_out") is True
    assert elapsed < 15.0