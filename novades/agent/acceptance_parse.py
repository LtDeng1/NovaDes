# -*- coding: utf-8 -*-
"""Validation for acceptance criteria.

Malformed input is reported, never guessed: a parser error is returned to the
model so it can fix the criterion instead of silently checking something else.
The accepted vocabulary and labels live in :mod:`acceptance_kinds`.
"""
from __future__ import annotations

from typing import Any

from .acceptance_kinds import (
    DEFAULT_ASSEMBLY_TOLERANCE,
    DEFAULT_HOLE_TOLERANCE,
    DEFAULT_TOLERANCE,
    DEFAULT_WALL_TOLERANCE,
    axis,
    default_tolerance,
    feature_baseline,
    is_supported,
    kind_of,
    number,
)
from .acceptance_parse_objects import (
    parse_center_offset as _parse_center_offset,
    parse_object_size as _parse_object_size,
)
from .acceptance_parse_holes import (
    parse_hole as _parse_hole,
    parse_positions as _parse_positions,
)


def parse_criteria(raw: Any) -> tuple[list[dict[str, Any]], list[str]]:
    """Normalises criteria; malformed entries are reported, never guessed."""
    if not isinstance(raw, list):
        return [], ["criteria 必须是数组。"]
    if not raw:
        return [], ["criteria 至少需要一个检查项。"]
    criteria: list[dict[str, Any]] = []
    errors: list[str] = []
    for index, item in enumerate(raw):
        label = "criteria[{}]".format(index)
        if not isinstance(item, dict):
            errors.append("{} 必须是对象。".format(label))
            continue
        kind = kind_of(item.get("kind") or item.get("type"))
        if not is_supported(kind):
            errors.append(
                "{} 的 kind「{}」不受支持；可用：size、hole_diameter、"
                "hole_position、hole_spacing、wall_thickness、clearance、"
                "feature_preserved、solid_count、object_count、volume、area、"
                "valid。".format(
                    label, item.get("kind") or item.get("type") or "(空)"
                )
            )
            continue
        tolerance = number(item.get("tolerance", item.get("tol")))
        if tolerance is None:
            if item.get("tolerance", item.get("tol")) is not None:
                errors.append("{} 的 tolerance 必须是有限数值。".format(label))
                continue
            tolerance = default_tolerance(kind)
        if tolerance < 0:
            errors.append("{} 的 tolerance 不能为负数。".format(label))
            continue
        criterion: dict[str, Any] = {
            "kind": kind,
            "tolerance": float(tolerance),
        }
        object_name = str(item.get("object") or "").strip()
        if object_name:
            criterion["object"] = object_name[:200]
        origin = item.get("origin")
        if isinstance(origin, dict):
            criterion["origin"] = {
                key: origin[key]
                for key in (
                    "parameter",
                    "scope",
                    "object",
                    "parameter_value",
                    "parameter_tolerance",
                    "tolerance_source",
                )
                if origin.get(key) not in (None, "")
            }
        if kind == "size":
            position = axis(item.get("axis"))
            if position is None:
                errors.append("{} 是尺寸条件，必须给出 axis=x/y/z。".format(label))
                continue
            criterion["axis"] = position
        if kind == "hole_position":
            if _parse_positions(item, criterion, label, errors):
                criteria.append(criterion)
            continue
        if kind == "feature_preserved":
            baseline, message = feature_baseline(item.get("baseline"))
            if baseline is None:
                errors.append("{} {}".format(label, message))
                continue
            criterion["baseline"] = baseline
            criteria.append(criterion)
            continue
        if kind == "object_size":
            if _parse_object_size(item, criterion, label, errors):
                criteria.append(criterion)
            continue
        if kind == "center_offset":
            if _parse_center_offset(item, criterion, label, errors):
                criteria.append(criterion)
            continue
        if kind == "clearance":
            if _parse_clearance(item, criterion, label, errors):
                criteria.append(criterion)
            continue
        if kind == "valid":
            target = item.get("value", item.get("expected", True))
            if isinstance(target, str):
                target = target.strip().lower() not in ("false", "0", "no")
            criterion["value"] = bool(target)
        else:
            value = number(item.get("value", item.get("target")))
            if value is None:
                errors.append("{} 缺少数值 value。".format(label))
                continue
            criterion["value"] = value
        if kind == "hole_diameter":
            if not _parse_hole(item, criterion, label, errors):
                continue
        elif kind == "hole_spacing":
            if "diameter" in item:
                diameter = number(item["diameter"])
                if diameter is None or diameter <= 0:
                    errors.append("{} 的 diameter 必须是正数。".format(label))
                    continue
                criterion["diameter"] = diameter
        elif kind == "wall_thickness":
            _parse_wall(item, criterion, label, errors)
            if "mode" not in criterion:
                continue
        criteria.append(criterion)
    return criteria, errors


def _parse_clearance(
    item: dict[str, Any],
    criterion: dict[str, Any],
    label: str,
    errors: list[str],
) -> bool:
    between = item.get("between")
    if (
        not isinstance(between, (list, tuple))
        or len(between) != 2
        or any(not str(name or "").strip() for name in between)
    ):
        errors.append("{} 的 clearance 需要 between=[对象A, 对象B]。".format(label))
        return False
    mode = str(item.get("mode") or "gap").strip().lower()
    if mode not in ("gap", "overlap"):
        errors.append("{} 的 clearance.mode 必须是 gap 或 overlap。".format(label))
        return False
    value = number(item.get("value", item.get("target", 0)))
    if value is None:
        errors.append("{} 的 clearance value 必须是有限数值。".format(label))
        return False
    axis_value = None
    direction = None
    if item.get("axis") is not None:
        axis_value = axis(item["axis"])
        if axis_value is None:
            errors.append("{} 的 clearance.axis 必须是 x/y/z。".format(label))
            return False
        if mode == "overlap":
            errors.append("{} 的有向 clearance 只能使用 gap 模式。".format(label))
            return False
        direction = str(item.get("direction") or "positive").strip().lower()
        if direction not in ("positive", "negative"):
            errors.append("{} 的 clearance.direction 必须是 positive/negative。".format(label))
            return False
    elif item.get("direction") is not None:
        errors.append("{} 的 clearance.direction 需要同时给出 axis。".format(label))
        return False
    criterion.update(
        {
            "between": [str(between[0]).strip(), str(between[1]).strip()],
            "mode": mode,
            "value": value,
        }
    )
    if axis_value is not None:
        criterion["axis"] = axis_value
        criterion["direction"] = direction
    return True


def _parse_wall(
    item: dict[str, Any],
    criterion: dict[str, Any],
    label: str,
    errors: list[str],
) -> None:
    mode = str(item.get("mode") or "exact").strip().lower()
    if item.get("minimum") is True:
        mode = "min"
    if mode not in ("exact", "min"):
        errors.append("{} 的 wall.mode 必须是 exact 或 min。".format(label))
        return
    criterion["mode"] = mode


__all__ = [
    "DEFAULT_ASSEMBLY_TOLERANCE",
    "DEFAULT_HOLE_TOLERANCE",
    "DEFAULT_TOLERANCE",
    "DEFAULT_WALL_TOLERANCE",
    "parse_criteria",
]