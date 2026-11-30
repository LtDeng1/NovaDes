# -*- coding: utf-8 -*-
"""Write a C3D10 CalculiX deck for a part or a bonded assembly."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np

from .materials import Material

_REAL = "{:.12e}"


@dataclass(frozen=True)
class SurfaceBlock:
    name: str
    rows: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class Tie:
    name: str
    slave: str
    master: str
    tolerance: float


def _lines(values: Iterable[int], per_line: int = 10):
    values = [str(value) for value in values]
    for start in range(0, len(values), per_line):
        yield ", ".join(values[start:start + per_line])


def _safe_name(value: str) -> str:
    text = "".join(
        ch for ch in str(value or "MAT").upper() if ch.isalnum() or ch == "_"
    )
    return text or "MAT"


def write_deck(
    path: str | Path,
    nodes: np.ndarray,
    elements: np.ndarray,
    part_of: np.ndarray,
    materials: Sequence[Material],
    held: Iterable[tuple[int, int]],
    frames: dict[int, np.ndarray],
    forces: np.ndarray,
    *,
    surfaces: Iterable[SurfaceBlock] = (),
    ties: Iterable[Tie] = (),
) -> dict[str, int]:
    """Writes one linear-static step and returns basic counts."""
    nodes = np.asarray(nodes, dtype=float)
    elements = np.asarray(elements, dtype=np.int64)
    part_of = np.asarray(part_of, dtype=np.int64)
    forces = np.array(forces, dtype=float, copy=True)
    surfaces = tuple(surfaces)
    ties = tuple(ties)
    if len(elements) == 0:
        raise ValueError("没有单元可写入 CalculiX")
    if len(part_of) != len(elements):
        raise ValueError("part_of 与 elements 数量不一致")
    out = ["** NovaDes linear static", "*NODE, NSET=NALL"]
    out.extend(
        "{}, {}, {}, {}".format(
            index + 1, _REAL.format(x), _REAL.format(y), _REAL.format(z)
        )
        for index, (x, y, z) in enumerate(nodes.tolist())
    )
    sets: list[str] = []
    for part_index, material in enumerate(materials):
        rows = np.flatnonzero(part_of == part_index)
        if not len(rows):
            continue
        name = "PART{}".format(part_index)
        sets.append(name)
        out.append("*ELEMENT, TYPE=C3D10, ELSET={}".format(name))
        out.extend(
            "{}, {}".format(
                element + 1, ", ".join(str(node + 1) for node in elements[element])
            )
            for element in rows.tolist()
        )
        material_name = _safe_name("MATERIAL{}".format(part_index))
        out.extend(
            [
                "*MATERIAL, NAME={}".format(material_name),
                "*ELASTIC",
                "{}, {}".format(_REAL.format(material.E), _REAL.format(material.nu)),
                "*SOLID SECTION, ELSET={}, MATERIAL={}".format(
                    name, material_name
                ),
            ]
        )
    held_pairs = sorted({(int(node), int(axis)) for node, axis in held})
    held_nodes = sorted({node for node, _ in held_pairs})
    if held_nodes:
        out.append("*NSET, NSET=NHELD")
        out.extend(_lines(node + 1 for node in held_nodes))
    for node in sorted(frames):
        frame = np.asarray(frames[node], dtype=float)
        out.extend(
            [
                "*NSET, NSET=T{}".format(node + 1),
                str(node + 1),
                "*TRANSFORM, NSET=T{}, TYPE=R".format(node + 1),
                ", ".join(_REAL.format(value) for value in (*frame[:, 0], *frame[:, 1])),
            ]
        )
    for surface in surfaces:
        out.append(
            "*SURFACE, NAME={}, TYPE=ELEMENT".format(surface.name)
        )
        out.extend(
            "{}, S{}".format(element + 1, face)
            for element, face in surface.rows
        )
    for tie in ties:
        out.extend(
            [
                "*TIE, NAME={}, POSITION TOLERANCE={}, ADJUST=YES".format(
                    tie.name, _REAL.format(tie.tolerance)
                ),
                "{}, {}".format(tie.slave, tie.master),
            ]
        )
    out.extend(["*STEP, NAME=NOVADES-STATIC", "*STATIC", "1.0, 1.0"])
    if held_pairs:
        out.append("*BOUNDARY")
        out.extend(
            "{}, {}, {}, 0.".format(node + 1, axis + 1, axis + 1)
            for node, axis in held_pairs
        )
    for node, frame in frames.items():
        forces[node] = np.asarray(frame).T @ forces[node]
    loaded = np.argwhere(forces != 0.0)
    if len(loaded):
        out.append("*CLOAD")
        out.extend(
            "{}, {}, {}".format(
                node + 1, axis + 1, _REAL.format(forces[node, axis])
            )
            for node, axis in loaded.tolist()
        )
    out.extend(
        [
            "*NODE PRINT, NSET=NALL, GLOBAL=YES",
            "U",
        ]
    )
    if held_nodes:
        out.extend(
            [
                "*NODE PRINT, NSET=NHELD, TOTALS=NO, GLOBAL=YES",
                "RF",
            ]
        )
    for name in sets:
        out.extend(["*EL PRINT, ELSET={}".format(name), "S"])
    out.extend(["*END STEP", ""])
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(out), encoding="ascii")
    except OSError as exc:
        raise ValueError("写入 CalculiX 输入文件失败：{}".format(exc)) from exc
    return {
        "nodes": len(nodes),
        "elements": len(elements),
        "parts": len(sets),
        "surfaces": sum(len(item.rows) for item in surfaces),
        "ties": len(ties),
    }


__all__ = ["SurfaceBlock", "Tie", "write_deck"]