# -*- coding: utf-8 -*-
"""Check an imported solver before and after it is installed.

The check calls the same discovery functions ``run_fea`` and ``run_sph``
use, with the same environment, so "verified" here means "will be found"
there.  A check reports one of ``found``, ``missing`` or ``error`` and never
raises: the wizard shows the message.
"""
from __future__ import annotations

import os
import subprocess
from typing import Any

from ..agent.fea import calculix
from ..agent.sph import discovery
from .solver_import import SolverImportError, build_manifest


def _wsl_available(distro: str) -> tuple[bool, str]:
    """Runs ``/bin/true`` in the chosen distribution to see that WSL works."""
    from ..agent.wsl import wsl_command

    try:
        process = subprocess.run(
            wsl_command(["/bin/true"], distro=distro),
            capture_output=True, timeout=20.0,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, "无法启动 WSL：{}".format(exc)
    if process.returncode != 0:
        detail = _decode(process.stderr or process.stdout).strip()
        return False, detail or "WSL 发行版无法启动。"
    return True, ""


def _decode(data: bytes | str) -> str:
    """wsl.exe's own messages are UTF-16LE (full of NULs); the rest is not."""
    if not isinstance(data, bytes):
        return data
    if data and data.count(0) >= len(data) // 4:
        return data.decode("utf-16-le", errors="replace").lstrip("﻿")
    for encoding in ("utf-8", "gbk"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _check_wsl(distro: str) -> tuple[bool, str]:
    """Reports whether the distribution starts; ``message`` says why not."""
    if os.name != "nt":
        return True, ""
    return _wsl_available(distro)


def check_solver(kind: str, fields: dict) -> dict[str, Any]:
    """Returns ``{state, message, detail}`` for the solver the form names."""
    try:
        manifest = build_manifest(kind, fields)
    except SolverImportError as exc:
        return {"state": "error", "message": str(exc), "detail": ""}
    runtime = manifest["runtime"]
    try:
        return _check(manifest, runtime)
    except Exception as exc:  # noqa: BLE001 - any failure is a report, not a crash
        return {"state": "error", "message": "检查时出错：{}".format(exc), "detail": ""}


def _check(manifest: dict, runtime: str) -> dict[str, Any]:
    # The same config the store builds from the written manifest, so the
    # check runs through the discovery the real solve will use.
    config = {
        "plugin_id": manifest["id"],
        "name": manifest["name"],
        "executable": manifest.get("executable", ""),
        "env_var": manifest.get("env_var", ""),
        "runtime": runtime,
        "solver_root": manifest.get("solver_root", ""),
    }
    if manifest.get("wsl_distro"):
        config["wsl_distro"] = manifest["wsl_distro"]
    if runtime == "wsl":
        # The distribution the solve will really use: the manifest's, else
        # the environment's.  Probing any other one proves nothing.
        distro = _effective_distro(manifest["kind"], config)
        ok, problem = _check_wsl(distro)
        if not ok:
            return {"state": "error", "message": problem, "detail": _distro_note(distro)}
    if manifest["kind"] == "sph_solver":
        return _check_sph(config, manifest.get("solver_root", ""))
    return _check_calculix(config)


def _effective_distro(kind: str, config: dict) -> str:
    if config.get("wsl_distro"):
        return config["wsl_distro"]
    name = "NOVADES_SPH_WSL_DISTRO" if kind == "sph_solver" else "NOVADES_CCX_WSL_DISTRO"
    return os.environ.get(name, "").strip()


def _check_calculix(config: dict) -> dict[str, Any]:
    solver = calculix.find_solver("", [config])
    runtime = config["runtime"]
    if not solver:
        target = config["executable"]
        return {
            "state": "missing",
            "message": "没有找到 CalculiX 可执行文件。",
            "detail": "在{}中没有找到 {}。请填写 ccx 的完整路径，"
                      "或先安装 CalculiX。".format(
                          " WSL 发行版" if runtime == "wsl" else "本机 PATH 与该路径", target
                      ),
        }
    where = "WSL" if runtime == "wsl" else "本机"
    return {
        "state": "found",
        "message": "已找到 CalculiX，可运行于{}。".format(where),
        # The WSL wrapper prints "WSL (distro): path"; the path is what the
        # user needs to see.
        "detail": getattr(solver, "executable", None) or str(solver),
    }


def _check_sph(config: dict, root: str) -> dict[str, Any]:
    if config.get("executable"):
        # The wizard registers one chosen binary; that is what discovery
        # will return, whatever backend/precision the run asks for.
        binary = discovery.find_sph("", [config])
        if binary:
            return {
                "state": "found",
                "message": "已找到 NovaSim 求解器。",
                "detail": binary,
            }
        return {
            "state": "missing",
            "message": "没有找到 sph 可执行文件。",
            "detail": "{} 不存在。请选择 Windows 上的 sph 文件（Linux 二进制，"
                      "由 WSL 运行）。".format(config["executable"]),
        }
    variants = [
        (backend, precision)
        for backend in discovery.BACKENDS
        for precision in discovery.PRECISIONS
    ]
    found = []
    for backend, precision in variants:
        binary = discovery.find_sph("", [config], backend, precision)
        if binary:
            found.append("{}/{}".format(backend, precision))
    if not found:
        return {
            "state": "missing",
            "message": "在 src2 目录下没有找到 sph 可执行文件。",
            "detail": "按 release/<后端>/<精度>/sph 在 {} 下查找，一个都没有。"
                      "请确认填的是 src2 根目录，且已经编译。".format(root),
        }
    return {
        "state": "found",
        "message": "已找到 NovaSim 求解器。",
        "detail": "可用：{}".format("、".join(found)),
    }


def _distro_note(distro: str) -> str:
    if distro:
        return "请确认发行版名称正确：{}".format(distro)
    return "请确认已安装 WSL，或填写一个发行版名称。"


__all__ = ["check_solver"]
