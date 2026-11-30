# -*- coding: utf-8 -*-
"""Linux bubblewrap launch builder (design: ``docs/sandbox-design.md``).

The worker sees an empty mount namespace with read-only system/Python/project
trees, read-write workspace and run temp only, no network, and a minimal
``/dev``/``/proc``.  If ``bwrap`` is missing we report "no backend" instead of
improvising with bare ``unshare``: a half-configured namespace can silently
look isolated while protecting nothing.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Callable

# Read-only host trees needed by the interpreter and common native libraries.
_SYSTEM_ROOTS = ("/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc")


def _unique(paths: list[str]) -> list[str]:
    """Deduplicates roots, dropping children already covered by a parent."""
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


def _python_roots() -> list[str]:
    """Interpreter, stdlib, site-packages and venv/frozen prefixes."""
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


def build(
    *,
    command: list[str],
    workspace: str,
    run_temp: str,
    project_root: str,
    which: Callable[[str], str | None],
) -> dict[str, Any] | None:
    """Returns the wrapped command, or ``None`` when ``bwrap`` is absent."""
    bwrap = which("bwrap")
    if not bwrap:
        return None

    workspace = os.path.abspath(workspace)
    run_temp = os.path.abspath(run_temp)
    project_root = os.path.abspath(project_root)

    args = [
        bwrap,
        "--die-with-parent",
        "--new-session",
        # Network, PID, user, IPC, UTS and cgroup namespaces in one flag.
        "--unshare-all",
        "--cap-drop", "ALL",
    ]
    read_paths = _unique([*_SYSTEM_ROOTS, *_python_roots()])
    for path in read_paths:
        if path == workspace:
            continue  # the read-write workspace bind below wins
        args += ["--ro-bind", path, path]
    if project_root not in read_paths and project_root != workspace:
        args += ["--ro-bind", project_root, project_root]

    args += ["--tmpfs", "/tmp", "--proc", "/proc", "--dev", "/dev"]
    # The workspace and this run's temp directory are the only writable
    # mounts.  They are bound after /tmp so neither is hidden by the tmpfs.
    args += ["--bind", workspace, workspace]
    if run_temp != workspace:
        args += ["--bind", run_temp, run_temp]
    args += ["--chdir", project_root, "--", *command]

    return {
        "backend": "bwrap",
        "command": args,
        "file_isolation": True,
        "network": "denied",
        "warnings": [],
        "attach": None,
        "close": None,
    }