# -*- coding: utf-8 -*-
"""Stable object and face reference listing."""
from __future__ import annotations

import json
from typing import Any

from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from ..references import object_references
from .base import BaseTool
from .policies import INSPECT


def _payload(
    prepared: dict[str, Any],
    faces: bool,
    max_faces: int,
    cancel: Any,
) -> dict[str, Any]:
    if not isinstance(prepared, dict) or prepared.get("ok") is False:
        return prepared if isinstance(prepared, dict) else {
            "ok": False,
            "error": "geometry_input_failed",
        }
    if cancel is not None and getattr(cancel, "is_set", lambda: False)():
        return {
            "ok": False,
            "cancelled": True,
            "error": "cancelled",
            "message": "引用列举已取消。",
        }
    refs = object_references(
        prepared.get("items") or [],
        max_faces=max_faces if faces else 0,
    )
    return {
        "ok": True,
        "objects": [ref.as_dict(include_faces=faces) for ref in refs],
        "model_version": prepared.get("model_version"),
    }


class ListReferencesTool(BaseTool):
    spec = ToolSpec(
        name="list_references",
        description=(
            "列出模型对象的稳定引用和面引用。引用由几何指纹生成（面类型、面积、"
            "质心、法向），同一模型重复运行保持稳定；提供 fingerprint 和 "
            "centroid 供编辑后重新匹配。names 可按对象名子串过滤。这只是引用"
            "清单，不会修改模型。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "names": {
                    "type": "array",
                    "items": {"type": "string", "maxLength": 200},
                    "maxItems": 20,
                },
                "faces": {"type": "boolean"},
                "max_faces": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 500,
                },
            },
            "additionalProperties": False,
        },
        risk=ToolRisk.READ,
        **INSPECT,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        names = arguments.get("names") or None
        faces = bool(arguments.get("faces", True))
        max_faces = int(arguments.get("max_faces") or 80)
        service = getattr(ctx, "service", None)
        method = getattr(service, "list_references", None)
        if callable(method):
            data = method(
                ctx.cad, names, faces, max_faces, ctx.meta, ctx.cancel
            )
        else:
            prepared = ctx.cad.geometry_input(names, ctx.meta)
            data = _payload(prepared, faces, max_faces, ctx.cancel)
        return ToolResult(
            call_id="",
            name="",
            content=json.dumps(data, ensure_ascii=False, default=str),
            is_error=not bool(data.get("ok", True)),
            cancelled=bool(data.get("cancelled")),
        )


def reference_tools() -> list[BaseTool]:
    return [ListReferencesTool()]


__all__ = ["ListReferencesTool", "reference_tools"]