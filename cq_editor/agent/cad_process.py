# -*- coding: utf-8 -*-
"""Parent side of the isolated CAD script process.

``run_script_process`` asks :mod:`sandbox` for the platform launch plan, starts
:mod:`cad_worker`, polls the cancel flag, and returns a structured outcome.  It
never touches Qt; the host passes a ``pump`` callback to keep the UI responsive
while waiting.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from contextlib import suppress
from pathlib import Path
from typing import Any, Callable

from . import sandbox
from .worker_entry import CAD_WORKER, worker_command

RUN_TIMEOUT = 600.0
CANCEL_GRACE = 1.0
_TAIL = 8_000


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _cancelled(duration_ms: int) -> dict[str, Any]:
    return {
        "ok": False,
        "cancelled": True,
        "duration_ms": duration_ms,
        "error": {
            "type": "Cancelled",
            "message": "用户已停止脚本执行，执行进程已结束。",
            "line": 0,
            "text": "",
            "traceback": "",
        },
    }


def _stop(process: subprocess.Popen) -> None:
    with suppress(OSError):
        process.terminate()
    try:
        process.wait(1.5)
    except subprocess.TimeoutExpired:
        with suppress(OSError):
            process.kill()
        with suppress(OSError, subprocess.TimeoutExpired):
            process.wait(1.0)


def _tail(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[-_TAIL:]
    except OSError:
        return ""


def _error(message: str, kind: str = "WorkerError") -> dict[str, Any]:
    return {
        "ok": False,
        "error": {
            "type": kind,
            "message": message,
            "line": 0,
            "text": "",
            "traceback": "",
        },
    }


def _tag(outcome: dict[str, Any], plan: sandbox.SandboxPlan) -> dict[str, Any]:
    """Attaches the isolation level that was actually used to the outcome."""
    outcome["sandbox"] = plan.info
    return outcome


def run_script_process(
    script: str,
    filename: str | None = None,
    workspace: str | None = None,
    cancel: Any = None,
    timeout: float = RUN_TIMEOUT,
    pump: Callable[[], None] | None = None,
    sandbox_mode: str | None = None,
) -> dict[str, Any]:
    """Runs ``script`` in a child process and returns a JSON-ready outcome.

    The child exits on its own when ``cancel`` is set; if it does not within
    the grace period the process is terminated, then killed.  ``sandbox_mode``
    selects ``off`` / ``best-effort`` / ``required``; when omitted, the
    ``NOVADES_SCRIPT_SANDBOX`` environment variable (or ``off``) applies.  The
    outcome always carries ``sandbox`` with the level that actually ran.
    """
    root = project_root()
    workdir = Path(workspace).expanduser() if workspace else root
    if not workdir.is_dir():
        workdir = root
    temp_dir = Path(tempfile.mkdtemp(prefix="novades-run-"))
    request_path = temp_dir / "request-{}.json".format(uuid.uuid4().hex[:8])
    response_path = temp_dir / "response.json"
    cancel_path = temp_dir / "cancel.flag"
    stderr_path = temp_dir / "stderr.log"
    objects_dir = temp_dir / "objects"
    # Keep interpreter/OS essentials. Provider credentials and arbitrary
    # application configuration are never forwarded to generated scripts.
    allowed = {
        "SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "SYSTEMDRIVE",
        "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL",
        "HOME", "USERPROFILE", "HOMEDRIVE", "HOMEPATH",
    }
    env = {key: value for key, value in os.environ.items() if key.upper() in allowed}
    # Keep the child's startup path (and cwd) at the project root: importing
    # the worker must not be shadowed by modules in the user's workspace.  The
    # worker adds the script directory at execution time instead.
    env["PYTHONPATH"] = str(root)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"

    try:
        plan = sandbox.plan(
            command=worker_command(
                CAD_WORKER, str(request_path), str(response_path)
            ),
            workspace=str(workdir),
            run_temp=str(temp_dir),
            project_root=str(root),
            mode=sandbox_mode,
            env=env,
        )
    except sandbox.SandboxUnavailable as exc:
        # Fail closed: required mode must not silently run without isolation.
        shutil.rmtree(temp_dir, ignore_errors=True)
        outcome = _error(str(exc), kind="SandboxUnavailable")
        outcome["sandbox"] = exc.info
        return outcome

    request = {
        "code": script,
        "filename": filename or "",
        "workspace": str(workdir),
        "objects_dir": str(objects_dir),
        "cancel_path": str(cancel_path),
    }

    try:
        if plan.backend == "wsl-bwrap":
            from .sandbox_wsl import translate_request, translate_result
            from .sph.common import SphError

            if filename:
                request["filename"] = str((workdir / filename).resolve())
            try:
                request = translate_request(request)
            except SphError as exc:
                shutil.rmtree(temp_dir, ignore_errors=True)
                return _tag(_error(str(exc), kind="SandboxUnavailable"), plan)
        request_path.write_text(
            json.dumps(request, ensure_ascii=False), encoding="utf-8"
        )
        started = time.perf_counter()
        with stderr_path.open("wb") as stderr_file:
            try:
                process = subprocess.Popen(
                    plan.command,
                    cwd=plan.cwd,
                    env=plan.env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=stderr_file,
                    **plan.kwargs,
                )
            except OSError as exc:
                shutil.rmtree(temp_dir, ignore_errors=True)
                return _tag(
                    _error("无法启动脚本执行进程：{}".format(exc)), plan
                )

            try:
                plan.attach(process)
            except sandbox.SandboxFailed as exc:
                # The backend was chosen but could not contain the worker; do
                # not fall back to an unsandboxed retry.
                _stop(process)
                shutil.rmtree(temp_dir, ignore_errors=True)
                outcome = _error(
                    "无法把脚本执行进程加入沙箱：{}".format(exc),
                    kind="SandboxFailed",
                )
                outcome["sandbox_failed"] = True
                return _tag(outcome, plan)

            deadline = time.monotonic() + max(1.0, float(timeout or RUN_TIMEOUT))
            forced = False
            while process.poll() is None:
                if pump is not None:
                    with suppress(Exception):
                        pump()
                if cancel is not None and getattr(cancel, "is_set", lambda: False)():
                    cancel_path.write_text("1", encoding="utf-8")
                    try:
                        process.wait(CANCEL_GRACE)
                    except subprocess.TimeoutExpired:
                        forced = True
                        _stop(process)
                    duration = int((time.perf_counter() - started) * 1000)
                    shutil.rmtree(temp_dir, ignore_errors=True)
                    outcome = _cancelled(duration)
                    outcome["forced_termination"] = forced
                    return _tag(outcome, plan)
                if time.monotonic() > deadline:
                    _stop(process)
                    duration = int((time.perf_counter() - started) * 1000)
                    shutil.rmtree(temp_dir, ignore_errors=True)
                    outcome = _error(
                        "脚本执行超过 {:.0f} 秒，已终止执行进程。".format(
                            max(1.0, float(timeout or RUN_TIMEOUT))
                        ),
                        kind="TimeoutError",
                    )
                    outcome["timed_out"] = True
                    outcome["duration_ms"] = duration
                    return _tag(outcome, plan)
                time.sleep(0.03)

        duration = int((time.perf_counter() - started) * 1000)
        if not response_path.is_file():
            tail = _tail(stderr_path)
            shutil.rmtree(temp_dir, ignore_errors=True)
            message = "脚本执行进程异常退出（exit={}）。".format(
                process.returncode
            )
            if tail:
                message += "\n" + tail
            isolating = plan.file_isolation
            outcome = _error(
                message, kind="SandboxError" if isolating else "WorkerError"
            )
            if isolating:
                outcome["sandbox_failed"] = True
            return _tag(outcome, plan)

        try:
            if plan.backend == "wsl-bwrap" and response_path.resolve() != temp_dir.resolve() / response_path.name:
                raise ValueError("WSL CAD 的响应文件已被重定向。")
            outcome = json.loads(response_path.read_text(encoding="utf-8"))
            if not isinstance(outcome, dict):
                raise ValueError("执行进程应返回 JSON 对象。")
            if plan.backend == "wsl-bwrap":
                translate_result(outcome, objects_dir)
        except (OSError, ValueError) as exc:
            shutil.rmtree(temp_dir, ignore_errors=True)
            return _tag(
                _error("执行进程没有返回有效结果：{}".format(exc)), plan
            )
        outcome["duration_ms"] = int(outcome.get("duration_ms") or duration)
        outcome["temp_dir"] = str(temp_dir)
        return _tag(outcome, plan)
    finally:
        plan.close()
