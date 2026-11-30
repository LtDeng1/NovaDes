# -*- coding: utf-8 -*-
"""The ``update_plan`` tool: the model declares its task plan.

The tool itself only validates and echoes; the *loop* owns the state change, so
the plan is applied even when the tool row is collapsed, and the session stays
the single writer.  Keeping the mutation out of the tool also means the plan
survives a UI reload without replaying tool output.
"""
from __future__ import annotations

import json
from typing import Any

from ..contracts import ToolContext, ToolResult
from ..plan import PLAN_SPEC, format_plan_text, parse_plan_steps
from .base import BaseTool


class UpdatePlanTool(BaseTool):
    spec = PLAN_SPEC

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        steps = parse_plan_steps(arguments.get("todos"))
        if steps is None:
            return ToolResult(
                call_id="",
                name=self.spec.name,
                content=(
                    "计划格式不正确：todos 必须是数组，每项包含 title 和 "
                    "status（pending / in_progress / completed）。"
                ),
                is_error=True,
            )
        payload = {
            "ok": True,
            "total": len(steps),
            "completed": sum(1 for step in steps if step.done),
            "plan": format_plan_text(steps),
        }
        return ToolResult(
            call_id="", name=self.spec.name, content=json.dumps(payload, ensure_ascii=False)
        )


__all__ = ["UpdatePlanTool"]
