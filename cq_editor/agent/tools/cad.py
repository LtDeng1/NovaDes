# -*- coding: utf-8 -*-
"""CAD read/inspect/export tools.

Editor write and run tools live in :mod:`cad_write` and are re-exported here,
so ``cq_editor.agent.tools.cad`` remains the stable entry point.
"""
from __future__ import annotations

from typing import Any

from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from .base import BaseTool
from .cad_shared import result
from .cad_write import (
    EditCodeTool,
    RunCurrentScriptTool,
    WriteAndRunTool,
    WriteCodeTool,
)
from .policies import EXPORT, INSPECT, READ, RUN

_EXPORT_FORMATS = ["step", "stl", "brep", "gltf", "svg", "dxf", "pdf"]


class GetWorkspaceStateTool(BaseTool):
    spec = ToolSpec(
        name="get_workspace_state",
        description=(
            "读取当前 NovaDes 工作区：编辑器脚本、文件名、最近一次运行错误、"
            "模型对象列表和选中对象。开始修改前先调用它。"
        ),
        parameters={"type": "object", "properties": {}, "additionalProperties": False},
        risk=ToolRisk.READ,
        **READ,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        return result(ctx.cad.get_state())


class GetEditorCodeTool(BaseTool):
    spec = ToolSpec(
        name="get_editor_code",
        description=(
            "读取当前编辑器中的完整 Python 脚本、文件名和 revision；"
            "需要精确修改时使用，随后把 revision 作为 expected_revision 传入写工具。"
        ),
        parameters={"type": "object", "properties": {}, "additionalProperties": False},
        risk=ToolRisk.READ,
        **READ,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        return result(ctx.cad.get_code())


class InspectGeometryTool(BaseTool):
    spec = ToolSpec(
        name="inspect_geometry",
        description=(
            "读取当前模型对象的几何验收数据：包围盒（min/max/尺寸）、体积、"
            "表面积、实体/面/边/顶点数量、是否有效、圆柱面半径。孔特征同时"
            "给出 through 与 through_state（through/blind/unknown），unknown "
            "表示孔的通盲无法可靠判定。可用 names "
            "按对象名（不区分大小写，子串匹配）过滤。运行成功后用它核对用户给出的尺寸。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "names": {
                    "type": "array",
                    "items": {"type": "string", "maxLength": 200},
                    "maxItems": 20,
                }
            },
            "additionalProperties": False,
        },
        risk=ToolRisk.READ,
        **INSPECT,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        names = arguments.get("names") or None
        service = getattr(ctx, "service", None)
        method = getattr(service, "inspect_geometry", None)
        if callable(method):
            data = method(ctx.cad, names, ctx.meta, ctx.cancel)
        else:
            data = ctx.cad.inspect_geometry(names, ctx.meta)
        return result(
            data,
            is_error=not data.get("ok", True),
            cancelled=bool(data.get("cancelled")),
        )


class GetRuntimeErrorTool(BaseTool):
    spec = ToolSpec(
        name="get_runtime_error",
        description=(
            "读取最近一次脚本运行的错误上下文（摘要、失败行号、代码片段、完整 traceback）。"
            "修复错误前调用它。"
        ),
        parameters={"type": "object", "properties": {}, "additionalProperties": False},
        risk=ToolRisk.READ,
        **READ,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        error = ctx.cad.get_runtime_error()
        return result({"has_error": bool(error), "error": error})


class GetModelObjectsTool(BaseTool):
    spec = ToolSpec(
        name="get_model_objects",
        description="读取当前 3D 模型树中的对象名称、类型和层级，用于确认建模结果。",
        parameters={"type": "object", "properties": {}, "additionalProperties": False},
        risk=ToolRisk.READ,
        **READ,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        return result({"objects": ctx.cad.get_objects()})


class ExportModelTool(BaseTool):
    spec = ToolSpec(
        name="export_model",
        description=(
            "导出当前模型。STEP 回读通过才交付。默认路径是工作区根目录的 "
            "export.<格式>。PDF 默认四视图，中文、公差、孔标注、剖视或 GD&T 用 export_drawing。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "format": {"type": "string", "enum": _EXPORT_FORMATS},
                "path": {"type": "string", "maxLength": 1_000},
            },
            "required": ["format"],
            "additionalProperties": False,
        },
        risk=ToolRisk.WRITE,
        **EXPORT,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        fmt = arguments["format"]
        path = arguments.get("path") or None
        service = getattr(ctx, "service", None)
        method = getattr(service, "export_model", None)
        if callable(method):
            data = method(ctx.cad, fmt, path, ctx.meta, ctx.cancel)
        else:
            data = ctx.cad.export_model(fmt, path, ctx.meta)
        return result(
            data,
            is_error=not data.get("ok", True),
            cancelled=bool(data.get("cancelled")),
        )


def cad_tools() -> list[BaseTool]:
    return [
        GetWorkspaceStateTool(),
        GetEditorCodeTool(),
        WriteCodeTool(),
        EditCodeTool(),
        WriteAndRunTool(),
        RunCurrentScriptTool(),
        GetRuntimeErrorTool(),
        GetModelObjectsTool(),
        InspectGeometryTool(),
        ExportModelTool(),
    ]


__all__ = [
    "EditCodeTool",
    "ExportModelTool",
    "GetEditorCodeTool",
    "GetModelObjectsTool",
    "GetRuntimeErrorTool",
    "GetWorkspaceStateTool",
    "InspectGeometryTool",
    "RunCurrentScriptTool",
    "WriteAndRunTool",
    "WriteCodeTool",
    "cad_tools",
]
