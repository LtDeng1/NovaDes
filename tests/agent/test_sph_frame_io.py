# -*- coding: utf-8 -*-
"""Output-dir resolution and frame index/file dispatch (unit)."""
from __future__ import annotations

import pytest

from cq_editor.agent.sph.common import SphError
from cq_editor.agent.sph.frame_io import (
    read_frame_file,
    read_frame_index,
    resolve_output_dir,
)

_SERIAL_CSV = (
    "step,physical_time,file,particles,segment_id\n"
    "2,0.0005,s0output_2.vtk,125,0\n"
    "4,0.001,s0output_4.vtk,125,0\n"
)
_MPI_CSV = (
    "step,physical_time,file,particles,segment_id,process_id\n"
    "5,0.0005,s0output_5.pvtu,125,0,-1\n"
    "5,0.0005,s0output_5_rank_0.vtu,60,0,0\n"
    "10,0.001,s1output_10.pvtu,125,1,-1\n"
    "10,0.001,s1output_10_rank_0.vtu,60,1,0\n"
)


def test_resolve_output_dir_direct(tmp_path):
    (tmp_path / "frames.csv").write_text(_SERIAL_CSV, encoding="utf-8")
    assert resolve_output_dir(tmp_path) == tmp_path


def test_resolve_output_dir_subdir(tmp_path):
    out = tmp_path / "case"
    out.mkdir()
    (out / "frames.csv").write_text(_SERIAL_CSV, encoding="utf-8")
    assert resolve_output_dir(tmp_path) == out


def test_resolve_output_dir_missing_raises(tmp_path):
    with pytest.raises(SphError, match="frames.csv"):
        resolve_output_dir(tmp_path)


def test_read_frame_index_serial_rows(tmp_path):
    (tmp_path / "frames.csv").write_text(_SERIAL_CSV, encoding="utf-8")
    output, rows = read_frame_index(tmp_path)
    assert output == tmp_path
    assert [r["file"] for r in rows] == ["s0output_2.vtk", "s0output_4.vtk"]


def test_read_frame_index_mpi_latest_segment_aggregate(tmp_path):
    (tmp_path / "frames.csv").write_text(_MPI_CSV, encoding="utf-8")
    output, rows = read_frame_index(tmp_path)
    assert output == tmp_path
    # only the latest segment's aggregate (.pvtu) row, not per-rank pieces
    assert [r["file"] for r in rows] == ["s1output_10.pvtu"]
    assert rows[0]["segment_id"] == 1


def test_read_frame_file_dispatches_vtu(tmp_path):
    path = tmp_path / "p.vtu"
    path.write_text(
        '<VTKFile type="UnstructuredGrid"><UnstructuredGrid>'
        '<Piece NumberOfPoints="1">'
        '<Points><DataArray NumberOfComponents="3" format="ascii">1 2 3</DataArray></Points>'
        '</Piece></UnstructuredGrid></VTKFile>',
        encoding="utf-8",
    )
    frame = read_frame_file(path)
    assert frame["points"].shape == (1, 3)


def test_read_frame_file_dispatches_legacy_vtk(tmp_path):
    path = tmp_path / "p.vtk"
    path.write_text(
        "# vtk DataFile Version 3.0\nsph\nASCII\nDATASET UNSTRUCTURED_GRID\n"
        "POINTS 2 float\n0 0 0\n1 1 1\n"
        "POINT_DATA 2\nVECTORS Velocity float\n1 0 0\n0 2 0\n",
        encoding="utf-8",
    )
    frame = read_frame_file(path)
    assert frame["points"].shape == (2, 3)
    assert frame["vectors"]["Velocity"].shape == (2, 3)


def test_serial_subdir_prefix_normalised(tmp_path):
    # Real serial layout: frames.csv lives in <case>/case/ and its file column
    # is "case/output_*.vtk" (relative to the case dir, not the output dir).
    out = tmp_path / "case"
    out.mkdir()
    vtk = out / "output_0_0.vtk"
    vtk.write_text(
        "# vtk DataFile Version 3.0\nsph\nASCII\nDATASET UNSTRUCTURED_GRID\n"
        "POINTS 1 float\n0 0 0\n",
        encoding="utf-8",
    )
    (out / "frames.csv").write_text(
        "step,physical_time,file,particles,segment_id\n"
        "0,0,case/output_0_0.vtk,1,0\n",
        encoding="utf-8",
    )
    output, rows = read_frame_index(tmp_path)
    assert output == out
    assert rows[0]["file"] == "output_0_0.vtk"  # normalised, no double "case/"
    frame = read_frame_file(output / rows[0]["file"])
    assert frame["points"].shape == (1, 3)