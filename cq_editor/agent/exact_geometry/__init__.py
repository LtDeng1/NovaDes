# -*- coding: utf-8 -*-
"""Exact geometry queries, split from the cheap metrics in ``geometry``."""
from __future__ import annotations

from .checks import (
    boundary_edges,
    free_edges,
    is_sound,
    self_intersections,
    topology_errors,
)
from .queries import (
    closest_points,
    mass_properties,
    overlap_volume,
    signed_volume,
)
from .types import (
    ClosestPoints,
    GeometryError,
    GeometryIssue,
    MassProperties,
)

__all__ = [
    "ClosestPoints",
    "GeometryError",
    "GeometryIssue",
    "MassProperties",
    "boundary_edges",
    "closest_points",
    "free_edges",
    "is_sound",
    "mass_properties",
    "overlap_volume",
    "self_intersections",
    "signed_volume",
    "topology_errors",
]