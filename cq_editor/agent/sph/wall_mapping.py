# -*- coding: utf-8 -*-
"""Combine fluid walls, container walls and curved faceting under a budget.

The solver allows at most 8 rigid walls (MaxRigidWalls).  Planar faces map
to single planes; cylindrical faces are faceted into tangent planes with
whatever budget remains.  Container faces use their outward normal as-is
(it points into the cavity/fluid); fluid-solid faces flip it inward.  A
container face only counts when its normal points toward the fluid
centroid, which selects inner faces and rejects the container's exterior.
When a container is present, fluid ``auto`` walls are suppressed so the two
sources do not double-count the same boundary.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from .curved_walls import facet_cylinder
from .walls import _card, _inward, _is_planar


def _toward_fluid(target: Any, centroid_m: np.ndarray, unit_scale: float) -> bool:
    if target.normal is None:
        return False
    # Use a point ON the surface, not the area centroid: a full cylindrical
    # face has its area centroid on the axis, which makes the radial normal
    # perpendicular to (centroid - centroid) and the test degenerate.
    surface = target.face.center()
    point = np.array([surface.X, surface.Y, surface.Z]) * unit_scale
    return float(np.dot(np.array(target.normal), centroid_m - point)) > 0


def _collect(
    face_table: Any, refs: Any, centroid_m: np.ndarray, unit_scale: float,
    flip: bool, toward_only: bool,
):
    planes, curved, unsupported = [], [], []
    if refs == "auto":
        targets = list(face_table.by_id.values())
    elif isinstance(refs, list):
        targets = [face_table.resolve(str(r), "wall") for r in refs]
    else:
        targets = []
    for target in targets:
        if toward_only and not _toward_fluid(target, centroid_m, unit_scale):
            continue
        if _is_planar(target):
            normal = _inward(target.normal) if flip else target.normal
            planes.append((np.array(target.center) * unit_scale, normal, target.short_ref))
        elif str(target.surface).upper() == "CYLINDER":
            curved.append(target)
        else:
            unsupported.append(target.short_ref)
    return planes, curved, unsupported


def map_walls(
    fluid_faces: Any,
    container_faces: Any,
    study: Any,
    centroid_m: np.ndarray,
    unit_scale: float,
) -> tuple[list[str], dict[str, Any]]:
    budget = int(study.wall_facets)
    fluid_walls = study.walls
    if study.container and fluid_walls == "auto":
        fluid_walls = "none"
    planes, curved, unsupported = [], [], []
    if fluid_walls != "none":
        p, c, u = _collect(fluid_faces, fluid_walls, centroid_m, unit_scale, True, False)
        planes += p; curved += c; unsupported += u
    if study.container and container_faces is not None:
        refs = study.container_faces if study.container_faces is not None else "auto"
        p, c, u = _collect(container_faces, refs, centroid_m, unit_scale, False, True)
        planes += p; curved += c; unsupported += u

    cards: list[str] = []
    used: list[str] = []
    truncated = False
    for point, normal, ref in planes:
        if len(used) >= budget:
            truncated = True
            break
        cards.extend(_card(tuple(point), tuple(normal), 1))
        used.append(ref)
    faceted: dict[str, int] = {}
    skipped_curved: list[str] = []
    remaining = budget - len(used)
    if curved and remaining >= 3:
        share = max(3, remaining // len(curved))
        for target in curved:
            if remaining < 3:
                skipped_curved.append(target.short_ref)
                continue
            n = min(share, remaining)
            facet_cards, count = facet_cylinder(
                target.face, n, centroid_m, unit_scale
            )
            cards.extend(facet_cards)
            used.append(target.short_ref)
            faceted[target.short_ref] = count
            remaining -= count
    else:
        skipped_curved.extend(t.short_ref for t in curved)
    info = {
        "wall_count": len(used),
        "walls": used,
        "faceted": faceted,
        "skipped_curved": skipped_curved,
        "unsupported_surfaces": unsupported,
        "wall_budget": budget,
        "wall_truncated": truncated,
    }
    return cards, info


__all__ = ["map_walls"]