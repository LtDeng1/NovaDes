# -*- coding: utf-8 -*-
"""CAD solid -> SPH particle lattice (BRep-native, no mesh round-trip).

The solver only accepts explicit ``point`` enumeration, so the front-end
fills the fluid volume with a Cartesian lattice and keeps the interior
points.  NovaDes holds the exact BRep solid, so classification uses
``BRepClass3d_SolidClassifier`` directly -- watertightness and orientation
are guaranteed by the kernel, unlike an STL re-import.  Model coordinates
are millimetres; the solver works in SI, so points are scaled to metres.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from .common import SphError, is_cancelled

# Safety cap on lattice candidates before classification (memory guard,
# mirrors the prepost voxel cell budget).  ~2M points is a few hundred MB.
MAX_CANDIDATES = 2_000_000


def particle_mass(rho: float, spacing_m: float, dimension: int) -> float:
    """rho * dx^d -- the per-particle mass the solver expects (SI)."""
    return float(rho) * float(spacing_m) ** int(dimension)


def _bbox_mm(solid: Any) -> tuple[np.ndarray, np.ndarray]:
    box = solid.bounding_box()
    return (
        np.array([box.min.X, box.min.Y, box.min.Z], dtype=float),
        np.array([box.max.X, box.max.Y, box.max.Z], dtype=float),
    )


def _lattice(lo: np.ndarray, hi: np.ndarray, dx: float, shrink: float):
    """Interior-offset Cartesian grid covering [lo, hi] (millimetres)."""
    start = lo + shrink * dx
    span = np.maximum(hi - start, 0.0)
    counts = np.floor(span / dx).astype(int) + 1
    axes = [start[a] + np.arange(counts[a]) * dx for a in range(3)]
    grid = np.meshgrid(*axes, indexing="ij")
    return np.column_stack([g.ravel() for g in grid])


def fill_shape(
    shape: Any,
    spacing_m: float,
    *,
    unit_scale: float = 1e-3,
    shrink: float = 0.5,
    cancel: Any = None,
    max_candidates: int = MAX_CANDIDATES,
) -> np.ndarray:
    """Returns (N, 3) interior particle positions in metres.

    ``shape`` is a build123d solid/compound; ``spacing_m`` is the particle
    spacing in metres; ``unit_scale`` converts model units to metres
    (default 1e-3 for mm).  ``shrink`` offsets the lattice inward by a
    fraction of the spacing so particles sit clear of the boundary.
    """
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_IN
    from OCP.gp import gp_Pnt

    if spacing_m <= 0 or not np.isfinite(spacing_m):
        raise SphError("spacing_m 必须是正的有限数值")
    if unit_scale <= 0:
        raise SphError("unit_scale 必须是正数")
    solids = shape.solids()
    if not solids:
        raise SphError("几何中没有实体；SPH 粒子需要封闭实体体积")
    dx_mm = float(spacing_m) / float(unit_scale)
    kept: list[np.ndarray] = []
    total = 0
    for solid in solids:
        lo, hi = _bbox_mm(solid)
        candidates = _lattice(lo, hi, dx_mm, shrink)
        total += len(candidates)
        if total > max_candidates:
            raise SphError(
                "晶格候选规模过大（>{}）；请增大 spacing_m".format(max_candidates)
            )
        classifier = BRepClass3d_SolidClassifier(solid.wrapped)
        inside = np.zeros(len(candidates), dtype=bool)
        for index, point in enumerate(candidates):
            if index % 4096 == 0 and is_cancelled(cancel):
                raise SphError("粒子生成已取消")
            classifier.Perform(gp_Pnt(*point), 1e-7)
            inside[index] = classifier.State() == TopAbs_IN
        kept.append(candidates[inside])
    if not kept or sum(len(block) for block in kept) == 0:
        raise SphError(
            "spacing_m 相对几何过大，未生成任何内部粒子；请减小 spacing_m"
        )
    points_mm = np.vstack(kept)
    return points_mm * float(unit_scale)


__all__ = ["MAX_CANDIDATES", "fill_shape", "particle_mass"]