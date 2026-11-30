# -*- coding: utf-8 -*-
"""JSON Schema validation for tool inputs and outputs.

The agent only needs the subset of JSON Schema that its own tool specs use,
but it must enforce that subset faithfully: ``None`` is not a string, an
array's ``maxItems`` is a hard cap, and nested objects get the same checks as
the top level.  Validation returns every problem it finds instead of stopping
at the first one, so the model can repair a call in one turn.
"""
from __future__ import annotations

from typing import Any

from .schema_rules import validate_node
from .schema_util import json_equal, json_key, value_preview

__all__ = [
    "ToolArgumentError",
    "ensure_valid",
    "json_equal",
    "json_key",
    "validate_json",
    "value_preview",
]


class ToolArgumentError(ValueError):
    """Raised when tool arguments or output violate their JSON Schema."""


def validate_json(
    value: Any,
    schema: Any,
    path: str = "工具参数",
    root: bool = True,
) -> list[str]:
    """Returns every schema violation; an empty list means valid."""
    if not isinstance(schema, dict) or not schema:
        return []
    errors: list[str] = []
    validate_node(value, schema, path, errors, root)
    return errors


def ensure_valid(
    value: Any,
    schema: Any,
    path: str = "工具参数",
    root: bool = True,
) -> None:
    errors = validate_json(value, schema, path, root)
    if errors:
        raise ToolArgumentError("；".join(errors))