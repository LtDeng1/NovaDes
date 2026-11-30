# -*- coding: utf-8 -*-
"""Conservative hole-feature extraction from build123d cylindrical faces."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable

from .hole_ends import classify_through


@dataclass(frozen=True)
class HoleFeature:
    axis_point: tuple[float, float, float]
    axis_dir: tuple[float, float, float]
    radii: tuple[float, ...]
    span: tuple[float, float]
    through: bool | None
    depth: float

    @property
    def radius(self) -> float:
        return max(self.radii) if self.radii else 0.0

    @property
    def diameter(self) -> float:
        return 2.0 * self.radius

    @property
    def through_state(self) -> str:
        if self.through is True:
            return "through"
        if self.through is False:
            return "blind"
        return "unknown"

    @property
    def through_label(self) -> str:
        return {"through": "通孔", "blind": "盲孔"}.get(
            self.through_state, "未确定"
        )


@dataclass(frozen=True)
class _Cylinder:
    position: tuple[float, float, float]
    direction: tuple[float, float, float]
    radius: float
    span_min: float
    span_max: float
    ends_known: bool


def _dot(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def _mul(a, scalar: float):
    return tuple(x * scalar for x in a)


def _norm(a) -> float:
    return math.sqrt(_dot(a, a))


def _unit(a):
    length = _norm(a)
    return _mul(a, 1.0 / length) if length > 1e-9 else (0.0, 0.0, 0.0)


def _point(value) -> tuple[float, float, float]:
    return (
        float(getattr(value, "X", 0.0)),
        float(getattr(value, "Y", 0.0)),
        float(getattr(value, "Z", 0.0)),
    )


def _end_centers(face: Any, position, direction) -> list[float]:
    """Axial positions of the circular/elliptical opening edges."""
    values: list[float] = []
    try:
        edges = list(face.edges())
    except Exception:  # noqa: BLE001 - no edges means no reliable ends
        return values
    for edge in edges:
        try:
            if edge.geom_type.name not in ("CIRCLE", "ELLIPSE"):
                continue
            center = _point(edge.arc_center)
        except Exception:  # noqa: BLE001 - a line or bad edge is skipped
            continue
        values.append(_dot(_sub(center, position), direction))
    return values


def _face_span(face: Any, position, direction) -> tuple[float, float]:
    values: list[float] = []
    try:
        edges = list(face.edges())
    except Exception:  # noqa: BLE001 - fall back to the face centre
        edges = []
    for edge in edges:
        try:
            kind = edge.geom_type.name
        except Exception:  # noqa: BLE001
            kind = ""
        count = 2 if kind == "LINE" else 8
        for index in range(count + 1):
            try:
                point = _point(edge.position_at(index / count))
            except Exception:  # noqa: BLE001
                continue
            values.append(_dot(_sub(point, position), direction))
    if len(values) < 2:
        return (0.0, 0.0)
    return (min(values), max(values))


def _cylinders(shape: Any) -> list[_Cylinder]:
    result: list[_Cylinder] = []
    try:
        faces = list(shape.faces())
    except Exception:  # noqa: BLE001
        return result
    for face in faces:
        try:
            if face.geom_type.name != "CYLINDER":
                continue
            radius = float(face.radius)
            axis = face.axis_of_rotation
            position = _point(axis.position)
            direction = _unit(_point(axis.direction))
        except Exception:  # noqa: BLE001 - unsupported cylindrical face
            continue
        if radius <= 1e-6 or _norm(direction) < 1e-6:
            continue
        try:
            center = _point(face.center())
            normal = _point(face.normal_at(face.center()))
        except Exception:  # noqa: BLE001
            continue
        offset = _sub(center, position)
        radial = _sub(offset, _mul(direction, _dot(offset, direction)))
        radial_length = _norm(radial)
        if radial_length <= 1e-6 or _dot(radial, normal) >= -0.15 * radial_length:
            continue
        centers = _end_centers(face, position, direction)
        if len(centers) >= 2 and max(centers) - min(centers) > 1e-6:
            # Opening-edge centres give the true axial span even when the
            # hole is inclined and the wall is trimmed by an oblique plane.
            span_min, span_max = min(centers), max(centers)
            ends_known = True
        else:
            span_min, span_max = _face_span(face, position, direction)
            ends_known = False
        span = span_max - span_min
        if span <= 1e-6:
            continue
        try:
            area_ratio = float(face.area) / (math.tau * radius * span)
        except Exception:  # noqa: BLE001
            continue
        if area_ratio < 0.82:
            continue
        result.append(
            _Cylinder(
                position=position,
                direction=direction,
                radius=radius,
                span_min=span_min,
                span_max=span_max,
                ends_known=ends_known,
            )
        )
    return result


def _same_axis(first: _Cylinder, second: _Cylinder) -> bool:
    if abs(_dot(first.direction, second.direction)) < 0.999:
        return False
    offset = _sub(second.position, first.position)
    perpendicular = _sub(offset, _mul(first.direction, _dot(offset, first.direction)))
    return _norm(perpendicular) < 0.05


def _groups(cylinders: list[_Cylinder]) -> list[list[_Cylinder]]:
    groups: list[list[_Cylinder]] = []
    for cylinder in cylinders:
        for group in groups:
            if _same_axis(group[0], cylinder):
                group.append(cylinder)
                break
        else:
            groups.append([cylinder])
    return groups


def _axial_span(cylinder: _Cylinder, origin, direction) -> tuple[float, float]:
    alignment = _dot(cylinder.direction, direction)
    offset = _dot(_sub(cylinder.position, origin), direction)
    first = offset + alignment * cylinder.span_min
    last = offset + alignment * cylinder.span_max
    return min(first, last), max(first, last)


def _connected_spans(group: list[_Cylinder], origin, direction):
    spans = sorted(
        ((_axial_span(cylinder, origin, direction), cylinder) for cylinder in group),
        key=lambda entry: entry[0],
    )
    start, end = spans[0][0]
    members = []
    for (low, high), cylinder in spans:
        if low > end + 0.05:
            yield start, end, members
            start, end, members = low, high, []
        end = max(end, high)
        members.append(cylinder)
    yield start, end, members


def _unique_radii(members: list[_Cylinder]) -> tuple[float, ...]:
    """Keeps kernel radii, merging only float-noise duplicates."""
    values = sorted((float(item.radius) for item in members), reverse=True)
    result: list[float] = []
    for value in values:
        if result and abs(value - result[-1]) <= 1e-9 * max(1.0, abs(value)):
            continue
        result.append(value)
    return tuple(result)


def extract_holes(shapes: Iterable[Any]) -> list[HoleFeature]:
    """Returns hole-like cylinders, grouped by shared axis and radius stack."""
    holes: list[HoleFeature] = []
    for shape in shapes:
        for group in _groups(_cylinders(shape)):
            origin = group[0].position
            direction = group[0].direction
            if direction[2] < -0.9:
                direction = _mul(direction, -1.0)
            for start, end, members in _connected_spans(group, origin, direction):
                radii = _unique_radii(members)
                through = (
                    classify_through(shape, origin, direction, start, end)
                    if all(item.ends_known for item in members)
                    else None
                )
                holes.append(
                    HoleFeature(
                        axis_point=_add(origin, _mul(direction, (start + end) / 2.0)),
                        axis_dir=direction,
                        radii=radii,
                        span=(start, end),
                        through=through,
                        depth=end - start,
                    )
                )
    return holes


def hole_signature(hole: HoleFeature):
    direction = tuple(round(abs(value), 3) for value in hole.axis_dir)
    through = "unknown" if hole.through is None else bool(hole.through)
    return (
        direction,
        tuple(round(radius, 2) for radius in hole.radii),
        through,
        round(hole.depth, 2),
    )


def group_holes(holes: Iterable[HoleFeature]) -> list[tuple[HoleFeature, int]]:
    counts: dict[Any, list[Any]] = {}
    for hole in holes:
        entry = counts.setdefault(hole_signature(hole), [hole, 0])
        entry[1] += 1
    return [(entry[0], entry[1]) for entry in counts.values()]


__all__ = [
    "HoleFeature",
    "extract_holes",
    "group_holes",
    "hole_signature",
]