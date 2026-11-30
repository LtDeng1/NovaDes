# -*- coding: utf-8 -*-
"""Viewport screenshot tool for vision-capable models."""
from __future__ import annotations

import json
from typing import Any

from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from .base import BaseTool
from .policies import VIEWPORT


class CaptureViewportTool(BaseTool):
    spec = ToolSpec(
        name="capture_viewport",
        description=(
            "捕获 3D 视口为 PNG，用于外观检查（颜色、摆放、明显缺口等）。"
            "可用 camera 选择视角（iso/top/front/back/left/right/bottom），"
            "display 选择显示模式（shaded/wireframe/transparent），fit=true "
            "把模型缩放到视图。仅当模型启用了图片输入时截图会附加到下一轮请求；"
            "否则只返回文件路径。path 省略时保存到工作区根目录的 viewport.png。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "maxLength": 1_000},
                "camera": {
                    "type": "string",
                    "enum": [
                        "iso",
                        "top",
                        "front",
                        "back",
                        "left",
                        "right",
                        "bottom",
                    ],
                },
                "display": {
                    "type": "string",
                    "enum": ["shaded", "wireframe", "transparent"],
                },
                "fit": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
        risk=ToolRisk.READ,
        **VIEWPORT,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        capture = getattr(ctx.cad, "capture_viewport", None)
        if not callable(capture):
            return _result(
                {
                    "ok": False,
                    "error": "viewport_unavailable",
                    "message": "当前 CAD 主机不支持视口截图。",
                },
                is_error=True,
            )
        data = capture(
            str(arguments.get("path") or ""),
            ctx.meta,
            camera=str(arguments.get("camera") or ""),
            display=str(arguments.get("display") or ""),
            fit=bool(arguments.get("fit") or False),
        )
        vision = bool((ctx.meta or {}).get("vision"))
        images: list[str] = []
        if isinstance(data, dict) and data.get("ok"):
            data = dict(data)
            data["vision"] = vision
            if vision and data.get("absolute_path"):
                images = [str(data["absolute_path"])]
            elif not vision:
                data["message"] = (
                    "当前模型未启用图片输入，截图已保存但不能直接查看；"
                    "请根据几何数据或让用户切换到视觉模型。"
                )
        return _result(
            data,
            is_error=not (isinstance(data, dict) and data.get("ok")),
            cancelled=bool(isinstance(data, dict) and data.get("cancelled")),
            images=images,
        )


def _result(
    payload: Any, is_error: bool = False, cancelled: bool = False,
    images: list[str] | None = None,
) -> ToolResult:
    return ToolResult(
        call_id="",
        name="",
        content=json.dumps(payload, ensure_ascii=False, default=str),
        is_error=is_error,
        cancelled=cancelled,
        images=list(images or []),
    )


def viewport_tools() -> list[BaseTool]:
    return [CaptureViewportTool()]


__all__ = ["CaptureViewportTool", "viewport_tools"]