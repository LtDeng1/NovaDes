# -*- coding: utf-8 -*-
"""Optional finite-element check (CalculiX, equivalent cantilever beam)."""
from __future__ import annotations

import json
from typing import Any

from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from ..model_version import reference_version_error
from ..fea import DIRECTIONS, analyze_fea
from .base import BaseTool
from .policies import FEA
from .solver_plugins import solver_options


class RunFeaTool(BaseTool):
    spec = ToolSpec(
        name="run_fea",
        description=(
            "可选 FEA：beam=包围盒悬臂梁 C3D8；part=netgen C3D10 零件；"
            "无 netgen/ccx 时不可用。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "expected_model_revision": {"type": "string", "maxLength": 64},
                "mode": {"type": "string"},
                "study": {
                    "type": ["object", "string"],
                    "description": "part 研究参数或 JSON 文件",
                },
                "part": {"type": "string", "maxLength": 200},
                "length": {"type": "number", "exclusiveMinimum": 0},
                "width": {"type": "number", "exclusiveMinimum": 0},
                "height": {"type": "number", "exclusiveMinimum": 0},
                "direction": {
                    "type": "string",
                    "enum": list(DIRECTIONS),
                },
                "load_n": {"type": "number"},
                "youngs_mpa": {"type": "number", "exclusiveMinimum": 0},
                "poisson": {"type": "number", "minimum": 0, "maximum": 0.49},
                "yield_mpa": {"type": "number", "exclusiveMinimum": 0},
                "nx": {"type": "integer", "minimum": 1, "maximum": 40},
                "ny": {"type": "integer", "minimum": 1, "maximum": 40},
                "nz": {"type": "integer", "minimum": 1, "maximum": 40},
                "material": {"type": "string", "maxLength": 40},
                "solver": {"type": "string", "maxLength": 500},
                "timeout": {
                    "type": "number",
                    "minimum": 1,
                    "maximum": 3_600,
                },
            },
            "additionalProperties": False,
        },
        risk=ToolRisk.EXECUTE,
        **FEA,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        service = getattr(ctx, "service", None)
        method = getattr(service, "run_fea", None)
        if callable(method):
            data = method(ctx.cad, arguments, ctx.meta, ctx.cancel)
        else:
            names = [arguments["part"]] if arguments.get("part") else None
            prepared = ctx.cad.geometry_input(names, ctx.meta)
            if not isinstance(prepared, dict) or prepared.get("ok") is False:
                data = prepared if isinstance(prepared, dict) else {
                    "ok": False,
                    "error": "geometry_input_failed",
                }
            elif mismatch := reference_version_error(
                prepared.get("model_version"), arguments.get("expected_model_revision", "")
            ):
                data = mismatch
            else:
                root = str(
                    (ctx.meta or {}).get("workspace_id")
                    or ctx.workspace_root
                    or ""
                )
                data = analyze_fea(
                    prepared.get("items") or [],
                    solver_options(ctx, arguments, "fea"),
                    root,
                    ctx.cancel,
                )
                data["model_version"] = prepared.get("model_version")
        return ToolResult(
            call_id="",
            name="",
            content=json.dumps(data, ensure_ascii=False, default=str),
            is_error=not bool(data.get("ok", True)),
            cancelled=bool(data.get("cancelled")),
        )


def fea_tools() -> list[BaseTool]:
    return [RunFeaTool()]


__all__ = ["RunFeaTool", "fea_tools"]
