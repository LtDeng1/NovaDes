"""Shared Windows-to-WSL solver launch and cancellation helpers."""

from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path

_DRIVE = re.compile(r"^([A-Za-z]):[\\/]")


def wsl_path(path: str | Path) -> str:
    text = str(path).replace("\\", "/")
    if text.startswith("//"):
        raise ValueError(f"WSL 桥接不支持 UNC 路径：{path}")
    drive = _DRIVE.match(text)
    if drive:
        return f"/mnt/{drive[1].lower()}/{text[2:].lstrip('/')}"
    if text.startswith("/"):
        return text
    raise ValueError(f"无法转换为 WSL 路径（需要盘符绝对路径）：{path}")


def wsl_command(inner: list[str], cwd: str | Path | None = None, distro: str = "") -> list[str]:
    command = ["wsl.exe"]
    if distro:
        command += ["-d", distro]
    if cwd is not None:
        command += ["--cd", wsl_path(cwd)]
    return [*command, "--exec", *inner]


def terminate_wsl(process: subprocess.Popen, pid_path: Path, distro: str) -> None:
    """Stops the Linux process recorded by the exec wrapper, then its relay."""
    try:
        pid = int(pid_path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        pid = 0
    if pid > 0:
        for signal in ("-TERM", "-KILL"):
            try:
                subprocess.run(
                    wsl_command(["/bin/kill", signal, str(pid)], distro=distro),
                    capture_output=True, timeout=5.0,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except (OSError, subprocess.TimeoutExpired):
                pass
            if signal == "-TERM":
                deadline = time.monotonic() + 3.0
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        return
                    time.sleep(0.2)
    try:
        process.kill()
    except OSError:
        pass
