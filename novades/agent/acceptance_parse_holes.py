# -*- coding: utf-8 -*-
"""Validation helpers for hole-related acceptance criteria."""
from __future__ import annotations

from typing import Any

from .acceptance_kinds import coordinates, count, number


def parse_positions(
    item: dict[str, Any],
    criterion: dict[str, Any],
    label: str,
    errors: list[str],
) -> bool:
    positions = item.get("positions", item.get("centers"))
    if not isinstance(positions, list) or not positions:
        errors.append("{} 的 hole_position 需要 positions 数组。".format(label))
        return False
    if len(positions) > 20:
        errors.append("{} 的 positions 最多 20 个。".format(label))
        return False
    parsed = [coordinates(position) for position in positions]
    if any(value is None for value in parsed):
        errors.append("{} 的 positions 每项必须是三个有限坐标。".format(label))
        return False
    criterion["positions"] = parsed
    criterion["count"] = len(parsed)
    if "diameter" in item:
        diameter = number(item["diameter"])
        if diameter is None or diameter <= 0:
            errors.append("{} 的 diameter 必须是正数。".format(label))
            return False
        criterion["diameter"] = diameter
    if "through" in item:
        if not isinstance(item["through"], bool):
            errors.append("{} 的 through 必须是布尔值。".format(label))
            return False
        criterion["through"] = item["through"]
    if "position_tolerance" in item:
        position_tolerance = number(item["position_tolerance"])
        if position_tolerance is None or position_tolerance < 0:
            errors.append("{} 的 position_tolerance 必须是非负数。".format(label))
            return False
        criterion["position_tolerance"] = position_tolerance
    return True


def parse_hole(
    item: dict[str, Any],
    criterion: dict[str, Any],
    label: str,
    errors: list[str],
) -> bool:
    raw_count = item.get("count")
    if raw_count is not None:
        parsed_count = count(raw_count)
        if parsed_count is None:
            errors.append("{} 的 count 必须是正整数。".format(label))
            return False
        criterion["count"] = parsed_count
    else:
        criterion["count"] = 1
    mode = item.get("count_mode", "at_least")
    if mode not in ("exact", "at_least"):
        errors.append("{} 的 count_mode 必须是 exact 或 at_least。".format(label))
        return False
    criterion["count_mode"] = mode
    if "through" in item:
        if not isinstance(item["through"], bool):
            errors.append("{} 的 through 必须是布尔值。".format(label))
            return False
        criterion["through"] = item["through"]
    if "center" in item:
        center = coordinates(item["center"])
        if center is None:
            errors.append("{} 的 center 必须包含三个有限坐标。".format(label))
            return False
        criterion["center"] = center
    for key in ("depth", "position_tolerance", "spacing", "spacing_tolerance"):
        if key in item:
            numeric = number(item[key])
            if numeric is None or numeric < 0:
                errors.append("{} 的 {} 必须是非负有限数值。".format(label, key))
                return False
            criterion[key] = numeric
    return True


__all__ = ["parse_hole", "parse_positions"]