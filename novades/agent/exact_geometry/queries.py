# -*- coding: utf-8 -*-
"""Exact distance, overlap, volume and mass queries.

Inputs are native build123d geometry in one coordinate system; lengths use the
input unit and volumes its cube.  These functions measure and never decide
whether a design passes.
"""
from __future__ import annotations

from math import isfinite
from typing import Any, Iterable

from .kernel import (
    copy_shape,
    distance_members,
    overlap,
    properties,
    solids,
    wrapped,
)
from .types import ClosestPoints, GeometryError, MassProperties


def closest_points(a: Any, b: Any) -> ClosestPoints:
    """Minimum set distance and one minimizing pair.

    Solid interiors count: contact, overlap and containment are distance zero.
    This is not penetration depth; pass faces or shells to ask about their
    boundaries.
    """
    from build123d import Vector
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape

    def measure(left: Any, right: Any) -> ClosestPoints:
        query = BRepExtrema_DistShapeShape(left, right)
        if not query.IsDone() or query.NbSolution() < 1:
            raise GeometryError("最近点计算未完成")
        distance = float(query.Value())
        point_a = Vector(query.PointOnShape1(1))
        point_b = Vector(query.PointOnShape2(1))
        values = (distance, *point_a, *point_b)
        if not all(isfinite(value) for value in values) or distance < 0:
            raise GeometryError("最近点计算返回了无效结果")
        return ClosestPoints(distance, point_a, point_b)

    left, right = wrapped(a), wrapped(b)
    try:
        left_members = distance_members(left)
        right_members = distance_members(right)
        if len(left_members) == len(right_members) == 1:
            return measure(left_members[0], right_members[0])

        from OCP.BRepBndLib import BRepBndLib
        from OCP.Bnd import Bnd_Box

        def bounds(shape: Any) -> Any:
            box = Bnd_Box()
            BRepBndLib.Add_s(shape, box, False)
            return box

        right_bounds = [bounds(member) for member in right_members]
        best: ClosestPoints | None = None
        for member in left_members:
            box = bounds(member)
            candidates = sorted(
                (box.Distance(other), index)
                for index, other in enumerate(right_bounds)
            )
            for lower_bound, index in candidates:
                if best is not None and lower_bound >= best.distance:
                    break
                result = measure(member, right_members[index])
                if best is None or result.distance < best.distance:
                    best = result
                    if best.distance == 0:
                        return best
        if best is None:
            raise GeometryError("最近点计算没有找到几何成员")
        return best
    except GeometryError:
        raise
    except Exception as exc:  # noqa: BLE001 - wrap kernel failures
        raise GeometryError("最近点计算失败：{}".format(exc)) from exc


def overlap_volume(a: Any, b: Any) -> float:
    """Intersection volume of two solids or compounds of solids.

    A compound's solids are measured pair by pair, each where the compound
    places it, so overlapping solids inside one compound are not fused.
    Contact is zero; a failed boolean raises instead of returning zero.
    """
    lefts, rights = solids(a), solids(b)
    return sum(
        (overlap(left, right) for left in lefts for right in rights), 0.0
    )


def signed_volume(shape: Any) -> float:
    """Volume with orientation sign; negative means the body is inside-out."""
    return float(properties(wrapped(shape)).Mass())


def mass_properties(bodies: Iterable[tuple[Any, float]]) -> MassProperties:
    """Adds uniform-density solids, including overlapping material as given.

    Density is mass/input-unit³; with millimetres and kg/mm³ the outputs are
    mm³, kg, mm and kg·mm².  Inertia is about the combined center of mass.
    """
    from build123d import Vector
    from OCP.GProp import GProp_GProps

    combined = GProp_GProps()
    volume = 0.0
    count = 0
    for body, density in bodies:
        if (
            isinstance(density, bool)
            or not isfinite(density)
            or density <= 0
        ):
            raise ValueError("密度必须是有限正数")
        try:
            natives = solids(body)
            for native in natives:
                props = properties(native)
                if props.Mass() <= 0:
                    raise ValueError("质量属性要求正向实体且体积为正")
                volume += float(props.Mass())
                combined.Add(props, float(density))
                count += 1
        except ValueError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise GeometryError("质量积分失败：{}".format(exc)) from exc
    if not count:
        raise ValueError("质量属性至少需要一个实体")
    tensor = combined.MatrixOfInertia()
    inertia = tuple(
        tuple(float(tensor.Value(row, col)) for col in range(1, 4))
        for row in range(1, 4)
    )
    center = Vector(combined.CentreOfMass())
    flat = [
        volume,
        combined.Mass(),
        *center,
        *(value for row in inertia for value in row),
    ]
    if not all(isfinite(value) for value in flat):
        raise GeometryError("质量积分返回了非有限值")
    return MassProperties(
        volume, float(combined.Mass()), center, inertia
    )


__all__ = [
    "closest_points",
    "mass_properties",
    "overlap_volume",
    "signed_volume",
]