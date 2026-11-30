# -*- coding: utf-8 -*-
"""External STL -> closed solid -> particle fill (unit)."""
from __future__ import annotations

import build123d as bd
import pytest

from cq_editor.agent.sph.common import SphError
from cq_editor.agent.sph.particles import fill_shape
from cq_editor.agent.sph.stl_source import load_stl_solid


def _box_stl(tmp_path, name="box.stl"):
    path = tmp_path / name
    bd.export_stl(bd.Box(100, 100, 100), str(path))
    return path


def test_load_stl_solid_is_closed_solid(tmp_path):
    solid = load_stl_solid(_box_stl(tmp_path))
    assert len(solid.solids()) == 1


def test_stl_solid_fills_particles(tmp_path):
    solid = load_stl_solid(_box_stl(tmp_path))
    points = fill_shape(solid, 0.02)
    assert points.shape == (125, 3)
    # 100 mm cube at 20 mm spacing, interior offset -> 5 per axis
    assert points.min() > -0.05 and points.max() < 0.05


def test_load_stl_missing_file_raises(tmp_path):
    with pytest.raises(SphError, match="不存在"):
        load_stl_solid(tmp_path / "nope.stl")


def test_load_stl_open_mesh_raises(tmp_path):
    path = tmp_path / "open.stl"
    bd.export_stl(bd.Box(100, 100, 100).faces()[0], str(path))
    with pytest.raises(SphError, match="STL"):
        load_stl_solid(path)


def test_load_stl_invalid_file_raises(tmp_path):
    path = tmp_path / "bad.stl"
    path.write_text("this is not an STL mesh", encoding="utf-8")
    with pytest.raises(SphError, match="STL"):
        load_stl_solid(path)