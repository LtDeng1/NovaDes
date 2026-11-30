# -*- coding: utf-8 -*-
"""End-to-end SPH runs through WSL; skipped when the bridge is unavailable.

Requires NOVADES_SPH_ROOT (the src2 tree with release binaries and
examples/dam) and a working WSL default or NOVADES_SPH_WSL_DISTRO.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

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


def _ready() -> bool:
    return bool(find_sph()) and _wsl_ok()


pytestmark = pytest.mark.skipif(not _ready(), reason="需要 WSL 与 SPH 二进制")


def test_existing_dam_case_runs_end_to_end(tmp_path):
    root = Path(os.environ["NOVADES_SPH_ROOT"])
    case = tmp_path / "dam"
    shutil.copytree(root / "examples" / "dam", case)
    data = analyze_sph(
        {"case_dir": str(case), "threads": 4, "timeout": 600}, tmp_path
    )
    assert data["ok"], data.get("message")
    assert data["available"] and data["checked"]
    assert data["status"] == "passed", data["findings"]
    assert data["frames"]["count"] >= 40
    assert data["energy"]["drift_pct"] < 1.0
    assert data["progress"]["step"] > 0
    assert (case / "case" / "frames.csv").is_file()


def test_generated_dam_case_runs_end_to_end(tmp_path):
    data = analyze_sph(
        {
            "case": "dam",
            "study": {"end_time_s": 0.05, "output_interval_s": 0.01},
            "threads": 4,
            "timeout": 300,
        },
        tmp_path,
    )
    assert data["ok"], data.get("message")
    assert data["status"] == "passed", data["findings"]
    assert data["frames"]["count"] >= 4
    assert data["energy"]["found"]
    assert data["run"]["returncode"] == 0


def test_validate_gate_rejects_a_broken_deck(tmp_path):
    case = tmp_path / "broken"
    (case / "input").mkdir(parents=True)
    (case / "config.ini").write_text("'./input/'\n'case.in'\n", encoding="utf-8")
    (case / "input" / "case.in").write_text(
        "%dimension\n2\n%not_a_card\n1\n%end\n", encoding="utf-8"
    )
    data = analyze_sph({"case_dir": str(case), "timeout": 120}, tmp_path)
    assert not data["ok"]
    assert data["error"] == "validate_failed"


def test_real_frame_renders_to_a_coloured_point_cloud(tmp_path):
    from cq_editor.agent.sph.post import read_frames
    from cq_editor.agent.sph.viz import frame_cloud
    from cq_editor.agent.sph.vtk_reader import read_vtk_frame

    data = analyze_sph(
        {
            "case": "dam",
            "study": {"end_time_s": 0.02, "output_interval_s": 0.01},
            "threads": 4,
            "timeout": 300,
        },
        tmp_path,
    )
    assert data["ok"], data.get("message")
    case = tmp_path / data["case_dir"]
    rows = read_frames(case / "case" / "frames.csv")
    assert rows
    frame = read_vtk_frame(case / rows[-1]["file"])
    cloud, info = frame_cloud(frame, "velocity")
    assert info["particles"] == 1250
    assert info["total_particles"] > 1250  # virtual wall particles exist
    assert cloud.GetPoints().VertexNumber() == 1250
    assert cloud.GetPoints().HasVertexColors()
    assert info["value_max"] > 0  # the dam break actually moved