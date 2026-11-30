# -*- coding: utf-8 -*-
"""Optional SPH simulation (src2 solver through WSL; cpu/cpu-gpu/mpi).

``run_sph`` solves synchronously; ``show_sph_frame`` renders a result frame
in the viewport.  The async job family lives in :mod:`sph_jobs` and is
re-exported here so ``from .sph import ...`` and the registry keep working.
"""
from __future__ import annotations

from typing import Any

from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from ..sph import analyze_sph
from ..sph.viz import FIELDS
from .base import BaseTool
from .policies import SPH, SPH_VIEW
from .solver_plugins import solver_options
from .sph_common import CASE_PARAMETERS, case_root, geometry_items, tool_result
from .sph_jobs import (
    CancelSphJobTool,
    SphJobStatusTool,
    StartSphJobTool,
    sph_job_tools,
)


class RunSphTool(BaseTool):
    spec = ToolSpec(
        name="run_sph",
        description=(
            "可选 SPH 仿真：case=dam 生成 2D Koshizuka 溃坝算例；"
            "case=geometry 把模型实体填充为 3D 粒子（study 需 spacing_m，"
            "part 选实体，walls 默认 auto 映射平面；study.stl 改用外部 STL 网格，"
            "study.node_sets 定义固定/约束粒子集；study.solid 选固体强度剖面"
            "steel_4340/aluminum_6061/elastic_steel/elastic_aluminum 算固体动力学）；"
            "case_dir 运行工作区内已有算例（含 config.ini）。"
            "经 WSL 调用 src2 求解器，先 --validate-only 门禁再求解，"
            "返回帧索引、能量漂移与 checks/findings。后端 cpu/cpu-gpu/mpi"
            "（mpi 拒绝壁面/周期，geometry 配 mpi 自动丢壁面成自由流体；cpu-gpu 无 CUDA 按 CPU）；"
            "restart=true 从最近检查点续算（MPI 须从最后检查点续算并延长终止时间）。"
            "缺少二进制或 WSL 时返回 available=false。"
            "长时间求解建议改用 start_sph_job 异步作业。"
        ),
        parameters=CASE_PARAMETERS,
        risk=ToolRisk.EXECUTE,
        **SPH,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        root = case_root(ctx)
        case = str(arguments.get("case") or "dam").strip().lower()
        items = None
        version = None
        if case == "geometry":
            items, version, error = geometry_items(arguments, ctx)
            if error is not None:
                return tool_result(error)
        data = analyze_sph(solver_options(ctx, arguments, "sph"), root, ctx.cancel, items=items)
        if version is not None:
            data["model_version"] = version
        return tool_result(data)


class ShowSphFrameTool(BaseTool):
    spec = ToolSpec(
        name="show_sph_frame",
        description=(
            "在 3D 视口显示 SPH 粒子帧（按场着色的点云），用于仿真结果审查；"
            "显示后调用 capture_viewport 截图查看。case_dir 是 run_sph 返回的"
            "算例目录；frame 默认最后一帧；虚拟壁面粒子默认隐藏。"
            "支持串行 .vtk 与 MPI .pvtu/.vtu 并行帧（自动拼接各 rank 分片）。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "case_dir": {"type": "string", "maxLength": 500},
                "frame": {
                    "type": "integer",
                    "description": "帧序号（0 起），负数从末尾数，默认 -1。",
                },
                "field": {"type": "string", "enum": list(FIELDS)},
                "fluid_only": {"type": "boolean"},
                "point_size": {"type": "number", "minimum": 1, "maximum": 20},
                "percentile": {
                    "type": "number",
                    "minimum": 1,
                    "maximum": 100,
                    "description": "色标截断百分位，默认 95；100 为全范围。",
                },
                "clear": {
                    "type": "boolean",
                    "description": "显示前清空视口（含 CAD 模型），默认叠加。",
                },
            },
            "required": ["case_dir"],
            "additionalProperties": False,
        },
        risk=ToolRisk.READ,
        **SPH_VIEW,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        method = getattr(ctx.cad, "show_sph_frame", None)
        if not callable(method):
            data = {
                "ok": False,
                "error": "not_supported",
                "message": "当前宿主不支持 SPH 帧显示。",
            }
        else:
            data = method(
                case_dir=str(arguments.get("case_dir") or ""),
                frame=int(arguments.get("frame", -1)),
                field=str(arguments.get("field") or "velocity"),
                fluid_only=bool(arguments.get("fluid_only", True)),
                point_size=float(arguments.get("point_size", 3.0)),
                percentile=float(arguments.get("percentile", 95.0)),
                clear=bool(arguments.get("clear", False)),
                meta=ctx.meta,
            )
        return tool_result(data)


def sph_tools() -> list[BaseTool]:
    return [RunSphTool(), ShowSphFrameTool(), *sph_job_tools()]


__all__ = [
    "CancelSphJobTool",
    "RunSphTool",
    "ShowSphFrameTool",
    "SphJobStatusTool",
    "StartSphJobTool",
    "sph_job_tools",
    "sph_tools",
]
