"""Discover and run the Linux CalculiX executable through WSL."""

from __future__ import annotations

import os
import subprocess
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from ..wsl import terminate_wsl, wsl_command, wsl_path

_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass(frozen=True)
class WslCalculix:
    executable: str
    distro: str

    def __str__(self):
        return f"WSL ({self.distro or '默认发行版'}): {self.executable}"


def find_wsl_calculix(candidate: str, distro: str = "") -> WslCalculix | None:
    """Probes ``candidate`` in ``distro``; empty means the one named by the
    environment, or the WSL default distribution."""
    distro = distro or os.environ.get("NOVADES_CCX_WSL_DISTRO", "").strip()
    if candidate.lower().endswith(".exe"):
        return None
    if Path(candidate).drive:
        try:
            candidate = wsl_path(candidate)
        except ValueError:
            return None
    # Positional parameters keep paths out of the shell program.
    probe = 'p=$(command -v -- "$1") && test -f "$p" && test -x "$p" && printf "%s\\n" "$p"'
    try:
        process = subprocess.run(
            wsl_command(["/bin/sh", "-c", probe, "novades-ccx-probe", candidate], distro=distro),
            capture_output=True, encoding="utf-8", errors="replace", timeout=12.0,
            creationflags=_FLAGS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    path = (process.stdout or "").strip()
    if process.returncode == 0 and path.startswith("/") and "\n" not in path:
        return WslCalculix(path, distro)
    return None


def run_wsl_calculix(solver: WslCalculix, deck: Path, workdir: Path, timeout: float, cancel):
    workdir = workdir.resolve()
    deck = deck.resolve()
    pid = workdir / f".novades-ccx-{uuid.uuid4().hex}.pid"
    # CalculiX's job parser can truncate absolute names containing spaces.
    job = deck.stem if deck.parent == workdir else wsl_path(deck.with_suffix(""))
    script = 'printf "%s\\n" "$$" > "$1" || exit 1; shift; exec "$@"'
    command = wsl_command(
        ["/bin/sh", "-c", script, "novades-ccx", pid.name, solver.executable, "-i", job],
        cwd=workdir, distro=solver.distro,
    )
    with subprocess.Popen(
        command, cwd=str(workdir), stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8",
        errors="replace", creationflags=_FLAGS,
    ) as process:
        started = time.monotonic()
        try:
            while True:
                try:
                    stdout, stderr = process.communicate(timeout=0.25)
                    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
                except subprocess.TimeoutExpired:
                    if cancel is not None and cancel.is_set():
                        terminate_wsl(process, pid, solver.distro)
                        raise InterruptedError("求解已取消")
                    if time.monotonic() - started >= timeout:
                        terminate_wsl(process, pid, solver.distro)
                        raise subprocess.TimeoutExpired(command, timeout)
        finally:
            pid.unlink(missing_ok=True)
