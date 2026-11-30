# -*- coding: utf-8 -*-
"""Read a study object from JSON text or a file path."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def study_value(value: Any, root: str | Path) -> Any:
    """Confines an existing study file to the workspace and resolves it."""
    if not isinstance(value, (str, Path)):
        return value
    text = str(value)
    if text.lstrip().startswith("{"):
        return value
    candidate = Path(text)
    if not candidate.is_absolute():
        candidate = Path(root) / candidate
    try:
        exists = candidate.is_file()
    except OSError:
        exists = False
    if not exists:
        return value
    resolved = candidate.resolve()
    try:
        resolved.relative_to(Path(root).resolve())
    except ValueError as exc:
        raise ValueError("study 文件必须位于工作区内") from exc
    return resolved


def read_study_json(value: str | Path) -> dict[str, Any]:
    text = str(value)
    path = Path(text)
    try:
        is_file = path.is_file()
    except OSError:  # a long JSON string is not a valid Windows path
        is_file = False
    source = path.read_text(encoding="utf-8") if is_file else text
    try:
        payload = json.loads(source)
    except (OSError, ValueError) as exc:
        raise ValueError(
            "无法读取 study 文件：{}".format(exc)
            if is_file
            else "study 不是有效 JSON 对象或文件"
        ) from exc
    if not isinstance(payload, dict):
        raise ValueError("study 必须是 JSON 对象")
    return payload


__all__ = ["read_study_json", "study_value"]