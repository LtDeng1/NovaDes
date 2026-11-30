# -*- coding: utf-8 -*-
"""Parser for the MPI solver's XML VTK frames (.vtu pieces, .pvtu index).

DataOut_MPI writes inline ASCII ``DataArray`` blocks (format="ascii", no
appended/binary data).  A ``.pvtu`` lists per-rank ``Piece Source`` files that
partition the particles without overlap (GhostLevel=0), so a full frame is the
concatenation of its pieces.  The result uses the same frame dict as the legacy
ASCII reader (points/vectors/scalars) so :mod:`viz` renders it unchanged;
``SpecificEnergy`` is aliased to ``Energy`` for the shared field palette.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import numpy as np

from .common import SphError


def _array_values(elem: ET.Element, count: int, components: int) -> np.ndarray:
    fmt = elem.get("format", "ascii")
    if fmt != "ascii":
        raise SphError(
            "只支持 ASCII 的 XML VTK DataArray（format={}）；二进制/appended 未接入".format(fmt)
        )
    tokens = (elem.text or "").split()
    try:
        values = np.asarray([float(token) for token in tokens], dtype=float)
    except ValueError as exc:
        raise SphError("XML VTK DataArray 含非数值：{}".format(exc)) from exc
    expected = count * components
    if values.size != expected:
        raise SphError(
            "XML VTK DataArray 长度 {} 与期望 {} 不符".format(values.size, expected)
        )
    return values.reshape(count, components)


def _alias_energy(scalars: dict[str, np.ndarray]) -> None:
    if "SpecificEnergy" in scalars and "Energy" not in scalars:
        scalars["Energy"] = scalars["SpecificEnergy"]


def read_vtu_piece(path: str | Path) -> dict[str, Any]:
    """Reads one .vtu piece: points (n,3), vectors and scalars by name."""
    target = Path(path)
    if not target.is_file():
        raise SphError("VTU 帧文件不存在：{}".format(path))
    try:
        piece = ET.parse(target).getroot().find(".//Piece")
    except ET.ParseError as exc:
        raise SphError("VTU XML 解析失败：{}".format(exc)) from exc
    if piece is None:
        raise SphError("VTU 缺少 Piece：{}".format(target.name))
    count = int(piece.get("NumberOfPoints", "0"))
    points_elem = piece.find("Points/DataArray")
    if points_elem is None:
        raise SphError("VTU 缺少 Points：{}".format(target.name))
    points = _array_values(points_elem, count, int(points_elem.get("NumberOfComponents", "3")))
    vectors: dict[str, np.ndarray] = {}
    scalars: dict[str, np.ndarray] = {}
    point_data = piece.find("PointData")
    if point_data is not None:
        for arr in point_data.findall("DataArray"):
            name = arr.get("Name") or ""
            components = int(arr.get("NumberOfComponents", "1"))
            values = _array_values(arr, count, components)
            if components == 3:
                vectors[name] = values
            elif components == 1:
                scalars[name] = values[:, 0]
            else:
                scalars[name] = values
    _alias_energy(scalars)
    return {"points": points, "vectors": vectors, "scalars": scalars}


def _concatenate(frames: list[dict[str, Any]]) -> dict[str, Any]:
    points = np.concatenate([f["points"] for f in frames], axis=0)
    vectors: dict[str, np.ndarray] = {}
    scalars: dict[str, np.ndarray] = {}
    try:
        for name in set().union(*[set(f["vectors"]) for f in frames]):
            vectors[name] = np.concatenate([f["vectors"][name] for f in frames], axis=0)
        for name in set().union(*[set(f["scalars"]) for f in frames]):
            scalars[name] = np.concatenate([f["scalars"][name] for f in frames], axis=0)
    except KeyError as exc:
        raise SphError("PVTU 各分片场不一致：缺少 {}".format(exc)) from exc
    _alias_energy(scalars)
    return {"points": points, "vectors": vectors, "scalars": scalars}


def read_pvtu_frame(path: str | Path) -> dict[str, Any]:
    """Reads a .pvtu index and concatenates its per-rank .vtu pieces."""
    target = Path(path)
    if not target.is_file():
        raise SphError("PVTU 帧文件不存在：{}".format(path))
    try:
        root = ET.parse(target).getroot()
    except ET.ParseError as exc:
        raise SphError("PVTU XML 解析失败：{}".format(exc)) from exc
    sources = [p.get("Source") for p in root.findall(".//Piece") if p.get("Source")]
    if not sources:
        raise SphError("PVTU 没有 Piece Source：{}".format(target.name))
    frames = [read_vtu_piece(target.parent / source) for source in sources]
    return _concatenate(frames)


def read_mpi_frame(path: str | Path) -> dict[str, Any]:
    """Dispatches by suffix: .pvtu (parallel) or .vtu (single piece)."""
    suffix = Path(path).suffix.lower()
    if suffix == ".pvtu":
        return read_pvtu_frame(path)
    if suffix == ".vtu":
        return read_vtu_piece(path)
    raise SphError("不是 MPI XML 帧（.pvtu/.vtu）：{}".format(path))


__all__ = ["read_mpi_frame", "read_pvtu_frame", "read_vtu_piece"]