# -*- coding: utf-8 -*-
"""Per-object dimensions and relative placement for assembly acceptance.

These checks read the per-object bounding boxes already present in the
geometry report, so they work for both the agent tool and the independent eval
runner without another kernel pass.
"""
from __future__ import annotations

from typing import Any

from .acceptance_eval_common import (
    bbox_center,
    bbox_size,
    object_entry,
    result,
    within,
)
from .acceptance_kinds import display_number


def evaluate_object_size(
    report: dict[str, Any], criterion: dict[str, Any]
) -> dict[str, Any]:
    entry, message = object_entry(
        report.get("objects") or [], criterion["object"]
    )
    sizes = bbox_size(entry) if entry is not None else None
    if sizes is None:
        return result(
            criterion,
            None,
            False,
            message or "对象 {} 没有包围盒。".format(criterion["object"]),
            checked=False,
        )
    axis = int(criterion["axis"])
    actual = sizes[axis]
    target = float(criterion["value"])
    return result(
        criterion,
        actual,
        within(actual, target, float(criterion["tolerance"])),
        "{} 的 {} 向尺寸 {}，目标 {}±{}。".format(
            criterion["object"],
            "xyz"[axis],
            display_number(actual),
            display_number(target),
            display_number(criterion["tolerance"]),
        ),
    )


def evaluate_center_offset(
    report: dict[str, Any], criterion: dict[str, Any]
) -> dict[str, Any]:
    objects = report.get("objects") or []
    first, first_message = object_entry(objects, criterion["between"][0])
    second, second_message = object_entry(objects, criterion["between"][1])
    first_center = bbox_center(first) if first is not None else None
    second_center = bbox_center(second) if second is not None else None
    if first_center is None or second_center is None:
        return result(
            criterion,
            None,
            False,
            first_message or second_message or "对象没有包围盒中心。",
            checked=False,
        )
    offsets = {
        "xyz"[int(axis)]: second_center[int(axis)] - first_center[int(axis)]
        for axis in criterion["axes"]
    }
    target = float(criterion["value"])
    tolerance = float(criterion["tolerance"])
    passed = all(
        within(abs(offset), target, tolerance)
        for offset in offsets.values()
    )
    detail = "中心偏移 " + "，".join(
        "{}={}".format(name, display_number(value))
        for name, value in offsets.items()
    )
    detail += "，目标 {}±{}。".format(
        display_number(target), display_number(tolerance)
    )
    return result(
        criterion,
        {"offsets": offsets, "distance": max(
            (abs(value) for value in offsets.values()), default=0.0
        )},
        passed,
        detail,
    )


__all__ = ["evaluate_center_offset", "evaluate_object_size"]