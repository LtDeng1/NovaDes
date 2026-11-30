# -*- coding: utf-8 -*-
"""Manufacturing (DFM) check tool."""
from __future__ import annotations

import json
from typing import Any

from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from ..dfm import PROCESSES, check_dfm
from .base import BaseTool
from .policies import INSPECT


class CheckDfmTool(BaseTool):
    spec = ToolSpec(
        name="check_dfm",
        description=(
            "按制造工艺检查当前模型：process=cnc / sheet / molding / printing。"
            "先测量包围盒、体积、面积、实体数、圆柱半径、采样壁厚和（打印）"
            "悬垂面积，再套用通用设计规则。每条 finding 有 pass/fail/warning/"
            "not_checked 状态、实测值和判定依据；not_checked 不能当作通过。"
            "options 可给 min_wall、thickness、tolerance、max_overhang_fraction 等。"
            "规则是通用经验值，不是车间极限或 DFM 认证。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "process": {"type": "string", "enum": list(PROCESSES)},
                "names": {
                    "type": "array",
                    "items": {"type": "string", "maxLength": 200},
                    "maxItems": 20,
                },
                "options": {
                    "type": "object",
                    "properties": {
                        "min_wall": {"type": "number", "exclusiveMinimum": 0},
                        "max_wall": {"type": "number", "exclusiveMinimum": 0},
                        "thickness": {"type": "number", "exclusiveMinimum": 0},
                        "tolerance": {"type": "number", "minimum": 0},
                        "min_bend_radius": {
                            "type": "number",
                            "exclusiveMinimum": 0,
                        },
                        "tool_diameter": {
                            "type": "number",
                            "exclusiveMinimum": 0,
                        },
                        "overhang_deg": {
                            "type": "number",
                            "minimum": 0,
                            "maximum": 90,
                        },
                        "max_overhang_fraction": {
                            "type": "number",
                            "minimum": 0,
                            "maximum": 1,
                        },
                        "max_wall_ratio": {
                            "type": "number",
                            "minimum": 1,
                        },
                        "material": {"type": "string", "maxLength": 80},
                    },
                    "additionalProperties": False,
                },
            },
            "required": ["process"],
            "additionalProperties": False,
        },
        risk=ToolRisk.READ,
        **INSPECT,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        process = str(arguments.get("process") or "")
        names = arguments.get("names") or None
        options = arguments.get("options") or {}
        service = getattr(ctx, "service", None)
        method = getattr(service, "check_dfm", None)
        if callable(method):
            data = method(
                ctx.cad, names, ctx.meta, process, options, ctx.cancel
            )
        else:
            prepared = ctx.cad.geometry_input(names, ctx.meta)
            if not isinstance(prepared, dict) or prepared.get("ok") is False:
                data = prepared if isinstance(prepared, dict) else {
                    "ok": False,
                    "error": "geometry_input_failed",
                }
            else:
                data = check_dfm(
                    prepared.get("items") or [], process, options, ctx.cancel
                )
                data["ok"] = not bool(data.get("cancelled"))
                data["model_version"] = prepared.get("model_version")
        return ToolResult(
            call_id="",
            name="",
            content=json.dumps(data, ensure_ascii=False, default=str),
            is_error=not bool(data.get("ok", True)),
            cancelled=bool(data.get("cancelled")),
        )


def dfm_tools() -> list[BaseTool]:
    return [CheckDfmTool()]


__all__ = ["CheckDfmTool", "dfm_tools"]