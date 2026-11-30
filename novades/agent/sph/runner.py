# -*- coding: utf-8 -*-
"""Run the SPH solver inside WSL with cancellation and timeout.

The solver reads ./config.ini from its working directory, so every run is
launched with ``wsl.exe --cd <case dir>``.  A bash wrapper records its own
PID before ``exec``-ing the solver; cancellation kills that Linux PID (the
Windows wsl.exe relay alone would leave the solver running in the VM).
stdout is mirrored to novades_run.log for judging and progress parsing.
"""
from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Any

from ..wsl import terminate_wsl
from .common import SphError, is_cancelled, win_to_wsl, wsl_argv, wsl_distro

PID_FILE = ".novades_sph.pid"
RUN_LOG = "novades_run.log"
_POLL_S = 0.5
_TAIL = 4_000

# echo $$ records the wrapper PID; exec keeps it for env -> sph.  "$@" is
# filled from the argv after the wrapper name, so no shell quoting of the
# solver path or arguments is needed.
_WRAPPER = 'echo $$ > {}; exec "$@"'.format(PID_FILE)


def build_command(
    binary: str | Path,
    case_dir: str | Path,
    args: tuple[str, ...] = (),
    distro: str = "",
    threads: int = 4,
    extra_env: dict[str, str] | None = None,
    backend: str = "cpu",
    procs: int = 4,
) -> list[str]:
    omp = 1 if backend == "mpi" else max(1, int(threads))
    inner = [
        "/bin/bash",
        "-c",
        _WRAPPER,
        "novades-sph",
        "/usr/bin/env",
        "OMP_NUM_THREADS={}".format(omp),
    ]
    for key, value in (extra_env or {}).items():
        inner.append("{}={}".format(key, value))
    if backend == "mpi":
        # mpirun launcher options precede the program path; --mpi-distributed
        # selects the MPI input/execution path.  The wrapper PID becomes the
        # mpirun PID, so cancellation kills the launcher (and its ranks).
        inner.extend([
            "mpirun", "--oversubscribe", "-np", str(max(1, int(procs))),
            win_to_wsl(binary), "--mpi-distributed",
        ])
    else:
        inner.append(win_to_wsl(binary))
    inner.extend(args)
    return wsl_argv(inner, cwd=case_dir, distro=distro)


def _terminate(
    process: subprocess.Popen,
    case_dir: Path,
    distro: str,
) -> None:
    """Kills the Linux solver PID, then the Windows relay as a fallback."""
    terminate_wsl(process, case_dir / PID_FILE, distro or wsl_distro())


def run_sph(
    binary: str | Path,
    case_dir: str | Path,
    args: tuple[str, ...] = (),
    distro: str = "",
    threads: int = 4,
    timeout: float = 900.0,
    cancel: Any = None,
    extra_env: dict[str, str] | None = None,
    backend: str = "cpu",
    procs: int = 4,
) -> dict[str, Any]:
    """Runs one solver invocation; returns exit code, log text and flags."""
    if is_cancelled(cancel):
        raise SphError("求解已取消")
    directory = Path(case_dir)
    if not directory.is_dir():
        raise SphError("算例目录不存在：{}".format(case_dir))
    command = build_command(
        binary, directory, args, distro, threads, extra_env, backend, procs
    )
    log_path = directory / RUN_LOG
    started = time.perf_counter()
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    cancelled = False
    timed_out = False
    try:
        with log_path.open("w", encoding="utf-8", errors="replace") as log:
            process = subprocess.Popen(
                command,
                cwd=str(directory),
                stdout=log,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                creationflags=flags,
            )
            deadline = started + max(1.0, float(timeout))
            while True:
                try:
                    process.wait(timeout=_POLL_S)
                    break
                except subprocess.TimeoutExpired:
                    if is_cancelled(cancel):
                        cancelled = True
                        _terminate(process, directory, distro)
                        break
                    if time.monotonic() >= deadline:
                        timed_out = True
                        _terminate(process, directory, distro)
                        break
    except OSError as exc:
        raise SphError("无法启动 WSL 求解进程：{}".format(exc)) from exc
    seconds = time.perf_counter() - started
    try:
        log_text = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        log_text = ""
    return {
        "returncode": process.returncode,
        "log_path": str(log_path),
        "log_text": log_text,
        "stdout_tail": log_text[-_TAIL:],
        "cancelled": cancelled,
        "timed_out": timed_out,
        "seconds": round(seconds, 3),
    }


__all__ = ["PID_FILE", "RUN_LOG", "build_command", "run_sph"]
