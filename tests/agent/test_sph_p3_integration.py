# -*- coding: utf-8 -*-
"""End-to-end P3 runs through WSL: cpu-gpu, restart, MPI, async jobs.

Requires NOVADES_SPH_ROOT and a working WSL (default or
NOVADES_SPH_WSL_DISTRO).  MPI tests additionally need the mpi release binary
and mpirun; they are skipped individually when that backend is absent.
"""
from __future__ import annotations

import subprocess
import time
from pathlib import Path

import pytest

from cq_editor.agent.sph import analyze_sph
from cq_editor.agent.sph.discovery import find_sph
from cq_editor.agent.sph.frame_io import read_frame_file, read_frame_index
from cq_editor.agent.sph.jobs import SphJobManager
from cq_editor.agent.sph.restart import (
    enable_checkpoints,
    last_checkpoint,
    last_mpi_checkpoint,
)
from cq_editor.agent.sph.viz import frame_cloud


def _wsl_ok() -> bool:
    try:
        result = subprocess.run(["wsl.exe", "-l", "-q"], capture_output=True, timeout=20)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


pytestmark = pytest.mark.skipif(
    not (bool(find_sph()) and _wsl_ok()), reason="需要 WSL 与 SPH 二进制"
)
_MPI = pytest.mark.skipif(not bool(find_sph(backend="mpi")), reason="需要 MPI 二进制")
_GPU = pytest.mark.skipif(not bool(find_sph(backend="cpu-gpu")), reason="需要 cpu-gpu 二进制")


def _free_fluid_case(root: Path, name: str) -> str:
    """Writes an MPI-compatible zero-gravity water cube (no walls/MLS/XSPH)."""
    case = root / name
    (case / "input").mkdir(parents=True, exist_ok=True)
    (case / "config.ini").write_text("'./input/'\n'case.in'\n", encoding="utf-8")
    dx = 0.01
    mass = 1000.0 * dx ** 3
    rows = []
    uid = 0
    for i in range(5):
        for j in range(5):
            for k in range(5):
                uid += 1
                rows.append(
                    "%8d %7d %.10e %.10e %.10e %.10e %.10e %.10e %.10e"
                    % (uid, 1, mass, (i - 2) * dx, (j - 2) * dx, (k - 2) * dx, 0, 0, 0)
                )
    deck = [
        "%dimension", "3", "%maxn", "20000", "%start", "0, 500, 0",
        "%part", "1", "1, 1, 1, 1", "%control_sph", "0, 0, 1, 0, 0, 0, 1, 1",
        "%sph_av", "0.1, 0.0", "%riemann", "0", "%section", "1",
        "1, 1.5, %.10g" % dx, "%material", "1", " $mat_water",
        "1, 1000, 0.001", "%eos", "1", " $eos_tait", "1, 7, 40",
        "%gravity", "0, 0, 0", "%time_integration", "1",
        "%control_termination", "0.001, 0.0005", "%dt_scale", "0.2",
        "%energy_history", "1, 20, 0, 0", "%particle", "point,%d" % uid,
    ] + rows + ["%end"]
    (case / "input" / "case.in").write_text("\n".join(deck) + "\n", encoding="utf-8")
    return name


@_GPU
def test_cpu_gpu_backend_runs(tmp_path):
    data = analyze_sph(
        {"case": "dam", "study": {"end_time_s": 0.05}, "backend": "cpu-gpu",
         "threads": 4, "timeout": 180},
        tmp_path,
    )
    assert data["ok"], data.get("message")
    assert data["backend"] == "cpu-gpu"
    assert data["status"] == "passed", data["findings"]
    assert data["energy"]["drift_pct"] < 1.0


def test_restart_continues_from_checkpoint(tmp_path):
    first = analyze_sph(
        {"case": "dam", "study": {"end_time_s": 0.1, "checkpoint_interval": 50},
         "threads": 4, "timeout": 180},
        tmp_path,
    )
    assert first["status"] == "passed", first.get("message")
    case_dir = first["case_dir"]
    assert last_checkpoint(tmp_path / case_dir, "case") >= 100
    second = analyze_sph(
        {"case_dir": case_dir, "restart": 100, "checkpoint_interval": 50,
         "threads": 4, "timeout": 180},
        tmp_path,
    )
    assert second["ok"], second.get("message")
    assert second["status"] == "passed", second["findings"]
    assert second["restart_step"] == 100
    assert second["frames"]["count"] > first["frames"]["count"]  # new segment
    assert second["energy"]["drift_pct"] < 1.0


