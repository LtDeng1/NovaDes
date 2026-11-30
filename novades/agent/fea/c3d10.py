# -*- coding: utf-8 -*-
"""C3D10 connectivity, integration points and netgen's tetrahedron order."""
from __future__ import annotations

from typing import Any

# netgen's mid-edge nodes 4-9 sit on these corner pairs.
NETGEN_EDGES = ((0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3))
# CalculiX's / Abaqus's C3D10 mid-edge nodes 4-9 sit on these corner pairs.
C3D10_EDGES = ((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3))
# The four C3D10 integration points, barycentric (point k nearest corner k).
C3D10_POINTS = tuple(
    tuple(
        0.585410196624968 if k == n else 0.138196601125011
        for k in range(4)
    )
    for n in range(4)
)
SMALLEST_JACOBIAN = 1e-20


def c3d10_elements(nodes: Any, tets: Any) -> Any:
    """Converts netgen (E, 10) tets into C3D10 order, turning negative tets."""
    import numpy as np

    values = np.asarray(tets)
    if values.ndim != 2 or values.shape[1] != 10:
        raise ValueError("CalculiX 的 C3D10 需要 10 节点二次四面体")
    x = np.asarray(nodes)
    a, b, c, d = (x[values[:, k]] for k in range(4))
    turned = np.einsum("ij,ij->i", np.cross(b - a, c - a), d - a) < 0.0
    slot = {pair: 4 + k for k, pair in enumerate(NETGEN_EDGES)}
    out = np.empty_like(values)
    for rows, corners in (
        (~turned, (0, 1, 2, 3)),
        (turned, (0, 2, 1, 3)),
    ):
        out[rows, :4] = values[rows][:, list(corners)]
        for k, (i, j) in enumerate(C3D10_EDGES, start=4):
            out[rows, k] = values[rows][
                :, slot[tuple(sorted((corners[i], corners[j])))]
            ]
    return out


def jacobians(points: Any, edges: Any, at: Any) -> Any:
    """(E, P) Jacobian determinant of each 10-node tet at each barycentric point."""
    import numpy as np

    out = np.empty((len(points), len(at)))
    for p, bary in enumerate(at):
        slope = np.zeros((4, 10))
        for i in range(4):
            slope[i, i] = 4.0 * bary[i] - 1.0
        for n, (i, j) in enumerate(edges, 4):
            slope[i, n], slope[j, n] = 4.0 * bary[j], 4.0 * bary[i]
        out[:, p] = np.linalg.det(
            np.einsum("ka,eki->eai", (slope[1:] - slope[:1]).T, points)
        )
    return out


def straighten_inverted(nodes: Any, tets: Any) -> int:
    """Makes inverted curved tets straight in place; returns how many were changed."""
    import numpy as np

    elements = c3d10_elements(nodes, tets)
    checked = (
        *C3D10_POINTS,
        *(tuple(float(k == n) for k in range(4)) for n in range(4)),
        *(
            tuple(0.5 if k in edge else 0.0 for k in range(4))
            for edge in C3D10_EDGES
        ),
    )
    straightened = np.zeros(len(tets), dtype=bool)
    while True:
        inverted = (
            jacobians(nodes[elements], C3D10_EDGES, checked)
            < SMALLEST_JACOBIAN
        ).any(axis=1)
        if not inverted.any():
            return int(straightened.sum())
        flat = np.flatnonzero(inverted & straightened)
        if flat.size:
            corners = "; ".join(
                "({:.4g}, {:.4g}, {:.4g})".format(*nodes[tets[flat[0], :4]][k])
                for k in range(4)
            )
            raise ValueError(
                "网格中有 {} 个单元的角点不包围体积，首个在 {} mm；"
                "CalculiX 无法求解，请减小 mesh.size_mm".format(flat.size, corners)
            )
        rows = tets[inverted]
        for k, (i, j) in enumerate(NETGEN_EDGES, 4):
            nodes[rows[:, k]] = 0.5 * (nodes[rows[:, i]] + nodes[rows[:, j]])
        straightened |= inverted


__all__ = [
    "C3D10_EDGES",
    "C3D10_POINTS",
    "NETGEN_EDGES",
    "SMALLEST_JACOBIAN",
    "c3d10_elements",
    "jacobians",
    "straighten_inverted",
]