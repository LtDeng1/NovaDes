# -*- coding: utf-8 -*-
"""Fixed faces and frictionless rollers as CalculiX boundary conditions."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

import numpy as np

from .faces import FaceTable
from .netgen_mesh import VolumeMesh
from .study import Fixture

AXIS_TOLERANCE = 1e-6
EDGE_SHARE = 0.2


@dataclass
class Supports:
    held: list[tuple[int, int]]
    per_fixture: list[np.ndarray] = field(default_factory=list)
    frames: dict[int, np.ndarray] = field(default_factory=dict)
    rollers: bool = False

    def local_vector(self, rows: np.ndarray) -> np.ndarray:
        out = np.asarray(rows).copy()
        for node, frame in self.frames.items():
            out[3 * node:3 * node + 3] = frame.T @ out[3 * node:3 * node + 3]
        return out


def _rows_on(volume: VolumeMesh, ids: Iterable[int]) -> np.ndarray:
    wanted = [int(value) for value in ids]
    return np.flatnonzero(np.isin(np.asarray(volume.boundary_face), wanted))


def _facet_normals(points: np.ndarray, triangles: np.ndarray) -> np.ndarray:
    corners = points[triangles[:, :3]]
    return np.cross(
        corners[:, 1] - corners[:, 0],
        corners[:, 2] - corners[:, 0],
    )


def _axes_of(directions: np.ndarray) -> list[int] | None:
    reach = np.linalg.norm(directions @ np.eye(3), axis=0)
    on = np.abs(reach - 1.0) <= AXIS_TOLERANCE
    off = reach <= AXIS_TOLERANCE
    if not np.all(on | off) or int(on.sum()) != len(directions):
        return None
    return [int(k) for k in np.flatnonzero(on)]


def _roller_directions(
    volume: VolumeMesh, roller_ids: list[set[int]]
) -> dict[int, np.ndarray]:
    boundary = np.asarray(volume.boundary)
    boundary_face = np.asarray(volume.boundary_face)
    per_node: dict[int, np.ndarray] = {}
    for ids in roller_ids:
        rows = _rows_on(volume, ids)
        if not len(rows):
            continue
        normal = _facet_normals(volume.nodes, boundary[rows])
        area = np.linalg.norm(normal, axis=1)
        unit = normal / np.where(area > 0, area, 1.0)[:, None]
        outer = area[:, None, None] * unit[:, :, None] * unit[:, None, :]
        for face in sorted({int(value) for value in boundary_face[rows]}):
            mine = boundary_face[rows] == face
            nodes = boundary[rows[mine]]
            unique, inverse = np.unique(nodes.ravel(), return_inverse=True)
            summed = np.zeros((len(unique), 3, 3))
            np.add.at(
                summed,
                inverse,
                np.repeat(outer[mine], nodes.shape[1], axis=0),
            )
            norm = np.zeros(len(unique))
            np.add.at(
                norm,
                inverse,
                np.repeat(area[mine], nodes.shape[1]),
            )
            summed /= np.where(norm > 0, norm, 1.0)[:, None, None]
            for node, matrix in zip(unique.tolist(), summed):
                per_node[node] = per_node.get(node, 0.0) + matrix
    directions: dict[int, np.ndarray] = {}
    for node, matrix in per_node.items():
        values, vectors = np.linalg.eigh(matrix)
        order = np.argsort(values)[::-1]
        values, vectors = values[order], vectors[:, order]
        rank = int((values >= EDGE_SHARE * values[0]).sum()) if values[0] > 0 else 0
        if rank:
            directions[node] = vectors[:, :rank].T
    return directions


def _node_dofs(nodes: np.ndarray) -> np.ndarray:
    values = np.asarray(nodes, dtype=np.int64)
    return (3 * values[:, None] + np.arange(3)).ravel()


def _fixture_normals(
    volume: VolumeMesh, ids: Iterable[int]
) -> tuple[np.ndarray, np.ndarray]:
    rows = _rows_on(volume, ids)
    nodes = np.asarray(volume.boundary)[rows]
    normal = _facet_normals(volume.nodes, nodes)
    unique, inverse = np.unique(nodes.ravel(), return_inverse=True)
    summed = np.zeros((len(unique), 3))
    np.add.at(summed, inverse, np.repeat(normal, nodes.shape[1], axis=0))
    length = np.linalg.norm(summed, axis=1)
    return unique, summed / np.where(length > 0, length, 1.0)[:, None]


def _disjoint(
    volume: VolumeMesh,
    fixtures: Iterable[Fixture],
    per_fixture: list[np.ndarray],
    ids_per: list[set[int]],
) -> list[np.ndarray]:
    """Assigns each shared DOF to the fixture that holds it most."""
    if len(per_fixture) < 2:
        return per_fixture
    size = 3 * len(volume.nodes)
    counts = np.zeros(size, dtype=np.int64)
    for dofs in per_fixture:
        counts[np.unique(dofs)] += 1
    if not (counts > 1).any():
        return per_fixture
    owner = np.full(size, -1, dtype=np.int64)
    best = np.full(size, -1.0)
    for index, (dofs, fixture, ids) in enumerate(
        zip(per_fixture, fixtures, ids_per)
    ):
        dofs = np.unique(dofs)
        if fixture.type == "roller":
            nodes, normals = _fixture_normals(volume, ids)
            share = np.zeros((len(volume.nodes), 3))
            share[nodes] = np.abs(normals)
            hold = share[dofs // 3, dofs % 3]
        else:
            hold = np.ones(len(dofs))
        better = hold > best[dofs] + 1e-9
        owner[dofs[better]] = index
        best[dofs[better]] = hold[better]
    return [
        dofs[owner[dofs] == index]
        for index, dofs in enumerate(per_fixture)
    ]


def _frame(directions: np.ndarray) -> np.ndarray:
    q, _ = np.linalg.qr(
        np.vstack([directions, np.eye(3)]).T,
        mode="complete",
    )
    frame = q[:, :3]
    frame[:, : len(directions)] = directions.T
    frame, _ = np.linalg.qr(frame)
    if np.linalg.det(frame) < 0:
        frame[:, 2] = -frame[:, 2]
    return frame


def supports_of(
    volume: VolumeMesh, fixtures: Iterable[Fixture], faces: FaceTable
) -> Supports:
    """Builds held DOFs, per-fixture DOFs and local frames for rollers."""
    fixtures = tuple(fixtures)
    ids_per = [
        {faces.resolve(ref, "fixture.face").id for ref in fixture.faces}
        for fixture in fixtures
    ]
    on_faces = []
    for fixture, ids in zip(fixtures, ids_per):
        rows = _rows_on(volume, ids)
        if not len(rows):
            raise ValueError(
                "约束面在网格边界上没有三角形：{}".format(
                    ", ".join(fixture.faces)
                )
            )
        nodes = np.unique(np.asarray(volume.boundary)[rows])
        on_faces.append(_node_dofs(nodes))
    per_fixture = _disjoint(volume, fixtures, on_faces, ids_per)
    fixed_dofs = [
        dofs
        for dofs, fixture in zip(on_faces, fixtures)
        if fixture.type == "fixed"
    ]
    fixed = (
        np.unique(np.concatenate(fixed_dofs))
        if fixed_dofs
        else np.zeros(0, dtype=np.int64)
    )
    roller_sets = [
        ids
        for ids, fixture in zip(ids_per, fixtures)
        if fixture.type != "fixed"
    ]
    if not roller_sets:
        return Supports(
            held=[(int(dof) // 3, int(dof) % 3) for dof in fixed],
            per_fixture=per_fixture,
        )

    directions = _roller_directions(volume, roller_sets)
    clamped_nodes = set((fixed // 3).tolist())
    more: list[int] = []
    frames: dict[int, np.ndarray] = {}
    for node, held_dirs in directions.items():
        if node in clamped_nodes:
            continue
        axes = _axes_of(held_dirs)
        if axes is not None:
            more.extend(3 * node + k for k in axes)
            continue
        frame = _frame(held_dirs)
        frames[node] = frame
        more.extend(3 * node + k for k in range(len(held_dirs)))
    fixed = np.unique(np.concatenate([fixed, np.asarray(more, dtype=np.int64)]))
    return Supports(
        held=[(int(dof) // 3, int(dof) % 3) for dof in fixed],
        per_fixture=per_fixture,
        frames=frames,
        rollers=True,
    )


def _unit_modes(points: np.ndarray) -> np.ndarray:
    centre = points.mean(axis=0)
    size = float(np.ptp(points, axis=0).max()) or 1.0
    x = (points - centre) / size
    modes = np.zeros((len(points), 3, 6))
    for k in range(3):
        modes[:, k, k] = 1.0
    modes[:, 1, 3], modes[:, 2, 3] = -x[:, 2], x[:, 1]
    modes[:, 0, 4], modes[:, 2, 4] = x[:, 2], -x[:, 0]
    modes[:, 0, 5], modes[:, 1, 5] = -x[:, 1], x[:, 0]
    return modes.reshape(3 * len(points), 6)


def unheld_motions(volume: VolumeMesh, supports: Supports) -> int:
    if not supports.held:
        return 6
    modes = supports.local_vector(_unit_modes(np.asarray(volume.nodes)))
    flat = np.asarray(
        [3 * int(node) + int(dof) for node, dof in supports.held],
        dtype=np.int64,
    )
    rows = modes[flat]
    values = np.linalg.svd(rows, compute_uv=False)
    rank = int((values > 1e-8 * max(float(values.max()), 1e-300)).sum())
    return 6 - rank


def check_held(volume: VolumeMesh, supports: Supports) -> None:
    loose = unheld_motions(volume, supports)
    if loose:
        raise ValueError(
            "约束没有限制住零件的 {} 个刚体运动；滚支至少需要三个不平行方向，"
            "或增加固定面".format(loose)
        )


__all__ = [
    "AXIS_TOLERANCE",
    "Supports",
    "check_held",
    "supports_of",
    "unheld_motions",
]