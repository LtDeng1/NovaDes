# -*- coding: utf-8 -*-
"""Small synthetic C3D10 meshes and CalculiX .dat text for FEA tests."""
from __future__ import annotations

import numpy as np

from cq_editor.agent.fea.c3d10 import NETGEN_EDGES
from cq_editor.agent.fea.faces import FaceTarget
from cq_editor.agent.fea.netgen_mesh import VolumeMesh

FACE_CORNERS = {
    0: (0, 2, 1),
    1: (0, 1, 3),
    2: (1, 2, 3),
    3: (0, 3, 2),
}


def _mid(a: int, b: int) -> int:
    return 4 + next(
        index
        for index, edge in enumerate(NETGEN_EDGES)
        if set(edge) == {a, b}
    )


def _triangle(corners):
    a, b, c = corners
    return [a, b, c, _mid(b, c), _mid(c, a), _mid(a, b)]


class TinyFaces:
    """Resolves object:tet/face:N without touching OCP."""

    def __init__(self):
        self.targets = {}
        for face_id in range(5):
            ref = face_ref(face_id)
            self.targets[ref] = FaceTarget(
                id=face_id,
                ref=ref,
                short_ref="tet/face:{}".format(face_id + 1),
                object_ref="object:tet",
                object_name="tet",
                surface="PLANE",
                area=0.0,
                center=(0.0, 0.0, 0.0),
                normal=None,
                face=None,
            )

    def resolve(self, reference, where="face"):
        if reference not in self.targets:
            raise ValueError("{} 未找到面引用：{}".format(where, reference))
        return self.targets[reference]


def face_ref(face_id: int) -> str:
    return "object:tet/face:{}".format(face_id + 1)


def tet_mesh() -> VolumeMesh:
    corners = np.array(
        [
            [0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
        ]
    )
    mids = np.array([(corners[i] + corners[j]) / 2.0 for i, j in NETGEN_EDGES])
    boundary = np.array(
        [_triangle(item) for item in FACE_CORNERS.values()],
        dtype=np.int64,
    )
    faces = {item.id: item for item in TinyFaces().targets.values()}
    return VolumeMesh(
        nodes=np.vstack([corners, mids]),
        tets=np.arange(10, dtype=np.int64)[None, :],
        boundary=boundary,
        boundary_face=np.arange(4, dtype=np.int64),
        faces=faces,
        max_h=1.0,
        diagonal=np.sqrt(3.0),
        seconds=0.0,
        part_of=np.zeros(1, dtype=np.int64),
        part_names=("object:tet",),
    )


def synthetic_dat(
    volume: VolumeMesh,
    forces: np.ndarray,
    held: list[tuple[int, int]],
    *,
    displacement: float = 0.01,
    stress: tuple[float, ...] = (100.0, 0.0, 0.0, 0.0, 0.0, 0.0),
) -> str:
    """Builds U/RF/S blocks that balance the given nodal force array."""
    held_nodes = sorted({int(node) for node, _ in held})
    held_set = set(held_nodes)
    lines = [
        " displacements (vx,vy,vz) for set NALL and time  1.000000E+00",
        "",
    ]
    for node in range(len(volume.nodes)):
        value = 0.0 if node in held_set else displacement
        lines.append(
            "{:10d} {:13.6E} {:13.6E} {:13.6E}".format(node + 1, value, 0.0, 0.0)
        )
    free = [node for node in range(len(volume.nodes)) if node not in held_set]
    # CalculiX's RF is the element force K u.  Its sum on the held nodes must
    # equal minus the load on the free nodes, so the support reaction balances.
    reaction_at_held = -forces[free].sum(axis=0)
    lines.extend(["", " forces (fx,fy,fz) for set NHELD and time  1.000000E+00", ""])
    if held_nodes:
        first = held_nodes[0]
        for node in held_nodes:
            reaction = reaction_at_held if node == first else np.zeros(3)
            lines.append(
                "{:10d} {:13.6E} {:13.6E} {:13.6E}".format(
                    node + 1, reaction[0], reaction[1], reaction[2]
                )
            )
    lines.extend(
        [
            "",
            " stresses (elem, integ.pnt.,sxx,syy,szz,sxy,sxz,syz)"
            " for set PART0 and time  1.000000E+00",
            "",
        ]
    )
    for element in range(len(volume.tets)):
        for point in range(1, 5):
            lines.append(
                "{:10d} {:3d} ".format(element + 1, point)
                + " ".join("{:13.6E}".format(value) for value in stress)
            )
    return "\n".join(lines)


__all__ = [
    "FACE_CORNERS",
    "TinyFaces",
    "face_ref",
    "synthetic_dat",
    "tet_mesh",
]