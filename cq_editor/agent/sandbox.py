# -*- coding: utf-8 -*-
"""Platform-neutral isolation policy for generated CAD scripts.

This module decides *how* a worker is launched and reports the honest level of
isolation; it never spawns a process itself.  :mod:`cad_process` consumes the
returned :class:`SandboxPlan` and copies :attr:`SandboxPlan.info` into the
outcome so the tool result, logs and UI all agree.

Modes (``NOVADES_SCRIPT_SANDBOX`` overrides the configured value):

``off``
    Current behaviour.  Reported explicitly as unisolated.
``best-effort``
    Wrap with the platform backend when one is available; otherwise run with a
    warning.  Windows currently only has Job Object containment here.
``required``
    Refuse to start unless a file-isolating backend is available.

The design and the staged rollout live in ``docs/sandbox-design.md``.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Any, Callable

MODES = ("off", "best-effort", "required")
ENV_VAR = "NOVADES_SCRIPT_SANDBOX"


class SandboxError(RuntimeError):
    """Base error carrying the sandbox metadata that explains the failure."""

    def __init__(self, message: str, info: dict[str, Any] | None = None):
        super().__init__(message)
        self.info = dict(info or {})


class SandboxUnavailable(SandboxError):
    """No acceptable backend exists; the process was not started."""


class SandboxFailed(SandboxError):
    """A backend was selected but the worker could not be placed in it."""


def normalize_mode(value: Any, default: str = "off") -> str:
    """Maps aliases and casing onto one of :data:`MODES`."""
    text = str(value or "").strip().lower().replace("_", "-")
    aliases = {
        "none": "off",
        "disabled": "off",
        "auto": "best-effort",
        "best": "best-effort",
        "besteffort": "best-effort",
        "require": "required",
    }
    text = aliases.get(text, text)
    return text if text in MODES else default


def configured_mode(value: Any = None) -> str:
    """The configured mode with the environment override applied."""
    override = os.environ.get(ENV_VAR, "").strip()
    return normalize_mode(override or value)


def approval_status(value: Any = None) -> str:
    mode = configured_mode(value)
    if mode == "off":
        return "沙箱关闭，脚本使用桌面用户的文件与网络权限。"
    if sys.platform == "win32":
        from .sandbox_wsl import configured

        if configured():
            return "计划使用 WSL bubblewrap，限制可访问的文件并关闭网络。"
        if mode == "required":
            return "缺少 WSL CAD 沙箱配置，脚本将被拒绝执行。"
        return "计划使用 Windows Job Object，文件与网络权限不受限制。"
    tool = {"linux": "bwrap", "darwin": "sandbox-exec"}.get(sys.platform)
    if tool and shutil.which(tool):
        return "计划使用 {} 限制文件与网络访问。".format(tool)
    if mode == "required":
        return "当前没有可用的文件隔离后端，脚本将被拒绝执行。"
    return "当前没有可用的文件隔离后端，将使用桌面用户权限。"


@dataclass
class SandboxPlan:
    """Everything the spawn path needs, plus truthful isolation metadata."""

    mode: str
    backend: str
    command: list[str]
    cwd: str
    env: dict[str, str]
    kwargs: dict[str, Any] = field(default_factory=dict)
    file_isolation: bool = False
    network: str = "allowed"
    warnings: list[str] = field(default_factory=list)
    _attach: Callable[[Any], None] | None = None
    _close: Callable[[], None] | None = None

    @property
    def info(self) -> dict[str, Any]:
        """JSON-ready description of what actually protects this run."""
        return {
            "mode": self.mode,
            "backend": self.backend,
            "file_isolation": bool(self.file_isolation),
            "network": self.network,
            "warnings": list(self.warnings),
        }

    def attach(self, process: Any) -> None:
        """Applies post-spawn hooks (for example a Windows Job Object)."""
        hook = self._attach
        if hook is None:
            return
        try:
            hook(process)
        except SandboxFailed:
            raise
        except Exception as exc:  # noqa: BLE001 - normalized for the caller
            raise SandboxFailed(str(exc), self.info) from exc

    def close(self) -> None:
        """Releases backend handles; safe to call more than once."""
        close, self._close = self._close, None
        if close is not None:
            try:
                close()
            except Exception:  # noqa: BLE001 - cleanup is best-effort
                pass


def _base_kwargs(platform: str) -> dict[str, Any]:
    if platform.startswith("win"):
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        return {"creationflags": flags} if flags else {}
    return {}


def _builder(platform: str):
    if platform.startswith("linux"):
        from .sandbox_linux import build
    elif platform == "darwin":
        from .sandbox_macos import build
    elif platform.startswith("win"):
        from .sandbox_windows import build
    else:
        return None
    return build


def _fallback_warning(platform: str) -> str:
    if platform.startswith("linux"):
        hint = "安装 bubblewrap（bwrap）后才能启用文件隔离。"
    elif platform == "darwin":
        hint = "未找到可用的 sandbox-exec。"
    elif platform.startswith("win"):
        hint = "可配置 WSL 发行版和 Linux CAD Python 来启用文件与网络隔离。"
    else:
        hint = "当前平台没有可用的脚本沙箱后端。"
    return "脚本沙箱不可用；本次按无隔离运行（文件与网络均未限制）。" + hint


def _required_message(platform: str) -> str:
    if platform.startswith("linux"):
        return (
            "脚本沙箱为 required，但未找到可用的 bubblewrap（bwrap）。"
            "请安装 bubblewrap，或把 script_sandbox 改为 best-effort/off。"
        )
    if platform == "darwin":
        return (
            "脚本沙箱为 required，但未找到可用的 sandbox-exec。"
            "请确认系统沙箱工具可用，或把 script_sandbox 改为 best-effort/off。"
        )
    if platform.startswith("win"):
        return (
            "脚本沙箱为 required。请配置 NOVADES_WSL_CAD_DISTRO 和 "
            "NOVADES_WSL_CAD_PYTHON 以启用 WSL 文件与网络隔离。"
            "Windows Job Object 只约束进程树。"
        )
    return "脚本沙箱为 required，但当前平台没有可用的隔离后端。"


def _invalid_mode_warning(raw: Any, resolved: str) -> list[str]:
    text = str(raw or "").strip()
    if not text or normalize_mode(text, default="") == resolved:
        return []
    return ["未知的脚本沙箱模式 {!r}，已按 {} 运行。".format(text, resolved)]


def plan(
    command: list[str],
    workspace: str,
    run_temp: str,
    project_root: str,
    mode: Any = None,
    env: dict[str, str] | None = None,
    platform: str | None = None,
    which: Callable[[str], str | None] | None = None,
) -> SandboxPlan:
    """Builds the launch plan for one worker.

    ``platform`` and ``which`` are injectable so command construction can be
    tested on any host.  Raises :class:`SandboxUnavailable` in ``required``
    mode; no process has been started at that point.
    """
    override = os.environ.get(ENV_VAR, "").strip()
    raw = override or mode
    resolved = normalize_mode(raw)
    warnings = _invalid_mode_warning(raw, resolved)
    platform = platform or sys.platform
    which = which or shutil.which
    command = [str(part) for part in command]
    env = dict(env or {})

    built: dict[str, Any] | None = None
    if resolved != "off":
        builder = _builder(platform)
        if builder is not None:
            try:
                built = builder(
                    command=list(command),
                    workspace=str(workspace),
                    run_temp=str(run_temp),
                    project_root=str(project_root),
                    which=which,
                )
            except OSError as exc:
                if resolved == "required" or (
                    platform.startswith("win")
                    and os.environ.get("NOVADES_WSL_CAD_DISTRO", "").strip()
                    and os.environ.get("NOVADES_WSL_CAD_PYTHON", "").strip()
                ):
                    info = {
                        "mode": resolved,
                        "backend": "none",
                        "file_isolation": False,
                        "network": "allowed",
                        "warnings": warnings + ["无法准备脚本沙箱：{}".format(exc)],
                    }
                    raise SandboxUnavailable(str(exc), info) from exc
                warnings.append(
                    "无法准备脚本沙箱（{}），本次按无隔离运行。".format(exc)
                )

    if built is not None and (resolved == "best-effort" or built.get("file_isolation")):
        warnings.extend(built.get("warnings") or [])
        return SandboxPlan(
            mode=resolved,
            backend=str(built.get("backend") or "none"),
            command=list(built.get("command") or command),
            cwd=str(project_root),
            env=env,
            kwargs={**_base_kwargs(platform), **(built.get("kwargs") or {})},
            file_isolation=bool(built.get("file_isolation")),
            network=str(built.get("network") or "allowed"),
            warnings=warnings,
            _attach=built.get("attach"),
            _close=built.get("close"),
        )

    if resolved == "required":
        if built is not None and built.get("close") is not None:
            built["close"]()
        info = {
            "mode": resolved,
            "backend": str((built or {}).get("backend") or "none"),
            "file_isolation": bool((built or {}).get("file_isolation")),
            "network": str((built or {}).get("network") or "allowed"),
            "warnings": warnings,
        }
        raise SandboxUnavailable(_required_message(platform), info)

    if resolved == "best-effort":
        warnings.append(_fallback_warning(platform))
    return SandboxPlan(
        mode=resolved,
        backend="none",
        command=command,
        cwd=str(project_root),
        env=env,
        kwargs=_base_kwargs(platform),
        warnings=warnings,
    )
