# -*- coding: utf-8 -*-
"""frames.csv and energy-history parsing, checks and findings."""
from __future__ import annotations

import pytest

from cq_editor.agent.sph.post import build_summary, read_energy, read_frames

FRAMES = (
    "# schema=1\n"
    "run_id,segment_id,step,physical_time,stage_id,process_id,file,particles\n"
    "run-1,0,0, 0.0000000000000000E+000,0,0,case/output_0_0.vtk,2027\n"
    "run-1,0,100, 1.0000000000000000E-001,0,0,case/output_0_100.vtk,2027\n"
)
ENERGY = (
    "step time active_particles mass kinetic_energy internal_energy "
    "potential_energy total_energy\n"
    "0  0.000000000000000E+00  1250  4.263230514526367E+01  0  0  "
    "6.106011962890625E+01  6.106011962890625E+01\n"
    "100  1.000000000000000E-01  1250  4.263230514526367E+01  50 -7  "
    "18  6.106072998046875E+01\n"
)


def _case(tmp_path, frames=FRAMES, energy=ENERGY):
    directory = tmp_path / "case"
    directory.mkdir()
    if frames is not None:
        (directory / "frames.csv").write_text(frames, encoding="utf-8")
    if energy is not None:
        (directory / "case_energy_history.log").write_text(energy, encoding="utf-8")
    return directory


def test_frames_parse_fortran_floats(tmp_path):
    rows = read_frames(_case(tmp_path) / "frames.csv")
    assert len(rows) == 2
    assert rows[0]["physical_time"] == 0.0
    assert rows[1]["physical_time"] == pytest.approx(0.1)
    assert rows[1]["file"] == "case/output_0_100.vtk"
    assert rows[1]["particles"] == 2027


def test_energy_drift_uses_full_precision_history(tmp_path):
    energy = read_energy(_case(tmp_path) / "case_energy_history.log")
    assert energy["found"] and energy["rows"] == 2
    assert energy["drift_pct"] == pytest.approx(0.001, abs=0.0005)
    assert energy["last"]["active"] == 1250


def test_summary_passes_a_conserved_run(tmp_path):
    summary = build_summary(_case(tmp_path))
    assert summary["frames"]["count"] == 2
    assert summary["frames"]["last_time"] == pytest.approx(0.1)
    kinds = {item["kind"]: item["status"] for item in summary["checks"]}
    assert kinds["energy_drift"] == "passes"
    assert kinds["frames"] == "passes"
    assert summary["findings"] == []


def test_drift_over_limit_fails(tmp_path):
    energy = ENERGY.replace("6.106072998046875E+01", "7.000000000000000E+01")
    summary = build_summary(_case(tmp_path, energy=energy))
    drift = next(c for c in summary["checks"] if c["kind"] == "energy_drift")
    assert drift["status"] == "fails"
    assert any(f["code"] == "energy_drift_exceeded" for f in summary["findings"])


def test_custom_check_limit_is_honoured(tmp_path):
    summary = build_summary(
        _case(tmp_path), checks=[{"kind": "energy_drift", "limit_pct": 0.0001}]
    )
    drift = next(c for c in summary["checks"] if c["kind"] == "energy_drift")
    assert drift["limit"] == 0.0001
    assert drift["status"] == "fails"


def test_missing_outputs_are_errors_not_passes(tmp_path):
    summary = build_summary(_case(tmp_path, frames=None, energy=None))
    codes = {f["code"] for f in summary["findings"]}
    assert "no_frames" in codes and "no_energy_history" in codes
    assert summary["frames"]["count"] == 0


def test_particle_loss_is_a_warning(tmp_path):
    energy = ENERGY.replace("1.000000000000000E-01  1250", "1.000000000000000E-01  1200")
    summary = build_summary(_case(tmp_path, energy=energy))
    assert any(
        f["code"] == "particle_count_changed" and f["severity"] == "warning"
        for f in summary["findings"]
    )


def test_zero_initial_but_energy_gained_is_real_drift(tmp_path):
    # total starts at 0 but ends at 61 J: energy appeared, so the drift is
    # real (relative to the active energy scale), not "unmeasurable".
    energy = (
        "step time active_particles mass kinetic_energy internal_energy "
        "potential_energy total_energy\n"
        "0  0.0  1250  42.6  0  0  0  0.000000000000000E+00\n"
        "100  0.1  1250  42.6  50 -7  18  6.106072998046875E+01\n"
    )
    result = read_energy(_case(tmp_path, energy=energy) / "case_energy_history.log")
    assert result["found"] and result["drift_pct"] == pytest.approx(100.0, abs=0.1)


def test_static_run_has_no_measurable_drift(tmp_path):
    energy = (
        "step time active_particles mass kinetic_energy internal_energy "
        "potential_energy total_energy\n"
        "0  0.0  1250  42.6  0  0  0  0\n"
        "100  0.1  1250  42.6  0  0  0  0\n"
    )
    result = read_energy(_case(tmp_path, energy=energy) / "case_energy_history.log")
    assert result["found"] and result["drift_pct"] is None


def test_conserved_near_zero_total_uses_energy_scale(tmp_path):
    # A body centred on the gravity origin: KE and PE cancel so total ~ 0
    # throughout, but the active energy scale is ~0.12 J.  Conservation is
    # excellent; the old first-row-relative metric reported a false 100%.
    energy = (
        "step time active_particles mass kinetic_energy internal_energy "
        "potential_energy total_energy\n"
        "0  0.0  1000  1.0  0  0  0  3.49e-10\n"
        "50  0.025  1000  1.0  0.03  0  -0.03  -1.3e-08\n"
        "100  0.05  1000  1.0  0.12  0  -0.12  0.0\n"
    )
    directory = _case(tmp_path, energy=energy)
    result = read_energy(directory / "case_energy_history.log")
    assert result["energy_scale"] == pytest.approx(0.12)
    assert result["drift_pct"] < 0.001
    summary = build_summary(directory)
    drift = next(c for c in summary["checks"] if c["kind"] == "energy_drift")
    assert drift["status"] == "passes"