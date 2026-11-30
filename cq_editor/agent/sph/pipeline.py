# -*- coding: utf-8 -*-
"""The validate -> run -> judge -> post pipeline for a prepared SPH case.

Shared by the synchronous ``analyze_sph`` entry and the async job manager so
both honour the same success contract (log flag, not exit code) and quality
gates.  ``cancel`` is any object with ``is_set()`` (threading.Event or the
tool cancel token); the runner polls it and kills the Linux solver PID.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .common import SphError, cancel_result, is_cancelled
from .discovery import resolve_distro
from .monitor import judge_run, judge_validate, log_tail, parse_progress
from .post import build_summary
from .post_mpi import build_summary_mpi
from .runner import run_sph

NOTES = [
    "CPU/CPU-GPU/MPI 后端；内置 2D 溃坝、工作区已有算例，或真实 CAD 实体填充粒子（3D）。",
    "显式动力学无残差收敛概念；完成判据是到达终止时间，能量漂移是质量门禁。",
    "结果是首轮工程校核，不是认证；VTK 文本精度有限，数值对比用能量历史。",
    "求解经 WSL 运行 Linux 二进制，可由 NovaSim 插件或环境变量提供。",
    "MPI 拒绝刚性壁面/周期/XSPH/MLS 等组合，含壁面的算例请用 cpu/cpu-gpu；曲面壁面是平面近似。",
    "MPI 忽略 --validate-only（直接求解），输出为 .pvtu 并行帧且能量日志不含势能。",
    "MPI 续算从最近分布式检查点（mpi_checkpoint_<step>.manifest）恢复：须从最后一个检查点"
    "续算并延长终止时间才能跑新步（写保护禁止重复提交已有检查点）；.pvtu/.vtu 可视口显示。",
    "backend=mpi 的 geometry 算例自动丢弃壁面/XSPH/MLS 等卡片，生成自由流体 deck"
    "（mpi_walls_dropped 标记被丢弃的壁面）。",
    "study.solid 选固体强度剖面（steel_4340/aluminum_6061 Johnson-Cook 塑性、elastic_* 纯弹性）"
    "算固体动力学，配 initial_velocity 撞击、node_sets 锚定；帧标量 VonMises/Epeff 佐证本构激活。",
    "MPI streaming 拒绝 node_set/boundary_* 等 prescribed boundaries：backend=mpi 自动丢弃"
    "（mpi_boundaries_dropped 标记），固定/约束粒子集仅 cpu/cpu-gpu 支持。",
]


def _failure(error: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"ok": False, "error": error, "message": message, **extra}


def _relative(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError):
        return str(path)


def run_prepared_case(
    binary: str,
    case_dir: Path,
    case_name: str,
    checks: Any,
    case_info: dict[str, Any],
    backend: str,
    precision: str,
    options: dict[str, Any],
    root: Path,
    cancel: Any = None,
) -> dict[str, Any]:
    """Validates then solves a prepared case; returns the structured result."""
    timeout = float(options.get("timeout") or 900.0)
    threads = max(1, int(options.get("threads") or 4))
    procs = max(1, int(options.get("procs") or threads))
    # The plugin that supplied the binary may name its own distribution.
    distro = resolve_distro(options.get("plugin_solvers") or (), backend, precision)
    if is_cancelled(cancel):
        return cancel_result()
    # The MPI build ignores --validate-only (arg1 is --mpi-distributed) and
    # would run the whole solve during the gate, committing a checkpoint that
    # makes the real run abort.  MPI decks are judged from the run log instead;
    # incompatible features abort at startup and surface in stdout_tail.
    if backend != "mpi":
        try:
            gate = run_sph(
                binary, case_dir, args=("--validate-only",), distro=distro,
                threads=threads, timeout=min(timeout, 120.0), cancel=cancel,
                backend=backend, procs=procs,
            )
        except SphError as exc:
            return _failure("validate_failed", str(exc))
        if gate["cancelled"]:
            return cancel_result()
        verdict = judge_validate(gate["log_text"], gate["returncode"])
        if not verdict["ok"]:
            return _failure(
                "validate_failed",
                "输入校验未通过：{}".format(verdict["reason"]),
                case_dir=_relative(case_dir, root),
                stdout_tail=log_tail(gate["log_text"]),
            )
    try:
        result = run_sph(
            binary, case_dir, distro=distro, threads=threads,
            timeout=timeout, cancel=cancel, backend=backend, procs=procs,
        )
    except SphError as exc:
        return _failure("run_failed", str(exc))
    if result["cancelled"]:
        return cancel_result()
    if result["timed_out"]:
        return _failure(
            "timeout",
            "SPH 求解超过 {:.0f} 秒，已终止；可用 restart 续算。".format(timeout),
            case_dir=_relative(case_dir, root),
        )
    verdict = judge_run(result["log_text"], result["returncode"])
    if not verdict["ok"]:
        return {
            "ok": False, "available": True, "error": "solver_failed",
            "status": verdict["status"],
            "message": "SPH 求解失败：{}".format(verdict["reason"]),
            "case_dir": _relative(case_dir, root),
            "returncode": result["returncode"],
            "stdout_tail": log_tail(result["log_text"]),
        }
    summary = (
        build_summary_mpi(case_dir / case_name, case_name, checks)
        if backend == "mpi"
        else build_summary(case_dir / case_name, case_name, checks)
    )
    failed = any(
        item.get("severity") == "error" for item in summary["findings"]
    ) or any(item.get("status") == "fails" for item in summary["checks"])
    return {
        "ok": True, "available": True,
        "status": "failed" if failed else "passed",
        "checked": True,
        "case_dir": _relative(case_dir, root),
        "case_name": case_name,
        "binary": binary, "backend": backend, "precision": precision,
        "threads": threads,
        "progress": parse_progress(result["log_text"]),
        "run": {"returncode": result["returncode"], "seconds": result["seconds"]},
        **case_info,
        **summary,
        "notes": NOTES,
    }


__all__ = ["NOTES", "run_prepared_case"]
