# -*- coding: utf-8 -*-
"""Engineering-drawing PDF export tool."""
from __future__ import annotations

import json
from typing import Any

from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from ..drawing import VIEWS, export_prepared_drawing
from .base import BaseTool
from .policies import EXPORT

_PAPERS = ["a4", "a3"]
_OPTION_KEYS = (
    "views", "paper", "scale", "title", "include_hidden", "include_dimensions",
    "notes", "general_tolerance", "overall_tolerance", "hole_tolerance",
    "part_number", "material", "revision", "hole_callouts", "center_marks",
    "dimensions", "sections", "gdt", "expected_model_revision",
)


class ExportDrawingTool(BaseTool):
    spec = ToolSpec(
        name="export_drawing",
        description=(
            "导出工程图 PDF：中文标题/注释、尺寸公差、孔标注、中心线、剖视剖面线、"
            "GD&T；尺寸/孔/GD&T 仅支持 front/top/right，剖视 offset 为模型毫米。"
            "dimensions: view/from/to/offset/label/tolerance；sections: view/offset/"
            "label；gdt: type/view/at/leader_to/symbol/tolerance/datums/datum。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "expected_model_revision": {"type": "string", "maxLength": 64},
                "path": {"type": "string", "maxLength": 1_000},
                "views": {
                    "type": "array",
                    "items": {"type": "string", "enum": list(VIEWS)},
                    "minItems": 1,
                    "maxItems": len(VIEWS),
                },
                "paper": {"type": "string", "enum": _PAPERS},
                "scale": {"type": "number", "minimum": 0},
                "title": {"type": "string", "maxLength": 120},
                "include_hidden": {"type": "boolean"},
                "include_dimensions": {"type": "boolean"},
                "notes": {
                    "type": "array",
                    "items": {"type": "string", "maxLength": 300},
                    "maxItems": 12,
                },
                "general_tolerance": {"type": "string", "maxLength": 100},
                "overall_tolerance": {"type": "string", "maxLength": 40},
                "hole_tolerance": {"type": "string", "maxLength": 40},
                "part_number": {"type": "string", "maxLength": 60},
                "material": {"type": "string", "maxLength": 60},
                "revision": {"type": "string", "maxLength": 20},
                "hole_callouts": {"type": "boolean"},
                "center_marks": {"type": "boolean"},
                "dimensions": {
                    "type": "array", "items": {"type": "object"},
                    "maxItems": 40,
                },
                "sections": {
                    "type": "array", "items": {"type": "object"},
                    "maxItems": 3,
                },
                "gdt": {
                    "type": "array", "items": {"type": "object"},
                    "maxItems": 20,
                },
            },
            "additionalProperties": False,
        },
        risk=ToolRisk.WRITE,
        **EXPORT,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        options = {
            key: arguments[key] for key in _OPTION_KEYS if key in arguments
        }
        if "path" in arguments:
            options["path"] = arguments["path"]
        service = getattr(ctx, "service", None)
        method = getattr(service, "export_drawing", None)
        if callable(method):
            data = method(ctx.cad, options, ctx.meta, ctx.cancel)
        else:
            prepared = ctx.cad.export_input(
                "pdf", options.get("path"), ctx.meta
            )
            if isinstance(prepared, dict) and prepared.get("ok") is not False:
                data = export_prepared_drawing(prepared, options, ctx.cancel)
            else:
                data = prepared if isinstance(prepared, dict) else {
                    "ok": False,
                    "error": "export_input_failed",
                }
        return ToolResult(
            call_id="",
            name="",
            content=json.dumps(data, ensure_ascii=False, default=str),
            is_error=not bool(data.get("ok", True)),
            cancelled=bool(data.get("cancelled")),
        )


def drawing_tools() -> list[BaseTool]:
    return [ExportDrawingTool()]


__all__ = ["ExportDrawingTool", "drawing_tools"]