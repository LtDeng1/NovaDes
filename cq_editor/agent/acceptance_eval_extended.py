# -*- coding: utf-8 -*-
"""Extended engineering acceptance: hole relations, wall, assembly, features.

These checks are deliberately separate from the basic dimension checks in
:mod:`acceptance_eval`.  A missing measurement returns ``not_checked`` rather
than a pass, so the task summary can say "未检查" instead of pretending the
requirement was verified.
"""
from __future__ import annotations

from itertools import combinations
from math import dist
from typing import Any

from .acceptance_eval_common import (
    bbox_values,
    criterion_holes,
    feature_equal,
    feature_snapshot,
    filtered_holes,
    find_pair,
    hole_centers,
    object_entry,
    result,
    unknown_through,
    within,
)
from .acceptance_kinds import criterion_label, display_number, number


def evaluate_hole_position(
    report: dict[str, Any], criterion: dict[str, Any]
) -> dict[str, Any]:
    tolerance = float(criterion["tolerance"])
    object_holes, missing = criterion_holes(
        report.get("objects") or [], criterion
    )
    if missing:
        return result(
            criterion,
            None,
            False,
            missing + " 未检查不等于符合要求。",
            checked=False,
        )
    holes = filtered_holes(object_holes, criterion, tolerance)
    position_tolerance = float(criterion.get("position_tolerance", tolerance))
    checks = []
    missing_count = 0
    for expected in criterion["positions"]:
        nearest = None
        for center in hole_centers(holes):
            distance = dist(center, expected)
            if nearest is None or distance < nearest[0]:
                nearest = (distance, center)
        found = nearest is not None and nearest[0] <= position_tolerance
        if not found:
            missing_count += 1
        checks.append(
            {
                "expected": expected,
                "nearest": nearest[1] if nearest else None,
                "distance": nearest[0] if nearest else None,
                "found": found,
            }
        )
    unknown = unknown_through(object_holes, criterion, tolerance)
    if missing_count and unknown:
        return result(
            criterion,
            {
                "matched": len(checks) - missing_count,
                "required": len(checks),
                "unknown_through": len(unknown),
                "positions": checks,
            },
            False,
            "有 {} 个孔的通/盲状态未确定；未检查不等于符合要求。".format(
                len(unknown)
            ),
            checked=False,
        )
    return result(
        criterion,
        {
            "matched": len(checks) - missing_count,
            "required": len(checks),
            "positions": checks,
        },
        missing_count == 0,
        "孔位匹配 {}/{}，位置容差 {}。".format(
            len(checks) - missing_count,
            len(checks),
            display_number(position_tolerance),
        ),
    )


def evaluate_hole_spacing(
    report: dict[str, Any], criterion: dict[str, Any]
) -> dict[str, Any]:
    tolerance = float(criterion["tolerance"])
    target = float(criterion["value"])
    object_holes, missing = criterion_holes(
        report.get("objects") or [], criterion
    )
    if missing:
        return result(
            criterion,
            None,
            False,
            missing + " 未检查不等于符合要求。",
            checked=False,
        )
    holes = filtered_holes(object_holes, criterion, tolerance)
    centers = hole_centers(holes)
    pairs = list(combinations(centers, 2))
    distances = [dist(first, second) for first, second in pairs]
    closest = min(distances, key=lambda value: abs(value - target), default=None)
    return result(
        criterion,
        {
            "spacing": closest,
            "pairs": len(pairs),
            "holes": len(holes),
        },
        within(closest, target, tolerance),
        "孔距 {}，目标 {}±{}（{} 对孔）。".format(
            display_number(closest), display_number(target),
            display_number(tolerance), len(pairs),
        ),
    )


