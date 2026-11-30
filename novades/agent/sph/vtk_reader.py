# -*- coding: utf-8 -*-
"""Parser for the solver's legacy ASCII VTK 3.0 particle frames.

DataOut.f90 writes DATASET UNSTRUCTURED_GRID with POINTS, vertex CELLS,
CELL_TYPES and POINT_DATA carrying VECTORS/SCALARS fields.  The parser is a
token stream so any line wrapping is accepted; only ASCII VTK is supported
(MPI's XML VTU/PVTU is handled by :mod:`vtk_xml_reader`).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from .common import SphError


_KEYWORDS = {
    "POINTS", "CELLS", "CELL_TYPES", "POINT_DATA", "VECTORS", "SCALARS",
    "LOOKUP_TABLE", "DATASET", "FIELD", "METADATA",
}


def _take_floats(
    lines: list[str], start: int, count: int
) -> tuple[np.ndarray, int]:
    """Consumes exactly ``count`` numeric tokens from subsequent lines.

    A keyword line inside a numeric block means the block was truncated;
    it must not be swallowed as data.
    """
    tokens: list[float] = []
    index = start
    while len(tokens) < count and index < len(lines):
        parts = lines[index].split()
        index += 1
        if not parts:
            continue
        if parts[0].upper() in _KEYWORDS:
            raise SphError(
                "VTK 数值块不完整：需要 {} 个数值，遇到关键字 {}".format(
                    count, parts[0]
                )
            )
        try:
            tokens.extend(float(part) for part in parts)
        except ValueError as exc:
            raise SphError(
                "VTK 数值块含非数值行：{}".format(lines[index - 1][:80])
            ) from exc
    if len(tokens) < count:
        raise SphError("VTK 数值块不完整：需要 {} 个数值".format(count))
    return np.asarray(tokens[:count], dtype=float), index


def read_vtk_frame(path: str | Path) -> dict[str, Any]:
    """Reads one frame: points (n,3), vectors and scalars by field name."""
    target = Path(path)
    if not target.is_file():
        raise SphError("VTK 帧文件不存在：{}".format(path))
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    if not any(line.strip() == "ASCII" for line in lines[:6]):
        raise SphError("只支持 ASCII 格式的 VTK 帧：{}".format(target.name))
    points = None
    vectors: dict[str, np.ndarray] = {}
    scalars: dict[str, np.ndarray] = {}
    data_count = 0
    index = 0
    while index < len(lines):
        parts = lines[index].split()
        if not parts:
            index += 1
            continue
        key = parts[0]
        if key == "POINTS":
            count = int(parts[1])
            values, index = _take_floats(lines, index + 1, count * 3)
            points = values.reshape(count, 3)
        elif key == "POINT_DATA":
            data_count = int(parts[1])
            index += 1
        elif key == "VECTORS":
            name = parts[1]
            values, index = _take_floats(lines, index + 1, data_count * 3)
            vectors[name] = values.reshape(data_count, 3)
        elif key == "SCALARS":
            name = parts[1]
            components = int(parts[3]) if len(parts) > 3 else 1
            index += 1
            if index < len(lines):
                head = lines[index].split()
                if head and head[0] == "LOOKUP_TABLE":
                    index += 1
            values, index = _take_floats(
                lines, index, data_count * components
            )
            scalars[name] = (
                values if components == 1 else values.reshape(data_count, components)
            )
        elif key == "CELLS":
            _, index = _take_floats(lines, index + 1, int(parts[2]))
        elif key == "CELL_TYPES":
            _, index = _take_floats(lines, index + 1, int(parts[1]))
        else:
            index += 1
    if points is None:
        raise SphError("VTK 帧缺少 POINTS 块：{}".format(target.name))
    return {"points": points, "vectors": vectors, "scalars": scalars}


__all__ = ["read_vtk_frame"]