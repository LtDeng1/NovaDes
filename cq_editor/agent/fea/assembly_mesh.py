# -*- coding: utf-8 -*-
"""Combine per-part meshes and build CalculiX *TIE surfaces."""
from __future__ import annotations

from typing import Iterable, Sequence

import numpy as np

from .c3d10 import c3d10_elements
from .deck import SurfaceBlock, Tie
from .faces import FaceTable
from .netgen_mesh import MeshError, VolumeMesh
from .study import Connection

# C3D10's four triangular faces: three corners, three mid-edge nodes, S number.
_FACES = (
    (0, 1, 2, 4, 5, 6, 1),
    (0, 3, 1, 7, 8, 4, 2),
    (1, 3, 2, 8, 9, 5, 3),
    (2, 3, 0, 9, 7, 6, 4),
)


def combine(
    meshes: Sequence[VolumeMesh], object_refs: Sequence[str]
) -> VolumeMesh:
    """Concatenates parts into one mesh, keeping global node and face ids."""
    if not meshes:
        raise MeshError("没有可组合的零件网格")
    nodes, tets, boundary, boundary_face, part_of = [], [], [], [], []
    faces: dict = {}
    node_offset = 0
    for index, mesh in enumerate(meshes):
        nodes.append(np.asarray(mesh.nodes))
        tets.append(np.asarray(mesh.tets) + node_offset)
        boundary.append(np.asarray(mesh.boundary) + node_offset)
        boundary_face.append(np.asarray(mesh.boundary_face))
        part_of.append(np.full(len(mesh.tets), index, dtype=np.int64))
        faces.update(mesh.faces)
        node_offset += len(mesh.nodes)
    all_nodes = np.concatenate(nodes)
    extent = all_nodes.max(axis=0) - all_nodes.min(axis=0)
    return VolumeMesh(
        nodes=all_nodes,
        tets=np.concatenate(tets),
        boundary=np.concatenate(boundary),
        boundary_face=np.concatenate(boundary_face),
        faces=faces,
        max_h=max(mesh.max_h for mesh in meshes),
        diagonal=float(np.linalg.norm(extent)),
        seconds=sum(mesh.seconds for mesh in meshes),
        straightened=sum(mesh.straightened for mesh in meshes),
        domains=len(meshes),
        part_of=np.concatenate(part_of),
        part_names=tuple(object_refs),
    )


def _face_lookup(mesh: VolumeMesh) -> dict[tuple[int, ...], tuple[int, int]]:
    elements = c3d10_elements(mesh.nodes, mesh.tets)
    lookup: dict[tuple[int, ...], tuple[int, int]] = {}
    for element, row in enumerate(elements):
        for *local, number in _FACES:
            key = tuple(sorted(int(row[index]) for index in local))
            lookup.setdefault(key, (element, number))
    return lookup


def _rows_for_faces(
    mesh: VolumeMesh, face_ids: Iterable[int], lookup: dict
) -> tuple[tuple[int, int], ...]:
    wanted = {int(value) for value in face_ids}
    rows = np.flatnonzero(np.isin(np.asarray(mesh.boundary_face), list(wanted)))
    found: set[tuple[int, int]] = set()
    for row in np.asarray(mesh.boundary)[rows]:
        key = tuple(sorted(int(value) for value in row))
        hit = lookup.get(key)
        if hit is None:
            raise MeshError("边界三角形无法对应到 C3D10 单元面")
        found.add(hit)
    return tuple(sorted(found))


def _part_index(faces: FaceTable, value: str, where: str) -> int:
    chosen = faces.resolve_object(value, where)
    for index, item in enumerate(faces.objects):
        if item["ref"] == chosen["ref"]:
            return index
    raise ValueError("{} 未找到零件：{}".format(where, value))


def tie_blocks(
    mesh: VolumeMesh,
    connections: Sequence[Connection],
    faces: FaceTable,
    tolerance_mm: float,
) -> tuple[list[SurfaceBlock], list[Tie]]:
    """Builds one slave/master surface pair per explicit bonded connection."""
    lookup = _face_lookup(mesh)
    surfaces: list[SurfaceBlock] = []
    ties: list[Tie] = []
    for index, connection in enumerate(connections):
        part_a = _part_index(faces, connection.a, "connection.a")
        part_b = _part_index(faces, connection.b, "connection.b")
        if part_a == part_b:
            raise ValueError("连接两边是同一个零件：{}".format(connection.a))
        targets_a = [
            faces.resolve(ref, "connections[{}].faces_a".format(index))
            for ref in connection.faces_a
        ]
        targets_b = [
            faces.resolve(ref, "connections[{}].faces_b".format(index))
            for ref in connection.faces_b
        ]
        ids_a = {target.id for target in targets_a}
        ids_b = {target.id for target in targets_b}
        if any(target.object_ref != faces.objects[part_a]["ref"] for target in targets_a):
            raise ValueError("faces_a 不属于连接的第一个零件")
        if any(target.object_ref != faces.objects[part_b]["ref"] for target in targets_b):
            raise ValueError("faces_b 不属于连接的第二个零件")
        rows_a = _rows_for_faces(mesh, ids_a, lookup)
        rows_b = _rows_for_faces(mesh, ids_b, lookup)
        if not rows_a or not rows_b:
            raise ValueError(
                "绑定 {} / {} 没有可用的接触面单元".format(
                    connection.a, connection.b
                )
            )
        name_a = "S{}A".format(index)
        name_b = "S{}B".format(index)
        if len(rows_a) >= len(rows_b):
            slave, master = name_a, name_b
        else:
            slave, master = name_b, name_a
        surfaces.append(SurfaceBlock(name_a, rows_a))
        surfaces.append(SurfaceBlock(name_b, rows_b))
        ties.append(
            Tie(
                name="TIE{}".format(index),
                slave=slave,
                master=master,
                tolerance=float(tolerance_mm),
            )
        )
    return surfaces, ties


def check_connected(
    mesh: VolumeMesh,
    fixtures: Iterable,
    connections: Sequence[Connection],
    faces: FaceTable,
) -> None:
    """Refuses a part with no bonded path to a fixed part."""
    count = len(mesh.part_names)
    roots = list(range(count))

    def find(value: int) -> int:
        while roots[value] != value:
            roots[value] = roots[roots[value]]
            value = roots[value]
        return value

    for connection in connections:
        a = _part_index(faces, connection.a, "connection.a")
        b = _part_index(faces, connection.b, "connection.b")
        roots[find(a)] = find(b)
    fixed: set[int] = set()
    for fixture in fixtures:
        for ref in fixture.faces:
            target = faces.resolve(ref, "fixture.face")
            fixed.add(_part_index(faces, target.object_ref, "fixture"))
    if not fixed:
        raise ValueError("装配体至少需要一个固定面所在的零件")
    fixed_roots = {find(index) for index in fixed}
    loose = [
        mesh.part_names[index]
        for index in range(count)
        if find(index) not in fixed_roots
    ]
    if loose:
        raise ValueError(
            "这些零件没有通过绑定连接到固定零件：{}".format(", ".join(loose))
        )


__all__ = ["check_connected", "combine", "tie_blocks"]