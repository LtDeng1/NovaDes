# -*- coding: utf-8 -*-
"""Full-chain SPH orchestration: case -> validate gate -> run -> post.

Case sources: the built-in 2D dam-break generator (P1), an existing case
directory inside the workspace, or a real CAD solid filled with particles
(P2 geometry, 3D BRep).  Backends: cpu, cpu-gpu (CPU fallback when no CUDA)
and mpi (mpirun --mpi-distributed; the solver rejects wall/periodic decks).
``restart`` resumes a case from its last checkpoint.  The success contract
is the log flag, never the exit code alone (Fortran error stop may exit 0).
"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from .common import SphError, cancel_result, is_cancelled
from .deck import generate_dam_deck, parse_dam_study, write_case_dir
from .discovery import find_sph
from .pipeline import NOTES, run_prepared_case
from .restart import DEFAULT_CHECKPOINT_INTERVAL, apply_restart

BACKENDS = ("cpu", "cpu-gpu", "mpi")
INSTALL_HINT = (
    "启用 NovaSim 插件，或设置 NOVADES_SPH（sph 二进制路径）"
    "或 NOVADES_SPH_ROOT（src2 根目录，"
    "按 release/<backend>/<precision>/sph 查找），并确保 WSL 可用；"
    "可用 NOVADES_SPH_WSL_DISTRO 指定发行版。"
)


def _failure(error: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"ok": False, "error": error, "message": message, **extra}


def _not_available(**extra: Any) -> dict[str, Any]:
    return {
        "ok": True,
        "available": False,
        "status": "not_available",
        "checked": False,
        "notes": NOTES,
        **extra,
    }


def _relative(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError):
        return str(path)


def _case_name_of(config: Path) -> str:
    """Reads the quoted second line of config.ini -> the case base name."""
    lines = [
        line.strip().strip("'\"")
        for line in config.read_text(encoding="utf-8", errors="replace").splitlines()
        if line.strip()
    ]
    if len(lines) < 2:
        raise SphError("config.ini 必须是两行（输入目录 + 算例名）")
    return Path(lines[1]).stem


def _prepare_case(
    options: dict[str, Any], root: Path, items: Any, cancel: Any
) -> tuple[Path, str, list[Any], dict[str, Any]]:
    """Returns (case_dir, case_name, checks, info) for the case source."""
    from ..fea.study_io import study_value  # shared JSON/file resolution

    raw_case_dir = str(options.get("case_dir") or "").strip()
    if raw_case_dir:
        candidate = Path(raw_case_dir)
        if not candidate.is_absolute():
            candidate = root / candidate
        case_dir = candidate.resolve()
        try:
            case_dir.relative_to(root)
        except ValueError as exc:
            raise SphError("case_dir 必须位于工作区内") from exc
        config = case_dir / "config.ini"
        if not config.is_file():
            raise SphError("case_dir 缺少 config.ini：{}".format(case_dir))
        checks = []
        study = options.get("study")
        if isinstance(study, dict):
            checks = study.get("checks") or []
        return case_dir, _case_name_of(config), checks, {}
    case = str(options.get("case") or "dam").strip().lower()
    if case == "geometry":
        from .geometry_case import prepare_geometry_case

        return prepare_geometry_case(items or [], options, root, cancel)
    if case != "dam":
        raise SphError("内置算例只有 dam 与 geometry；其他算例请用 case_dir")
    study = parse_dam_study(study_value(options.get("study"), root))
    case_dir = root / "tmp" / "sph-dam-{}".format(uuid.uuid4().hex[:8])
    write_case_dir(case_dir, generate_dam_deck(study))
    checks = []
    raw_study = options.get("study")
    if isinstance(raw_study, dict):
        checks = raw_study.get("checks") or []
    return case_dir, "case", checks, {"case_kind": "dam"}


def _apply_restart(
    options: dict[str, Any], case_dir: Path, case_name: str,
    info: dict[str, Any], backend: str,
) -> None:
    """Rewrites %start to resume from a checkpoint when restart is requested."""
    restart = options.get("restart")
    if not restart:
        return
    interval = int(options.get("checkpoint_interval") or DEFAULT_CHECKPOINT_INTERVAL)
    step = 0
    if isinstance(restart, int) and not isinstance(restart, bool) and restart > 0:
        step = restart
    info["restart_step"] = apply_restart(case_dir, case_name, step, interval, backend)
    info["checkpoint_interval"] = interval


def analyze_sph(
    options: dict[str, Any],
    workspace_root: str | Path,
    cancel: Any = None,
    items: Any = None,
) -> dict[str, Any]:
    """Runs one SPH case end to end and reports checks and findings."""
    if is_cancelled(cancel):
        return cancel_result()
    root = Path(workspace_root or ".").resolve()
    backend = str(options.get("backend") or "cpu").strip().lower()
    if backend not in BACKENDS:
        return _failure(
            "backend_not_supported",
            "支持的后端：cpu / cpu-gpu / mpi；收到 {!r}。".format(backend),
        )
    precision = str(options.get("precision") or "single").strip().lower()
    try:
        case_dir, case_name, checks, case_info = _prepare_case(
            options, root, items, cancel
        )
        case_info = dict(case_info)
        _apply_restart(options, case_dir, case_name, case_info, backend)
    except (SphError, ValueError) as exc:
        return _failure("invalid_case", str(exc))
    try:
        binary = find_sph(
            str(options.get("solver") or ""),
            options.get("plugin_solvers") or (),
            backend,
            precision,
        )
    except SphError as exc:
        return _failure("invalid_case", str(exc))
    if not binary:
        return _not_available(
            case_dir=_relative(case_dir, root), install_hint=INSTALL_HINT,
            **case_info,
        )
    return run_prepared_case(
        binary, case_dir, case_name, checks, case_info,
        backend, precision, options, root, cancel,
    )


__all__ = ["BACKENDS", "INSTALL_HINT", "NOTES", "analyze_sph"]
