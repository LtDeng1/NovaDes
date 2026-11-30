# -*- coding: utf-8 -*-
"""Acceptance kinds, constants and human labels.

Split from :mod:`acceptance_parse` so each module stays within the file
budget.  This module owns the vocabulary only; validation and evaluation use
it without re-defining aliases.
"""
from __future__ import annotations

from typing import Any

from .acceptance_format import criterion_label, display_number, number

DEFAULT_TOLERANCE = 0.01
DEFAULT_HOLE_TOLERANCE = 0.05
DEFAULT_WALL_TOLERANCE = 0.1
DEFAULT_ASSEMBLY_TOLERANCE = 0.05

_DIMENSION_KINDS = {
    "size",
    "overall_size",
    "bbox_size",
    "dimension",
    "dimensions",
    "length",
    "width",
    "height",
}
_HOLE_KINDS = {
    "hole",
    "hole_diameter",
    "hole_dia",
    "diameter",
    "cylinder_diameter",
    "cylinder_radii",
}
_HOLE_POSITION_KINDS = {
    "hole_position",
    "hole_positions",
    "hole_pattern",
    "孔位",
}
_HOLE_SPACING_KINDS = {
    "hole_spacing",
    "hole_distance",
    "hole_pitch",
    "孔距",
    "间距",
}
_WALL_KINDS = {
    "wall_thickness",
    "wall",
    "thickness",
    "min_wall",
    "壁厚",
    "厚度",
}
_CLEARANCE_KINDS = {
    "clearance",
    "assembly",
    "gap",
    "fit",
    "装配",
    "间隙",
}
_FEATURE_KINDS = {
    "feature_preserved",
    "feature",
    "features",
    "feature_keep",
    "特征保持",
}
_OBJECT_SIZE_KINDS = {
    "object_size",
    "part_size",
    "object_dimension",
    "part_dimension",
    "对象尺寸",
    "零件尺寸",
}
_CENTER_OFFSET_KINDS = {
    "center_offset",
    "centering",
    "alignment",
    "中心偏移",
    "对齐",
}
_COUNT_KINDS = {
    "solid_count": "solid_count",
    "solids": "solid_count",
    "object_count": "object_count",
    "objects": "object_count",
}
_AXES = {"x": 0, "y": 1, "z": 2, "0": 0, "1": 1, "2": 2}
_FLAT_KINDS = {"volume", "area", "valid", "is_valid"}
_KINDS = (
    _DIMENSION_KINDS
    | _HOLE_KINDS
    | _HOLE_POSITION_KINDS
    | _HOLE_SPACING_KINDS
    | _WALL_KINDS
    | _CLEARANCE_KINDS
    | _FEATURE_KINDS
    | _OBJECT_SIZE_KINDS
    | _CENTER_OFFSET_KINDS
    | set(_COUNT_KINDS)
    | _FLAT_KINDS
)
FEATURE_NUMERIC = {"solid_count", "object_count", "hole_count", "volume", "area"}
FEATURE_LISTS = {"hole_diameters", "cylinder_radii", "bbox_size"}


def kind_of(value: Any) -> str:
    """Maps every accepted alias onto one canonical kind."""
    text = str(value or "").strip().lower().replace("-", "_")
    if text in _DIMENSION_KINDS:
        return "size"
    if text in _HOLE_KINDS:
        return "hole_diameter"
    if text in _HOLE_POSITION_KINDS:
        return "hole_position"
    if text in _HOLE_SPACING_KINDS:
        return "hole_spacing"
    if text in _WALL_KINDS:
        return "wall_thickness"
    if text in _CLEARANCE_KINDS:
        return "clearance"
    if text in _FEATURE_KINDS:
        return "feature_preserved"
    if text in _OBJECT_SIZE_KINDS:
        return "object_size"
    if text in _CENTER_OFFSET_KINDS:
        return "center_offset"
    if text in _COUNT_KINDS:
        return _COUNT_KINDS[text]
    if text == "is_valid":
        return "valid"
    return text


def axis(value: Any) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 2:
        return value
    return _AXES.get(str(value or "").strip().lower())


def default_tolerance(kind: str) -> float:
    if kind in ("solid_count", "object_count", "valid"):
        return 0.0
    if kind == "hole_diameter":
        return DEFAULT_HOLE_TOLERANCE
    if kind == "wall_thickness":
        return DEFAULT_WALL_TOLERANCE
    if kind == "clearance":
        return DEFAULT_ASSEMBLY_TOLERANCE
    if kind == "center_offset":
        return DEFAULT_ASSEMBLY_TOLERANCE
    return DEFAULT_TOLERANCE


def count(value: Any) -> int | None:
    numeric = number(value)
    if numeric is None or numeric < 1 or not numeric.is_integer():
        return None
    return int(numeric)


def coordinates(value: Any) -> list[float] | None:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return None
    values = [number(item) for item in value]
    if any(item is None for item in values):
        return None
    return [float(item) for item in values]


def feature_baseline(value: Any) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(value, dict) or not value:
        return None, "baseline 必须是包含至少一个特征键的对象。"
    clean: dict[str, Any] = {}
    for key, raw in value.items():
        name = str(key)
        if name in FEATURE_NUMERIC:
            numeric = number(raw)
            if numeric is None or numeric < 0:
                return None, "baseline.{} 必须是非负有限数值。".format(name)
            clean[name] = int(numeric) if name.endswith("count") else numeric
        elif name in FEATURE_LISTS:
            if not isinstance(raw, (list, tuple)):
                return None, "baseline.{} 必须是数组。".format(name)
            values = [number(item) for item in raw]
            if any(item is None or item < 0 for item in values):
                return None, "baseline.{} 必须是非负有限数值数组。".format(name)
            clean[name] = [float(item) for item in values]
        else:
            return None, "baseline.{} 不受支持。".format(name)
    return clean, ""


def is_supported(kind: str) -> bool:
    return kind in _KINDS


__all__ = [
    "DEFAULT_ASSEMBLY_TOLERANCE",
    "DEFAULT_HOLE_TOLERANCE",
    "DEFAULT_TOLERANCE",
    "DEFAULT_WALL_TOLERANCE",
    "FEATURE_LISTS",
    "FEATURE_NUMERIC",
    "axis",
    "coordinates",
    "count",
    "criterion_label",
    "default_tolerance",
    "display_number",
    "feature_baseline",
    "is_supported",
    "kind_of",
    "number",
]