# -*- coding: utf-8 -*-
"""Parsers for per-object acceptance criteria.

``object_size`` checks one bounding-box dimension of a named object, while
``center_offset`` compares the bounding-box centres of two named objects.
Both live here so :mod:`acceptance_parse` stays a small dispatcher.
"""
from __future__ import annotations

from typing import Any

from .acceptance_kinds import axis, number


def parse_object_size(
    item: dict[str, Any],
    criterion: dict[str, Any],
    label: str,
    errors: list[str],
) -> bool:
    name = str(item.get("object") or item.get("name") or "").strip()
    if not name:
        errors.append("{} 的 object_size 需要 object 名称。".format(label))
        return False
    position = axis(item.get("axis"))
    if position is None:
        errors.append("{} 的 object_size 必须给出 axis=x/y/z。".format(label))
        return False
    value = number(item.get("value", item.get("target")))
    if value is None:
        errors.append("{} 缺少数值 value。".format(label))
        return False
    criterion.update({"object": name, "axis": position, "value": value})
    return True


def parse_center_offset(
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
        errors.append("{} 的 center_offset 需要 between=[对象A, 对象B]。".format(label))
        return False
    raw_axes = item.get("axes", item.get("axis", ["x", "y"]))
    if isinstance(raw_axes, (str, int)):
        raw_axes = [raw_axes]
    if not isinstance(raw_axes, (list, tuple)) or not raw_axes:
        errors.append("{} 的 center_offset 需要 axes 数组。".format(label))
        return False
    axes = []
    for raw in raw_axes:
        position = axis(raw)
        if position is None or position in axes:
            errors.append("{} 的 axes 必须是 x/y/z 且不重复。".format(label))
            return False
        axes.append(position)
    value = number(item.get("value", item.get("target", 0)))
    if value is None:
        errors.append("{} 的 center_offset value 必须是有限数值。".format(label))
        return False
    criterion.update(
        {
            "between": [str(between[0]).strip(), str(between[1]).strip()],
            "axes": axes,
            "value": value,
        }
    )
    return True


__all__ = ["parse_center_offset", "parse_object_size"]