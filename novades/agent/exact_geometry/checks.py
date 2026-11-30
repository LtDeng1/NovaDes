# -*- coding: utf-8 -*-
"""Soundness, topology, boundary-edge and self-intersection checks.

These are diagnostic queries: an empty result means the kernel found no such
fault, not that the part is dimensionally correct.  Expensive checks raise
``GeometryError`` when the kernel cannot answer instead of guessing.
"""
from __future__ import annotations

from typing import Any

from .kernel import cast, copy_shape, items, wrapped
from .types import GeometryError, GeometryIssue


def _verdict_input(shape: Any) -> Any:
    from build123d import Shape

    if not isinstance(shape, Shape):
        raise TypeError(
            "期望 Shape，实际是 {}".format(type(shape).__name__)
        )
    native = getattr(shape, "_wrapped", None)
    if native is None:
        native = getattr(shape, "wrapped", None)
    return None if native is None or native.IsNull() else native


def is_sound(shape: Any) -> bool:
    """The boolean kernel's argument check (BRepAlgoAPI_Check).

    A null or empty shape is not sound, which is a verdict rather than an
    error.  A check the kernel cannot complete raises ``GeometryError``.
    """
    from OCP.BOPAlgo import BOPAlgo_CheckStatus
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Check

    native = _verdict_input(shape)
    if native is None:
        return False
    inconclusive = (
        BOPAlgo_CheckStatus.BOPAlgo_CheckUnknown,
        BOPAlgo_CheckStatus.BOPAlgo_OperationAborted,
    )
    try:
        checker = BRepAlgoAPI_Check(native)
        if checker.HasErrors():
            raise GeometryError("布尔参数检查失败")
        for result in items(checker.Result()):
            if result.GetCheckStatus() in inconclusive:
                raise GeometryError(
                    "布尔参数检查不确定：{}".format(
                        result.GetCheckStatus().name
                    )
                )
        return bool(checker.IsValid())
    except GeometryError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise GeometryError("有效性检查失败：{}".format(exc)) from exc


def boundary_edges(shell: Any) -> tuple[Any, ...]:
    """Free edges of a shell; seams are not boundaries.

    An empty result establishes no free edges, not full manifold validity.
    """
    from build123d import Shell
    from OCP.ShapeAnalysis import ShapeAnalysis_Shell
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp
    from OCP.collections import IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher

    native = wrapped(shell, Shell)
    try:
        analyzer = ShapeAnalysis_Shell()
        private = copy_shape(native)
        analyzer.LoadShells(private)
        analyzer.CheckOrientedShells(private, True)
        free = analyzer.FreeEdges()
        edges = IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher()
        TopExp.MapShapes_s(free, TopAbs_EDGE, edges)
        return tuple(
            cast(edges.FindKey(index))
            for index in range(1, edges.Extent() + 1)
        )
    except Exception as exc:  # noqa: BLE001
        raise GeometryError("自由边检查失败：{}".format(exc)) from exc


def free_edges(shape: Any) -> tuple[Any, ...]:
    """Free edges across every shell of a solid or compound."""
    try:
        shells = shape.shells()
    except Exception:  # noqa: BLE001 - not every shape has shells
        return ()
    found: list[Any] = []
    for shell in shells:
        found.extend(boundary_edges(shell))
    return tuple(found)


def self_intersections(shape: Any) -> tuple[GeometryIssue, ...]:
    """Explicit boolean self-intersection check in the supplied placement."""
    from OCP.BOPAlgo import BOPAlgo_CheckStatus
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Check

    native = wrapped(shape)
    try:
        private = copy_shape(native)
        checker = BRepAlgoAPI_Check(private, False, True)
        if checker.HasErrors():
            raise GeometryError("自交检查失败")
        issues: list[GeometryIssue] = []
        for result in items(checker.Result()):
            status = result.GetCheckStatus()
            if status != BOPAlgo_CheckStatus.BOPAlgo_SelfIntersect:
                raise GeometryError(
                    "自交检查不确定：{}".format(status.name)
                )
            entities = (
                items(result.GetFaultyShapes1())
                + items(result.GetFaultyShapes2())
            )
            issues.append(
                GeometryIssue(
                    status.name,
                    tuple(cast(item) for item in entities or [private]),
                )
            )
        if not checker.IsValid() and not issues:
            raise GeometryError("自交检查失败且没有诊断")
        return tuple(issues)
    except GeometryError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise GeometryError("自交检查失败：{}".format(exc)) from exc


def _statuses(result: Any) -> tuple[Any, ...]:
    if result is None:
        return ()
    try:
        statuses = result.Status()
    except Exception:  # noqa: BLE001 - OCP may not bind the list type
        return ()
    try:
        return tuple(items(statuses))
    except Exception:  # noqa: BLE001
        try:
            return tuple(statuses)
        except Exception:  # noqa: BLE001
            return ()


def topology_errors(shape: Any) -> tuple[GeometryIssue, ...]:
    """BRepCheck faults with their affected entities, best effort.

    OCP 8 does not always bind the status list; when it does not, one
    ``BRepCheck_Invalid`` issue names the private copy instead of inventing
    a code.
    """
    from OCP.BRepCheck import BRepCheck_Analyzer, BRepCheck_NoError
    from OCP.TopAbs import (
        TopAbs_EDGE,
        TopAbs_FACE,
        TopAbs_SHELL,
        TopAbs_SOLID,
        TopAbs_VERTEX,
    )
    from OCP.TopExp import TopExp_Explorer

    native = wrapped(shape)
    try:
        private = copy_shape(native)
        analyzer = BRepCheck_Analyzer(private)
        if analyzer.IsValid():
            return ()
        issues: list[GeometryIssue] = []
        seen: set[str] = set()
        for kind in (
            TopAbs_SOLID,
            TopAbs_SHELL,
            TopAbs_FACE,
            TopAbs_EDGE,
            TopAbs_VERTEX,
        ):
            explorer = TopExp_Explorer(private, kind)
            while explorer.More():
                entity = explorer.Current()
                try:
                    result = analyzer.Result(entity)
                except Exception:  # noqa: BLE001
                    result = None
                for status in _statuses(result):
                    if status == BRepCheck_NoError:
                        continue
                    code = getattr(status, "name", str(status))
                    if code not in seen:
                        seen.add(code)
                        issues.append(
                            GeometryIssue(code, (cast(entity),))
                        )
                explorer.Next()
        if not issues:
            issues.append(
                GeometryIssue("BRepCheck_Invalid", (cast(private),))
            )
        return tuple(issues)
    except GeometryError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise GeometryError("拓扑检查失败：{}".format(exc)) from exc


__all__ = [
    "boundary_edges",
    "free_edges",
    "is_sound",
    "self_intersections",
    "topology_errors",
]