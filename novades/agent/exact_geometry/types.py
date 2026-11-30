# -*- coding: utf-8 -*-
"""Result types for exact geometry queries."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

Matrix3 = tuple[
    tuple[float, float, float],
    tuple[float, float, float],
    tuple[float, float, float],
]


class GeometryError(RuntimeError):
    """The kernel could not establish the requested geometric result."""


@dataclass(frozen=True)
class ClosestPoints:
    distance: float
    point_a: Any
    point_b: Any

    def as_dict(self) -> dict[str, Any]:
        return {
            "distance": round(float(self.distance), 6),
            "point_a": _point(self.point_a),
            "point_b": _point(self.point_b),
        }


@dataclass(frozen=True)
class GeometryIssue:
    code: str
    entities: tuple[Any, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "entities": len(self.entities)}


@dataclass(frozen=True)
class MassProperties:
    volume: float
    mass: float
    center_of_mass: Any
    inertia: Matrix3

    def as_dict(self) -> dict[str, Any]:
        return {
            "volume": round(float(self.volume), 6),
            "mass": round(float(self.mass), 6),
            "center_of_mass": _point(self.center_of_mass),
            "inertia": [
                [round(float(value), 6) for value in row] for row in self.inertia
            ],
        }


def _point(vector: Any) -> list[float]:
    values = []
    for axis in ("X", "Y", "Z"):
        try:
            values.append(round(float(getattr(vector, axis)), 6))
        except (AttributeError, TypeError, ValueError):
            values.append(0.0)
    return values


__all__ = [
    "ClosestPoints",
    "GeometryError",
    "GeometryIssue",
    "MassProperties",
    "Matrix3",
]