def test_restart_without_checkpoint_is_invalid(tmp_path):
    case = tmp_path / "bare"
    (case / "input").mkdir(parents=True)
    (case / "config.ini").write_text("'./input/'\n'case.in'\n", encoding="utf-8")
    (case / "input" / "case.in").write_text("%start\n0, 500, 0\n%end\n", encoding="utf-8")
    data = analyze_sph({"case_dir": "bare", "restart": True}, tmp_path)
    assert not data["ok"]
    assert data["error"] == "invalid_case"
    assert "检查点" in data["message"]


@_MPI
def test_mpi_free_fluid_runs(tmp_path):
    name = _free_fluid_case(tmp_path, "free")
    data = analyze_sph(
        {"case_dir": name, "backend": "mpi", "procs": 2, "threads": 1, "timeout": 180},
        tmp_path,
    )
    assert data["ok"], data.get("message")
    assert data["backend"] == "mpi"
    assert data["status"] == "passed", data["findings"]
    assert data["frames"]["count"] >= 2
    assert data["frames"]["last_file"].endswith(".pvtu")
    assert data["energy"]["found"]
    assert data["progress"]["step"] > 0


@_MPI
def test_mpi_wall_deck_is_rejected(tmp_path):
    data = analyze_sph(
        {"case": "dam", "study": {"end_time_s": 0.05}, "backend": "mpi",
         "procs": 2, "timeout": 120},
        tmp_path,
    )
    assert not data["ok"]
    assert data["error"] == "solver_failed"
    assert "MPI" in data.get("stdout_tail", "")


@_MPI
def test_mpi_restart_continues_from_last_checkpoint(tmp_path):
    name = _free_fluid_case(tmp_path, "free")
    enable_checkpoints(tmp_path / name, "case", 5)
    first = analyze_sph(
        {"case_dir": name, "backend": "mpi", "procs": 2, "threads": 1, "timeout": 180},
        tmp_path,
    )
    assert first["status"] == "passed", first.get("message")
    last = last_mpi_checkpoint(tmp_path / name, "case")
    assert last is not None and last > 0
    # MPI write guard forbids re-committing an existing checkpoint, so a genuine
    # continuation resumes from the LAST checkpoint and extends the end time.
    deck = tmp_path / name / "input" / "case.in"
    deck.write_text(
        deck.read_text(encoding="utf-8").replace("0.001, 0.0005", "0.002, 0.0005"),
        encoding="utf-8",
    )
    second = analyze_sph(
        {"case_dir": name, "backend": "mpi", "restart": True,
         "checkpoint_interval": 5, "procs": 2, "threads": 1, "timeout": 180},
        tmp_path,
    )
    assert second["ok"], second.get("message")
    assert second["status"] == "passed", second["findings"]
    assert second["restart_step"] == last
    assert second["progress"]["step"] > last  # ran new steps beyond the checkpoint
    assert second["frames"]["last_file"].startswith("s1")  # new output segment
    assert last_mpi_checkpoint(tmp_path / name, "case") > last


@_MPI
def test_mpi_frame_renders_in_viewport(tmp_path):
    name = _free_fluid_case(tmp_path, "free")
    data = analyze_sph(
        {"case_dir": name, "backend": "mpi", "procs": 2, "threads": 1, "timeout": 180},
        tmp_path,
    )
    assert data["status"] == "passed", data.get("message")
    output, rows = read_frame_index(tmp_path / name)
    assert rows and rows[-1]["file"].endswith(".pvtu")
    frame = read_frame_file(output / rows[-1]["file"])
    assert frame["points"].shape == (125, 3)
    assert "Velocity" in frame["vectors"]
    cloud, info = frame_cloud(frame, "velocity")
    assert info["particles"] == 125
    assert cloud is not None


def test_async_job_runs_to_completion(tmp_path):
    manager = SphJobManager(tmp_path)
    started = manager.start(
        {"case": "dam", "study": {"end_time_s": 0.05}, "threads": 4, "timeout": 180}
    )
    assert started["ok"] and started["status"] == "running"
    data = manager.wait(started["job_id"], timeout=180)
    assert data["status"] == "done", data
    assert data["result"]["status"] == "passed", data["result"]["findings"]
    assert data["result"]["frames"]["count"] >= 4


def test_async_job_cancel_stops_the_solver(tmp_path):
    manager = SphJobManager(tmp_path)
    started = manager.start(
        {"case": "dam", "study": {"end_time_s": 0.5}, "threads": 4, "timeout": 300}
    )
    job_id = started["job_id"]
    time.sleep(1.5)  # let the WSL solver start so cancel hits a live process
    cancelled = manager.cancel(job_id)
    assert cancelled["ok"], cancelled
    data = manager.wait(job_id, timeout=60)
    assert data["status"] == "cancelled", data
    assert data["result"]["cancelled"]