# -*- coding: utf-8 -*-
"""Turn a CalculiX displacement/stress printout into checks and a summary."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np

from .c3d10 import C3D10_EDGES, C3D10_POINTS
from .materials import Material
from .netgen_mesh import VolumeMesh
from .post_checks import check_record, face_ids, findings, stress_factor
from .supports import Supports


@dataclass
class Outcome:
    displacement: np.ndarray
    von_mises: np.ndarray
    von_mises_parts: np.ndarray | None
    gauss_max: float
    summary: dict[str, Any]


def _von_mises(stress: np.ndarray) -> np.ndarray:
    xx, yy, zz, xy, xz, yz = (stress[..., k] for k in range(6))
    value = (
        0.5 * ((xx - yy) ** 2 + (yy - zz) ** 2 + (zz - xx) ** 2)
        + 3.0 * (xy * xy + xz * xz + yz * yz)
    )
    return np.sqrt(np.maximum(value, 0.0))


def _corner_extrapolation() -> np.ndarray:
    return np.linalg.inv(np.asarray(C3D10_POINTS))


def _peak_face(volume: VolumeMesh, node: int) -> str:
    rows = np.flatnonzero(
        (np.asarray(volume.boundary) == int(node)).any(axis=1)
    )
    for face_id in np.asarray(volume.boundary_face)[rows]:
        target = volume.faces.get(int(face_id))
        if target is not None:
            return target.ref
    return ""


def _reaction_vectors(
    forces: np.ndarray, rf: np.ndarray, supports: Supports
) -> tuple[list[tuple[float, float, float]], np.ndarray]:
    reaction = np.zeros(3 * len(forces))
    for node, axis in supports.held:
        frame = supports.frames.get(node)
        if frame is None:
            reaction[3 * node + axis] = rf[node, axis] - forces[node, axis]
        else:
            along = np.asarray(frame)[:, axis]
            reaction[3 * node:3 * node + 3] += (
                along @ (rf[node] - forces[node])
            ) * along
    found = []
    for dofs in supports.per_fixture:
        dofs = np.asarray(dofs, dtype=np.int64)
        found.append(
            tuple(
                float(reaction[dofs[dofs % 3 == axis]].sum())
                for axis in range(3)
            )
        )
    total = tuple(float(reaction[axis::3].sum()) for axis in range(3))
    return found, np.asarray(total, dtype=float)


def _round_list(values: Any, digits: int = 4) -> list[float]:
    return [round(float(value), digits) for value in values]


def _part_record(
    index: int,
    material: Material,
    volume: VolumeMesh,
    elements: np.ndarray,
    part_of: np.ndarray,
    field: np.ndarray,
    displacement: np.ndarray,
    gauss: np.ndarray,
    margin: float,
) -> dict[str, Any]:
    rows = part_of == index
    nodes = np.unique(elements[rows])
    peak_node = int(nodes[field[nodes].argmax()])
    move_node = int(nodes[np.linalg.norm(displacement[nodes], axis=1).argmax()])
    peak = float(field[peak_node])
    factor = stress_factor(peak, material)
    return {
        "index": index,
        "material": material.name,
        "yield_mpa": material.yield_strength,
        "max_von_mises_mpa": round(peak, 4),
        "max_von_mises_gauss_mpa": round(float(gauss[rows].max()), 4),
        "max_von_mises_at_mm": _round_list(volume.nodes[peak_node]),
        "peak_face": _peak_face(volume, peak_node),
        "max_displacement_mm": round(
            float(np.linalg.norm(displacement[move_node])), 6
        ),
        "max_displacement_at_mm": _round_list(volume.nodes[move_node]),
        "safety_factor": round(factor, 4) if factor is not None else None,
        "margin": margin,
        "findings": findings(
            peak,
            material,
            margin,
            float(np.linalg.norm(displacement[move_node])),
            volume.diagonal,
            float(gauss[rows].max()),
        ),
    }


def build_outcome(
    volume: VolumeMesh,
    elements: np.ndarray,
    dat: dict[str, Any],
    forces: np.ndarray,
    supports: Supports,
    part_of: np.ndarray,
    materials: Sequence[Material],
    study_checks: Sequence[dict[str, Any]],
    margin: float,
    solver: str,
) -> Outcome:
    """Builds nodal fields, reactions, checks and the public summary."""
    nodes = np.asarray(volume.nodes)
    count = len(nodes)
    if "U" not in dat or "S" not in dat:
        raise ValueError("CalculiX .dat 缺少位移或应力块")
    displacement = np.zeros((count, 3))
    u = np.asarray(dat["U"])
    displacement[u[:, 0].astype(np.int64) - 1] = u[:, 1:4]
    rf = np.zeros((count, 3))
    if "RF" in dat:
        rows = np.asarray(dat["RF"])
        rf[rows[:, 0].astype(np.int64) - 1] = rows[:, 1:4]
    reactions, reaction_total = _reaction_vectors(forces, rf, supports)
    applied = forces.sum(axis=0)
    mismatch = float(np.max(np.abs(applied + reaction_total)))
    if mismatch > 1e-3 * max(1.0, float(np.max(np.abs(applied)))):
        raise ValueError(
            "反力与外力不平衡（差 {:.3g} N），结果不可用".format(mismatch)
        )
    stress = np.full((len(elements), 4, 6), np.nan)
    s = np.asarray(dat["S"])
    stress[s[:, 0].astype(np.int64) - 1, s[:, 1].astype(np.int64) - 1] = s[:, 2:8]
    if np.isnan(stress).any():
        raise ValueError("CalculiX 应力输出缺少单元或积分点")
    at_points = _von_mises(stress)
    corners = np.einsum("ck,tkj->tcj", _corner_extrapolation(), stress)
    mids = np.stack(
        [(corners[:, i] + corners[:, j]) / 2.0 for i, j in C3D10_EDGES],
        axis=1,
    )
    at_nodes = _von_mises(np.concatenate([corners, mids], axis=1))

    def averaged(rows: Any) -> np.ndarray:
        total, seen = np.zeros(count), np.zeros(count)
        np.add.at(total, elements[rows].ravel(), at_nodes[rows].ravel())
        np.add.at(seen, elements[rows].ravel(), 1.0)
        return np.divide(total, seen, out=np.zeros(count), where=seen > 0)

    parts = None
    if len(materials) > 1:
        parts = np.stack(
            [averaged(part_of == index) for index in range(len(materials))]
        )
        field = parts.max(axis=0)
    else:
        field = averaged(slice(None))
    records = [
        _part_record(
            index,
            material,
            volume,
            elements,
            part_of,
            parts[index] if parts is not None else field,
            displacement,
            at_points.max(axis=1),
            margin,
        )
        for index, material in enumerate(materials)
    ]
    weakest = min(
        records,
        key=lambda item: (
            float("inf")
            if item["safety_factor"] is None
            else float(item["safety_factor"])
        ),
    )
    peak_node = int(field.argmax())
    move_node = int(np.linalg.norm(displacement, axis=1).argmax())
    peak = float(field[peak_node])
    move = float(np.linalg.norm(displacement[move_node]))
    peak_where = {
        "part": weakest["index"],
        "at_mm": _round_list(nodes[peak_node]),
        "face": _peak_face(volume, peak_node),
    }
    checks: list[dict[str, Any]] = []
    explicit = [item for item in study_checks if item["kind"] == "displacement"]
    wants_stress = not study_checks or any(
        item["kind"] == "stress" for item in study_checks
    )
    if wants_stress:
        factor = stress_factor(peak, materials[weakest["index"]])
        checks.append(
            check_record(
                "Stress",
                "stress",
                peak,
                materials[weakest["index"]].yield_strength,
                peak_where,
            )
        )
        if factor is not None:
            checks[-1]["safety_factor"] = round(factor, 4)
    for spec in explicit:
        ids = face_ids(volume, spec["faces"])
        rows = (
            np.isin(volume.boundary_face, list(ids))
            if ids
            else np.ones(len(volume.boundary_face), dtype=bool)
        )
        selected = (
            np.unique(np.asarray(volume.boundary)[rows]).tolist()
            if ids
            else list(range(count))
        )
        node = max(selected, key=lambda item: float(np.linalg.norm(displacement[item])))
        checks.append(
            check_record(
                spec["label"],
                "displacement",
                float(np.linalg.norm(displacement[node])),
                float(spec["limit_mm"]),
                {"at_mm": _round_list(nodes[node]), "face": _peak_face(volume, node)},
            )
        )
    issue_list = findings(
        float(weakest["max_von_mises_mpa"]),
        materials[weakest["index"]],
        margin,
        move,
        volume.diagonal,
        float(weakest["max_von_mises_gauss_mpa"]),
    )
    summary = {
        "max_von_mises_mpa": round(peak, 4),
        "max_von_mises_gauss_mpa": round(float(at_points.max()), 4),
        "max_von_mises_at_mm": _round_list(nodes[peak_node]),
        "max_von_mises_face": _peak_face(volume, peak_node),
        "max_displacement_mm": round(move, 6),
        "max_displacement_at_mm": _round_list(nodes[move_node]),
        "yield_mpa": materials[weakest["index"]].yield_strength,
        "safety_factor": weakest["safety_factor"],
        "applied_force_n": _round_list(applied),
        "reaction_force_n": _round_list(reaction_total),
        "reactions": [list(item) for item in reactions],
        "node_count": count,
        "stress_samples": len(s),
        "checks": checks,
        "findings": issue_list,
        "parts": records,
        "weakest_part": weakest["index"],
        "solver": solver,
    }
    return Outcome(
        displacement=displacement,
        von_mises=field,
        von_mises_parts=parts,
        gauss_max=float(at_points.max()),
        summary=summary,
    )


__all__ = ["Outcome", "build_outcome"]