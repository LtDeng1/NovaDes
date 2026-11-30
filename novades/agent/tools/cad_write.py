# -*- coding: utf-8 -*-
"""Editor write/run tools.

Split from :mod:`cad` so the tool descriptions can stay detailed without
pushing either module over the per-file line budget.  ``cad`` re-exports these
names, so existing imports keep working.
"""
from __future__ import annotations

from typing import Any

from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from .base import BaseTool
from .cad_shared import expected_revision, result
from .policies import EDITOR_WRITE, RUN


class WriteCodeTool(BaseTool):
    spec = ToolSpec(
        name="write_code",
        description=(
            "把完整 build123d 脚本写入编辑器，但不运行。只用于新建脚本或整份重写；"
            "局部修改优先用 edit_code，避免意外删改长脚本的无关内容。"
            "写入后需要运行请调用 run_current_script。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "code": {"type": "string", "maxLength": 200_000},
                "summary": {"type": "string", "maxLength": 500},
                "expected_revision": {"type": "string", "maxLength": 64},
            },
            "required": ["code"],
            "additionalProperties": False,
        },
        risk=ToolRisk.WRITE,
        **EDITOR_WRITE,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        data = ctx.cad.write_code(
            arguments["code"],
            arguments.get("summary") or "",
            expected_revision(arguments, ctx),
            ctx.meta,
        )
        return result(data, is_error=not data.get("ok", True))


class EditCodeTool(BaseTool):
    spec = ToolSpec(
        name="edit_code",
        description=(
            "精确替换编辑器脚本中的一段文本，不运行。局部修改优先用它，不要为"
            "小改动整份重写。old_string 必须在当前脚本中唯一匹配（或设 "
            "replace_all=true）；先读取代码并带 expected_revision，避免覆盖"
            "用户同时做的手动修改。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "old_string": {"type": "string", "maxLength": 200_000},
                "new_string": {"type": "string", "maxLength": 200_000},
                "replace_all": {"type": "boolean"},
                "expected_revision": {"type": "string", "maxLength": 64},
            },
            "required": ["old_string", "new_string"],
            "additionalProperties": False,
        },
        risk=ToolRisk.WRITE,
        **EDITOR_WRITE,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        data = ctx.cad.edit_code(
            arguments["old_string"],
            arguments["new_string"],
            bool(arguments.get("replace_all")),
            expected_revision(arguments, ctx),
            ctx.meta,
        )
        return result(data, is_error=not data.get("ok", True))


class WriteAndRunTool(BaseTool):
    spec = ToolSpec(
        name="write_and_run",
        description=(
            "把整份 build123d 脚本写入编辑器并立即运行渲染。只用于新建脚本或"
            "确认需要整体重写；局部修改先 edit_code 再 run_current_script，"
            "避免重写时丢失无关代码。返回成功/失败、错误摘要、失败行号、"
            "完整 traceback 和对象列表。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "code": {"type": "string", "maxLength": 200_000},
                "summary": {"type": "string", "maxLength": 500},
                "expected_revision": {"type": "string", "maxLength": 64},
            },
            "required": ["code"],
            "additionalProperties": False,
        },
        risk=ToolRisk.EXECUTE,
        **RUN,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        data = ctx.cad.run_code(
            arguments["code"],
            expected_revision(arguments, ctx),
            ctx.cancel,
            ctx.meta,
        )
        return result(
            data,
            is_error=not data.get("ok", False),
            cancelled=bool(data.get("cancelled")),
        )


class RunCurrentScriptTool(BaseTool):
    spec = ToolSpec(
        name="run_current_script",
        description=(
            "运行编辑器当前脚本并返回渲染结果、错误摘要、行号和对象列表。"
            "配合 edit_code 使用：先精确替换，再运行验证。"
        ),
        parameters={"type": "object", "properties": {}, "additionalProperties": False},
        risk=ToolRisk.EXECUTE,
        **RUN,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        data = ctx.cad.run_code(None, None, ctx.cancel, ctx.meta)
        return result(
            data,
            is_error=not data.get("ok", False),
            cancelled=bool(data.get("cancelled")),
        )


__all__ = [
    "EditCodeTool",
    "RunCurrentScriptTool",
    "WriteAndRunTool",
    "WriteCodeTool",
]