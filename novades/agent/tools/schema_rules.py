# -*- coding: utf-8 -*-
"""Recursive JSON Schema keyword checks used by :mod:`schema`."""
from __future__ import annotations

import re
from typing import Any

from .schema_util import (
    as_integer,
    as_number,
    bound_message,
    is_number,
    json_equal,
    json_key,
    type_label,
    value_preview,
)


def validate_node(
    value: Any,
    schema: dict[str, Any],
    path: str,
    errors: list[str],
    root: bool,
) -> None:
    """Appends every violation of ``schema`` to ``errors``."""
    _validate_combinators(value, schema, path, errors)

    branches = schema.get("allOf")
    if isinstance(branches, list):
        for branch in branches:
            if isinstance(branch, dict):
                validate_node(value, branch, path, errors, root)

    if "const" in schema and not json_equal(value, schema["const"]):
        errors.append("{} 必须等于 {}".format(path, value_preview(schema["const"])))
    choices = schema.get("enum")
    if isinstance(choices, list) and not any(
        json_equal(value, choice) for choice in choices
    ):
        errors.append("{} 必须是 {} 之一".format(path, ", ".join(map(str, choices))))

    expected = schema.get("type")
    if expected is not None and not _matches_type(value, expected):
        errors.append("{} 必须是{}".format(path, type_label(expected)))
        return

    if isinstance(value, str):
        _validate_string(value, schema, path, errors)
    if is_number(value):
        _validate_number(value, schema, path, errors)
    if isinstance(value, list):
        _validate_array(value, schema, path, errors)
    if isinstance(value, dict):
        _validate_object(value, schema, path, errors, root)


def _validate_combinators(
    value: Any, schema: dict[str, Any], path: str, errors: list[str]
) -> None:
    branches = schema.get("anyOf")
    if isinstance(branches, list) and branches:
        if not any(_is_valid(value, branch) for branch in branches):
            errors.append("{} 不满足 anyOf 中任一模式".format(path))

    branches = schema.get("oneOf")
    if isinstance(branches, list) and branches:
        matches = sum(1 for branch in branches if _is_valid(value, branch))
        if matches != 1:
            errors.append(
                "{} 必须恰好匹配 oneOf 中的一种模式（实际匹配 {} 种）".format(
                    path, matches
                )
            )

    if isinstance(schema.get("not"), dict) and _is_valid(value, schema["not"]):
        errors.append("{} 不允许匹配 not 模式".format(path))


def _validate_string(
    value: str, schema: dict[str, Any], path: str, errors: list[str]
) -> None:
    minimum = as_integer(schema.get("minLength"))
    if minimum is not None and len(value) < minimum:
        errors.append("{} 长度不能小于 {}".format(path, minimum))
    maximum = as_integer(schema.get("maxLength"))
    if maximum is not None and len(value) > maximum:
        errors.append("{} 超过最大长度 {}".format(path, maximum))
    pattern = schema.get("pattern")
    if isinstance(pattern, str):
        try:
            if re.search(pattern, value) is None:
                errors.append("{} 不匹配模式 {}".format(path, pattern))
        except re.error:
            # An invalid pattern is a declaration bug, not a call error.
            pass


def _validate_number(
    value: int | float, schema: dict[str, Any], path: str, errors: list[str]
) -> None:
    minimum = as_number(schema.get("minimum"))
    if minimum is not None:
        exclusive = schema.get("exclusiveMinimum") is True
        if value < minimum or (exclusive and value == minimum):
            errors.append(bound_message(path, "不能小于", minimum))
    exclusive_min = as_number(schema.get("exclusiveMinimum"))
    if exclusive_min is not None and value <= exclusive_min:
        errors.append(bound_message(path, "必须大于", exclusive_min))

    maximum = as_number(schema.get("maximum"))
    if maximum is not None:
        exclusive = schema.get("exclusiveMaximum") is True
        if value > maximum or (exclusive and value == maximum):
            errors.append(bound_message(path, "不能大于", maximum))
    exclusive_max = as_number(schema.get("exclusiveMaximum"))
    if exclusive_max is not None and value >= exclusive_max:
        errors.append(bound_message(path, "必须小于", exclusive_max))

    multiple = as_number(schema.get("multipleOf"))
    if multiple is not None and multiple > 0:
        quotient = float(value) / float(multiple)
        if abs(quotient - round(quotient)) > 1e-9:
            errors.append("{} 必须是 {} 的整数倍".format(path, multiple))


def _validate_array(
    value: list[Any], schema: dict[str, Any], path: str, errors: list[str]
) -> None:
    minimum = as_integer(schema.get("minItems"))
    if minimum is not None and len(value) < minimum:
        errors.append("{} 至少需要 {} 项".format(path, minimum))
    maximum = as_integer(schema.get("maxItems"))
    if maximum is not None and len(value) > maximum:
        errors.append("{} 最多允许 {} 项".format(path, maximum))

    if schema.get("uniqueItems") is True:
        seen: set[str] = set()
        for item in value:
            key = json_key(item)
            if key in seen:
                errors.append("{} 不允许重复项".format(path))
                break
            seen.add(key)

    items = schema.get("items")
    if isinstance(items, dict):
        for index, item in enumerate(value):
            validate_node(item, items, "{}[{}]".format(path, index), errors, False)
    elif isinstance(items, list):
        for index, item in enumerate(value):
            if index >= len(items):
                break
            branch = items[index]
            if isinstance(branch, dict):
                validate_node(
                    item, branch, "{}[{}]".format(path, index), errors, False
                )


def _validate_object(
    value: dict[str, Any],
    schema: dict[str, Any],
    path: str,
    errors: list[str],
    root: bool,
) -> None:
    properties = schema.get("properties")
    properties = properties if isinstance(properties, dict) else {}
    required = schema.get("required")
    required = required if isinstance(required, list) else []
    for key in required:
        if isinstance(key, str) and key not in value:
            if root:
                errors.append("缺少必填参数 {}".format(key))
            else:
                errors.append("{} 缺少必填字段 {}".format(path, key))

    for key, child in properties.items():
        if key not in value or not isinstance(child, dict):
            continue
        child_path = "参数 {}".format(key) if root else "{}.{}".format(path, key)
        validate_node(value[key], child, child_path, errors, False)

    minimum = as_integer(schema.get("minProperties"))
    if minimum is not None and len(value) < minimum:
        errors.append("{} 至少需要 {} 个字段".format(path, minimum))
    maximum = as_integer(schema.get("maxProperties"))
    if maximum is not None and len(value) > maximum:
        errors.append("{} 最多允许 {} 个字段".format(path, maximum))

    extra_schema = schema.get("additionalProperties")
    if extra_schema is False:
        unknown = [key for key in value if key not in properties]
        if unknown:
            if root:
                errors.append("未知参数：{}".format(", ".join(unknown)))
            else:
                errors.append("{} 包含未知字段：{}".format(path, ", ".join(unknown)))
    elif isinstance(extra_schema, dict):
        for key in value:
            if key not in properties:
                validate_node(
                    value[key],
                    extra_schema,
                    "{}.{}".format(path, key),
                    errors,
                    False,
                )


def _is_valid(value: Any, schema: Any) -> bool:
    if not isinstance(schema, dict) or not schema:
        return True
    errors: list[str] = []
    validate_node(value, schema, "value", errors, False)
    return not errors


def _matches_type(value: Any, expected: Any) -> bool:
    if isinstance(expected, list):
        return any(_matches_type(value, item) for item in expected)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return is_number(value)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    return True