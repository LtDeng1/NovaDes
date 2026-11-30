# -*- coding: utf-8 -*-
"""Imported-document inspection with a process-local cache."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from ..documents import report_document
from .base import BaseTool
from .fs_common import resolve
from .policies import INSPECT


def _workspace_root(ctx: ToolContext) -> str:
    meta = ctx.meta or {}
    root = str(meta.get("workspace_id") or ctx.workspace_root or "")
    if not root:
        try:
            root = str(ctx.cad.workspace_root())
        except Exception:  # noqa: BLE001 - fall back to an explicit error
            root = ""
    return root


class InspectDocumentTool(BaseTool):
    spec = ToolSpec(
        name="inspect_document",
        description=(
            "导入工作区内的 STEP/STP、BREP 或 STL 文件并测量几何，不会把对象"
            "加入当前模型树。重复检查同一路径会命中进程内文档缓存（文件大小或"
            "mtime 变化后自动失效）。deep=true 追加布尔有效性和拓扑检查。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "maxLength": 1_000},
                "deep": {"type": "boolean"},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        risk=ToolRisk.READ,
        **INSPECT,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        root = _workspace_root(ctx)
        target = resolve(root, str(arguments.get("path") or ""))
        if target is None:
            data = {
                "ok": False,
                "error": "path_outside_workspace",
                "message": "文档路径必须位于工作区内。",
            }
        elif not target.is_file():
            data = {
                "ok": False,
                "error": "document_missing",
                "message": "文件不存在：{}".format(
                    Path(arguments.get("path") or "").name
                ),
            }
        else:
            deep = bool(arguments.get("deep"))
            service = getattr(ctx, "service", None)
            method = getattr(service, "inspect_document", None)
            if callable(method):
                data = method(
                    ctx.cad, str(target), deep, ctx.meta, ctx.cancel
                )
            else:
                data = report_document(str(target), deep, ctx.cancel)
        return ToolResult(
            call_id="",
            name="",
            content=json.dumps(data, ensure_ascii=False, default=str),
            is_error=not bool(data.get("ok", True)),
            cancelled=bool(data.get("cancelled")),
        )


def document_tools() -> list[BaseTool]:
    return [InspectDocumentTool()]


__all__ = ["InspectDocumentTool", "document_tools"]