# -*- coding: utf-8 -*-
"""Script execution half of :class:`NovadesCadHost`.

The script runs in a child process (:mod:`cq_editor.agent.cad_process`); the Qt
thread only imports the resulting BREP shapes and updates the viewport.  While
waiting, Qt events are pumped so the Stop button remains responsive.
"""
from __future__ import annotations

import linecache
import shutil
import time
from types import SimpleNamespace
from typing import Any, Callable

from ..agent.cad_process import RUN_TIMEOUT, run_script_process
from ..agent.revisions import code_revision
from .ai_cad_host_results import cancelled_result, sandbox_label, script_error

DUMMY_FILE = "<novades-string>"


class RemoteScriptError(RuntimeError):
    """Synthetic exception carrying the child process's failure location."""

    def __init__(self, message: str, line: int = 0, text: str = ""):
        super().__init__(message)
        self.lineno = int(line or 0)
        self.text = text or ""


def synthetic_traceback(code: str, line: int):
    """Builds a traceback-like chain pointing at ``line`` in ``code``."""
    if line <= 0:
        return None
    linecache.cache[DUMMY_FILE] = (
        len(code),
        None,
        code.splitlines(True),
        DUMMY_FILE,
    )
    source = "\n" * (line - 1) + "raise RuntimeError('remote script error')\n"
    try:
        compiled = compile(source, DUMMY_FILE, "exec")
        exec(compiled, {})
    except RuntimeError as exc:
        return exc.__traceback__
    return None


