# -*- coding: utf-8 -*-
"""Legacy ASCII VTK frame parsing (the solver's DataOut.f90 layout)."""
from __future__ import annotations

import numpy as np
import pytest

from cq_editor.agent.sph.common import SphError
from cq_editor.agent.sph.vtk_reader import read_vtk_frame

VTK = """# vtk DataFile Version 3.0
SPH Particle Data
ASCII
DATASET UNSTRUCTURED_GRID
POINTS        4 double
 1.000000E-003  2.000000E-003  0.000000E+000
 3.000000E-003  4.000000E-003  0.000000E+000
 5.000000E-003  6.000000E-003  0.000000E+000
 7.000000E-003  8.000000E-003  0.000000E+000
CELLS        4        8
 1 0
 1 1
 1 2
 1 3
CELL_TYPES        4
 1
 1
 1
 1
POINT_DATA        4
VECTORS Velocity double
 1.0 0.0 0.0
 0.0 2.0 0.0
 0.0 0.0 3.0
 1.0 1.0 1.0
SCALARS Pressure double 1
LOOKUP_TABLE default
 10.0
 20.0
 30.0
 40.0
SCALARS BoundaryType int 1
LOOKUP_TABLE default
 0
 0
 1
 1
"""


def _write(tmp_path, text=VTK):
    path = tmp_path / "frame.vtk"
    path.write_text(text, encoding="utf-8")
    return path


def test_points_vectors_and_scalars(tmp_path):
    frame = read_vtk_frame(_write(tmp_path))
    assert frame["points"].shape == (4, 3)
    assert frame["points"][0, 0] == pytest.approx(1e-3)
    assert frame["vectors"]["Velocity"][2, 2] == 3.0
    assert frame["scalars"]["Pressure"].tolist() == [10, 20, 30, 40]
    assert frame["scalars"]["BoundaryType"].tolist() == [0, 0, 1, 1]


def test_wrapped_numeric_lines_are_accepted(tmp_path):
    wrapped = VTK.replace(
        " 1.000000E-003  2.000000E-003  0.000000E+000\n"
        " 3.000000E-003  4.000000E-003  0.000000E+000\n",
        " 1.000000E-003  2.000000E-003  0.000000E+000"
        " 3.000000E-003  4.000000E-003  0.000000E+000\n",
    )
    frame = read_vtk_frame(_write(tmp_path, wrapped))
    assert frame["points"].shape == (4, 3)
    assert frame["points"][1, 1] == pytest.approx(4e-3)


def test_missing_file_is_user_facing(tmp_path):
    with pytest.raises(SphError, match="不存在"):
        read_vtk_frame(tmp_path / "nope.vtk")


def test_binary_vtk_is_refused(tmp_path):
    path = tmp_path / "bin.vtk"
    path.write_text("# vtk DataFile Version 3.0\nx\nBINARY\n", encoding="utf-8")
    with pytest.raises(SphError, match="ASCII"):
        read_vtk_frame(path)


def test_missing_points_block_is_refused(tmp_path):
    text = VTK.replace("POINTS        4 double", "NOT_POINTS 4 double")
    with pytest.raises(SphError, match="POINTS"):
        read_vtk_frame(_write(tmp_path, text))


def test_truncated_numeric_block_is_refused(tmp_path):
    text = VTK.replace(" 7.000000E-003  8.000000E-003  0.000000E+000\n", "")
    with pytest.raises(SphError, match="不完整"):
        read_vtk_frame(_write(tmp_path, text))