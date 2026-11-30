"""Dispatch CAD workers before the frozen application initializes Qt."""
from __future__ import annotations

import sys

CAD_WORKER = "cq_editor.agent.cad_worker"
GEOMETRY_WORKER = "cq_editor.agent.geometry_check_worker"


def worker_command(module: str, *arguments: str) -> list[str]:
    flag = "--novades-worker" if getattr(sys, "frozen", False) else "-m"
    return [sys.executable or "python", flag, module, *arguments]


def dispatch(argv: list[str]) -> int | None:
    if not argv or argv[0] != "--novades-worker":
        return None
    if len(argv) != 4:
        return 2
    if argv[1] == CAD_WORKER:
        from .cad_worker import main

        return main(argv[2:])
    if argv[1] == GEOMETRY_WORKER:
        from .geometry_check_worker import main

        return main(argv[2], argv[3])
    return 2
