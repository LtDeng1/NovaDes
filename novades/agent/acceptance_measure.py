# -*- coding: utf-8 -*-
"""Extra measurements needed by extended acceptance criteria.

Wall thickness and assembly clearance are not part of the cheap geometry
report, so they are measured only when a criterion asks for them.  The result
is merged into the report before evaluation; a missing object is reported as
an error and the criterion becomes ``not_checked``.
"""
from __future__ import annotations

from typing import Any, Iterable

from .dfm.measure import measure_items
from .exact_geometry import closest_points, overlap_volume
from .geometry import cancel_requested


def _find(items: list[dict[str, Any]], name: str) -> tuple[dict[str, Any] | None, str]:
    key = str(name or "").strip().casefold()
    if not key:
        return None, "对象名为空。"
    exact = [
        item for item in items
        if str(item.get("name") or "").strip().casefold() == key
    ]
    if len(exact) == 1:
        return exact[0], ""
    if len(exact) > 1:
        return None, "对象名「{}」不唯一。".format(name)
    partial = [
        item for item in items
        if key in str(item.get("name") or "").strip().casefold()
    ]
    if len(partial) == 1:
        return partial[0], ""
    if not partial:
        available = [str(item.get("name") or "?") for item in items]
        return None, "找不到对象「{}」；可用：{}。".format(
            name, "、".join(available[:20])
        )
    return None, "对象名「{}」匹配到多个对象，请写完整名称。".format(name)


def _pairs(values: Iterable[Any]) -> list[tuple[str, str]]:
    result = []
    seen = set()
    for value in values or []:
        if not isinstance(value, (list, tuple)) or len(value) != 2:
            continue
        key = tuple(sorted(str(item).strip().casefold() for item in value))
        if key in seen:
            continue
        seen.add(key)
        result.append((str(value[0]).strip(), str(value[1]).strip()))
    return result


def measure_for_acceptance(
    items: Iterable[dict[str, Any]],
    wall: bool = False,
    pairs: Iterable[Any] | None = None,
    cancel: Any = None,
    wall_objects: Iterable[Any] | None = None,
) -> dict[str, Any]:
    source = list(items)
    totals: dict[str, Any] = {}
    errors: list[dict[str, str]] = []
    if wall:
        measurement = measure_items(source, include_overhang=False, cancel=cancel)
        if not measurement.get("ok"):
            return measurement
        measured = measurement.get("totals") or {}
        totals.update(
            {
                "min_wall": measured.get("min_wall"),
                "wall_samples": measured.get("wall_samples"),
                "wall_objects": measured.get("wall_objects"),
                "estimated_thickness": measured.get("estimated_thickness"),
            }
        )
        errors.extend(measurement.get("errors") or [])
    wall_by_object: dict[str, Any] = {}
    for target in wall_objects or []:
        name = str(target or "").strip()
        if not name or any(
            key.casefold() == name.casefold() for key in wall_by_object
        ):
            continue
        if cancel_requested(cancel):
            return {
                "ok": False,
                "cancelled": True,
                "error": "cancelled",
                "message": "验收测量已取消。",
            }
        item, message = _find(source, name)
        if item is None:
            errors.append({"object": name, "check": "wall", "error": message})
            continue
        measurement = measure_items(
            [item], include_overhang=False, cancel=cancel
        )
        if not measurement.get("ok"):
            errors.extend(measurement.get("errors") or [])
            continue
        measured = measurement.get("totals") or {}
        wall_by_object[str(item.get("name") or name)] = {
            "min_wall": measured.get("min_wall"),
            "wall_samples": measured.get("wall_samples"),
            "wall_objects": measured.get("wall_objects"),
            "estimated_thickness": measured.get("estimated_thickness"),
        }
    if wall_by_object:
        totals["wall_by_object"] = wall_by_object
    measured_pairs = []
    for first_name, second_name in _pairs(pairs or []):
        if cancel_requested(cancel):
            return {
                "ok": False,
                "cancelled": True,
                "error": "cancelled",
                "message": "验收测量已取消。",
            }
        first, message = _find(source, first_name)
        if first is None:
            errors.append({"object": first_name, "check": "assembly", "error": message})
            continue
        second, message = _find(source, second_name)
        if second is None:
            errors.append({"object": second_name, "check": "assembly", "error": message})
            continue
        try:
            closest = closest_points(first["shape"], second["shape"])
            distance = float(closest.distance)
            gaps = {
                name: float(getattr(closest.point_b, name.upper()))
                - float(getattr(closest.point_a, name.upper()))
                for name in ("x", "y", "z")
            }
        except Exception as exc:  # noqa: BLE001 - one pair must not abort
            errors.append(
                {"object": "{} / {}".format(first_name, second_name),
                 "check": "distance", "error": str(exc)}
            )
            distance = None
            gaps = None
        try:
            overlap = float(overlap_volume(first["shape"], second["shape"]))
        except Exception as exc:  # noqa: BLE001 - report per pair
            errors.append(
                {"object": "{} / {}".format(first_name, second_name),
                 "check": "overlap", "error": str(exc)}
            )
            overlap = None
        measured_pairs.append(
            {
                "a": str(first.get("name") or first_name),
                "b": str(second.get("name") or second_name),
                "distance": distance,
                "overlap_volume": overlap,
                "gaps": gaps,
            }
        )
    return {
        "ok": True,
        "totals": totals,
        "assembly": {"pairs": measured_pairs},
        "errors": errors,
    }


__all__ = ["measure_for_acceptance"]