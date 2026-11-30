# -*- coding: utf-8 -*-
"""Parent side of the isolated deep-geometry check process.

``BRepAlgoAPI_Check`` (sound / self-intersections) can run for minutes on some
perfectly valid solids and holds the GIL while it does so.  Running it in the
app process freezes every Qt and agent thread, including the stop button and
the session writer.  The shapes are therefore written as BREP and checked in a
killable child process with a hard deadline.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

from .worker_entry import GEOMETRY_WORKER, worker_command

CHECK_TIMEOUT = 90.0
_TAIL = 4_000


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _stop(process: subprocess.Popen) -> None:
    try:
        process.terminate()
    except OSError:
        pass
    try:
        process.wait(1.5)
    except subprocess.TimeoutExpired:
        try:
            process.kill()
        except OSError:
            pass
        try:
            process.wait(1.0)
        except (OSError, subprocess.TimeoutExpired):
            pass


def _tail(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[-_TAIL:]
    except OSError:
        return ""


def _error(message: str, kind: str = "GeometryCheckError", **extra: Any) -> dict[str, Any]:
    result = {
        "ok": False,
        "error": kind,
        "message": message,
        "objects": [],
        "errors": [{"object": "", "check": "process", "error": message}],
        "summary": {},
        "has_findings": True,
    }
    result.update(extra)
    return result


def _export_items(
    items: list[dict[str, Any]], objects_dir: Path
) -> list[dict[str, Any]]:
    """Snapshots each shape to BREP so the child never owns a live OCC reference."""
    from build123d import export_brep

    entries = []
    for index, item in enumerate(items):
        name = str(item.get("name") or "?")
        entry: dict[str, Any] = {
            "name": name,
            "type": str(item.get("type") or "Shape"),
        }
        shape = item.get("shape")
        if shape is None:
            entry["error"] = "对象没有几何。"
            entries.append(entry)
            continue
        target = objects_dir / "{:04d}.brep".format(index)
        try:
            export_brep(shape, str(target))
            entry["brep"] = str(target)
        except Exception as exc:  # noqa: BLE001 - report per object
            entry["error"] = "BREP 导出失败：{}".format(exc)
        entries.append(entry)
    return entries


def run_geometry_check_process(
    items: list[dict[str, Any]],
    checks: list[str],
    cancel: Any = None,
    timeout: float = CHECK_TIMEOUT,
    pump: Callable[[], None] | None = None,
) -> dict[str, Any]:
    """Runs ``check_objects`` in a child process; never blocks longer than ``timeout``."""
    root = _project_root()
    temp_dir = Path(tempfile.mkdtemp(prefix="novades-check-"))
    try:
        objects_dir = temp_dir / "objects"
        objects_dir.mkdir()
        request_path = temp_dir / "request.json"
        response_path = temp_dir / "response.json"
        stderr_path = temp_dir / "stderr.log"
        request = {
            "objects": _export_items(list(items or []), objects_dir),
            "checks": list(checks or []),
            "timeout": max(1.0, float(timeout or CHECK_TIMEOUT)),
        }
        request_path.write_text(
            json.dumps(request, ensure_ascii=False), encoding="utf-8"
        )

        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join(
            [str(root), env.get("PYTHONPATH", "")]
        ).rstrip(os.pathsep)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

        with stderr_path.open("wb") as stderr_file:
            try:
                process = subprocess.Popen(
                    worker_command(GEOMETRY_WORKER, str(request_path), str(response_path)),
                    cwd=str(root),
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=stderr_file,
                    creationflags=flags,
                )
            except OSError as exc:
                return _error("无法启动几何检查进程：{}".format(exc))

            deadline = time.monotonic() + max(1.0, float(timeout or CHECK_TIMEOUT))
            while process.poll() is None:
                if pump is not None:
                    try:
                        pump()
                    except Exception:  # noqa: BLE001 - pumping is best-effort
                        pass
                if cancel is not None and getattr(
                    cancel, "is_set", lambda: False
                )():
                    _stop(process)
                    return _error(
                        "几何检查已取消。", kind="Cancelled", cancelled=True
                    )
                if time.monotonic() > deadline:
                    _stop(process)
                    return _error(
                        "几何检查超过 {:.0f} 秒，已终止执行进程。".format(
                            max(1.0, float(timeout or CHECK_TIMEOUT))
                        ),
                        kind="TimeoutError",
                        timed_out=True,
                    )
                time.sleep(0.03)

        if not response_path.is_file():
            tail = _tail(stderr_path)
            message = "几何检查进程异常退出（exit={}）。".format(process.returncode)
            if tail:
                message += "\n" + tail
            return _error(message)
        try:
            result = json.loads(response_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return _error("几何检查进程没有返回有效结果：{}".format(exc))
        if not isinstance(result, dict):
            return _error("几何检查进程返回了非对象结果。")
        return result
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


__all__ = ["CHECK_TIMEOUT", "run_geometry_check_process"]