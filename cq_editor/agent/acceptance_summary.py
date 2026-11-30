# -*- coding: utf-8 -*-
"""Task-level acceptance summary.

The summary has one line per checked criterion plus one line for every user
dimension that no criterion covered.  An unchecked requirement is rendered as
"未检查", never as "通过", so a task cannot look fully accepted while a stated
requirement was silently skipped.
"""
from __future__ import annotations

from typing import Any

from .acceptance_kinds import axis, number
from .design_constraints import normalize

UNCHECKED_TEXT = "未检查（未检查不等于符合要求）"
NOTE = "未检查项不等于符合要求，请补齐检查或明确说明原因。"

_LABEL_KINDS = {
    "长": "size",
    "长度": "size",
    "宽": "size",
    "宽度": "size",
    "高": "size",
    "高度": "size",
    "尺寸": "size",
    "length": "size",
    "width": "size",
    "height": "size",
    "size": "size",
    "厚": "thickness",
    "厚度": "thickness",
    "壁厚": "thickness",
    "thickness": "thickness",
    "wall": "thickness",
    "孔径": "hole",
    "直径": "hole",
    "内径": "hole",
    "外径": "hole",
    "diameter": "hole",
    "hole": "hole",
    "半径": "hole_radius",
    "radius": "hole_radius",
    "孔距": "spacing",
    "间距": "spacing",
    "spacing": "spacing",
    "pitch": "spacing",
    "角度": "angle",
    "倒角": "angle",
    "圆角": "angle",
    "angle": "angle",
}
_FACTORS = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "inch": 25.4}


def _criterion_covers(
    result: dict[str, Any], requirement: dict[str, Any], single_part: bool
) -> bool:
    criterion = result.get("criterion") or result
    scope = str(requirement.get("scope") or "").strip().casefold()
    if scope:
        origin = criterion.get("origin") or {}
        target = str(
            criterion.get("object")
            or (origin.get("object") if isinstance(origin, dict) else "")
            or ""
        ).strip().casefold()
        if target != scope and (target or not single_part):
            return False
    kind = criterion.get("kind")
    target = requirement["target"]
    slack = requirement["slack"]
    expected_axis = requirement["axis"]

    def matches(raw_value: Any, tolerance_key: str = "tolerance") -> bool:
        value = number(raw_value)
        if value is None:
            return False
        difference = abs(value - target)
        if slack is None:
            return difference <= (0.51 if expected_axis is None else 1e-9)
        tolerance = number(criterion.get(tolerance_key, criterion.get("tolerance")))
        return tolerance is not None and difference + tolerance <= slack + 1e-9

    if requirement["family"] == "size":
        return (
            kind in ("size", "object_size")
            and (expected_axis is None or axis(criterion.get("axis")) == expected_axis)
            and matches(criterion.get("value"))
        )
    if requirement["family"] == "thickness":
        if kind == "wall_thickness" and slack is not None and criterion.get("mode") != "exact":
            return False
        return kind in ("wall_thickness", "size", "object_size") and matches(criterion.get("value"))
    if requirement["family"] == "hole":
        if kind in ("hole_diameter", "hole_position"):
            return matches(criterion.get("value")) or matches(criterion.get("diameter"))
        return kind == "hole_spacing" and matches(criterion.get("diameter"))
    if requirement["family"] == "spacing":
        if kind == "hole_spacing" and matches(criterion.get("value")):
            return True
        return kind == "hole_diameter" and matches(criterion.get("spacing"), "spacing_tolerance")
    return False


def _requirements(constraints: Any) -> list[dict[str, Any]]:
    data = normalize(constraints)
    default_unit = data.get("units") or "mm"
    requirements = []
    seen = set()
    for item in data["dimensions"]:
        label = str(item.get("label") or "").strip()
        value = number(item.get("value"))
        if value is None or not label:
            continue
        family = _LABEL_KINDS.get(label) or _LABEL_KINDS.get(label.lower())
        if family is None:
            continue
        unit = item.get("unit") or default_unit
        factor = _FACTORS.get(unit, 1.0)
        target = value * factor
        if family == "hole_radius":
            target *= 2.0
        tolerance = number(item.get("tolerance"))
        key = (item.get("scope") or "", label, item.get("value"), item.get("axis"))
        if key in seen:
            continue
        seen.add(key)
        requirements.append(
            {
                "family": family,
                "axis": axis(item.get("axis")),
                "label": label,
                "scope": item.get("scope") or "",
                "display": "{}={}{}{}".format(
                    label,
                    item.get("value"),
                    "±" + str(item["tolerance"]) if tolerance is not None else "",
                    " " + unit if item.get("unit") else "",
                ),
                "target": target,
                "slack": (
                    tolerance * factor * (2.0 if family == "hole_radius" else 1.0)
                    if tolerance is not None else None
                ),
            }
        )
    return requirements


def _criterion_line(item: dict[str, Any]) -> str:
    status = item.get("status")
    if status == "passed":
        return "{}：通过".format(item["label"])
    if status == "failed":
        return "{}：未通过".format(item["label"])
    return "{}：{}".format(item["label"], UNCHECKED_TEXT)


def summarize_acceptance(
    acceptance: dict[str, Any], constraints: Any = None, *, single_part: bool = False
) -> dict[str, Any]:
    """Builds the user/model facing summary for one acceptance call."""
    criteria = list(acceptance.get("criteria") or [])
    lines = [_criterion_line(item) for item in criteria]
    requirements = _requirements(constraints)
    named_scopes = {item["scope"].strip().casefold() for item in requirements if item["scope"]}
    single_part = single_part and len(named_scopes) <= 1
    inferred = []
    missing_criteria = []
    for requirement in requirements:
        if any(_criterion_covers(item, requirement, single_part) for item in criteria):
            continue
        prefix = requirement["scope"] + " " if requirement["scope"] else ""
        direction = requirement["axis"]
        axis_prefix = "XYZ"[direction] + " 向" if direction is not None else ""
        detail = "{}{}{}：{}".format(prefix, axis_prefix, requirement["display"], UNCHECKED_TEXT)
        inferred.append(detail)
        missing_criteria.append({
            "label": axis_prefix + requirement["label"],
            "status": "not_checked",
            "target": requirement["target"],
            "tolerance": requirement["slack"],
            "object": requirement["scope"],
            "detail": detail,
        })
    lines.extend(inferred)
    unchecked = int(acceptance.get("unchecked") or 0) + len(inferred)
    complete = bool(acceptance.get("complete", True)) and not inferred
    return {
        "ok": complete and bool(acceptance.get("ok")),
        "complete": complete,
        "lines": lines,
        "text": "；".join(lines),
        "checked": len(criteria) - int(acceptance.get("unchecked") or 0),
        "unchecked": unchecked,
        "unchecked_requirements": inferred,
        "unchecked_criteria": missing_criteria,
        "note": "" if complete else NOTE,
    }


__all__ = ["NOTE", "UNCHECKED_TEXT", "summarize_acceptance"]
