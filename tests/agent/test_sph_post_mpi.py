# -*- coding: utf-8 -*-
"""MPI distributed-output parsing (unit, synthetic frames/energy)."""
from __future__ import annotations

import pytest

from cq_editor.agent.sph.post_mpi import (
    build_summary_mpi,
    read_mpi_energy,
    read_mpi_frames,
)

_FRAMES = """# schema=1
run_id,segment_id,step,physical_time,stage_id,process_id,file,particles
mpi-run,0,0,0.0,0,-1,s0output_0.pvtu,100
mpi-run,0,0,0.0,0,0,s0output_0_0.vtu,50
mpi-run,0,0,0.0,0,1,s0output_1_0.vtu,50
mpi-run,0,1,0.001,0,-1,s0output_1.pvtu,100
mpi-run,1,0,0.0,0,-1,s1output_0.pvtu,100
mpi-run,1,1,0.001,0,-1,s1output_1.pvtu,100
"""
_ENERGY_S0 = """step,time,mass,px,py,pz,kinetic,internal,total
0,0.0,1,0,0,0,100,0,100
1,0.001,1,0,0,0,100,0,100
"""
_ENERGY_S1 = """step,time,mass,px,py,pz,kinetic,internal,total
0,0.0,1,0,0,0,100,0,100
1,0.001,1,0,0,0,101,0,101
"""


def _output(tmp_path):
    (tmp_path / "frames.csv").write_text(_FRAMES, encoding="utf-8")
    (tmp_path / "s0mpi_energy.csv").write_text(_ENERGY_S0, encoding="utf-8")
    (tmp_path / "s1mpi_energy.csv").write_text(_ENERGY_S1, encoding="utf-8")
    return tmp_path


def test_frames_filter_aggregate_and_latest_segment(tmp_path):
    rows = read_mpi_frames(_output(tmp_path))
    assert len(rows) == 2  # segment 1 aggregate rows only
    assert all(r["file"].startswith("s1output_") for r in rows)
    assert all(r["particles"] == 100 for r in rows)


def test_frames_empty_when_missing(tmp_path):
    assert read_mpi_frames(tmp_path) == []


def test_energy_uses_latest_segment_and_drift(tmp_path):
    energy = read_mpi_energy(_output(tmp_path))
    assert energy["found"] and energy["rows"] == 2
    assert energy["first"]["total"] == 100.0
    assert energy["last"]["total"] == 101.0
    assert energy["drift_pct"] == pytest.approx(1.0 / 101.0 * 100.0, rel=1e-6)
    assert energy["potential_energy_bookkept"] is False


def test_energy_missing(tmp_path):
    assert read_mpi_energy(tmp_path)["found"] is False


def test_summary_passes_with_info_note(tmp_path):
    summary = build_summary_mpi(_output(tmp_path), "case")
    assert summary["frames"]["count"] == 2
    assert summary["frames"]["last_file"] == "s1output_1.pvtu"
    codes = {f["code"] for f in summary["findings"]}
    assert "mpi_energy_no_potential" in codes
    assert "no_frames" not in codes
    drift_check = next(c for c in summary["checks"] if c["kind"] == "energy_drift")
    assert drift_check["status"] == "passes"


def test_summary_no_frames_is_error(tmp_path):
    (tmp_path / "s0mpi_energy.csv").write_text(_ENERGY_S0, encoding="utf-8")
    summary = build_summary_mpi(tmp_path, "case")
    assert summary["frames"]["count"] == 0
    assert any(f["code"] == "no_frames" for f in summary["findings"])