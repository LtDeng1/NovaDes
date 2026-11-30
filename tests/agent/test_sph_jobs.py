# -*- coding: utf-8 -*-
"""SphJobManager lifecycle with a stubbed solver pipeline (unit)."""
from __future__ import annotations

import json
import time

import cq_editor.agent.sph.jobs as jobs_mod
from cq_editor.agent.sph.jobs import SphJobManager, get_manager


def _stub(monkeypatch, fn):
    monkeypatch.setattr(jobs_mod, "analyze_sph", fn)


def _ok(options, root, cancel=None, items=None):
    return {"ok": True, "available": True, "status": "passed", "case_dir": "tmp/x"}


def test_start_then_wait_done(tmp_path, monkeypatch):
    _stub(monkeypatch, _ok)
    manager = SphJobManager(tmp_path)
    started = manager.start({"case": "dam"})
    assert started["ok"] and started["status"] == "running"
    data = manager.wait(started["job_id"], timeout=5)
    assert data["status"] == "done"
    assert data["result"]["status"] == "passed"
    assert data["finished_at"] is not None


def test_failed_result_marks_failed(tmp_path, monkeypatch):
    _stub(monkeypatch, lambda *a, **k: {"ok": False, "error": "solver_failed"})
    manager = SphJobManager(tmp_path)
    job_id = manager.start({})["job_id"]
    assert manager.wait(job_id, timeout=5)["status"] == "failed"


def test_not_available_result(tmp_path, monkeypatch):
    _stub(monkeypatch, lambda *a, **k: {"ok": True, "available": False})
    manager = SphJobManager(tmp_path)
    job_id = manager.start({})["job_id"]
    assert manager.wait(job_id, timeout=5)["status"] == "not_available"


def test_exception_marks_failed(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("boom")
    _stub(monkeypatch, boom)
    manager = SphJobManager(tmp_path)
    job_id = manager.start({})["job_id"]
    data = manager.wait(job_id, timeout=5)
    assert data["status"] == "failed"
    assert data["result"]["error"] == "job_exception"


def test_cancel_signals_event(tmp_path, monkeypatch):
    def waiting(options, root, cancel=None, items=None):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if cancel is not None and cancel.is_set():
                return {"ok": False, "cancelled": True, "error": "cancelled"}
            time.sleep(0.02)
        return {"ok": True, "available": True, "status": "passed"}
    _stub(monkeypatch, waiting)
    manager = SphJobManager(tmp_path)
    job_id = manager.start({})["job_id"]
    cancelled = manager.cancel(job_id)
    assert cancelled["ok"] and cancelled["status"] == "cancelling"
    assert manager.wait(job_id, timeout=5)["status"] == "cancelled"


def test_cancel_finished_job_refused(tmp_path, monkeypatch):
    _stub(monkeypatch, _ok)
    manager = SphJobManager(tmp_path)
    job_id = manager.start({})["job_id"]
    manager.wait(job_id, timeout=5)
    data = manager.cancel(job_id)
    assert not data["ok"] and data["error"] == "not_running"


def test_unknown_job(tmp_path):
    manager = SphJobManager(tmp_path)
    assert manager.status("nope")["error"] == "unknown_job"
    assert manager.cancel("nope")["error"] == "unknown_job"


def test_list_jobs(tmp_path, monkeypatch):
    _stub(monkeypatch, _ok)
    manager = SphJobManager(tmp_path)
    job_id = manager.start({"backend": "mpi"})["job_id"]
    manager.wait(job_id, timeout=5)
    listing = manager.list_jobs()
    assert listing["count"] == 1
    assert listing["jobs"][0]["job_id"] == job_id
    assert listing["jobs"][0]["backend"] == "mpi"


def test_done_result_persists_across_managers(tmp_path, monkeypatch):
    _stub(monkeypatch, _ok)
    first = SphJobManager(tmp_path)
    job_id = first.start({})["job_id"]
    first.wait(job_id, timeout=5)
    second = SphJobManager(tmp_path)
    data = second.status(job_id)
    assert data["status"] == "done"
    assert data["result"]["status"] == "passed"


def test_running_record_loads_as_interrupted(tmp_path):
    index = tmp_path / "tmp" / "sph-jobs.json"
    index.parent.mkdir(parents=True)
    index.write_text(json.dumps({
        "abc": {"job_id": "abc", "status": "running", "started_at": 1.0},
    }), encoding="utf-8")
    manager = SphJobManager(tmp_path)
    assert manager.status("abc")["status"] == "interrupted"


def test_get_manager_is_per_root_singleton(tmp_path):
    a = get_manager(tmp_path)
    b = get_manager(tmp_path)
    assert a is b