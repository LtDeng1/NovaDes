# -*- coding: utf-8 -*-
"""Evaluation of parsed acceptance criteria against a geometry report.

A criterion has three outcomes: passed, failed, or not checked.  The third
state exists because "the tool could not measure this" must never be reported
as compliant; it makes the overall result incomplete.  Extended engineering
checks live in :mod:`acceptance_eval_extended`.
"""
from __future__ import annotations

from itertools import combinations
from math import dist
from typing import Any

from .acceptance_eval_common import (
    criterion_holes,
    filtered_holes,
    result,
    unknown_through,
    within,
)
from .acceptance_eval_extended import (
    evaluate_clearance,
    evaluate_feature_preserved,
    evaluate_hole_position,
    evaluate_hole_spacing,
    evaluate_wall,
)
from .acceptance_eval_objects import (
    evaluate_center_offset,
    evaluate_object_size,
)
from .acceptance_kinds import criterion_label, display_number


def _evaluate_one(report: dict[str, Any], criterion: dict[str, Any]) -> dict[str, Any]:
    kind = criterion["kind"]
    totals = report.get("totals") or {}
    objects = report.get("objects") or []
    tolerance = float(criterion["tolerance"])
    target = criterion.get("value")

    if kind == "size":
        if criterion.get("object"):
            return evaluate_object_size(report, criterion)
        name = "xyz"[criterion["axis"]]
        sizes = totals.get("bbox_size") or []
        actual = sizes[criterion["axis"]] if len(sizes) > criterion["axis"] else None
        return result(
            criterion,
            actual,
            within(actual, float(target), tolerance),
            "总体 {} 尺寸 {}，目标 {}±{}。".format(
                name, display_number(actual), display_number(target),
                display_number(tolerance),
            ),
        )

    if kind == "hole_diameter":
        holes, missing = criterion_holes(objects, criterion)
        if missing:
            return result(
                criterion,
                None,
                False,
                missing + " 未检查不等于符合要求。",
                checked=False,
            )
        matched = filtered_holes(holes, criterion, tolerance)
        required = criterion["count"]
        exact = criterion["count_mode"] == "exact"
        passed = len(matched) == required if exact else len(matched) >= required
        unknown = unknown_through(holes, criterion, tolerance)
        if unknown and (exact or len(matched) < required):
            return result(
                criterion,
                {
                    "matched": len(matched),
                    "required": required,
                    "unknown_through": len(unknown),
                    "diameters": [value for hole in holes for value in hole["diameters"]],
                    "holes": matched,
                },
                False,
                "有 {} 个孔的通/盲状态未确定；未检查不等于符合要求。".format(
                    len(unknown)
                ),
                checked=False,
            )
        spacing_detail = {}
        if "spacing" in criterion:
            expected = criterion["spacing"]
            spacing_tolerance = criterion.get("spacing_tolerance", tolerance)
            distances = (
                dist(first["center"], second["center"])
                for first, second in combinations(matched, 2)
                if "center" in first and "center" in second
            )
            closest = min(distances, key=lambda value: abs(value - expected), default=None)
            passed = passed and within(closest, expected, spacing_tolerance)
            spacing_detail = {
                "spacing": closest,
                "spacing_target": expected,
                "spacing_tolerance": spacing_tolerance,
            }
        return result(
            criterion,
            {
                "matched": len(matched),
                "required": required,
                "diameters": [value for hole in holes for value in hole["diameters"]],
                "holes": matched,
                **spacing_detail,
            },
            passed,
            "{}，匹配 {} 个（要求{} {} 个）。".format(
                criterion_label(criterion),
                len(matched),
                "恰好" if exact else "至少",
                required,
            ),
        )

    if kind == "object_size":
        return evaluate_object_size(report, criterion)
    if kind == "center_offset":
        return evaluate_center_offset(report, criterion)
    if kind == "hole_position":
        return evaluate_hole_position(report, criterion)
    if kind == "hole_spacing":
        return evaluate_hole_spacing(report, criterion)
    if kind == "wall_thickness":
        return evaluate_wall(totals, criterion)
    if kind == "clearance":
        return evaluate_clearance(report, criterion)
    if kind == "feature_preserved":
        return evaluate_feature_preserved(report, criterion)

    if kind in ("solid_count", "object_count"):
        actual = totals.get(kind)
        return result(
            criterion,
            actual,
            within(actual, float(target), tolerance),
            "{} 实际 {}，目标 {}±{}。".format(
                kind, display_number(actual), display_number(target),
                display_number(tolerance),
            ),
        )

    if kind in ("volume", "area"):
        actual = totals.get(kind)
        return result(
            criterion,
            actual,
            within(actual, float(target), tolerance),
            "{} 实际 {}，目标 {}±{}。".format(
                kind, display_number(actual), display_number(target),
                display_number(tolerance),
            ),
        )

    actual = bool(totals.get("valid"))
    return result(
        criterion,
        actual,
        actual is bool(target),
        "有效性实际 {}，期望 {}。".format(actual, bool(target)),
    )


def evaluate_acceptance(
    report: dict[str, Any], criteria: list[dict[str, Any]]
) -> dict[str, Any]:
    """Evaluates every criterion; unchecked is not the same as passed."""
    results = [_evaluate_one(report, criterion) for criterion in criteria]
    failed = [item for item in results if item["status"] == "failed"]
    unchecked = [item for item in results if item["status"] == "not_checked"]
    passed = [item for item in results if item["status"] == "passed"]
    return {
        "ok": not failed and not unchecked,
        "complete": not unchecked,
        "total": len(results),
        "passed": len(passed),
        "failed": len(failed),
        "unchecked": len(unchecked),
        "criteria": results,
        "failures": [
            "{}（{}）: {}".format(
                item["key"], item["label"], item["detail"]
            )
            for item in failed
        ],
        "unchecked_details": [
            "{}（{}）: {}".format(
                item["key"], item["label"], item["detail"]
            )
            for item in unchecked
        ],
    }


__all__ = ["evaluate_acceptance"]