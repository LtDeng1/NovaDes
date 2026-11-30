# -*- coding: utf-8 -*-
"""Shared helpers for the SPH tool family (sync run + async jobs).

Kept in its own module so ``sph.py`` (run/show) and ``sph_jobs.py``
(start/status/cancel) can reuse the result wrapper, the geometry snapshot
gate and the case-parameter schema without a circular import.
"""
from __future__ import annotations

import json
from typing import Any

from ..contracts import ToolContext, ToolResult
from ..model_version import reference_version_error


def tool_result(data: dict[str, Any]) -> ToolResult:
    return ToolResult(
        call_id="",
        name="",
        content=json.dumps(data, ensure_ascii=False, default=str),
        is_error=not bool(data.get("ok", True)),
        cancelled=bool(data.get("cancelled")),
    )


def case_root(ctx: ToolContext) -> str:
    return str((ctx.meta or {}).get("workspace_id") or ctx.workspace_root or "")


def study_uses_stl(arguments: dict[str, Any], root: str) -> bool:
    """True when the geometry study sources its volume from an external STL."""
    study = arguments.get("study")
    if isinstance(study, dict):
        return bool(str(study.get("stl") or "").strip())
    if study is None:
        return False
    from ..fea.study_io import read_study_json, study_value

    try:
        payload = read_study_json(study_value(study, root))
    except (ValueError, OSError):
        return False
    return bool(str(payload.get("stl") or "").strip())


def geometry_items(
    arguments: dict[str, Any], ctx: ToolContext
) -> tuple[Any, Any, dict[str, Any] | None]:
    """Snapshots the model for geometry mode.

    Returns ``(items, model_version, error)``; ``error`` is a result dict to
    return immediately when the snapshot or the revision gate fails.  An
    external STL source (``study.stl``) needs no model snapshot, so the gate
    is skipped and the case is filled from the mesh file instead.
    """
    if study_uses_stl(arguments, case_root(ctx)):
        return None, None, None
    prepared = ctx.cad.geometry_input(None, ctx.meta)
    if not isinstance(prepared, dict) or prepared.get("ok") is False:
        data = prepared if isinstance(prepared, dict) else {
            "ok": False, "error": "geometry_input_failed",
        }
        return None, None, data
    mismatch = reference_version_error(
        prepared.get("model_version"),
        arguments.get("expected_model_revision", ""),
    )
    if mismatch:
        return None, None, mismatch
    return prepared.get("items") or [], prepared.get("model_version"), None


# Case-source parameters shared by run_sph and start_sph_job.
CASE_PARAMETERS: dict[str, Any] = {
    "type": "object",
    "properties": {
        "case_dir": {
            "type": "string", "maxLength": 500,
            "description": "工作区内已有算例目录（含 config.ini）。",
        },
        "case": {
            "type": "string", "enum": ["dam", "geometry"],
            "description": "内置算例，默认 dam；与 case_dir 二选一。",
        },
        "part": {
            "type": "string", "maxLength": 200,
            "description": "geometry 模式的流体实体名称（省略用全部实体）。",
        },
        "expected_model_revision": {"type": "string", "maxLength": 64},
        "study": {
            "type": ["object", "string"],
            "description": "研究参数或 JSON 文件；case_dir 模式只读 checks。",
        },
        "backend": {"type": "string", "enum": ["cpu", "cpu-gpu", "mpi"]},
        "precision": {"type": "string", "enum": ["single", "double"]},
        "solver": {
            "type": "string", "maxLength": 500,
            "description": "显式 sph 二进制路径，省略时按发现链查找。",
        },
        "threads": {"type": "integer", "minimum": 1, "maximum": 64},
        "procs": {
            "type": "integer", "minimum": 1, "maximum": 64,
            "description": "mpi 后端的进程数（mpirun -np），默认同 threads。",
        },
        "restart": {
            "type": ["boolean", "integer"],
            "description": "true 从最近检查点续算；正整数指定续算步。",
        },
        "checkpoint_interval": {
            "type": "integer", "minimum": 1,
            "description": "检查点保存间隔（步），默认 500。",
        },
        "timeout": {"type": "number", "minimum": 1, "maximum": 7200},
    },
    "additionalProperties": False,
}

__all__ = ["CASE_PARAMETERS", "case_root", "geometry_items", "study_uses_stl", "tool_result"]