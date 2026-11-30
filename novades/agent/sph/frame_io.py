# -*- coding: utf-8 -*-
"""Unified SPH frame index + file reading for the viewport.

Resolves the solver output directory (the ``frames.csv`` may sit directly in
the given dir or in a ``<name>/`` subdir), picks the right frame index for the
backend (MPI aggregate ``.pvtu`` rows of the latest segment vs serial rows),
and dispatches frame parsing to the legacy ASCII or XML VTK reader.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .common import SphError
from .post import read_frames
from .post_mpi import read_mpi_frames
from .vtk_reader import read_vtk_frame
from .vtk_xml_reader import read_mpi_frame


def resolve_output_dir(case_dir: str | Path) -> Path:
    """The directory holding frames.csv (case_dir itself or a <name> subdir)."""
    case = Path(case_dir)
    if (case / "frames.csv").is_file():
        return case
    if case.is_dir():
        for sub in sorted(case.iterdir()):
            if sub.is_dir() and (sub / "frames.csv").is_file():
                return sub
    raise SphError("算例没有输出帧索引 frames.csv：{}".format(case_dir))


def _output_relative(output: Path, raw: str) -> str:
    """Normalises a frames.csv ``file`` entry to be relative to ``output``.

    The serial solver writes ``<name>/output_*.vtk`` (relative to the case
    dir, i.e. ``output.parent``) while MPI writes ``s<seg>output_*.pvtu``
    (relative to ``output`` itself); the actual files always sit directly in
    ``output``.  Resolve against either base so the viewport joins correctly.
    """
    path = Path(raw)
    for base in (output, output.parent):
        candidate = base / path
        if candidate.is_file():
            try:
                return candidate.resolve().relative_to(output.resolve()).as_posix()
            except ValueError:
                return path.name
    if (output / path.name).is_file():
        return path.name
    return raw


def read_frame_index(case_dir: str | Path) -> tuple[Path, list[dict[str, Any]]]:
    """Returns (output_dir, frame rows); MPI uses latest-segment aggregate rows.

    Row ``file`` entries are normalised relative to ``output_dir`` so callers
    can join ``output / row["file"]`` for both serial and MPI layouts.
    """
    output = resolve_output_dir(case_dir)
    rows = read_frames(output / "frames.csv")
    if any(str(row["file"]).lower().endswith(".pvtu") for row in rows):
        rows = read_mpi_frames(output)
    for row in rows:
        row["file"] = _output_relative(output, str(row["file"]))
    return output, rows


def read_frame_file(path: str | Path) -> dict[str, Any]:
    """Parses one frame file: legacy .vtk or MPI .pvtu/.vtu."""
    suffix = Path(path).suffix.lower()
    if suffix in (".pvtu", ".vtu"):
        return read_mpi_frame(path)
    return read_vtk_frame(path)


__all__ = ["read_frame_file", "read_frame_index", "resolve_output_dir"]