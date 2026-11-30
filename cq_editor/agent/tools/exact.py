# -*- coding: utf-8 -*-
"""Deep geometry check tool (soundness, topology, self-intersections)."""
from __future__ import annotations

import json
from typing import Any

from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from ..exact_report import check_objects
from .base import BaseTool
from .policies import INSPECT

_CHECKS = [
    "sound",
    "topology",
    "self_intersections",
    "boundary_edges",
    "overlap",
]


class CheckGeometryTool(BaseTool):
    spec = ToolSpec(
        name="check_geometry",
        description=(
            "对当前模型做深度几何检查：sound（布尔参数有效性）、topology"
            "（BRepCheck 错误代码与数量）、self_intersections（自交）、"
            "boundary_edges（自由边数量）、overlap（对象两两干涉体积）。"
            "这些检查比 inspect_geometry 慢；默认只跑 sound + topology。"
            "返回逐对象结果、干涉对和汇总；有 finding 不代表已通过制造检查。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "names": {
                    "type": "array",
                    "items": {"type": "string", "maxLength": 200},
                    "maxItems": 20,
                },
                "checks": {
                    "type": "array",
                    "items": {"type": "string", "enum": _CHECKS},
                    "minItems": 1,
                    "maxItems": len(_CHECKS),
                },
            },
            "additionalProperties": False,
        },
        risk=ToolRisk.READ,
        **INSPECT,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        names = arguments.get("names") or None
        checks = arguments.get("checks") or ["sound", "topology"]
        service = getattr(ctx, "service", None)
        method = getattr(service, "check_geometry", None)
        if callable(method):
            data = method(ctx.cad, names, ctx.meta, checks, ctx.cancel)
        else:
            prepared = ctx.cad.geometry_input(names, ctx.meta)
            if not isinstance(prepared, dict) or prepared.get("ok") is False:
                data = prepared if isinstance(prepared, dict) else {
                    "ok": False,
                    "error": "geometry_input_failed",
                }
            else:
                data = check_objects(
                    prepared.get("items") or [], checks, ctx.cancel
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


def exact_tools() -> list[BaseTool]:
    return [CheckGeometryTool()]


__all__ = ["CheckGeometryTool", "exact_tools"]