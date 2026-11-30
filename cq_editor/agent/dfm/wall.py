# -*- coding: utf-8 -*-
"""Ray-sampled wall thickness and face-normal overhang area."""
from __future__ import annotations

from math import cos, radians
from statistics import median
from typing import Any

MAX_WALL_FACES = 80


def _planar_faces(shape: Any) -> list[Any]:
    try:
        from build123d import GeomType
    except Exception:  # noqa: BLE001 - no kernel
        return []
    try:
        faces = list(shape.faces())
    except Exception:  # noqa: BLE001
        return []
    planar: list[Any] = []
    for face in faces:
        try:
            if face.geom_type != GeomType.PLANE:
                continue
            if float(face.area or 0.0) <= 1e-9:
                continue
            planar.append(face)
        except Exception:  # noqa: BLE001 - one bad face is skipped
            continue
    planar.sort(key=lambda face: float(face.area or 0.0), reverse=True)
    return planar[:MAX_WALL_FACES]


def _first_hit(
    native: Any,
    point: Any,
    direction: tuple[float, float, float],
    max_distance: float,
) -> float | None:
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    from OCP.gp import gp_Dir, gp_Lin, gp_Pnt

    length = (
        direction[0] ** 2 + direction[1] ** 2 + direction[2] ** 2
    ) ** 0.5
    if length <= 1e-12:
        return None
    query = IntCurvesFace_ShapeIntersector()
    query.Load(native, 1e-6)
    line = gp_Lin(
        gp_Pnt(point.X, point.Y, point.Z),
        gp_Dir(
            direction[0] / length,
            direction[1] / length,
            direction[2] / length,
        ),
    )
    query.Perform(line, 1e-6, max(1e-3, float(max_distance)))
    values = [
        float(query.WParameter(index))
        for index in range(1, query.NbPnt() + 1)
    ]
    values = [value for value in values if value > 1e-5]
    return min(values) if values else None


def sampled_wall(shape: Any) -> dict[str, Any]:
    """Ray-sampled wall thickness from planar face centers."""
    try:
        native = shape.wrapped
        bbox = shape.bounding_box()
        diagonal = (
            (bbox.size.X ** 2 + bbox.size.Y ** 2 + bbox.size.Z ** 2) ** 0.5
        )
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc), "samples": 0}
    lengths: list[float] = []
    faces = _planar_faces(shape)
    for face in faces:
        try:
            center = face.center()
            normal = face.normal_at(center)
            distance = _first_hit(
                native,
                center,
                (-normal.X, -normal.Y, -normal.Z),
                diagonal * 2.0 + 1.0,
            )
            if distance is None:
                distance = _first_hit(
                    native,
                    center,
                    (normal.X, normal.Y, normal.Z),
                    diagonal * 2.0 + 1.0,
                )
        except Exception:  # noqa: BLE001 - skip a face that cannot be sampled
            continue
        if distance is not None:
            lengths.append(distance)
    if not lengths:
        return {"samples": 0, "faces": len(faces)}
    return {
        "min": min(lengths),
        "max": max(lengths),
        "median": float(median(lengths)),
        "samples": len(lengths),
        "faces": len(faces),
    }


def measure_overhang(shape: Any, threshold_deg: float = 45.0) -> dict[str, Any]:
    """Area of downward-facing faces above the build plate, by face normal."""
    threshold = max(0.0, min(89.9, float(threshold_deg)))
    limit = -cos(radians(threshold))
    try:
        minimum_z = float(shape.bounding_box().min.Z)
    except Exception:  # noqa: BLE001
        minimum_z = 0.0
    total = 0.0
    overhang = 0.0
    excluded = 0.0
    for face in shape.faces():
        try:
            area = float(face.area)
        except Exception:  # noqa: BLE001
            continue
        if area <= 1e-9:
            continue
        total += area
        try:
            center = face.center()
            normal = face.normal_at(center)
        except Exception:  # noqa: BLE001
            continue
        if normal.Z > limit:
            continue
        if center.Z <= minimum_z + 1e-3:
            excluded += area
        else:
            overhang += area
    fraction = overhang / total if total > 0 else 0.0
    return {
        "threshold_deg": threshold,
        "area": overhang,
        "total_area": total,
        "fraction": fraction,
        "build_plate_area": excluded,
    }


__all__ = [
    "MAX_WALL_FACES",
    "measure_overhang",
    "sampled_wall",
]