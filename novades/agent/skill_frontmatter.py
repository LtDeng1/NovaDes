# -*- coding: utf-8 -*-
"""Minimal YAML frontmatter for skill files.

A skill may start with::

    ---
    name: cad
    description: 建模与检查流程。
    license: MIT
    metadata:
      version: "1.0"
    ---
    # 正文

Only the subset skill files need is supported: top-level ``key: value``
scalars, one nested mapping (``metadata``), and literal/folded block scalars.
There is deliberately no dependency on PyYAML: an invalid or missing block is
ignored rather than turning a readable skill into a load failure.
"""
from __future__ import annotations

from typing import Any

DELIMITER = "---"
_BLOCK_MARKERS = frozenset(("|", ">", "|-", ">-", "|+", ">+"))


def split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Returns ``(fields, body)``; no valid block means ``({}, text)``."""
    source = str(text or "")
    if source.startswith("﻿"):
        source = source[1:]
    lines = source.splitlines(keepends=True)
    if not lines or lines[0].strip() != DELIMITER:
        return {}, source
    end = None
    for index in range(1, len(lines)):
        if lines[index].strip() == DELIMITER:
            end = index
            break
    if end is None:
        return {}, source
    fields = parse_frontmatter("".join(lines[1:end]))
    if not fields:
        # A delimiter pair around text that is not a key/value map is ordinary
        # content (for example a Markdown horizontal rule).  Keep it rather
        # than silently deleting lines the author wrote.
        return {}, source
    body = "".join(lines[end + 1 :])
    if body.startswith("\r\n"):
        body = body[2:]
    elif body.startswith("\n"):
        body = body[1:]
    return fields, body


def parse_frontmatter(raw: str) -> dict[str, Any]:
    """Parses the supported YAML subset; never raises on malformed input."""
    fields: dict[str, Any] = {}
    lines = str(raw or "").splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.strip() or line.lstrip().startswith("#"):
            index += 1
            continue
        if line[:1].isspace():
            index += 1
            continue
        key, separator, value = line.partition(":")
        key = key.strip()
        if not separator or not key:
            index += 1
            continue
        value = value.strip()
        if value in _BLOCK_MARKERS:
            block, index = _read_block(lines, index + 1, value.startswith(">"))
            fields[key] = block
            continue
        if not value:
            nested, index = _read_mapping(lines, index + 1)
            fields[key] = nested if nested else ""
            continue
        fields[key] = scalar(value)
        index += 1
    return fields


def scalar(value: str) -> Any:
    """Normalizes a one-line scalar: quotes, booleans, integers stay words."""
    text = str(value or "").strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        return text[1:-1]
    lowered = text.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if text.isdigit():
        return int(text)
    return text


def _read_mapping(lines: list[str], start: int) -> tuple[dict[str, str], int]:
    """Reads one indented mapping; stops at the next top-level line."""
    nested: dict[str, Any] = {}
    index = start
    while index < len(lines):
        line = lines[index]
        if not line.strip() or line.lstrip().startswith("#"):
            index += 1
            continue
        if not line[:1].isspace():
            break
        key, separator, value = line.strip().partition(":")
        if separator and key.strip():
            nested[key.strip()] = scalar(value)
        index += 1
    return nested, index


def _read_block(lines: list[str], start: int, fold: bool) -> tuple[str, int]:
    """Reads an indented block scalar and returns the next line index."""
    block: list[str] = []
    indent = None
    index = start
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            block.append("")
            index += 1
            continue
        current = len(line) - len(line.lstrip(" "))
        if indent is None:
            indent = current
        if current < indent:
            break
        block.append(line[indent:])
        index += 1
    while block and not block[-1]:
        block.pop()
    if not fold:
        return "\n".join(block), index
    paragraphs: list[str] = []
    current: list[str] = []
    for item in block:
        if item:
            current.append(item.strip())
        else:
            if current:
                paragraphs.append(" ".join(current))
                current = []
            paragraphs.append("")
    if current:
        paragraphs.append(" ".join(current))
    return "\n".join(paragraphs).strip(), index


__all__ = [
    "DELIMITER",
    "parse_frontmatter",
    "scalar",
    "split_frontmatter",
]