class RunMixin:
    script_sandbox: str | None = None
    script_sandbox_resolver: Callable[[], str] | None = None

    def effective_script_sandbox(self) -> str | None:
        resolver = self.script_sandbox_resolver
        return resolver() if resolver is not None else self.script_sandbox

    def run_code(
        self,
        code: str | None = None,
        expected_revision: str | None = None,
        cancel: Any = None,
        meta: dict[str, Any] | None = None,
        timeout: float = RUN_TIMEOUT,
    ) -> dict[str, Any]:
        guard = self._document_guard(meta)
        if guard is not None:
            return guard
        editor = self._editor
        debugger = self._component("debugger")
        if editor is None or debugger is None:
            return {"ok": False, "error": "当前没有可用的脚本运行器。"}

        if code is not None:
            written = self.write_code(
                code, expected_revision=expected_revision, meta=meta
            )
            if not written.get("ok"):
                return written
        script = editor.toPlainText()
        revision = code_revision(script)
        filename = getattr(editor, "filename", "") or None
        if cancel is not None and getattr(cancel, "is_set", lambda: False)():
            return self._cancelled_result(revision, 0)
        # Keep the debugger's "current script" in sync with what the agent ran;
        # otherwise a later F5 would re-run the previously loaded script.
        setter = getattr(debugger, "set_script", None)
        if callable(setter):
            try:
                setter(script, filename)
            except Exception:  # noqa: BLE001 - display is best-effort
                pass
        self._status("渲染中…")

        started = time.perf_counter()
        # The run stays in the workspace it was submitted in; selecting another
        # project while the child process runs must not redirect its imports
        # or relative file access.
        workspace = str(
            (meta or {}).get("workspace_id") or self.workspace_root()
        )
        try:
            outcome = self._run_script_process(
                script, filename, workspace, cancel, timeout
            )
        except Exception as exc:  # noqa: BLE001 - report to the model
            return self._script_error(
                script,
                revision,
                {
                    "type": type(exc).__name__,
                    "message": "无法执行脚本进程：{}".format(exc),
                    "line": 0,
                    "text": "",
                    "traceback": "",
                },
                int((time.perf_counter() - started) * 1000),
            )
        duration = int(
            outcome.get("duration_ms")
            or (time.perf_counter() - started) * 1000
        )
        try:
            if outcome.get("cancelled") or (cancel is not None and cancel.is_set()):
                return self._cancelled_result(
                    revision, duration, outcome.get("sandbox")
                )
            # Recheck the document after the UI has processed events while waiting.
            guard = self._document_guard(meta)
            if guard is not None:
                return guard
            if not outcome.get("ok"):
                return self._script_error(
                    script,
                    revision,
                    outcome.get("error") or {},
                    duration,
                    outcome.get("sandbox"),
                )
            objects, notes = self._import_objects(outcome.get("objects") or [])
        finally:
            run_dir = str(outcome.get("temp_dir") or "")
            if "novades-run-" in run_dir:
                shutil.rmtree(run_dir, ignore_errors=True)
        sandbox = outcome.get("sandbox") or {}
        if code_revision(editor.toPlainText()) != revision:
            self._status("脚本已变化，请重新运行")
            return {
                "ok": False, "script_executed": True, "model_loaded": False,
                "error": "stale_script_revision", "revision": revision,
                "sandbox": sandbox,
            }
        if outcome.get("objects_truncated"):
            notes.append("模型对象数量超过执行器传输上限。")
        if notes or not objects:
            self._status("模型加载失败")
            return {
                "ok": False, "script_executed": True, "model_loaded": False,
                "error": "model_load_failed", "revision": revision,
                "duration_ms": duration, "object_count": len(objects),
                "object_notes": notes or ["脚本没有生成可显示的几何对象。"],
                "sandbox": sandbox,
            }
        self._publish_success(
            script, objects, outcome.get("locals") or {}
        )
        self.last_success_revision = revision
        label = sandbox_label(sandbox)
        self._status(
            "运行完成：{} 个对象{}".format(
                len(objects), "（{}）".format(label) if label else ""
            )
        )
        return {
            "ok": True,
            "script_executed": True,
            "model_loaded": True,
            "duration_ms": duration,
            "revision": revision,
            "object_count": len(objects),
            "objects": list(objects.keys()),
            "sandbox": sandbox,
        }

    # ------------------------------------------------------------------
    # Process / display seams
    # ------------------------------------------------------------------
    def _run_script_process(
        self,
        script: str,
        filename: str | None,
        workspace: str,
        cancel: Any,
        timeout: float,
    ) -> dict[str, Any]:
        return run_script_process(
            script,
            filename=filename,
            workspace=workspace,
            cancel=cancel,
            timeout=timeout,
            pump=self._pump_events,
            sandbox_mode=self.effective_script_sandbox(),
        )

    @staticmethod
    def _pump_events() -> None:
        try:
            from PySide6.QtCore import QThread
            from PySide6.QtWidgets import QApplication

            app = QApplication.instance()
            if app is not None and QThread.currentThread() == app.thread():
                app.processEvents()
        except Exception:  # noqa: BLE001 - pumping is best-effort
            pass

    def _import_objects(
        self, entries: list[dict[str, Any]]
    ) -> tuple[dict[str, Any], list[str]]:
        from build123d import import_brep

        objects: dict[str, Any] = {}
        notes: list[str] = []
        for entry in entries:
            if entry.get("error"):
                notes.append(
                    "{}：{}".format(entry.get("name"), entry.get("error"))
                )
                continue
            try:
                shape = import_brep(entry["brep"])
            except Exception as exc:  # noqa: BLE001 - per-object display
                notes.append(
                    "{}：BREP 导入失败（{}）".format(entry.get("name"), exc)
                )
                continue
            objects[str(entry.get("name") or "对象")] = SimpleNamespace(
                shape=shape, options=entry.get("options") or {}
            )
        return objects, notes

    def _publish_success(
        self, script: str, objects: dict[str, Any], locals_view: dict[str, Any]
    ) -> None:
        debugger = self._component("debugger")
        if debugger is None:
            return
        try:
            debugger.sigRendered.emit(objects)
            debugger.sigTraceback.emit(None, script)
            if locals_view:
                debugger.sigLocals.emit(locals_view)
        except Exception:  # noqa: BLE001 - display is best-effort
            pass

    def _publish_error(self, script: str, error: dict[str, Any]) -> None:
        debugger = self._component("debugger")
        if debugger is None:
            return
        line = int(error.get("line") or 0)
        message = str(error.get("message") or "脚本执行失败。")
        type_name = str(error.get("type") or "RuntimeError")
        error_type = type(
            type_name, (RemoteScriptError,), {"__module__": __name__}
        )
        exc = error_type(message, line, str(error.get("text") or ""))
        traceback_object = synthetic_traceback(script, line)
        try:
            debugger.sigTraceback.emit(
                (error_type, exc.with_traceback(traceback_object), traceback_object),
                script,
            )
        except Exception:  # noqa: BLE001 - display is best-effort
            pass

    # ------------------------------------------------------------------
    # Result shaping (implemented in ai_cad_host_results)
    # ------------------------------------------------------------------
    def _script_error(
        self,
        script: str,
        revision: str,
        error: dict[str, Any],
        duration: int,
        sandbox: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return script_error(self, script, revision, error, duration, sandbox)

    def _cancelled_result(
        self,
        revision: str,
        duration: int,
        sandbox: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return cancelled_result(self, revision, duration, sandbox)
