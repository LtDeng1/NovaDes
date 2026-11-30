# -*- coding: utf-8 -*-
"""Tool for reading oversized results that were saved to disk."""
from __future__ import annotations

from typing import Any

from ..artifacts import (
    DEFAULT_READ_CHARS,
    MAX_READ_CHARS,
    artifact_session_key,
    artifact_store_for,
)
from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from .base import BaseTool
from .fs_common import fail, ok
from .policies import ARTIFACT_READ


class ReadArtifactTool(BaseTool):
    spec = ToolSpec(
        name="read_artifact",
        description=(
            "分段读取因过大而保存到本地的完整工具结果。结果被截断时，返回 JSON 的 "
            "artifact.id 就是引用；用它和 offset/limit（字符偏移）继续读取。"
            "只在需要完整 traceback、对象清单、几何检查报告或导出记录时使用，"
            "不要为了同一份内容重复调用原工具。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "artifact_id": {"type": "string", "maxLength": 80},
                "offset": {"type": "integer", "minimum": 0},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": MAX_READ_CHARS,
                },
            },
            "required": ["artifact_id"],
            "additionalProperties": False,
        },
        risk=ToolRisk.READ,
        **ARTIFACT_READ,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        artifact_id = str(arguments["artifact_id"])
        data = artifact_store_for(ctx).load(
            artifact_session_key(ctx),
            artifact_id,
            arguments.get("offset") or 0,
            arguments.get("limit") or DEFAULT_READ_CHARS,
        )
        if data is None:
            return fail(
                "artifact_not_found",
                message=(
                    "找不到该会话保存的结果 {}。只能读取本会话中由工具结果"
                    "落盘生成的 artifact_id。".format(artifact_id)
                ),
                artifact_id=artifact_id,
            )
        payload = {"ok": True}
        payload.update(data)
        return ok(payload)


def artifact_tools() -> list[BaseTool]:
    return [ReadArtifactTool()]