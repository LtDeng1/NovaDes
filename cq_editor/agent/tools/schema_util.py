# -*- coding: utf-8 -*-
"""Small JSON-value helpers shared by the schema validator."""
from __future__ import annotations

import json
from typing import Any

TYPE_LABELS = {
    "string": "字符串",
    "integer": "整数",
    "number": "数字",
    "boolean": "布尔值",
    "array": "数组",
    "object": "对象",
    "null": "null",
}


def type_label(expected: Any) -> str:
    if isinstance(expected, list):
        return "或".join(type_label(item) for item in expected)
    return TYPE_LABELS.get(str(expected), str(expected))


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def as_integer(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def as_number(value: Any) -> int | float | None:
    return value if is_number(value) else None


def bound_message(path: str, verb: str, bound: int | float) -> str:
    return "{} {} {}".format(path, verb, bound)


def json_equal(left: Any, right: Any) -> bool:
    """JSON equality: ``true`` is not ``1`` and ``1`` is not ``true``."""
    if isinstance(left, bool) or isinstance(right, bool):
        return isinstance(left, bool) and isinstance(right, bool) and left == right
    if is_number(left) and is_number(right):
        return float(left) == float(right)
    return left == right


def json_key(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def value_preview(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        return repr(value)