# -*- coding: utf-8 -*-
"""Approximate a cylindrical CAD face with planar rigid-wall facets.

The solver's ``%rigid_wall`` is a plane and is capped at 8 walls total
(MaxRigidWalls), so an exact curved boundary is not representable.  A
cylindrical face is approximated by N tangent planes (a circumscribed
polygon); each plane uses extent 0 so the fluid is confined to the
intersection of the inward half-spaces.  Normals are oriented toward the
fluid centroid, which handles both cavity (inner) and outer faces.  This is
a coarse approximation -- reported as such, not an exact curved BC.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np


def _cylinder_frame(face: Any):
    from OCP.BRepAdaptor import BRepAdaptor_Surface

    adaptor = BRepAdaptor_Surface(face.wrapped)
    cylinder = adaptor.Cylinder()
    axis = cylinder.Position()
    location = np.array([
        axis.Location().X(), axis.Location().Y(), axis.Location().Z()
    ])
    direction = np.array([
        axis.Direction().X(), axis.Direction().Y(), axis.Direction().Z()
    ])
    x_dir = np.array([
        axis.XDirection().X(), axis.XDirection().Y(), axis.XDirection().Z()
    ])
    y_dir = np.array([
        axis.YDirection().X(), axis.YDirection().Y(), axis.YDirection().Z()
    ])
    u0, u1 = adaptor.FirstUParameter(), adaptor.LastUParameter()
    v0, v1 = adaptor.FirstVParameter(), adaptor.LastVParameter()
    return cylinder.Radius(), location, direction, x_dir, y_dir, (u0, u1), (v0, v1)


def _fmt(values) -> str:
    return ", ".join("{:.10g}".format(float(value)) for value in values)


def facet_cylinder(
    face: Any,
    budget: int,
    centroid_m: np.ndarray,
    unit_scale: float,
    part_id: int = 1,
) -> tuple[list[str], int]:
    """Facets one cylindrical face into <=budget tangent planes (metres)."""
    if budget < 1:
        return [], 0
    radius, loc, direction, x_dir, y_dir, (u0, u1), (v0, v1) = _cylinder_frame(face)
    n = max(3, budget) if budget >= 3 else budget
    span = u1 - u0
    v_mid = 0.5 * (v0 + v1)
    cards: list[str] = []
    for k in range(n):
        theta = u0 + (k + 0.5) * span / n
        radial = math.cos(theta) * x_dir + math.sin(theta) * y_dir
        point_mm = loc + v_mid * direction + radius * radial
        point_m = point_mm * unit_scale
        toward = centroid_m - point_m
        normal = radial if float(np.dot(radial, toward)) > 0 else -radial
        cards.extend([
            "%rigid_wall",
            "1, {}, 0.0, {}, {}".format(part_id, _fmt(point_m), _fmt(normal)),
            "%rigid_wall_extent", "0",
        ])
    return cards, n


__all__ = ["facet_cylinder"]