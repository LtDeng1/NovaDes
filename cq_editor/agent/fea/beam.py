# -*- coding: utf-8 -*-
"""Generate a structured-hex CalculiX cantilever deck.

This is deliberately an *equivalent beam* analysis: the part's bounding box is
meshed as a rectangular cantilever.  It is useful for force/deflection trends
and solver integration, not a substitute for meshing the real part.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .calculix import FeaError

DIRECTIONS = {"x": 1, "y": 2, "z": 3}
MAX_ELEMENTS_PER_AXIS = 40


def _positive(name: str, value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise FeaError("{} 必须是数值".format(name)) from exc
    if number <= 0:
        raise FeaError("{} 必须大于 0".format(name))
    return number


def _count(name: str, value: Any) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise FeaError("{} 必须是整数".format(name)) from exc
    if not 1 <= number <= MAX_ELEMENTS_PER_AXIS:
        raise FeaError(
            "{} 必须在 1..{} 之间".format(name, MAX_ELEMENTS_PER_AXIS)
        )
    return number


def _node_id(
    ix: int, iy: int, iz: int, nx: int, ny: int
) -> int:
    return 1 + ix + (nx + 1) * (iy + (ny + 1) * iz)


def generate_cantilever_deck(
    path: str | Path,
    length: float,
    width: float,
    height: float,
    youngs_mpa: float = 210_000.0,
    poisson: float = 0.3,
    load_n: float = 100.0,
    direction: str = "z",
    nx: int = 20,
    ny: int = 4,
    nz: int = 4,
    material: str = "STEEL",
) -> dict[str, Any]:
    """Writes a C3D8 cantilever deck fixed at x=0 with a tip point load."""
    size_x = _positive("length", length)
    size_y = _positive("width", width)
    size_z = _positive("height", height)
    modulus = _positive("youngs_mpa", youngs_mpa)
    ratio = float(poisson)
    if not 0.0 <= ratio < 0.5:
        raise FeaError("poisson 必须在 [0, 0.5) 内")
    load = float(load_n)
    if load == 0:
        raise FeaError("load_n 不能为 0")
    axis = str(direction or "z").lower()
    if axis not in DIRECTIONS:
        raise FeaError("direction 必须是 x/y/z")
    nx = _count("nx", nx)
    ny = _count("ny", ny)
    nz = _count("nz", nz)
    safe_material = "".join(
        ch for ch in str(material or "STEEL").upper() if ch.isalnum() or ch == "_"
    ) or "STEEL"

    nodes: list[tuple[int, float, float, float]] = []
    for iz in range(nz + 1):
        z = -size_z / 2 + size_z * iz / nz
        for iy in range(ny + 1):
            y = -size_y / 2 + size_y * iy / ny
            for ix in range(nx + 1):
                x = size_x * ix / nx
                nodes.append(
                    (_node_id(ix, iy, iz, nx, ny), x, y, z)
                )

    lines = [
        "*HEADING",
        "NovaDes equivalent cantilever beam",
        "*NODE, NSET=NALL",
    ]
    for node_id, x, y, z in nodes:
        lines.append("{}, {:.6f}, {:.6f}, {:.6f}".format(node_id, x, y, z))
    lines.append("*ELEMENT, TYPE=C3D8, ELSET=EALL")
    element_id = 0
    for iz in range(nz):
        for iy in range(ny):
            for ix in range(nx):
                element_id += 1
                corners = [
                    (ix, iy, iz),
                    (ix + 1, iy, iz),
                    (ix + 1, iy + 1, iz),
                    (ix, iy + 1, iz),
                    (ix, iy, iz + 1),
                    (ix + 1, iy, iz + 1),
                    (ix + 1, iy + 1, iz + 1),
                    (ix, iy + 1, iz + 1),
                ]
                ids = [
                    _node_id(cx, cy, cz, nx, ny)
                    for cx, cy, cz in corners
                ]
                lines.append(
                    "{}, {}".format(element_id, ", ".join(str(i) for i in ids))
                )
    fixed = [
        _node_id(0, iy, iz, nx, ny)
        for iz in range(nz + 1)
        for iy in range(ny + 1)
    ]
    lines.append("*NSET, NSET=FIXED")
    for start in range(0, len(fixed), 12):
        lines.append(", ".join(str(value) for value in fixed[start:start + 12]))
    load_node = _node_id(nx, ny // 2, nz // 2, nx, ny)
    lines.extend(
        [
            "*NSET, NSET=LOAD",
            str(load_node),
            "*MATERIAL, NAME={}".format(safe_material),
            "*ELASTIC",
            "{:.6f}, {:.6f}".format(modulus, ratio),
            "*SOLID SECTION, ELSET=EALL, MATERIAL={}".format(safe_material),
            "*STEP, NAME=NOVADES-STATIC",
            "*STATIC",
            "1.0, 1.0",
            "*BOUNDARY",
            "FIXED, 1, 3, 0.0",
            "*CLOAD",
            "{}, {}, {:.6f}".format(load_node, DIRECTIONS[axis], load),
            "*NODE PRINT, NSET=NALL",
            "U",
            "*EL PRINT, ELSET=EALL",
            "S",
            "*END STEP",
        ]
    )
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(lines) + "\n", encoding="ascii")
    except OSError as exc:
        raise FeaError("写入 CalculiX 输入文件失败：{}".format(exc)) from exc
    return {
        "path": str(target),
        "nodes": len(nodes),
        "elements": element_id,
        "fixed_nodes": len(fixed),
        "load_node": load_node,
        "direction": axis,
        "length": size_x,
        "width": size_y,
        "height": size_z,
        "youngs_mpa": modulus,
        "poisson": ratio,
        "load_n": load,
    }


__all__ = ["DIRECTIONS", "generate_cantilever_deck"]