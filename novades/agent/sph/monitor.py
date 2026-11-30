# -*- coding: utf-8 -*-
"""Run judging and progress parsing for the SPH solver log.

Fortran ``error stop`` can exit with code 0, so the return code alone must
never decide success.  The contract (mirrored from the prepost driver):
a run succeeded only when the log contains ``Normal Termination!`` and none
of the known error patterns.  Explicit dynamics has no residual convergence;
completion means the termination time was reached.
"""
from __future__ import annotations

import re
from typing import Any

NORMAL_TERMINATION = re.compile(r"Normal Termination!")
ERROR_PATTERN = re.compile(
    r"\*\*\* Error \*\*\*"
    r"|>>> Error"
    r"|Non Numeric Field"
    r"|ERROR STOP"
    r"|End of record"
    r"|Fortran runtime error"
)
VALIDATE_SNAPSHOT = re.compile(r"model_snapshot\s*=\s*1")
PROGRESS = re.compile(
    r"step\s*=\s*(\d+)\s+dt\s*=\s*([0-9.eE+-]+)\s+time\s*=\s*([0-9.eE+-]+)"
)
COMPLETE = re.compile(r"([0-9.]+)%\s*complete")
COMPLETE_MPI = re.compile(r"complete\(%\)\s*=\s*([0-9.]+)")


def judge_run(log_text: str, returncode: int) -> dict[str, Any]:
    """Classifies a finished solver run from its log and exit code."""
    text = log_text or ""
    if returncode != 0:
        return {
            "ok": False,
            "status": "crashed",
            "reason": "求解进程退出码 {}".format(returncode),
        }
    error = ERROR_PATTERN.search(text)
    if error:
        return {
            "ok": False,
            "status": "failed",
            "reason": "日志含错误标志：{}".format(error.group(0)),
        }
    if not NORMAL_TERMINATION.search(text):
        return {
            "ok": False,
            "status": "failed",
            "reason": "日志缺少 Normal Termination!（未到达终止时间或中途停止）",
        }
    return {"ok": True, "status": "passed", "reason": ""}


def judge_validate(log_text: str, returncode: int) -> dict[str, Any]:
    """The --validate-only gate: parsed and initialised, no time stepping."""
    text = log_text or ""
    if returncode != 0:
        return {
            "ok": False,
            "reason": "校验进程退出码 {}".format(returncode),
        }
    error = ERROR_PATTERN.search(text)
    if error:
        return {"ok": False, "reason": "校验日志含错误：{}".format(error.group(0))}
    if not VALIDATE_SNAPSHOT.search(text):
        return {"ok": False, "reason": "校验未打印 model_snapshot=1"}
    return {"ok": True, "reason": ""}


def parse_progress(log_text: str) -> dict[str, Any] | None:
    """Returns the last progress line's step/dt/time and completion percent."""
    last = None
    for found in PROGRESS.finditer(log_text or ""):
        last = found
    if last is None:
        return None
    percent = None
    tail = (log_text or "")[last.end():]
    line = tail.splitlines()[0] if tail.splitlines() else ""
    complete = COMPLETE.search(line) or COMPLETE_MPI.search(line)
    if complete:
        percent = float(complete.group(1))
    return {
        "step": int(last.group(1)),
        "dt": float(last.group(2)),
        "time": float(last.group(3)),
        "percent": percent,
    }


def log_tail(log_text: str, limit: int = 4_000) -> str:
    return (log_text or "")[-limit:]


__all__ = [
    "ERROR_PATTERN",
    "NORMAL_TERMINATION",
    "judge_run",
    "judge_validate",
    "log_tail",
    "parse_progress",
]