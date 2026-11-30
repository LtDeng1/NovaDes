# -*- coding: utf-8 -*-
"""End-to-end P2 geometry runs through WSL; skipped without the bridge.

Requires NOVADES_SPH_ROOT and a working WSL (default or
NOVADES_SPH_WSL_DISTRO), same contract as test_sph_integration.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from build123d import Box, Cylinder

from cq_editor.agent.sph import analyze_sph
from cq_editor.agent.sph.discovery import find_sph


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


def _box_items():
    return [{"name": "water", "shape": Box(100, 100, 100)}]  # mm


def test_box_fill_runs_end_to_end(tmp_path):
    data = analyze_sph(
        {
            "case": "geometry",
            "study": {
                "spacing_m": 0.01, "part": "water",
                "end_time_s": 0.05, "output_interval_s": 0.01,
            },
            "threads": 4, "timeout": 300,
        },
        tmp_path,
        items=_box_items(),
    )
    assert data["ok"], data.get("message")
    assert data["available"] and data["checked"]
    assert data["status"] == "passed", data["findings"]
    assert data["particle_count"] == 1000
    assert data["wall_count"] == 6
    assert data["frames"]["count"] >= 4
    assert data["energy"]["drift_pct"] < 1.0
    assert data["progress"]["percent"] == pytest.approx(100.0)


def test_geometry_frame_renders_a_3d_cloud(tmp_path):
    from cq_editor.agent.sph.post import read_frames
    from cq_editor.agent.sph.viz import frame_cloud
    from cq_editor.agent.sph.vtk_reader import read_vtk_frame

    data = analyze_sph(
        {
            "case": "geometry",
            "study": {
                "spacing_m": 0.01, "part": "water",
                "end_time_s": 0.03, "output_interval_s": 0.01,
            },
            "threads": 4, "timeout": 300,
        },
        tmp_path,
        items=_box_items(),
    )
    assert data["ok"], data.get("message")
    case = tmp_path / data["case_dir"]
    rows = read_frames(case / "case" / "frames.csv")
    assert rows
    frame = read_vtk_frame(case / rows[-1]["file"])
    cloud, info = frame_cloud(frame, "velocity")
    assert info["particles"] == 1000
    assert info["total_particles"] > 1000  # virtual wall particles
    assert cloud.GetPoints().VertexNumber() == 1000
    assert cloud.GetPoints().HasVertexColors()
    # a real 3D fill has extent in z, unlike the 2D dam
    import numpy as np

    assert np.ptp(frame["points"][:, 2]) > 0.05


def test_geometry_without_model_is_invalid(tmp_path):
    data = analyze_sph(
        {"case": "geometry", "study": {"spacing_m": 0.01}}, tmp_path
    )
    assert not data["ok"]
    assert data["error"] == "invalid_case"


def test_geometry_spacing_too_large_is_invalid(tmp_path):
    data = analyze_sph(
        {"case": "geometry", "study": {"spacing_m": 1.0, "part": "water"}},
        tmp_path,
        items=_box_items(),
    )
    assert not data["ok"]
    assert data["error"] == "invalid_case"


def test_material_library_oil_runs(tmp_path):
    data = analyze_sph(
        {
            "case": "geometry",
            "study": {
                "spacing_m": 0.01, "part": "water", "material": "oil",
                "end_time_s": 0.05, "output_interval_s": 0.01,
            },
            "threads": 4, "timeout": 300,
        },
        tmp_path,
        items=_box_items(),
    )
    assert data["ok"], data.get("message")
    assert data["status"] == "passed", data["findings"]
    assert data["material"] == "oil" and data["rho"] == 900.0


def test_planar_container_runs(tmp_path):
    tank = Box(120, 120, 120) - Box(100, 100, 100)
    data = analyze_sph(
        {
            "case": "geometry",
            "study": {
                "spacing_m": 0.02, "part": "fluid", "container": "tank",
                "end_time_s": 0.05, "output_interval_s": 0.01,
            },
            "threads": 4, "timeout": 300,
        },
        tmp_path,
        items=[{"name": "fluid", "shape": Box(90, 90, 90)}, {"name": "tank", "shape": tank}],
    )
    assert data["ok"], data.get("message")
    assert data["status"] == "passed", data["findings"]
    assert data["wall_count"] == 6
    assert data["container"] == "tank"


def test_faceted_cylindrical_container_confines_fluid(tmp_path):
    import numpy as np
    from cq_editor.agent.sph.post import read_frames
    from cq_editor.agent.sph.vtk_reader import read_vtk_frame

    cup = Cylinder(radius=50, height=100) - Cylinder(radius=40, height=100).translate((0, 0, 10))
    fluid = Cylinder(radius=35, height=80).translate((0, 0, -5))
    data = analyze_sph(
        {
            "case": "geometry",
            "study": {
                "spacing_m": 0.01, "part": "fluid", "container": "cup",
                "end_time_s": 0.05, "output_interval_s": 0.01,
            },
            "threads": 4, "timeout": 300,
        },
        tmp_path,
        items=[{"name": "fluid", "shape": fluid}, {"name": "cup", "shape": cup}],
    )
    assert data["ok"], data.get("message")
    assert data["status"] == "passed", data["findings"]
    assert sum(data["faceted"].values()) == 7  # heptagon facet approximation
    case = tmp_path / data["case_dir"]
    rows = read_frames(case / "case" / "frames.csv")
    frame = read_vtk_frame(case / rows[-1]["file"])
    boundary = frame["scalars"]["BoundaryType"]
    fluid_pts = frame["points"][boundary == 0]
    radial = np.hypot(fluid_pts[:, 0], fluid_pts[:, 1])
    # fluid stays inside the R40 cavity; unconfined particles would escape
    assert radial.max() < 0.05


@_MPI
def test_mpi_geometry_deck_runs_free_fluid(tmp_path):
    from cq_editor.agent.sph.frame_io import read_frame_file, read_frame_index
    from cq_editor.agent.sph.viz import frame_cloud

    data = analyze_sph(
        {
            "case": "geometry", "backend": "mpi", "procs": 2, "threads": 1,
            "study": {
                "spacing_m": 0.02, "part": "water", "gravity": [0, 0, 0],
                "end_time_s": 0.001, "output_interval_s": 0.0005,
            },
            "timeout": 180,
        },
        tmp_path,
        items=_box_items(),
    )
    assert data["ok"], data.get("message")
    assert data["status"] == "passed", data["findings"]
    assert data["particle_count"] == 125
    assert data["wall_count"] == 0
    assert data["mpi_walls_dropped"] is True
    assert data["frames"]["last_file"].endswith(".pvtu")
    output, rows = read_frame_index(tmp_path / data["case_dir"])
    frame = read_frame_file(output / rows[-1]["file"])
    cloud, info = frame_cloud(frame, "velocity")
    assert info["particles"] == 125
    assert cloud.GetPoints().VertexNumber() == 125


def test_stl_source_runs_end_to_end(tmp_path):
    import build123d as bd
    from cq_editor.agent.sph.frame_io import read_frame_file, read_frame_index
    from cq_editor.agent.sph.viz import frame_cloud

    bd.export_stl(Box(100, 100, 100), str(tmp_path / "box.stl"))
    data = analyze_sph(
        {
            "case": "geometry", "backend": "cpu", "threads": 4, "timeout": 180,
            "study": {"spacing_m": 0.02, "stl": "box.stl", "gravity": [0, -9.81, 0],
                      "end_time_s": 0.01, "output_interval_s": 0.005},
        },
        tmp_path,
        items=None,
    )
    assert data["ok"], data.get("message")
    assert data["status"] == "passed", data["findings"]
    assert data["stl_source"] is True
    assert data["particle_count"] == 125
    assert data["wall_count"] == 0
    assert data["frames"]["count"] >= 2
    output, rows = read_frame_index(tmp_path / data["case_dir"])
    frame = read_frame_file(output / rows[-1]["file"])
    cloud, info = frame_cloud(frame, "velocity")
    assert info["particles"] == 125
    assert cloud is not None


def test_node_set_anchors_particles_under_gravity(tmp_path):
    import numpy as np
    from cq_editor.agent.sph.frame_io import read_frame_file, read_frame_index

    data = analyze_sph(
        {
            "case": "geometry", "backend": "cpu", "threads": 4, "timeout": 180,
            "study": {"spacing_m": 0.02, "part": "water", "gravity": [0, -9.81, 0],
                      "walls": "none",
                      "end_time_s": 0.02, "output_interval_s": 0.005,
                      "node_sets": [{"name": "anchor",
                                     "region": {"min": [-0.05, -0.05, -0.05],
                                                "max": [0.05, -0.03, 0.05]}}]},
        },
        tmp_path,
        items=_box_items(),
    )
    assert data["ok"], data.get("message")
    assert data["status"] == "passed", data["findings"]
    assert data["constrained_particles"] == 25
    output, rows = read_frame_index(tmp_path / data["case_dir"])
    first = read_frame_file(output / rows[0]["file"])
    last = read_frame_file(output / rows[-1]["file"])
    nid_f = first["scalars"]["NodeId"].astype(int)
    nid_l = last["scalars"]["NodeId"].astype(int)
    pf = first["points"][np.argsort(nid_f)]
    pl = last["points"][np.argsort(nid_l)]
    fixed = pf[:, 1] <= -0.03  # anchored bottom layer
    disp = np.linalg.norm(pl - pf, axis=1)
    assert int(fixed.sum()) == 25
    assert disp[fixed].max() < 1e-9  # anchored particles do not move
    assert disp[~fixed].max() > 1e-4  # free particles fall under gravity