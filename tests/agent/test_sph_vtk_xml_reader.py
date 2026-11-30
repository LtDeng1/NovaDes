# -*- coding: utf-8 -*-
"""Synthetic .vtu/.pvtu parsing for the MPI XML VTK reader (unit)."""
from __future__ import annotations

import numpy as np
import pytest

from cq_editor.agent.sph.common import SphError
from cq_editor.agent.sph.vtk_xml_reader import (
    read_mpi_frame,
    read_pvtu_frame,
    read_vtu_piece,
)


def _vtu(name, points, velocity, density, energy, fmt="ascii"):
    flat = " ".join(str(v) for row in points for v in row)
    vel = " ".join(str(v) for row in velocity for v in row)
    den = " ".join(str(v) for v in density)
    ene = " ".join(str(v) for v in energy)
    n = len(points)
    text = (
        '<VTKFile type="UnstructuredGrid"><UnstructuredGrid>'
        '<Piece NumberOfPoints="{n}">'
        '<Points><DataArray NumberOfComponents="3" format="{fmt}">{flat}</DataArray></Points>'
        '<PointData>'
        '<DataArray Name="Velocity" NumberOfComponents="3" format="{fmt}">{vel}</DataArray>'
        '<DataArray Name="Density" NumberOfComponents="1" format="{fmt}">{den}</DataArray>'
        '<DataArray Name="SpecificEnergy" NumberOfComponents="1" format="{fmt}">{ene}</DataArray>'
        '</PointData></Piece></UnstructuredGrid></VTKFile>'
    ).format(n=n, fmt=fmt, flat=flat, vel=vel, den=den, ene=ene)
    path = name
    path.write_text(text, encoding="utf-8")
    return path


def _piece(tmp_path, stem, offset):
    pts = [[offset, 0, 0], [offset + 1, 1, 1]]
    vel = [[1, 0, 0], [0, 2, 0]]
    return _vtu(tmp_path / (stem + ".vtu"), pts, vel, [1000, 1000], [0.5, 0.6])


def test_read_vtu_piece_points_vectors_scalars(tmp_path):
    path = _piece(tmp_path, "p0", 0)
    frame = read_vtu_piece(path)
    assert frame["points"].shape == (2, 3)
    assert frame["vectors"]["Velocity"].shape == (2, 3)
    assert frame["scalars"]["Density"].shape == (2,)
    np.testing.assert_allclose(frame["points"][1], [1, 1, 1])


def test_specific_energy_aliases_to_energy(tmp_path):
    frame = read_vtu_piece(_piece(tmp_path, "p0", 0))
    np.testing.assert_allclose(frame["scalars"]["Energy"], [0.5, 0.6])


def test_read_pvtu_concatenates_pieces(tmp_path):
    _piece(tmp_path, "p0", 0)
    _piece(tmp_path, "p1", 10)
    pvtu = tmp_path / "frame.pvtu"
    pvtu.write_text(
        '<VTKFile type="PUnstructuredGrid"><PUnstructuredGrid>'
        '<Piece Source="p0.vtu"/><Piece Source="p1.vtu"/>'
        '</PUnstructuredGrid></VTKFile>',
        encoding="utf-8",
    )
    frame = read_pvtu_frame(pvtu)
    assert frame["points"].shape == (4, 3)
    np.testing.assert_allclose(frame["points"][2], [10, 0, 0])
    assert frame["vectors"]["Velocity"].shape == (4, 3)
    assert frame["scalars"]["Energy"].shape == (4,)


def test_read_mpi_frame_dispatches_by_suffix(tmp_path):
    vtu = _piece(tmp_path, "p0", 0)
    assert read_mpi_frame(vtu)["points"].shape == (2, 3)
    pvtu = tmp_path / "f.pvtu"
    pvtu.write_text(
        '<VTKFile type="PUnstructuredGrid"><PUnstructuredGrid>'
        '<Piece Source="p0.vtu"/></PUnstructuredGrid></VTKFile>',
        encoding="utf-8",
    )
    assert read_mpi_frame(pvtu)["points"].shape == (2, 3)


def test_read_mpi_frame_rejects_other_suffix(tmp_path):
    path = tmp_path / "f.vtk"
    path.write_text("x", encoding="utf-8")
    with pytest.raises(SphError, match="pvtu"):
        read_mpi_frame(path)


def test_non_ascii_dataarray_is_refused(tmp_path):
    path = _piece(tmp_path, "p0", 0)
    text = path.read_text(encoding="utf-8").replace('format="ascii"', 'format="binary"', 1)
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SphError, match="ASCII"):
        read_vtu_piece(path)


def test_dataarray_length_mismatch_raises(tmp_path):
    path = tmp_path / "bad.vtu"
    path.write_text(
        '<VTKFile type="UnstructuredGrid"><UnstructuredGrid>'
        '<Piece NumberOfPoints="2">'
        '<Points><DataArray NumberOfComponents="3" format="ascii">0 0 0</DataArray></Points>'
        '</Piece></UnstructuredGrid></VTKFile>',
        encoding="utf-8",
    )
    with pytest.raises(SphError, match="长度"):
        read_vtu_piece(path)


def test_missing_file_raises(tmp_path):
    with pytest.raises(SphError, match="不存在"):
        read_vtu_piece(tmp_path / "nope.vtu")


def test_pvtu_without_sources_raises(tmp_path):
    pvtu = tmp_path / "empty.pvtu"
    pvtu.write_text(
        '<VTKFile type="PUnstructuredGrid"><PUnstructuredGrid/></VTKFile>',
        encoding="utf-8",
    )
    with pytest.raises(SphError, match="Source"):
        read_pvtu_frame(pvtu)