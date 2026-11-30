# -*- coding: utf-8 -*-
"""OCCT helpers shared by the exact geometry queries.

Everything here is lazy-imported so the agent core stays importable without a
CAD kernel; a missing OCP or build123d only fails the individual query.
"""
from __future__ import annotations

from math import isfinite
from typing import Any

from .types import GeometryError


def wrapped(shape: Any, expected: type | None = None) -> Any:
    """Returns a nonempty ``TopoDS_Shape`` or raises ``TypeError``/``ValueError``."""
    from build123d import Shape
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_VERTEX
    from OCP.TopExp import TopExp_Explorer

    if not isinstance(shape, expected or Shape):
        name = (expected or Shape).__name__
        raise TypeError(
            "期望 {}，实际是 {}".format(name, type(shape).__name__)
        )
    try:
        value = shape.wrapped
    except AssertionError as exc:  # empty build123d wrapper
        raise ValueError("几何为空") from exc
    if value is None or value.IsNull():
        raise ValueError("几何为空")
    if not any(
        TopExp_Explorer(value, kind).More()
        for kind in (TopAbs_FACE, TopAbs_EDGE, TopAbs_VERTEX)
    ):
        raise ValueError("几何为空")
    return value


def copy_shape(shape: Any) -> Any:
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy

    copier = BRepBuilderAPI_Copy(shape, True, False)
    if not copier.IsDone() or copier.Shape().IsNull():
        raise GeometryError("无法复制几何")
    return copier.Shape()


def cast(shape: Any) -> Any:
    from build123d import Compound

    return Compound.cast(shape)


def items(collection: Any) -> list[Any]:
    """Reads exactly ``Size()`` elements without exhausting the binding."""
    try:
        size = int(collection.Size())
    except (AttributeError, TypeError):
        return list(collection)
    iterator = iter(collection)
    return [next(iterator) for _ in range(size)]


def properties(shape: Any) -> Any:
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps

    result = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, result, False, False, False)
    if not isfinite(result.Mass()):
        raise GeometryError("体积积分返回了非有限值")
    return result


def distance_members(shape: Any) -> list[Any]:
    """Unpacks compounds without turning a solid interior into a boundary."""
    from OCP.TopAbs import TopAbs_COMPOUND, TopAbs_COMPSOLID
    from OCP.TopoDS import TopoDS_Iterator

    members: list[Any] = []
    pending = [shape]
    while pending:
        current = pending.pop()
        if current.ShapeType() in (TopAbs_COMPOUND, TopAbs_COMPSOLID):
            children = TopoDS_Iterator(current, True, True)
            while children.More():
                pending.append(children.Value())
                children.Next()
        else:
            members.append(current)
    return members


def solids(shape: Any) -> list[Any]:
    """A Solid's native solid, or a Compound's solids with its placements."""
    from build123d import Compound, Solid
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer

    if isinstance(shape, Solid):
        return [wrapped(shape, Solid)]
    if not isinstance(shape, Compound):
        raise TypeError(
            "期望 Solid 或 Compound，实际是 {}".format(type(shape).__name__)
        )
    explorer = TopExp_Explorer(wrapped(shape, Compound), TopAbs_SOLID)
    found: list[Any] = []
    while explorer.More():
        found.append(explorer.Current())
        explorer.Next()
    if not found:
        raise TypeError("Compound 中没有实体")
    return found


def overlap(left: Any, right: Any) -> float:
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.Bnd import Bnd_Box

    try:
        if properties(left).Mass() <= 0 or properties(right).Mass() <= 0:
            raise ValueError("干涉体积要求正向实体且体积为正")
        boxes = (Bnd_Box(), Bnd_Box())
        for shape, bounds in zip((left, right), boxes):
            BRepBndLib.Add_s(shape, bounds, False)
        if boxes[0].IsOut(boxes[1]):
            return 0.0
        boolean = BRepAlgoAPI_Common(copy_shape(left), copy_shape(right))
        if not boolean.IsDone():
            raise GeometryError("求交布尔运算未完成")
        common = boolean.Shape()
        if common.IsNull() or not BRepCheck_Analyzer(common).IsValid():
            raise GeometryError("求交布尔运算返回了无效几何")
        volume = float(properties(common).Mass())
        if volume < 0:
            raise GeometryError("求交布尔运算返回了负体积")
        return volume
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001 - wrap kernel failures
        raise GeometryError("干涉计算失败：{}".format(exc)) from exc


__all__ = [
    "cast",
    "copy_shape",
    "distance_members",
    "items",
    "overlap",
    "properties",
    "solids",
    "wrapped",
]