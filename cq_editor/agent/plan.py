# -*- coding: utf-8 -*-
"""Model-declared task plan ("todo list").

ZCode renders the plan twice: a collapsible panel above the composer
(``TodoPanel``) and a step list inside the ``TodoWrite`` tool row.  NovaDes
keeps one source of truth — the plan lives on the session, the loop applies it
when the model calls ``update_plan``, and both surfaces read the same steps.

The parser mirrors ZCode's ``tool-plan-adapter``: a payload may be a list or a
JSON string, each step may be a bare string or an object using any of several
title keys, and a status may be written ``in_progress`` or ``in-progress``.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .contracts import (
    ToolCancelMode,
    ToolCancellationPolicy,
    ToolExecutionMode,
    ToolRisk,
    ToolSideEffectScope,
    ToolSpec,
    ToolTimeoutPolicy,
)

PLAN_TOOL_NAME = "update_plan"
STATUSES = ("pending", "in_progress", "completed")
_GLYPHS = {"completed": "✓", "in_progress": "▸", "pending": "○"}
_TITLE_KEYS = ("content", "step", "title", "text", "activeForm")
_COLLECTION_KEYS = ("todos", "plan", "steps", "items")


@dataclass
class PlanStep:
    """One line of the plan; ``status`` is always one of :data:`STATUSES`."""

    id: str
    title: str
    status: str = "pending"

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "title": self.title, "status": self.status}

    @property
    def done(self) -> bool:
        return self.status == "completed"

    @property
    def glyph(self) -> str:
        return _GLYPHS.get(self.status, "○")


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _status(value: Any) -> str | None:
    text = _text(value).replace("-", "_").lower()
    return text if text in STATUSES else None


def _step_from(value: Any, index: int) -> PlanStep | None:
    if isinstance(value, str):
        title = value.strip()
        if not title:
            return None
        # A bare string list is treated as "the first step is running", which
        # is how ZCode reads shorthand plans.
        status = "in_progress" if index == 0 else "pending"
        return PlanStep(id=title, title=title, status=status)
    if not isinstance(value, dict):
        return None
    title = ""
    for key in _TITLE_KEYS:
        title = _text(value.get(key))
        if title:
            break
    status = _status(value.get("status"))
    if not title or status is None:
        return None
    return PlanStep(id=_text(value.get("id")) or title, title=title, status=status)


def _collection(value: Any) -> list[Any] | None:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            return None
    if isinstance(value, list):
        return value
    if not isinstance(value, dict):
        return None
    for key in _COLLECTION_KEYS:
        if isinstance(value.get(key), list):
            return value[key]
    return None


def parse_plan_steps(value: Any) -> list[PlanStep] | None:
    """Normalises a plan payload; ``None`` means the payload is malformed."""
    items = _collection(value)
    if items is None:
        return None
    steps = [_step_from(item, index) for index, item in enumerate(items)]
    if any(step is None for step in steps):
        return None
    return steps


def steps_from_dicts(payload: Any) -> list[PlanStep]:
    """Lenient restore used for persisted sessions (never fails)."""
    steps = parse_plan_steps(payload)
    return steps or []


def format_plan_text(steps: list[PlanStep]) -> str:
    """Plain-text list used inside the tool row's expandable detail."""
    return "\n".join("{} {}".format(step.glyph, step.title) for step in steps)


PLAN_SPEC = ToolSpec(
    name=PLAN_TOOL_NAME,
    description=(
        "更新本次任务的待办计划。开始多步建模任务时先列出步骤，之后每完成一步就用"
        "同一工具更新状态。步骤标题保持简短；status 取 pending、in_progress、"
        "completed，同一时间只保留一个 in_progress。任务结束时把全部步骤标为 completed。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "todos": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string", "maxLength": 120},
                        "status": {"type": "string", "enum": list(STATUSES)},
                    },
                    "required": ["title", "status"],
                },
            }
        },
        "required": ["todos"],
    },
    risk=ToolRisk.READ,
    side_effect_scope=ToolSideEffectScope.SESSION,
    execution=ToolExecutionMode.UI,
    timeout=ToolTimeoutPolicy(seconds=10.0),
    cancellation=ToolCancellationPolicy(ToolCancelMode.NONE),
    output_schema={
        "type": "object",
        "properties": {
            "ok": {"type": "boolean"},
            "total": {"type": "integer"},
            "completed": {"type": "integer"},
            "plan": {"type": "string"},
        },
        "required": ["ok", "total", "completed", "plan"],
        "additionalProperties": False,
    },
)


__all__ = [
    "PLAN_SPEC",
    "PLAN_TOOL_NAME",
    "STATUSES",
    "PlanStep",
    "format_plan_text",
    "parse_plan_steps",
    "steps_from_dicts",
]
