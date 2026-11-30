# -*- coding: utf-8 -*-
"""macOS ``sandbox-exec`` launch builder (design: ``docs/sandbox-design.md``).

The profile is default-deny: the worker may execute the interpreter and read
system/Python/project trees, may write only the workspace and this run's temp
directory, and may not use the network.  ``sandbox-exec`` is deprecated by
Apple but still ships; when it disappears ``plan()`` reports no backend rather
than pretending the run is isolated.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Callable

_READ_ROOTS = (
    "/System",
    "/Library",
    "/usr/lib",
    "/usr/bin",
    "/usr/local",
    "/opt/homebrew",
    "/bin",
    "/sbin",
    "/private/etc",
    "/dev",
)


def _quote(path: str) -> str:
    """Escapes a path for a Scheme string literal."""
    return str(path).replace("\\", "\\\\").replace('"', '\\"')


def _python_roots() -> list[str]:
    paths = [sys.prefix, sys.base_prefix]
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            paths.append(str(meipass))
        paths.append(str(Path(sys.executable).resolve().parent))
    executable = Path(sys.executable or "python").resolve()
    paths.append(str(executable.parent))
    paths.append(str(executable.parent.parent))
    return _unique(paths)


def _unique(paths: list[str]) -> list[str]:
    result: list[str] = []
    for raw in paths:
        if not raw:
            continue
        path = os.path.abspath(raw)
        if not os.path.exists(path):
            continue
        if any(path == root or path.startswith(root + os.sep) for root in result):
            continue
        result.append(path)
    return result


def _profile(workspace: str, run_temp: str, project_root: str) -> str:
    read_roots = _unique([*_READ_ROOTS, *_python_roots(), project_root])
    exec_roots = _unique([*_python_roots(), project_root, "/usr/bin", "/bin"])
    lines = ["(deny default)", ""]
    lines.append("(allow process-exec")
    for path in exec_roots:
        lines.append('    (subpath "{}")'.format(_quote(path)))
    lines.append(")")
    lines.append("(allow process-fork)")
    lines.append("(allow sysctl-read)")
    lines.append("(allow mach-lookup)")
    lines.append("")
    lines.append("(allow file-read*")
    for path in read_roots:
        lines.append('    (subpath "{}")'.format(_quote(path)))
    lines.append(")")
    # The worker must read its request and write its response in run_temp, so
    # these paths need both read and write (unlike the write-only design
    # sketch, which omitted the read side).
    lines.append("(allow file-read* file-write*")
    for path in _unique([workspace, run_temp, "/dev"]):
        lines.append('    (subpath "{}")'.format(_quote(path)))
    lines.append(")")
    lines.append("(deny network*)")
    return "\n".join(lines) + "\n"


def build(
    *,
    command: list[str],
    workspace: str,
    run_temp: str,
    project_root: str,
    which: Callable[[str], str | None],
) -> dict[str, Any] | None:
    """Writes the profile into the run temp and wraps the command."""
    sandbox_exec = which("sandbox-exec")
    if not sandbox_exec:
        return None
    profile_path = Path(run_temp) / "sandbox-profile.sb"
    profile_path.write_text(
        _profile(
            os.path.abspath(workspace),
            os.path.abspath(run_temp),
            os.path.abspath(project_root),
        ),
        encoding="utf-8",
    )
    return {
        "backend": "sandbox-exec",
        "command": [sandbox_exec, "-f", str(profile_path), *command],
        "file_isolation": True,
        "network": "denied",
        "warnings": [
            "macOS 的 sandbox-exec 不提供 Job Object 式进程树收敛；"
            "脚本自行派生的后台子进程可能继续运行。"
        ],
        "attach": None,
        "close": None,
    }