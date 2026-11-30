# -*- coding: utf-8 -*-
"""End-to-end solid strength-model runs through WSL; skipped without bridge.

Requires NOVADES_SPH_ROOT and a working WSL (default or
NOVADES_SPH_WSL_DISTRO), same contract as test_sph_geometry_integration.
Proves the constitutive model is active via the solid-only output scalars
VonMises (stress) and Epeff (effective plastic strain).
"""
from __future__ import annotations

import subprocess

import numpy as np
import pytest
from build123d import Box

from cq_editor.agent.sph import analyze_sph
from cq_editor.agent.sph.discovery import find_sph
from cq_editor.agent.sph.frame_io import read_frame_file, read_frame_index


def _wsl_ok() -> bool:
    try:
        result = subprocess.run(
            ["wsl.exe", "-l", "-q"], capture_output=True, timeout=20
        )
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


pytestmark = pytest.mark.skipif(
    not (bool(find_sph()) and _wsl_ok()), reason="需要 WSL 与 SPH 二进制"
)
_MPI = pytest.mark.skipif(not bool(find_sph(backend="mpi")), reason="需要 MPI 二进制")


def _cube_items():
    return [{"name": "cube", "shape": Box(20, 20, 20)}]  # mm -> 125 particles


def _solid_study(solid, vel, **kw):
    base = {
        "spacing_m": 0.004, "solid": solid, "gravity": [0, 0, 0],
        "end_time_s": 2e-4, "output_interval_s": 5e-5, "dt_scale": 0.2,
        "initial_velocity": vel,
        "node_sets": [{"name": "anchor",
                       "region": {"min": [-1, -1, -1], "max": [1, -0.006, 1]}}],
    }
    base.update(kw)
    return base


def _run(tmp_path, study, **opts):
    options = {"case": "geometry", "backend": "cpu", "threads": 4,
               "timeout": 300, "study": study}
    options.update(opts)
    return analyze_sph(options, tmp_path, items=_cube_items())


def _last_scalars(tmp_path, data):
    output, rows = read_frame_index(tmp_path / data["case_dir"])
    frame = read_frame_file(output / rows[-1]["file"])
    return frame["scalars"]


def test_elastic_solid_impact_conserves_energy(tmp_path):
    data = _run(tmp_path, _solid_study("elastic_steel", [0, -50, 0]))
    assert data["ok"], data.get("message")
    assert data["available"] and data["checked"]
    assert data["status"] == "passed", data["findings"]
    assert data["solid"] == "elastic_steel"
    assert data["solid_model"] == "plastic_kinematic"
    assert data["particle_count"] == 125
    assert data["wall_count"] == 0  # free body, no rigid walls
    assert data["energy"]["drift_pct"] < 1.0
    sc = _last_scalars(tmp_path, data)
    assert float(np.max(sc["VonMises"])) > 1e6  # elastic stress is active
    assert float(np.max(sc["Epeff"])) == 0.0  # sigma_y=1e30 -> no plasticity
    assert float(np.max(sc["Damage"])) == 0.0


def test_johnson_cook_solid_accumulates_plastic_strain(tmp_path):
    data = _run(tmp_path, _solid_study("steel_4340", [0, -200, 0]))
    assert data["ok"], data.get("message")
    assert data["status"] == "passed", data["findings"]
    assert data["solid"] == "steel_4340"
    assert data["solid_model"] == "johnson_cook"
    assert data["energy"]["drift_pct"] < 1.0
    sc = _last_scalars(tmp_path, data)
    assert float(np.max(sc["VonMises"])) > 1e8  # reaches yield stress
    assert float(np.max(sc["Epeff"])) > 0.01  # accumulated plastic strain
    assert float(np.max(sc["Damage"])) == 0.0  # damage_flag=0 by default


def test_solid_overrides_change_density(tmp_path):
    data = _run(tmp_path, _solid_study(
        "elastic_aluminum", [0, -30, 0], solid_overrides={"rho": 2800.0}))
    assert data["ok"], data.get("message")
    assert data["status"] == "passed", data["findings"]
    assert data["rho"] == 2800.0
    assert data["solid_model"] == "plastic_kinematic"


def test_solid_stl_source_runs(tmp_path):
    import build123d as bd

    bd.export_stl(Box(20, 20, 20), str(tmp_path / "cube.stl"))
    study = _solid_study("steel_4340", [0, -200, 0], stl="cube.stl")
    data = analyze_sph(
        {"case": "geometry", "backend": "cpu", "threads": 4, "timeout": 300,
         "study": study},
        tmp_path, items=None,
    )
    assert data["ok"], data.get("message")
    assert data["status"] == "passed", data["findings"]
    assert data["stl_source"] is True
    assert data["solid_model"] == "johnson_cook"
    assert data["particle_count"] == 125
    sc = _last_scalars(tmp_path, data)
    assert float(np.max(sc["Epeff"])) > 0.01


@_MPI
def test_mpi_solid_free_body_runs(tmp_path):
    study = _solid_study("steel_4340", [0, -200, 0])
    study.pop("node_sets")  # free body, no anchors
    data = analyze_sph(
        {"case": "geometry", "backend": "mpi", "procs": 2, "threads": 1,
         "timeout": 180, "study": study},
        tmp_path, items=_cube_items(),
    )
    assert data["ok"], data.get("message")
    assert data["status"] == "passed", data["findings"]
    assert data["particle_count"] == 125
    assert data["wall_count"] == 0
    assert data["frames"]["last_file"].endswith(".pvtu")


@_MPI
def test_mpi_solid_drops_node_set_boundaries(tmp_path):
    # MPI streaming input rejects %node_set / %boundary_* (DataIn_Dispatch);
    # the deck must drop them and flag it rather than crash.
    data = analyze_sph(
        {"case": "geometry", "backend": "mpi", "procs": 2, "threads": 1,
         "timeout": 180, "study": _solid_study("steel_4340", [0, -200, 0])},
        tmp_path, items=_cube_items(),
    )
    assert data["ok"], data.get("message")
    assert data["status"] == "passed", data["findings"]
    assert data["mpi_boundaries_dropped"] is True
    assert data["constrained_particles"] == 0
    assert data["node_set_count"] == 0