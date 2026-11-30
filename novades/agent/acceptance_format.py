# -*- coding: utf-8 -*-
"""Numeric formatting and human labels for acceptance criteria.

Kept apart from :mod:`acceptance_kinds` so the vocabulary module stays small.
Labels are display-only: they never feed a rounded value back into a check.
"""
from __future__ import annotations

from math import isfinite
from typing import Any

_AXIS_NAMES = {"x": "长", "y": "宽", "z": "高"}


def number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        numeric = float(value)
        return numeric if isfinite(numeric) else None
    except (TypeError, ValueError):
        return None


def display_number(value: Any) -> str:
    """Formats a measured value for humans without feeding it back to checks.

    Twelve significant digits keep sub-micron differences visible while
    suppressing float noise such as ``10.000400000000001``.
    """
    numeric = number(value)
    if numeric is None:
        return "-" if value is None else str(value)
    return "{:.12g}".format(numeric)


def _num(value: Any) -> str:
    return display_number(value) if number(value) is not None else str(value or "")


def _criterion_label(criterion: dict[str, Any]) -> str:
    """Short human label shared by tool results and the task summary."""
    kind = criterion.get("kind")
    if kind == "size":
        position = int(criterion.get("axis") or 0)
        name = "xyz"[position]
        text = "总体{} {}={}".format(
            _AXIS_NAMES[name], name.upper(), _num(criterion.get("value"))
        )
        if criterion.get("object"):
            text = "{} {}".format(criterion["object"], text)
        return text
    if kind == "hole_diameter":
        diameter = _num(criterion.get("value"))
        through = "通孔" if criterion.get("through") else "孔"
        required = int(criterion.get("count") or 1)
        if criterion.get("count_mode") == "at_least":
            prefix = "至少 {} 个".format(required)
        else:
            prefix = "{} 个".format(required)
        text = "{} Ø{} {}".format(prefix, diameter, through)
        if criterion.get("object"):
            text = "{} {}".format(criterion["object"], text)
        return text
    if kind == "hole_position":
        return "孔位（{} 处）".format(len(criterion.get("positions") or []))
    if kind == "hole_spacing":
        return "孔距 {}".format(_num(criterion.get("value")))
    if kind == "wall_thickness":
        mode = "不小于 " if criterion.get("mode") == "min" else ""
        text = "壁厚 {}{}".format(mode, _num(criterion.get("value")))
        if criterion.get("object"):
            text = "{} {}".format(criterion["object"], text)
        return text
    if kind == "object_size":
        position = int(criterion.get("axis") or 0)
        name = "xyz"[position]
        return "{} {}={}".format(
            criterion.get("object") or "对象",
            "总" + _AXIS_NAMES[name] + " " + name.upper(),
            _num(criterion.get("value")),
        )
    if kind == "center_offset":
        between = criterion.get("between") or ["A", "B"]
        axes = "".join("xyz"[int(item)] for item in criterion.get("axes") or [])
        return "中心偏移 {}↔{}（{}）".format(between[0], between[1], axes)
    if kind == "clearance":
        between = criterion.get("between") or ["A", "B"]
        label = "间隙" if criterion.get("mode") != "overlap" else "干涉体积"
        text = "{} {}↔{} {}".format(
            label, between[0], between[1], _num(criterion.get("value"))
        )
        if "axis" in criterion:
            direction = "+" if criterion.get("direction") == "positive" else "-"
            text += "（{}{}）".format("XYZ"[int(criterion["axis"])], direction)
        return text
    if kind == "feature_preserved":
        keys = sorted((criterion.get("baseline") or {}).keys())
        return "特征保持（{}）".format("、".join(keys))
    if kind in ("solid_count", "object_count"):
        return "实体数量" if kind == "solid_count" else "对象数量"
    if kind == "volume":
        return "体积"
    if kind == "area":
        return "表面积"
    return "有效性"


def criterion_label(criterion: dict[str, Any]) -> str:
    """Adds the design-parameter origin so the target value is auditable."""
    text = _criterion_label(criterion)
    origin = criterion.get("origin") or {}
    parameter = origin.get("parameter") if isinstance(origin, dict) else None
    return "{}（参数 {}）".format(text, parameter) if parameter else text


__all__ = ["criterion_label", "display_number", "number"]