def evaluate_wall(
    totals: dict[str, Any], criterion: dict[str, Any]
) -> dict[str, Any]:
    name = str(criterion.get("object") or "").strip()
    if name:
        by_object = totals.get("wall_by_object") or {}
        measured = None
        for key, value in by_object.items():
            if str(key).strip().casefold() == name.casefold():
                measured = value
                break
        if not isinstance(measured, dict):
            return result(
                criterion,
                None,
                False,
                "没有对象「{}」的壁厚测量数据；未检查不等于符合要求。".format(
                    name
                ),
                checked=False,
            )
        actual = measured.get("min_wall")
    else:
        actual = totals.get("min_wall")
    if actual is None:
        return result(
            criterion,
            None,
            False,
            "没有壁厚测量数据；未检查不等于符合要求。",
            checked=False,
        )
    target = float(criterion["value"])
    tolerance = float(criterion["tolerance"])
    if criterion.get("mode") == "min":
        passed = number(actual) is not None and float(actual) >= target - tolerance
    else:
        passed = within(actual, target, tolerance)
    subject = name + " 的" if name else ""
    return result(
        criterion,
        actual,
        passed,
        "{}采样最小壁厚 {}，目标 {}±{}。".format(
            subject,
            display_number(actual),
            display_number(target),
            display_number(tolerance),
        ),
    )


def _directional_gap(
    report: dict[str, Any], pair: dict[str, Any], criterion: dict[str, Any]
) -> float | None:
    axis = int(criterion["axis"])
    key = "xyz"[axis]
    negative = criterion.get("direction") == "negative"
    gaps = pair.get("gaps")
    if isinstance(gaps, dict) and key in gaps:
        value = number(gaps[key])
        if value is None:
            return None
        return -value if negative else value
    first, _ = object_entry(report.get("objects") or [], pair.get("a"))
    second, _ = object_entry(report.get("objects") or [], pair.get("b"))
    first_box = bbox_values(first) if first is not None else None
    second_box = bbox_values(second) if second is not None else None
    if first_box is None or second_box is None:
        return None
    if negative:
        return first_box[0][axis] - second_box[1][axis]
    return second_box[0][axis] - first_box[1][axis]


def evaluate_clearance(
    report: dict[str, Any], criterion: dict[str, Any]
) -> dict[str, Any]:
    pair = find_pair(report, criterion["between"])
    if pair is None:
        return result(
            criterion,
            None,
            False,
            "没有 {} 与 {} 的装配测量；未检查不等于符合要求。".format(
                *criterion["between"]
            ),
            checked=False,
        )
    if "axis" in criterion:
        actual = _directional_gap(report, pair, criterion)
        if actual is None:
            return result(
                criterion,
                None,
                False,
                "没有可用的有向间隙；未检查不等于符合要求。",
                checked=False,
            )
        axis = "XYZ"[int(criterion["axis"])]
        direction = "正向" if criterion.get("direction") == "positive" else "负向"
        return result(
            criterion,
            actual,
            within(actual, float(criterion["value"]), float(criterion["tolerance"])),
            "{} 向{}间隙 {}↔{} 实测 {}，目标 {}±{}。".format(
                axis,
                direction,
                criterion["between"][0],
                criterion["between"][1],
                display_number(actual),
                display_number(criterion["value"]),
                display_number(criterion["tolerance"]),
            ),
        )
    overlap = criterion.get("mode") == "overlap"
    actual = pair.get("overlap_volume") if overlap else pair.get("distance")
    return result(
        criterion,
        actual,
        within(actual, float(criterion["value"]), float(criterion["tolerance"])),
        "{} {}↔{} 实测 {}，目标 {}±{}。".format(
            "干涉体积" if overlap else "最小间隙",
            criterion["between"][0],
            criterion["between"][1],
            display_number(actual),
            display_number(criterion["value"]),
            display_number(criterion["tolerance"]),
        ),
    )


def evaluate_feature_preserved(
    report: dict[str, Any], criterion: dict[str, Any]
) -> dict[str, Any]:
    objects = report.get("objects") or []
    totals = report.get("totals") or {}
    current = feature_snapshot(objects, totals)
    tolerance = float(criterion["tolerance"])
    deltas = {}
    passed = True
    for key, expected in criterion["baseline"].items():
        actual = current.get(key)
        kept = feature_equal(actual, expected, tolerance)
        passed = passed and kept
        deltas[key] = {"expected": expected, "actual": actual, "kept": kept}
    return result(
        criterion,
        deltas,
        passed,
        "{}：特征{}。".format(
            criterion_label(criterion), "保持" if passed else "发生变化"
        ),
    )


__all__ = [
    "evaluate_clearance",
    "evaluate_feature_preserved",
    "evaluate_hole_position",
    "evaluate_hole_spacing",
    "evaluate_wall",
]