# -*- coding: utf-8 -*-
"""Shared helpers for acceptance evaluation.

Kept separate so the basic checks, the extended engineering checks and the
public facade each stay within the per-file line budget.
"""
from __future__ import annotations

from math import dist
from typing import Any

from .acceptance_kinds import criterion_label, display_number, number


def within(actual: Any, target: float, tolerance: float) -> bool:
    value = number(actual)
    return value is not None and abs(value - target) <= tolerance


def all_holes(objects: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [hole for item in objects for hole in item.get("holes", [])]


def criterion_holes(
    objects: list[dict[str, Any]], criterion: dict[str, Any]
) -> tuple[list[dict[str, Any]], str]:
    """Holes of the criterion's target object, or all holes when unscoped."""
    name = str(criterion.get("object") or "").strip()
    if not name:
        return all_holes(objects), ""
    entry, message = object_entry(objects, name)
    if entry is None:
        return [], message
    return list(entry.get("holes") or []), ""


def object_entry(
    objects: list[dict[str, Any]], name: str
) -> tuple[dict[str, Any] | None, str]:
    """Case-insensitive object lookup; ambiguity is reported, not guessed."""
    key = str(name or "").strip().casefold()
    if not key:
        return None, "对象名为空。"
    exact = [
        item for item in objects
        if str(item.get("name") or "").strip().casefold() == key
    ]
    if len(exact) == 1:
        return exact[0], ""
    if len(exact) > 1:
        return None, "对象名「{}」不唯一。".format(name)
    partial = [
        item for item in objects
        if key in str(item.get("name") or "").strip().casefold()
    ]
    if len(partial) == 1:
        return partial[0], ""
    if not partial:
        return None, "找不到对象「{}」。".format(name)
    return None, "对象名「{}」匹配到多个对象。".format(name)


def bbox_values(entry: dict[str, Any]) -> tuple[list[float], list[float]] | None:
    bbox = entry.get("bbox")
    if not isinstance(bbox, dict):
        return None
    low = bbox.get("min")
    high = bbox.get("max")
    if (
        not isinstance(low, (list, tuple))
        or not isinstance(high, (list, tuple))
        or len(low) != 3
        or len(high) != 3
    ):
        return None
    try:
        return [float(value) for value in low], [float(value) for value in high]
    except (TypeError, ValueError):
        return None


def bbox_size(entry: dict[str, Any]) -> list[float] | None:
    bbox = entry.get("bbox")
    if isinstance(bbox, dict) and isinstance(bbox.get("size"), (list, tuple)):
        try:
            values = [float(value) for value in bbox["size"]]
        except (TypeError, ValueError):
            values = []
        if len(values) == 3:
            return values
    bounds = bbox_values(entry)
    if bounds is None:
        return None
    low, high = bounds
    return [high[index] - low[index] for index in range(3)]


def bbox_center(entry: dict[str, Any]) -> list[float] | None:
    bounds = bbox_values(entry)
    if bounds is None:
        return None
    low, high = bounds
    return [(low[index] + high[index]) / 2.0 for index in range(3)]


def result(
    criterion: dict[str, Any],
    actual: Any,
    passed: bool,
    detail: str,
    checked: bool = True,
) -> dict[str, Any]:
    if not checked:
        status = "not_checked"
    else:
        status = "passed" if passed else "failed"
    origin = criterion.get("origin")
    if isinstance(origin, dict) and origin.get("parameter"):
        target = origin.get("object") or criterion.get("object") or "整体"
        detail = detail.rstrip("。") + "；参数 {}，目标零件 {}，公差 {}。".format(
            origin.get("parameter"),
            target,
            display_number(criterion.get("tolerance")),
        )
    return {
        "kind": criterion["kind"],
        "label": criterion_label(criterion),
        "key": (
            "overall_size_" + "xyz"[int(criterion["axis"])]
            if criterion["kind"] == "size"
            else criterion["kind"]
        ),
        "criterion": criterion,
        "origin": origin if isinstance(origin, dict) else None,
        "target": criterion.get("value"),
        "tolerance": criterion["tolerance"],
        "actual": actual,
        "passed": bool(passed) and checked,
        "checked": bool(checked),
        "status": status,
        "detail": detail,
    }


def hole_centers(holes: list[dict[str, Any]]) -> list[list[float]]:
    return [
        hole["center"] for hole in holes
        if isinstance(hole.get("center"), (list, tuple)) and len(hole["center"]) == 3
    ]


def filtered_holes(
    holes: list[dict[str, Any]],
    criterion: dict[str, Any],
    tolerance: float,
    include_unknown_through: bool = False,
) -> list[dict[str, Any]]:
    diameter = criterion.get("diameter")
    if diameter is None and criterion.get("kind") == "hole_diameter":
        diameter = criterion.get("value")
    through = criterion.get("through")
    selected = []
    for hole in holes:
        if diameter is not None and not any(
            within(value, float(diameter), tolerance)
            for value in hole.get("diameters") or []
        ):
            continue
        if through is not None:
            state = hole.get("through")
            if state != through and not (
                include_unknown_through and state is None
            ):
                continue
        if "depth" in criterion and not within(
            hole.get("depth"), float(criterion["depth"]), tolerance
        ):
            continue
        center = hole.get("center")
        if "center" in criterion and isinstance(center, (list, tuple)):
            if dist(center, criterion["center"]) > criterion.get(
                "position_tolerance", tolerance
            ):
                continue
        selected.append(hole)
    return selected


def unknown_through(
    holes: list[dict[str, Any]],
    criterion: dict[str, Any],
    tolerance: float,
) -> list[dict[str, Any]]:
    """Holes whose through/blind state is unknown and blocks a decision."""
    if criterion.get("through") is None:
        return []
    candidates = filtered_holes(
        holes, criterion, tolerance, include_unknown_through=True
    )
    return [hole for hole in candidates if hole.get("through") is None]


def find_pair(
    report: dict[str, Any], between: list[str]
) -> dict[str, Any] | None:
    wanted = {str(name).strip().casefold() for name in between}
    for pair in (report.get("assembly") or {}).get("pairs") or []:
        names = {
            str(pair.get("a") or "").strip().casefold(),
            str(pair.get("b") or "").strip().casefold(),
        }
        if names == wanted:
            return pair
    return None


def feature_snapshot(
    objects: list[dict[str, Any]], totals: dict[str, Any]
) -> dict[str, Any]:
    holes = all_holes(objects)
    radii = [
        radius for item in objects for radius in item.get("cylinder_radii") or []
    ]
    return {
        "solid_count": totals.get("solid_count"),
        "object_count": totals.get("object_count"),
        "hole_count": len(holes),
        "volume": totals.get("volume"),
        "area": totals.get("area"),
        "hole_diameters": sorted(
            value for hole in holes for value in hole.get("diameters") or []
        ),
        "cylinder_radii": sorted(radii),
        "bbox_size": totals.get("bbox_size"),
    }


def feature_equal(actual: Any, expected: Any, tolerance: float) -> bool:
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            return False
        return all(
            within(left, float(right), tolerance)
            for left, right in zip(sorted(actual), sorted(expected))
        )
    return within(actual, float(expected), tolerance)


__all__ = [
    "all_holes",
    "bbox_center",
    "bbox_size",
    "bbox_values",
    "criterion_holes",
    "feature_equal",
    "feature_snapshot",
    "filtered_holes",
    "find_pair",
    "hole_centers",
    "object_entry",
    "result",
    "unknown_through",
    "within",
]