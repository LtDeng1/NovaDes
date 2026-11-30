# -*- coding: utf-8 -*-
"""Async SPH job tools: start_sph_job / sph_job_status / sph_job_cancel.

The start tool snapshots geometry (geometry mode) on its service lane, then
hands the case to the per-workspace SphJobManager, which solves on a daemon
thread and returns a job id immediately.  Status and cancel only touch the
manager, so they run on the worker lane and never block on the solve.
"""
from __future__ import annotations

from typing import Any

from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from ..sph.jobs import get_manager
from .base import BaseTool
from .policies import SPH_JOB_CANCEL, SPH_JOB_QUERY, SPH_JOB_START
from .solver_plugins import solver_options
from .sph_common import CASE_PARAMETERS, case_root, geometry_items, tool_result


class StartSphJobTool(BaseTool):
    spec = ToolSpec(
        name="start_sph_job",
        description=(
            "异步启动 SPH 仿真作业（参数同 run_sph：case=dam/geometry 或 case_dir，"
            "backend=cpu/cpu-gpu/mpi，restart 续算）。立即返回 job_id，求解在后台线程"
            "进行，不阻塞其他工具；用 sph_job_status 轮询结果，sph_job_cancel 取消。"
            "适合长时间求解；geometry 模式在启动时快照模型实体。"
        ),
        parameters=CASE_PARAMETERS,
        risk=ToolRisk.EXECUTE,
        **SPH_JOB_START,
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
        data = get_manager(root).start(solver_options(ctx, arguments, "sph"), items=items)
        if version is not None:
            data["model_version"] = version
        return tool_result(data)


class SphJobStatusTool(BaseTool):
    spec = ToolSpec(
        name="sph_job_status",
        description=(
            "查询 SPH 作业状态。运行中返回 status=running 与已用时间；结束返回完整"
            "结果（帧索引、能量漂移、checks/findings，同 run_sph）。wait 可阻塞等待"
            "至多该秒数（≤25）以便一次调用拿到结果；省略则立即返回当前状态。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "job_id": {"type": "string", "maxLength": 64},
                "wait": {
                    "type": "number", "minimum": 0, "maximum": 25,
                    "description": "阻塞等待秒数（≤25），0/省略立即返回。",
                },
            },
            "required": ["job_id"],
            "additionalProperties": False,
        },
        risk=ToolRisk.READ,
        **SPH_JOB_QUERY,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        job_id = str(arguments.get("job_id") or "").strip()
        if not job_id:
            return tool_result({
                "ok": False, "error": "missing_job_id",
                "message": "必须提供 start_sph_job 返回的 job_id。",
            })
        manager = get_manager(case_root(ctx))
        wait = min(25.0, max(0.0, float(arguments.get("wait") or 0)))
        data = manager.wait(job_id, timeout=wait) if wait > 0 else manager.status(job_id)
        return tool_result(data)


class CancelSphJobTool(BaseTool):
    spec = ToolSpec(
        name="sph_job_cancel",
        description=(
            "取消运行中的 SPH 作业：置位取消信号，后台线程终止 WSL 求解进程并返回"
            "cancelled 结果。已保存的检查点可用 run_sph/start_sph_job 的 restart 续算。"
        ),
        parameters={
            "type": "object",
            "properties": {"job_id": {"type": "string", "maxLength": 64}},
            "required": ["job_id"],
            "additionalProperties": False,
        },
        risk=ToolRisk.EXECUTE,
        **SPH_JOB_CANCEL,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        job_id = str(arguments.get("job_id") or "").strip()
        if not job_id:
            return tool_result({
                "ok": False, "error": "missing_job_id",
                "message": "必须提供要取消的 job_id。",
            })
        return tool_result(get_manager(case_root(ctx)).cancel(job_id))


def sph_job_tools() -> list[BaseTool]:
    return [StartSphJobTool(), SphJobStatusTool(), CancelSphJobTool()]


__all__ = [
    "CancelSphJobTool",
    "SphJobStatusTool",
    "StartSphJobTool",
    "sph_job_tools",
]
