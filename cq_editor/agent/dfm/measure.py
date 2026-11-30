# -*- coding: utf-8 -*-
"""Measurements shared by every DFM process.

Basic envelope values come from :func:`agent.geometry.shape_metrics`; wall
thickness and overhang are sampled in :mod:`dfm.wall`.  Sampled wall thickness
is an estimate for local wall, not a certified minimum, and the finding says
so.
"""
from __future__ import annotations

from typing import Any, Iterable

from ..geometry import cancel_requested, shape_metrics
from .wall import MAX_WALL_FACES, measure_overhang, sampled_wall

MAX_OBJECTS = 50


def _merge_bbox(
    current: dict[str, list[float]] | None,
    bbox: dict[str, Any] | None,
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


def measure_items(
    items: Iterable[dict[str, Any]],
    include_overhang: bool = False,
    overhang_deg: float = 45.0,
    cancel: Any = None,
) -> dict[str, Any]:
    """Per-object metrics plus process-independent totals."""
    source = list(items)
    objects: list[dict[str, Any]] = []
    volume = 0.0
    signed_total = 0.0
    area = 0.0
    solids = 0
    valid = True
    bbox: dict[str, list[float]] | None = None
    radii: set[float] = set()
    wall_mins: list[float] = []
    wall_rays = 0
    wall_objects = 0
    inside_out: list[str] = []
    overhang_area = 0.0
    overhang_total = 0.0
    errors: list[dict[str, str]] = []

    for item in source[:MAX_OBJECTS]:
        if cancel_requested(cancel):
            return {
                "ok": False,
                "cancelled": True,
                "error": "cancelled",
                "message": "制造检查已取消。",
                "objects": objects,
            }
        shape = item.get("shape")
        if shape is None:
            continue
        name = str(item.get("name") or "?")
        metrics = shape_metrics(shape)
        entry: dict[str, Any] = {
            "name": name,
            "type": str(item.get("type") or "Shape"),
            "valid": bool(metrics.get("valid")),
            "volume": metrics.get("volume"),
            "area": metrics.get("area"),
            "bbox_size": (metrics.get("bbox") or {}).get("size"),
            "cylinder_radii": metrics.get("cylinder_radii") or [],
            "signed_volume": metrics.get("signed_volume"),
        }
        if metrics.get("inside_out"):
            entry["inside_out"] = True
            inside_out.append(name)
        try:
            wall = sampled_wall(shape)
        except Exception as exc:  # noqa: BLE001
            wall = {"samples": 0, "error": str(exc)}
            errors.append(
                {"object": name, "check": "wall", "error": str(exc)}
            )
        entry["sampled_wall"] = wall
        if wall.get("min") is not None:
            wall_mins.append(float(wall["min"]))
            wall_objects += 1
            wall_rays += int(wall.get("samples") or 0)
        if include_overhang:
            try:
                over = measure_overhang(shape, overhang_deg)
            except Exception as exc:  # noqa: BLE001
                over = {"error": str(exc), "fraction": None}
                errors.append(
                    {"object": name, "check": "overhang", "error": str(exc)}
                )
            entry["overhang"] = over
            if over.get("fraction") is not None:
                overhang_area += float(over.get("area") or 0.0)
                overhang_total += float(over.get("total_area") or 0.0)
        objects.append(entry)
        volume += float(metrics.get("volume") or 0.0)
        signed_total += float(metrics.get("signed_volume") or 0.0)
        area += float(metrics.get("area") or 0.0)
        solids += int((metrics.get("counts") or {}).get("solids") or 0)
        valid = valid and bool(metrics.get("valid"))
        bbox = _merge_bbox(bbox, metrics.get("bbox"))
        radii.update(
            float(radius) for radius in (metrics.get("cylinder_radii") or [])
        )

    size = None
    if bbox:
        size = [bbox["max"][i] - bbox["min"][i] for i in range(3)]
    totals = {
        "object_count": len(objects),
        "solid_count": solids,
        "volume": volume,
        "signed_volume": signed_total,
        "area": area,
        "valid": valid if objects else False,
        "bbox": bbox,
        "bbox_size": size,
        "min_wall": min(wall_mins) if wall_mins else None,
        "wall_samples": wall_rays,
        "wall_objects": wall_objects,
        "cylinder_radii": sorted(radii)[:40],
        "inside_out": inside_out,
        "estimated_thickness": (
            2.0 * volume / area if area > 0 else None
        ),
    }
    if include_overhang:
        totals["overhang_fraction"] = (
            overhang_area / overhang_total
            if overhang_total > 0
            else None
        )
        totals["overhang_area"] = overhang_area
    return {
        "ok": True,
        "objects": objects,
        "totals": totals,
        "errors": errors,
        "truncated": len(source) > MAX_OBJECTS,
    }


__all__ = [
    "MAX_OBJECTS",
    "MAX_WALL_FACES",
    "measure_items",
    "measure_overhang",
    "sampled_wall",
]