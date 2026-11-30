"""Windows CAD worker isolation using bubblewrap in a trusted WSL distro."""
from __future__ import annotations

import os
import re
from pathlib import Path, PurePosixPath

from .sph.common import SphError, win_to_wsl

_PYTHON = "NOVADES_WSL_CAD_PYTHON"
_DISTRO = "NOVADES_WSL_CAD_DISTRO"


def configured():
    return bool(os.environ.get(_PYTHON, "").strip() and os.environ.get(_DISTRO, "").strip())


def build(*, command, workspace, run_temp, project_root, which):
    python = os.environ.get(_PYTHON, "").strip()
    distro = os.environ.get(_DISTRO, "").strip()
    if not configured():
        return None
    wsl = which("wsl.exe")
    if not wsl:
        raise OSError("找不到 wsl.exe，无法启动脚本沙箱。")
    executable = PurePosixPath(python)
    prefix = executable.parent.parent
    if (
        not executable.is_absolute() or ".." in executable.parts
        or executable.parent.name != "bin"
        or prefix.parts[:2] not in (("/", "usr"), ("/", "opt"), ("/", "home"))
        or prefix in (PurePosixPath("/opt"), PurePosixPath("/home"))
    ):
        raise OSError("WSL CAD Python 必须是发行版内 /usr、/opt 或 /home 下的 bin/python。")
    if not (Path(project_root) / "cq_editor" / "agent" / "cad_worker.py").is_file():
        raise OSError("WSL CAD 沙箱需要可访问的 NovaDes 源码目录。")
    try:
        root = win_to_wsl(project_root)
        work = win_to_wsl(workspace)
        temp = win_to_wsl(run_temp)
        request, response = map(win_to_wsl, command[-2:])
    except SphError as exc:
        raise OSError(str(exc)) from exc
    project_path, work_path = (PurePosixPath(path.casefold()) for path in (root, work))
    if (
        len(work_path.parts) <= 3
        or project_path.is_relative_to(work_path)
        or work_path.is_relative_to(project_path / "cq_editor")
    ):
        raise OSError("WSL CAD 沙箱需要独立的工作区，不能把安装目录或整个磁盘设为可写。")
    args = [
        wsl, "--distribution", distro, "--cd", "/", "--exec",
        "/usr/bin/bwrap", "--die-with-parent", "--new-session",
        "--unshare-all", "--unshare-user", "--disable-userns",
        "--cap-drop", "ALL", "--clearenv",
        "--ro-bind", "/usr", "/usr",
        "--ro-bind", "/bin", "/bin",
        "--ro-bind", "/lib", "/lib",
        "--ro-bind-try", "/lib64", "/lib64",
        "--ro-bind-try", "/etc/fonts", "/etc/fonts",
        "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
        "--setenv", "PATH", "/usr/bin:/bin",
        "--setenv", "PYTHONPATH", root,
        "--setenv", "PYTHONUTF8", "1",
        "--setenv", "HOME", "/tmp",
    ]
    if prefix.parts[:2] != ("/", "usr"):
        args += ["--ro-bind", str(prefix), str(prefix)]
    args += ["--ro-bind", root, root]
    args += ["--bind", work, work, "--bind", temp, temp, "--chdir", root, "--"]
    args += [python, "-s", "-m", "cq_editor.agent.cad_worker", request, response]
    return {
        "backend": "wsl-bwrap",
        "command": args,
        "file_isolation": True,
        "network": "denied",
        "warnings": ["脚本在 WSL 中运行。工作区和本次临时目录可写。"],
    }


def translate_request(request):
    translated = dict(request)
    for key in ("workspace", "filename", "objects_dir", "cancel_path"):
        if translated[key]:
            translated[key] = win_to_wsl(translated[key])
    return translated


def translate_result(outcome, objects_dir):
    if objects_dir.resolve() != objects_dir.parent.resolve() / objects_dir.name:
        raise ValueError("WSL CAD 的几何输出目录已被重定向。")
    prefix = win_to_wsl(objects_dir)
    entries = outcome.get("objects") or []
    if not isinstance(entries, list) or any(not isinstance(entry, dict) for entry in entries):
        raise ValueError("WSL CAD 返回了无效的几何列表。")
    for entry in entries:
        raw = entry.get("brep")
        if not raw:
            continue
        if not isinstance(raw, str):
            raise ValueError("WSL CAD 返回了无效的几何路径。")
        path = PurePosixPath(raw)
        if str(path.parent) != prefix or not re.fullmatch(r"[0-9]{4}\.brep", path.name):
            raise ValueError("WSL CAD 返回了临时目录之外的几何路径。")
        target = objects_dir / path.name
        if target.resolve() != objects_dir.resolve() / path.name:
            raise ValueError("WSL CAD 返回的几何路径指向临时目录之外。")
        entry["brep"] = str(target)
