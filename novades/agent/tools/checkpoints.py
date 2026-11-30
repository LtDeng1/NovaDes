# -*- coding: utf-8 -*-
"""Checkpoint tools: list Agent write snapshots and restore one."""
from __future__ import annotations

import json
from typing import Any

from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from .base import BaseTool
from .policies import CHECKPOINT, CHECKPOINT_READ


def _json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, default=str)


def _result(payload: Any, is_error: bool = False) -> ToolResult:
    return ToolResult(call_id="", name="", content=_json(payload), is_error=is_error)


class ListCheckpointsTool(BaseTool):
    spec = ToolSpec(
        name="list_checkpoints",
        description=(
            "列出本会话中 Agent 写入前的检查点（脚本和本次运行改动的项目文件，"
            "最新在前）。修改导致错误时，可用 restore_checkpoint 回到某次写入前的状态。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 50}
            },
            "additionalProperties": False,
        },
        risk=ToolRisk.READ,
        **CHECKPOINT_READ,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        data = ctx.cad.list_checkpoints(ctx.meta, arguments.get("limit") or 20)
        return _result(data, is_error=not data.get("ok", True))


class RestoreCheckpointTool(BaseTool):
    spec = ToolSpec(
        name="restore_checkpoint",
        description=(
            "把编辑器脚本和该检查点覆盖的项目文件恢复到写入前的快照。"
            "默认恢复后立即运行脚本，让对象树/画布与脚本一致；"
            "传 rerun=false 只恢复不运行，结果会标记 model_stale 并提示运行当前脚本。"
            "用户在其他程序中改过的文件会保留并在结果中列为冲突。"
            "恢复本身也会先保存当前状态，便于再次回退。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "checkpoint_id": {"type": "string", "maxLength": 120},
                "rerun": {
                    "type": "boolean",
                    "default": True,
                    "description": "恢复后是否立即运行恢复的脚本。",
                },
            },
            "required": ["checkpoint_id"],
            "additionalProperties": False,
        },
        risk=ToolRisk.WRITE,
        **CHECKPOINT,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        rerun = arguments.get("rerun")
        data = ctx.cad.restore_checkpoint(
            arguments["checkpoint_id"],
            ctx.meta,
            rerun=True if rerun is None else bool(rerun),
            cancel=ctx.cancel,
        )
        return _result(data, is_error=not data.get("ok", True))


def checkpoint_tools() -> list[BaseTool]:
    return [ListCheckpointsTool(), RestoreCheckpointTool()]