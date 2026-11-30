# -*- coding: utf-8 -*-
"""Dimensions, centre marks and grouped hole callouts."""
from __future__ import annotations

import math
from typing import Any, Iterable

from .features import HoleFeature, group_holes
from .layout import Placement, map_point
from .project import VIEW_AXIS, project_point
from .types import DrawingError


def _fmt(value: float) -> str:
    text = "{:.2f}".format(float(value)).rstrip("0").rstrip(".")
    return text or "0"


def _point(value: Any, label: str) -> tuple[float, float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise DrawingError("{} 必须是 [x, y, z]".format(label))
    try:
        points = tuple(float(item) for item in value)
    except (TypeError, ValueError) as exc:
        raise DrawingError("{} 必须由数字组成".format(label)) from exc
    if not all(math.isfinite(item) for item in points):
        raise DrawingError("{} 必须由有限数字组成".format(label))
    return points


def parse_dimensions(raw: Any) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        raise DrawingError("dimensions 必须是数组")
    result: list[dict[str, Any]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise DrawingError("dimensions[{}] 必须是对象".format(index))
        view = str(item.get("view") or "front").strip().lower()
        if view not in VIEW_AXIS:
            raise DrawingError("尺寸只支持 front/top/right：{}".format(view))
        start = _point(item.get("from"), "dimensions[{}].from".format(index))
        end = _point(item.get("to"), "dimensions[{}].to".format(index))
        try:
            offset = float(item.get("offset", 14.0 + index * 7.0))
        except (TypeError, ValueError) as exc:
            raise DrawingError("dimensions[{}].offset 必须是数字".format(index)) from exc
        if not math.isfinite(offset):
            raise DrawingError("dimensions[{}].offset 必须是有限数字".format(index))
        result.append(
            {
                "view": view,
                "from": start,
                "to": end,
                "offset": offset,
                "label": str(item.get("label") or "").replace("\n", " ").strip(),
                "tolerance": str(item.get("tolerance") or "").replace("\n", " ").strip(),
            }
        )
    return result


def _arrow(canvas, x: float, y: float, ux: float, uy: float) -> None:
    canvas.line(x, y, x + 4 * ux + 2 * uy, y + 4 * uy - 2 * ux,
                width=0.35, gray=0.2)
    canvas.line(x, y, x + 4 * ux - 2 * uy, y + 4 * uy + 2 * ux,
                width=0.35, gray=0.2)


def _with_tolerance(label: str, tolerance: str) -> str:
    if not tolerance:
        return label
    if tolerance.startswith(("+", "-", "±")):
        return "{} {}".format(label, tolerance)
    return "{} ±{}".format(label, tolerance)


def draw_dimensions(canvas, placement: Placement, specs: list[dict[str, Any]]) -> int:
    if placement.drawing.name not in VIEW_AXIS:
        return 0
    count = 0
    for spec in specs:
        if spec["view"] != placement.drawing.name:
            continue
        p1 = project_point(spec["view"], spec["from"])
        p2 = project_point(spec["view"], spec["to"])
        model_length = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        if model_length <= 1e-6:
            continue
        x1, y1 = map_point(placement, p1)
        x2, y2 = map_point(placement, p2)
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        if length <= 0.2:
            continue
        ux, uy = dx / length, dy / length
        nx, ny = -uy, ux
        offset = spec["offset"]
        a = (x1 + nx * offset, y1 + ny * offset)
        b = (x2 + nx * offset, y2 + ny * offset)
        canvas.line(x1, y1, a[0] + nx * 3, a[1] + ny * 3,
                    width=0.3, gray=0.35)
        canvas.line(x2, y2, b[0] + nx * 3, b[1] + ny * 3,
                    width=0.3, gray=0.35)
        canvas.line(a[0], a[1], b[0], b[1], width=0.4, gray=0.2)
        _arrow(canvas, a[0], a[1], ux, uy)
        _arrow(canvas, b[0], b[1], -ux, -uy)
        label = spec["label"] or _fmt(model_length)
        label = _with_tolerance(label, spec["tolerance"])
        canvas.text(
            (a[0] + b[0]) / 2 + nx * 4,
            (a[1] + b[1]) / 2 + ny * 4,
            label,
            size=7.2,
            align="center",
            gray=0.15,
        )
        count += 1
    return count


def draw_center_marks(canvas, placement: Placement, holes: Iterable[HoleFeature]) -> int:
    view = placement.drawing.name
    if view not in VIEW_AXIS:
        return 0
    axis = VIEW_AXIS[view]
    count = 0
    for hole in holes:
        alignment = abs(sum(a * b for a, b in zip(hole.axis_dir, axis)))
        if alignment > 0.99:
            cx, cy = map_point(placement, project_point(view, hole.axis_point))
            radius = max(3.0, hole.radius * placement.scale + 4.0)
            canvas.polyline(
                [(cx - radius, cy), (cx + radius, cy)],
                width=0.3, gray=0.45, dash=True,
            )
            canvas.polyline(
                [(cx, cy - radius), (cx, cy + radius)],
                width=0.3, gray=0.45, dash=True,
            )
            count += 1
        elif alignment < 0.05:
            half = hole.depth / 2.0 + 2.0
            start = tuple(
                hole.axis_point[i] - hole.axis_dir[i] * half for i in range(3)
            )
            end = tuple(
                hole.axis_point[i] + hole.axis_dir[i] * half for i in range(3)
            )
            p1 = map_point(placement, project_point(view, start))
            p2 = map_point(placement, project_point(view, end))
            if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) > 2.0:
                canvas.polyline([p1, p2], width=0.3, gray=0.45, dash=True)
                count += 1
    return count


def _hole_text(hole: HoleFeature, count: int, tolerance: str) -> str:
    diameters = sorted({round(item * 2.0, 2) for item in hole.radii}, reverse=True)
    if len(diameters) > 1:
        diameter = "/".join("Ø{}".format(_fmt(value)) for value in diameters)
    else:
        diameter = "Ø{}".format(_fmt(diameters[0] if diameters else hole.diameter))
    text = "{}{}".format("{}× ".format(count) if count > 1 else "", diameter)
    if tolerance:
        text += " {}".format(tolerance)
    if hole.through:
        text += " THRU"
    else:
        text += " DEPTH {}".format(_fmt(hole.depth))
    return text


def draw_hole_callouts(
    canvas,
    placement: Placement,
    holes: Iterable[HoleFeature],
    tolerance: str = "",
    include_in_plane: bool = False,
) -> int:
    view = placement.drawing.name
    if view not in VIEW_AXIS:
        return 0
    axis = VIEW_AXIS[view]
    groups = []
    for hole, count in group_holes(holes):
        alignment = abs(sum(a * b for a, b in zip(hole.axis_dir, axis)))
        if alignment > 0.99 or (include_in_plane and alignment < 0.05):
            groups.append((hole, count))
    count = 0
    for index, (hole, multiplicity) in enumerate(groups):
        cx, cy = map_point(placement, project_point(view, hole.axis_point))
        radius = max(3.0, hole.radius * placement.scale)
        anchor = (
            cx + radius + 12.0 + (index % 2) * 18.0,
            max(
                cy + radius + 8.0 + index * 10.0,
                placement.y + placement.height + 8.0 + index * 10.0,
            ),
        )
        start = (cx + radius * 0.7071, cy + radius * 0.7071)
        canvas.line(start[0], start[1], anchor[0], anchor[1],
                    width=0.35, gray=0.2)
        direction = (anchor[0] - start[0], anchor[1] - start[1])
        length = math.hypot(*direction) or 1.0
        ux, uy = direction[0] / length, direction[1] / length
        _arrow(canvas, start[0], start[1], ux, uy)
        canvas.text(
            anchor[0] + 2, anchor[1] + 3,
            _hole_text(hole, multiplicity, tolerance),
            size=7.2, gray=0.1,
        )
        count += 1
    return count


__all__ = [
    "draw_center_marks",
    "draw_dimensions",
    "draw_hole_callouts",
    "parse_dimensions",
]