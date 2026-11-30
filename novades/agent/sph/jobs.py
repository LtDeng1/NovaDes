# -*- coding: utf-8 -*-
"""Asynchronous SPH jobs: start / status / cancel / list.

A job runs the full ``analyze_sph`` pipeline on its own daemon thread (not
the serialized CAD ToolService, which would block every other tool for the
whole solve).  Each job owns a ``threading.Event`` the runner polls to kill
the Linux solver PID on cancel.  A compact index is persisted under
``tmp/sph-jobs.json`` so finished results survive a process restart; jobs
still "running" at load time are marked "interrupted" (their threads died
with the previous process).  Geometry items are snapshotted by the start
tool on the UI/service lane before the thread is spawned.
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .analysis import analyze_sph

_RUNNING = ("running", "cancelling")
_TERMINAL = ("done", "failed", "cancelled", "not_available", "interrupted")


def _now() -> float:
    return round(time.time(), 3)


def _status_of(result: dict[str, Any]) -> str:
    if result.get("cancelled"):
        return "cancelled"
    if not result.get("ok", False):
        return "failed"
    if result.get("available") is False:
        return "not_available"
    return "done"


class SphJobManager:
    """Per-workspace registry of background SPH solves."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root or ".").resolve()
        self._lock = threading.RLock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._events: dict[str, threading.Event] = {}
        self._index = self.root / "tmp" / "sph-jobs.json"
        self._load()

    def _load(self) -> None:
        try:
            raw = json.loads(self._index.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(raw, dict):
            return
        for job_id, record in raw.items():
            if not isinstance(record, dict):
                continue
            if record.get("status") in _RUNNING:
                record["status"] = "interrupted"
                record["finished_at"] = _now()
                record.setdefault("message", "进程重启，作业线程已丢失；可用 restart 续算。")
            self._jobs[str(job_id)] = record

    def _persist(self) -> None:
        try:
            self._index.parent.mkdir(parents=True, exist_ok=True)
            self._index.write_text(
                json.dumps(self._jobs, ensure_ascii=False, default=str),
                encoding="utf-8",
            )
        except OSError:
            pass

    def start(self, options: dict[str, Any], items: Any = None) -> dict[str, Any]:
        job_id = uuid.uuid4().hex[:8]
        record = {
            "job_id": job_id,
            "status": "running",
            "backend": str(options.get("backend") or "cpu"),
            "case": str(options.get("case") or ("case_dir" if options.get("case_dir") else "dam")),
            "options": options,
            "started_at": _now(),
            "finished_at": None,
            "case_dir": None,
            "result": None,
        }
        event = threading.Event()
        with self._lock:
            self._jobs[job_id] = record
            self._events[job_id] = event
            self._persist()
        thread = threading.Thread(
            target=self._run, args=(job_id, options, items, event),
            name="sph-job-" + job_id, daemon=True,
        )
        thread.start()
        return {
            "ok": True, "job_id": job_id, "status": "running",
            "message": "SPH 作业已在后台启动；用 sph_job_status 轮询，sph_job_cancel 取消。",
        }

    def _run(
        self, job_id: str, options: dict[str, Any], items: Any,
        event: threading.Event,
    ) -> None:
        try:
            result = analyze_sph(options, self.root, cancel=event, items=items)
        except Exception as exc:  # noqa: BLE001 - report any failure to the job
            result = {"ok": False, "error": "job_exception", "message": str(exc)}
        status = _status_of(result)
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                return
            record["status"] = status
            record["finished_at"] = _now()
            record["result"] = result
            record["case_dir"] = result.get("case_dir")
            self._persist()

    def status(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                return {"ok": False, "error": "unknown_job",
                        "message": "没有该作业：{}".format(job_id)}
            data = {
                "ok": True, "job_id": job_id, "status": record["status"],
                "backend": record.get("backend"), "case_dir": record.get("case_dir"),
                "started_at": record.get("started_at"),
                "finished_at": record.get("finished_at"),
            }
            if record["status"] in _RUNNING:
                data["elapsed_s"] = round(time.time() - record["started_at"], 1)
                data["message"] = "作业仍在运行；继续轮询或取消。"
            else:
                data["result"] = record.get("result")
            return data

    def cancel(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            record = self._jobs.get(job_id)
            event = self._events.get(job_id)
            if record is None:
                return {"ok": False, "error": "unknown_job",
                        "message": "没有该作业：{}".format(job_id)}
            if record["status"] != "running" or event is None:
                return {"ok": False, "error": "not_running",
                        "status": record["status"],
                        "message": "作业不在运行状态，无法取消。"}
            event.set()
            record["status"] = "cancelling"
            self._persist()
            return {"ok": True, "job_id": job_id, "status": "cancelling",
                    "message": "已请求取消；求解进程将被终止。"}

    def list_jobs(self) -> dict[str, Any]:
        with self._lock:
            jobs = [
                {key: record.get(key) for key in
                 ("job_id", "status", "backend", "case_dir", "started_at", "finished_at")}
                for record in self._jobs.values()
            ]
        return {"ok": True, "count": len(jobs), "jobs": jobs}

    def wait(self, job_id: str, timeout: float = 300.0) -> dict[str, Any]:
        """Blocks until the job reaches a terminal state (test/helper use)."""
        deadline = time.monotonic() + max(0.0, float(timeout))
        while True:
            data = self.status(job_id)
            if data.get("status") in _TERMINAL or not data.get("ok"):
                return data
            if time.monotonic() >= deadline:
                return data
            time.sleep(0.2)


_MANAGERS: dict[str, SphJobManager] = {}
_REG_LOCK = threading.Lock()


def get_manager(root: str | Path) -> SphJobManager:
    """Returns the process-wide manager for a workspace root."""
    key = str(Path(root or ".").resolve())
    with _REG_LOCK:
        manager = _MANAGERS.get(key)
        if manager is None:
            manager = SphJobManager(key)
            _MANAGERS[key] = manager
        return manager


__all__ = ["SphJobManager", "get_manager"]