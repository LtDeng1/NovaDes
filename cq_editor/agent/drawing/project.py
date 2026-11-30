# -*- coding: utf-8 -*-
"""Orthographic projection of build123d shapes into 2D drawing segments."""
from __future__ import annotations

from typing import Any, Iterable

from .types import LABELS, VIEW_CONFIG, DrawingError, Segment, ViewDrawing

MAX_CURVE_SEGMENTS = 72
CURVE_MM_PER_SEGMENT = 1.5

VIEW_AXIS = {
    "front": (0.0, -1.0, 0.0),
    "top": (0.0, 0.0, 1.0),
    "right": (1.0, 0.0, 0.0),
}


def project_point(
    view: str, point: tuple[float, float, float]
) -> tuple[float, float]:
    """Maps a model point into the same 2D coordinates as ``project_view``."""
    if not isinstance(point, (list, tuple)):
        point = (
            getattr(point, "X", 0.0),
            getattr(point, "Y", 0.0),
            getattr(point, "Z", 0.0),
        )
    x, y, z = (float(value) for value in point)
    if view == "front":
        return (x, z)
    if view == "top":
        return (x, y)
    if view == "right":
        return (y, z)
    raise DrawingError("该标注只支持 front/top/right 正交视图：{}".format(view))


def _edge_points(edge: Any) -> tuple[tuple[float, float], ...]:
    try:
        kind = edge.geom_type.name
    except Exception:  # noqa: BLE001 - unknown edges still get sampled
        kind = ""
    if kind == "LINE":
        count = 2
    else:
        length = float(getattr(edge, "length", 0.0) or 0.0)
        count = max(12, min(MAX_CURVE_SEGMENTS, int(length / CURVE_MM_PER_SEGMENT)))
    points: list[tuple[float, float]] = []
    for index in range(count + 1):
        point = edge.position_at(index / count)
        xy = (
            round(float(getattr(point, "X", 0.0)), 6),
            round(float(getattr(point, "Y", 0.0)), 6),
        )
        if not points or points[-1] != xy:
            points.append(xy)
    return tuple(points)


def _bbox(segments: list[Segment]) -> tuple[float, float, float, float]:
    xs = [x for segment in segments for x, _ in segment.points]
    ys = [y for segment in segments for _, y in segment.points]
    if not xs or not ys:
        return (0.0, 0.0, 0.0, 0.0)
    return (min(xs), min(ys), max(xs), max(ys))


def project_view(
    shapes: Iterable[Any],
    name: str,
    include_hidden: bool = False,
) -> ViewDrawing:
    """Projects every shape onto one configured view, in model millimetres."""
    if name not in VIEW_CONFIG:
        raise DrawingError("不支持的视图：{}".format(name))
    viewpoint, up = VIEW_CONFIG[name]
    segments: list[Segment] = []
    for shape in shapes:
        try:
            visible, hidden = shape.drawing_view(viewpoint, up=up)
        except Exception as exc:  # noqa: BLE001 - report which view failed
            raise DrawingError("{} 视图投影失败：{}".format(name, exc)) from exc
        for edge in visible:
            points = _edge_points(edge)
            if len(points) >= 2:
                segments.append(Segment(points, visible=True))
        if include_hidden:
            for edge in hidden:
                points = _edge_points(edge)
                if len(points) >= 2:
                    segments.append(Segment(points, visible=False))
    drawing = ViewDrawing(
        name=name,
        label=LABELS.get(name, name.upper()),
        segments=segments,
    )
    drawing.bbox = _bbox(segments)
    return drawing


def project_drawing(
    shapes: Iterable[Any],
    views: Iterable[str] = ("front", "top", "right", "iso"),
    include_hidden: bool = False,
) -> list[ViewDrawing]:
    shapes = list(shapes)
    if not shapes:
        raise DrawingError("没有可投影的模型对象")
    selected = list(dict.fromkeys(str(view).strip().lower() for view in views))
    if not selected:
        raise DrawingError("至少需要一个视图")
    drawings = [
        project_view(shapes, name, include_hidden=include_hidden)
        for name in selected
    ]
    if all(drawing.empty for drawing in drawings):
        raise DrawingError("投影结果为空，无法生成工程图")
    return drawings


__all__ = ["VIEW_AXIS", "project_drawing", "project_point", "project_view"]