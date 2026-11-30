# -*- coding: utf-8 -*-
"""Vector GD&T symbols, feature-control frames and datum symbols."""
from __future__ import annotations

import math
from typing import Any

from .layout import Placement, map_point
from .project import VIEW_AXIS, project_point
from .types import DrawingError

SYMBOLS = {
    "flatness", "straightness", "circularity", "cylindricity",
    "position", "concentricity", "symmetry", "parallelism",
    "perpendicularity", "angularity", "profile_line", "profile_surface",
    "runout", "total_runout",
}

_ALIASES = {
    "profile_of_line": "profile_line",
    "profile_of_surface": "profile_surface",
    "circular_runout": "runout",
    "total_runout": "total_runout",
}


def parse_gdt(raw: Any) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        raise DrawingError("gdt 必须是数组")
    result: list[dict[str, Any]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise DrawingError("gdt[{}] 必须是对象".format(index))
        view = str(item.get("view") or "front").strip().lower()
        if view not in VIEW_AXIS:
            raise DrawingError("形位公差只支持 front/top/right：{}".format(view))
        at = _point(item.get("at"), "gdt[{}].at".format(index))
        leader = item.get("leader_to")
        if leader is not None:
            leader = _point(leader, "gdt[{}].leader_to".format(index))
        kind = str(item.get("type") or "feature_control").strip().lower()
        if kind not in ("feature_control", "datum"):
            raise DrawingError("gdt[{}] 不支持的类型：{}".format(index, kind))
        if kind == "datum":
            letter = str(item.get("datum") or item.get("letter") or "").strip()
            if not letter:
                raise DrawingError("gdt[{}] 基准符号缺少 datum".format(index))
            result.append(
                {"type": "datum", "view": view, "at": at, "leader_to": leader,
                 "datum": letter[0].upper()}
            )
            continue
        symbol = str(item.get("symbol") or "position").strip().lower()
        symbol = _ALIASES.get(symbol, symbol)
        if symbol not in SYMBOLS:
            raise DrawingError("gdt[{}] 不支持的符号：{}".format(index, symbol))
        tolerance = str(item.get("tolerance") or "").replace("\n", " ").strip()
        if not tolerance:
            raise DrawingError("gdt[{}] 缺少 tolerance".format(index))
        datums = item.get("datums") or []
        if isinstance(datums, str):
            datums = [part.strip() for part in datums.split(",") if part.strip()]
        datums = [str(part).strip().upper()[:1] for part in datums if str(part).strip()]
        if len(datums) > 3:
            raise DrawingError("gdt[{}] 最多三个基准".format(index))
        result.append(
            {"type": "feature_control", "view": view, "at": at,
             "leader_to": leader, "symbol": symbol,
             "tolerance": tolerance, "datums": datums}
        )
    return result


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


def _line(canvas, points, gray=0.1, width=0.45, closed=False) -> None:
    canvas.polyline(points, width=width, gray=gray, closed=closed)


def draw_symbol(canvas, symbol: str, cx: float, cy: float, size: float = 10.0) -> None:
    half = size / 2.0
    left, right = cx - half, cx + half
    bottom, top = cy - half, cy + half
    if symbol == "flatness":
        _line(canvas, [(left, bottom), (cx, top), (right, bottom), (cx, cy),
                       (left, bottom)])
    elif symbol == "straightness":
        _line(canvas, [(left, cy), (right, cy)])
    elif symbol == "circularity":
        canvas.circle(cx, cy, half * 0.9, width=0.45)
    elif symbol == "cylindricity":
        canvas.circle(cx, cy, half * 0.75, width=0.45)
        _line(canvas, [(left, cy), (right, cy)])
        _line(canvas, [(cx, bottom), (cx, top)])
    elif symbol == "position":
        canvas.circle(cx, cy, half * 0.8, width=0.45)
        _line(canvas, [(left, cy), (right, cy)])
        _line(canvas, [(cx, bottom), (cx, top)])
    elif symbol == "concentricity":
        canvas.circle(cx, cy, half * 0.85, width=0.45)
        canvas.circle(cx, cy, half * 0.35, width=0.45)
    elif symbol == "symmetry":
        _line(canvas, [(left, bottom), (right, top)])
        _line(canvas, [(left, top), (right, bottom)])
        _line(canvas, [(cx, bottom), (cx, top)])
    elif symbol == "parallelism":
        _line(canvas, [(left + 2, bottom), (left + 5, top)])
        _line(canvas, [(right - 5, bottom), (right - 2, top)])
    elif symbol == "perpendicularity":
        _line(canvas, [(cx, bottom), (cx, top)])
        _line(canvas, [(left, bottom), (right, bottom)])
    elif symbol == "angularity":
        _line(canvas, [(left, bottom), (right, bottom)])
        _line(canvas, [(left, bottom), (right, bottom + size * 0.7)])
    elif symbol == "profile_line":
        points = [
            (cx + half * math.cos(math.pi * i / 12),
             cy + half * math.sin(math.pi * i / 12))
            for i in range(13)
        ]
        _line(canvas, points)
    elif symbol == "profile_surface":
        points = [
            (cx + half * math.cos(math.pi * i / 12),
             cy + half * math.sin(math.pi * i / 12))
            for i in range(13)
        ]
        _line(canvas, points)
        _line(canvas, [(left, bottom + 1), (right, bottom + 1)])
    elif symbol in ("runout", "total_runout"):
        _line(canvas, [(left, bottom), (right, top)])
        _line(canvas, [(right - 3, top), (right, top), (right, top - 3)])
        if symbol == "total_runout":
            _line(canvas, [(left + 3, bottom), (right - 3, top - 3)])


def draw_feature_control(
    canvas,
    x: float,
    y: float,
    symbol: str,
    tolerance: str,
    datums: list[str],
) -> tuple[float, float, float, float]:
    height = 14.0
    symbol_width = 16.0
    tolerance_width = max(30.0, canvas.string_width(tolerance, 7.5) + 8.0)
    datum_width = 13.0
    width = symbol_width + tolerance_width + datum_width * len(datums)
    canvas.rect(x, y, width, height, gray=0.15, line_width=0.45)
    canvas.line(x + symbol_width, y, x + symbol_width, y + height,
                width=0.35, gray=0.35)
    draw_symbol(canvas, symbol, x + symbol_width / 2, y + height / 2, 8.0)
    text_x = x + symbol_width + tolerance_width / 2
    canvas.text(text_x, y + 4.2, tolerance, size=7.5, align="center", gray=0.1)
    left = x + symbol_width + tolerance_width
    for index, datum in enumerate(datums):
        cell_x = left + index * datum_width
        if index:
            canvas.line(cell_x, y, cell_x, y + height, width=0.3, gray=0.35)
        canvas.text(
            cell_x + datum_width / 2, y + 4.2, datum,
            size=7.2, align="center", gray=0.1,
        )
    return (x, y, width, height)


def draw_datum(canvas, x: float, y: float, letter: str) -> tuple[float, float]:
    size = 12.0
    canvas.rect(x, y, size, size, gray=0.15, line_width=0.45)
    canvas.text(x + size / 2, y + 3.6, letter, size=7.5, align="center")
    return (x + size / 2, y)


def _leader(canvas, start, target) -> None:
    canvas.line(start[0], start[1], target[0], target[1], width=0.35, gray=0.2)
    dx, dy = start[0] - target[0], start[1] - target[1]
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    canvas.line(target[0], target[1], target[0] + 4 * ux + 2 * uy,
                target[1] + 4 * uy - 2 * ux, width=0.35, gray=0.2)
    canvas.line(target[0], target[1], target[0] + 4 * ux - 2 * uy,
                target[1] + 4 * uy + 2 * ux, width=0.35, gray=0.2)


def draw_gdt(canvas, placement: Placement, specs: list[dict[str, Any]]) -> int:
    view = placement.drawing.name
    if view not in VIEW_AXIS:
        return 0
    count = 0
    for spec in specs:
        if spec["view"] != view:
            continue
        ax, ay = map_point(placement, project_point(view, spec["at"]))
        target = None
        if spec.get("leader_to"):
            target = map_point(placement, project_point(view, spec["leader_to"]))
        if spec["type"] == "datum":
            start = draw_datum(canvas, ax, ay, spec["datum"])
        else:
            x, y, width, height = draw_feature_control(
                canvas, ax, ay, spec["symbol"], spec["tolerance"], spec["datums"]
            )
            start = (x, y + height / 2)
        if target is not None:
            _leader(canvas, start, target)
        count += 1
    return count


__all__ = ["SYMBOLS", "draw_datum", "draw_feature_control", "draw_gdt",
           "draw_symbol", "parse_gdt"]