# -*- coding: utf-8 -*-
"""Geometric verification metrics for CAD results.

The agent can only see what a tool returns, so a successful run is not enough
evidence: the report asks for bounding box, volume, solid count, validity and
key dimensions.  These are read from the actual build123d shapes in the model
tree, not recomputed from the script.
"""
from __future__ import annotations

from typing import Any, Iterable

from .exact_geometry import signed_volume

MAX_OBJECTS = 50
MAX_RADII = 20


def cancel_requested(cancel: Any) -> bool:
    """The service loop checks the caller's event between objects."""
    checker = getattr(cancel, "is_set", None)
    try:
        return bool(checker and checker())
    except Exception:  # noqa: BLE001 - a bad cancel object must not abort
        return False


def _number(value: Any) -> float | None:
    """Kernel values stay full precision; rounding happens at display only.

    Tolerance checks compare against these values, so a 10.0004 mm edge must
    not become 10.000 just because the report is rendered to a human later.
    """
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number


def is_valid(shape: Any) -> bool:
    value = getattr(shape, "is_valid", False)
    try:
        return bool(value() if callable(value) else value)
    except Exception:  # noqa: BLE001 - validity is best-effort
        return False


def _vector(vector: Any) -> list[float]:
    return [
        _number(getattr(vector, "X", 0.0)) or 0.0,
        _number(getattr(vector, "Y", 0.0)) or 0.0,
        _number(getattr(vector, "Z", 0.0)) or 0.0,
    ]


def _cylinder_radii(shape: Any) -> list[float]:
    try:
        from build123d import GeomType
    except Exception:  # noqa: BLE001 - optional geometry backend
        return []
    radii: set[float] = set()
    try:
        faces = shape.faces()
    except Exception:  # noqa: BLE001
        return []
    for face in faces:
        try:
            if face.geom_type != GeomType.CYLINDER:
                continue
            radius = _number(getattr(face, "radius", None))
            if radius and radius > 0:
                radii.add(radius)
        except Exception:  # noqa: BLE001 - one bad face must not fail all
            continue
    return sorted(radii)[:MAX_RADII]


def shape_metrics(shape: Any) -> dict[str, Any]:
    """Metrics for one shape; missing values are omitted, never invented."""
    metrics: dict[str, Any] = {"valid": is_valid(shape)}
    for key in ("volume", "area"):
        try:
            raw = getattr(shape, key)
            value = _number(raw() if callable(raw) else raw)
        except Exception:  # noqa: BLE001 - a metric may be unavailable
            value = None
        if value is not None:
            metrics[key] = value
    counts: dict[str, int] = {}
    for name in ("solids", "faces", "edges", "vertices"):
        try:
            counts[name] = len(getattr(shape, name)())
        except Exception:  # noqa: BLE001
            continue
    metrics["counts"] = counts
    try:
        box = shape.bounding_box()
        metrics["bbox"] = {
            "min": _vector(box.min),
            "max": _vector(box.max),
            "size": _vector(box.size),
        }
    except Exception:  # noqa: BLE001
        metrics["bbox"] = None
    from .drawing.features import extract_holes

    metrics["holes"] = [
        {
            "diameters": [2 * radius for radius in hole.radii],
            "center": list(hole.axis_point),
            "axis": list(hole.axis_dir),
            "through": hole.through,
            "through_state": hole.through_state,
            "through_label": hole.through_label,
            "depth": hole.depth,
        }
        for hole in extract_holes([shape])
    ]
    radii = _cylinder_radii(shape)
    if radii:
        metrics["cylinder_radii"] = radii
    try:
        signed = _number(signed_volume(shape))
    except Exception:  # noqa: BLE001 - signed volume is best-effort
        signed = None
    if signed is not None:
        metrics["signed_volume"] = signed
        if signed < 0:
            metrics["inside_out"] = True
    return metrics


def _merge_bbox(
    current: dict[str, list[float]] | None, bbox: dict[str, Any] | None
) -> dict[str, list[float]] | None:
    if not bbox:
        return current
    low = list(bbox.get("min") or [0.0, 0.0, 0.0])
    high = list(bbox.get("max") or [0.0, 0.0, 0.0])
    if current is None:
        return {"min": low, "max": high}
    return {
        "min": [min(current["min"][i], low[i]) for i in range(3)],
        "max": [max(current["max"][i], high[i]) for i in range(3)],
    }


def describe_objects(
    items: Iterable[dict[str, Any]], cancel: Any = None
) -> dict[str, Any]:
    """Per-object metrics plus assembly totals for the model tree.

    ``items`` come from :func:`ai_object_snapshot.named_shapes`; entries whose
    ``shape`` is missing are ignored.  ``cancel`` is polled between objects so
    the service can stop a long inspection without blocking the UI.
    """
    objects: list[dict[str, Any]] = []
    volume = 0.0
    signed_total = 0.0
    area = 0.0
    solids = 0
    all_valid = True
    inside_out: list[str] = []
    bbox: dict[str, list[float]] | None = None
    source = list(items)
    for item in source[:MAX_OBJECTS]:
        if cancel_requested(cancel):
            return {
                "ok": False,
                "cancelled": True,
                "error": "cancelled",
                "message": "几何检查已取消。",
                "objects": objects,
                "totals": {"object_count": len(objects)},
                "truncated": False,
            }
        shape = item.get("shape")
        if shape is None:
            continue
        metrics = shape_metrics(shape)
        entry = {
            "name": str(item.get("name") or "?"),
            "type": str(item.get("type") or "Shape"),
            **metrics,
        }
        objects.append(entry)
        volume += float(metrics.get("volume") or 0.0)
        signed = metrics.get("signed_volume")
        if signed is not None:
            signed_total += float(signed)
        if metrics.get("inside_out"):
            inside_out.append(entry["name"])
        area += float(metrics.get("area") or 0.0)
        solids += int((metrics.get("counts") or {}).get("solids") or 0)
        all_valid = all_valid and bool(metrics.get("valid"))
        bbox = _merge_bbox(bbox, metrics.get("bbox"))
    size = None
    if bbox:
        size = [bbox["max"][i] - bbox["min"][i] for i in range(3)]
    return {
        "objects": objects,
        "totals": {
            "object_count": len(objects),
            "solid_count": solids,
            "volume": volume,
            "signed_volume": signed_total,
            "inside_out": inside_out,
            "area": area,
            "valid": all_valid if objects else False,
            "bbox": bbox,
            "bbox_size": size,
        },
        "truncated": len(source) > MAX_OBJECTS,
    }