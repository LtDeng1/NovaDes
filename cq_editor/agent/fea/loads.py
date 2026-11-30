# -*- coding: utf-8 -*-
"""Face forces, pressures and body loads as consistent nodal forces."""
from __future__ import annotations

from typing import Iterable

import numpy as np

from .faces import FaceTable
from .netgen_mesh import VolumeMesh
from .study import Load

GRAVITY_MM_S2 = 9806.65
_A1, _B1, _W1 = 0.445948490915965, 0.091576213509771, 0.111690794839005
_A2, _B2, _W2 = 0.108103018168070, 0.816847572980459, 0.054975871827661
_TRIANGLE_POINTS = (
    (_A1, _A1),
    (1 - 2 * _A1, _A1),
    (_A1, 1 - 2 * _A1),
    (_B1, _B1),
    (1 - 2 * _B1, _B1),
    (_B1, 1 - 2 * _B1),
)
_TRIANGLE_WEIGHTS = (_W1,) * 3 + (_W2,) * 3


def _surface_quadrature(points: np.ndarray, triangles: np.ndarray):
    """Weights (B, P, 6) and normals (B, P, 3) on six-node triangles."""
    c0, c1, c2, m12, m02, m01 = (
        points[triangles[:, k]] for k in range(6)
    )
    weights, normals = [], []
    for (xi, eta), weight in zip(_TRIANGLE_POINTS, _TRIANGLE_WEIGHTS):
        l0, l1, l2 = 1.0 - xi - eta, xi, eta
        shape = np.array(
            [
                l0 * (2 * l0 - 1),
                l1 * (2 * l1 - 1),
                l2 * (2 * l2 - 1),
                4 * l1 * l2,
                4 * l0 * l2,
                4 * l0 * l1,
            ]
        )
        d_xi = (
            (-(4 * l0 - 1)) * c0
            + (4 * l1 - 1) * c1
            + 4 * l2 * m12
            - 4 * l2 * m02
            + 4 * (l0 - l1) * m01
        )
        d_eta = (
            (-(4 * l0 - 1)) * c0
            + (4 * l2 - 1) * c2
            + 4 * l1 * m12
            + 4 * (l0 - l2) * m02
            - 4 * l1 * m01
        )
        jacobian = np.cross(d_xi, d_eta)
        area = np.linalg.norm(jacobian, axis=1)
        weights.append(weight * area[:, None] * shape[None, :])
        normals.append(jacobian / np.where(area > 0, area, 1.0)[:, None])
    return np.stack(weights, axis=1), np.stack(normals, axis=1)


def _rows_for(volume: VolumeMesh, ids: Iterable[int]) -> np.ndarray:
    return np.flatnonzero(
        np.isin(np.asarray(volume.boundary_face), [int(v) for v in ids])
    )


def _face_force(
    volume: VolumeMesh,
    load: Load,
    ids: set[int],
) -> np.ndarray:
    rows = _rows_for(volume, ids)
    if not len(rows):
        raise ValueError(
            "载荷面在网格边界上没有三角形：{}".format(", ".join(load.faces))
        )
    weights, normals = _surface_quadrature(
        np.asarray(volume.nodes), np.asarray(volume.boundary)[rows]
    )
    if load.type == "force":
        area = float(weights.sum())
        if area <= 0:
            raise ValueError("载荷面面积为零")
        traction = np.asarray(load.vector, dtype=float) / area
        per_node = weights.sum(axis=1)[:, :, None] * traction
    else:
        per_node = -float(load.pressure) * np.einsum(
            "bpi,bpk->bik", weights, normals
        )
    forces = np.zeros((len(volume.nodes), 3))
    np.add.at(forces, np.asarray(volume.boundary)[rows].ravel(), per_node.reshape(-1, 3))
    return forces


def _element_volumes(volume: VolumeMesh) -> np.ndarray:
    corners = np.asarray(volume.nodes)[np.asarray(volume.tets)[:, :4]]
    a, b, c, d = (corners[:, k] for k in range(4))
    return np.abs(
        np.einsum("ij,ij->i", np.cross(b - a, c - a), d - a)
    ) / 6.0


def _body_forces(
    volume: VolumeMesh,
    accelerations: list[tuple[float, float, float]],
    density_of_element: np.ndarray,
) -> np.ndarray:
    total = np.sum(np.asarray(accelerations, dtype=float), axis=0) * GRAVITY_MM_S2
    forces = np.zeros((len(volume.nodes), 3))
    if not np.any(total):
        return forces
    mass = _element_volumes(volume) * np.asarray(density_of_element)
    per_node = mass[:, None] / 10.0
    np.add.at(
        forces,
        np.asarray(volume.tets).ravel(),
        (per_node[:, :, None] * total).reshape(-1, 3),
    )
    return forces


def nodal_forces(
    volume: VolumeMesh,
    loads: Iterable[Load],
    faces: FaceTable,
    density_of_element: np.ndarray,
) -> np.ndarray:
    """All loads as an (N, 3) nodal force array in N."""
    forces = np.zeros((len(volume.nodes), 3))
    body: list[tuple[float, float, float]] = []
    for load in loads:
        if load.body:
            body.append(
                tuple(-value for value in load.vector)
                if load.type == "acceleration"
                else load.vector
            )
            continue
        ids = {faces.resolve(ref, "load.face").id for ref in load.faces}
        forces += _face_force(volume, load, ids)
    if body:
        if np.any(np.asarray(density_of_element) <= 0):
            raise ValueError("重力/加速度载荷需要材料密度大于 0")
        forces += _body_forces(volume, body, density_of_element)
    return forces


__all__ = ["GRAVITY_MM_S2", "nodal_forces"]