# -*- coding: utf-8 -*-
"""Tool marshaling for :class:`AgentController`.

Split out of the controller so both files stay under the line limit.  Lane
routing comes from the tool's declared ``ToolExecutionMode``: editor/viewport
work stays on the Qt main thread, file I/O runs on the agent worker, and heavy
CAD work runs on a dedicated service thread after a UI-thread snapshot.  The
mixin also owns the request generation counter: a call queued for the UI is
skipped when the user stopped the run before it started, and a late result is
never executed.  Work that already started keeps its real result.
"""
from __future__ import annotations

import threading
import time
from concurrent.futures import TimeoutError as FutureTimeout

from PySide6.QtCore import QThread

from ..agent.artifacts import ArtifactStore
from ..agent.contracts import (
    ToolCall,
    ToolContext,
    ToolExecutionMode,
    ToolResult,
)
from ..agent.tool_runner import CANCELLED_REASON
from ..agent.tool_service import ToolService
from ..agent.loop_request import RequestCancellation
from .ai_agent_execution import CadToolService

_TOOL_TIMEOUT = 900.0
_UI_CALL_TIMEOUT = 30.0
_IO_TIMEOUT = 120.0
_SERVICE_POLL = 0.1


class ToolDispatchMixin:
    def _init_tool_dispatch(self) -> None:
        self._tool_generation = 0
        self._pending_boxes: list[dict] = []
        self._tool_lock = threading.Lock()
        self._artifacts = ArtifactStore()
        self._service = None
        self._io_service = None
        self._cad_service = CadToolService(self._ui_call)

    def _shutdown_tool_dispatch(self) -> None:
        services = (self._service, self._io_service)
        self._service = None
        self._io_service = None
        for service in services:
            if service is not None:
                service.shutdown()

    def _cancel_pending_tools(self) -> None:
        with self._tool_lock:
            self._tool_generation += 1
            boxes = list(self._pending_boxes)
            self._pending_boxes.clear()
        for box in boxes:
            box["stale"] = True
            box["event"].set()

    def _timeout_for(self, call: ToolCall) -> float:
        """Reads the tool's own deadline; the global value is only a fallback."""
        registry = getattr(self, "_registry", None)
        tool = registry.get(call.name) if registry is not None else None
        policy = getattr(getattr(tool, "spec", None), "timeout", None)
        budget = getattr(policy, "budget_seconds", None)
        limit = _TOOL_TIMEOUT if budget is None else max(0.1, float(budget))
        if call.deadline:
            limit = min(limit, max(0.0, call.deadline - time.monotonic()))
        return limit

    # ------------------------------------------------------------------
    # Called from the agent worker thread
    # ------------------------------------------------------------------
    def dispatch(self, call: ToolCall) -> ToolResult:
        if self._shutting_down:
            return self._error(call, "Agent 正在关闭，工具未执行。")
        if self._runtime.cancel_event.is_set():
            return self._cancelled(call)
        call.deadline = time.monotonic() + self._timeout_for(call)
        with self._tool_lock:
            generation = self._tool_generation
        mode = self._execution_mode(call)
        if mode == ToolExecutionMode.WORKER:
            return self._run_on_worker(call, generation)
        if mode == ToolExecutionMode.SERVICE:
            return self._run_on_service(call, generation)
        if QThread.currentThread() == self.thread():
            return self._execute(call, generation)
        return self._run_on_ui(call, generation)

    def _execution_mode(self, call: ToolCall) -> ToolExecutionMode:
        registry = getattr(self, "_registry", None)
        tool = registry.get(call.name) if registry is not None else None
        mode = getattr(getattr(tool, "spec", None), "execution", None)
        return (
            mode if isinstance(mode, ToolExecutionMode) else ToolExecutionMode.UI
        )

    def _run_on_worker(self, call: ToolCall, generation: int) -> ToolResult:
        try:
            return self._execute(call, generation)
        except Exception as exc:  # noqa: BLE001 - keep the run alive
            return self._error(call, "工具执行失败：{}".format(exc))

    def _run_on_ui(self, call: ToolCall, generation: int) -> ToolResult:
        box = {
            "call": call,
            "event": threading.Event(),
            "result": None,
            "generation": generation,
            "stale": False,
        }
        with self._tool_lock:
            self._pending_boxes.append(box)
        self._toolRequested.emit(box)

        completed = box["event"].wait(self._timeout_for(call))
        result = box.get("result")
        if isinstance(result, ToolResult):
            return result
        if box.get("stale") or box.get("generation") != self._tool_generation:
            return self._cancelled(call)
        if not completed:
            box["stale"] = True
            return self._error(call, "工具执行超时。")
        return self._error(call, "工具没有返回结果。")

    def _run_on_service(self, call: ToolCall, generation: int) -> ToolResult:
        service = self._service_instance()
        future = service.submit(self._service_job, call, generation)
        deadline = time.monotonic() + self._timeout_for(call)
        while True:
            if (
                self._runtime.cancel_event.is_set()
                or generation != self._tool_generation
            ):
                return self._cancelled(call)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                future.cancel()
                return self._error(call, "工具执行超时。")
            try:
                return future.result(timeout=min(_SERVICE_POLL, remaining))
            except FutureTimeout:
                continue
            except Exception as exc:  # noqa: BLE001 - report to the model
                return self._error(call, "工具执行失败：{}".format(exc))

    def _service_job(self, call: ToolCall, generation: int) -> ToolResult:
        if (
            self._shutting_down
            or generation != self._tool_generation
            or self._runtime.cancel_event.is_set()
        ):
            return self._cancelled(call)
        return self._execute(call, generation)

    def _service_instance(self) -> ToolService:
        if self._service is None:
            self._service = ToolService("novades-cad-service")
        return self._service

    def _io_instance(self) -> ToolService:
        if self._io_service is None:
            self._io_service = ToolService("novades-file-io")
        return self._io_service

    def _run_file_io(self, fn, timeout: float = _IO_TIMEOUT):
        """Moves blocking file I/O off the Qt main thread when needed."""
        if self._shutting_down or QThread.currentThread() != self.thread():
            return fn()
        return self._io_instance().submit(fn).result(timeout)

    # ------------------------------------------------------------------
    # Qt main thread
    # ------------------------------------------------------------------
    def _run_tool_on_ui(self, box: dict) -> None:
        call = box["call"]
        try:
            if box.get("stale") or box.get("generation") != self._tool_generation:
                box["stale"] = True
                box["result"] = self._cancelled(call)
            else:
                box["result"] = self._execute(call, box.get("generation", 0))
        except Exception as exc:  # noqa: BLE001 - the worker must be released
            box["result"] = self._error(call, "工具调度失败：{}".format(exc))
        finally:
            with self._tool_lock:
                try:
                    self._pending_boxes.remove(box)
                except ValueError:
                    pass
            box["event"].set()

    def _ui_call(self, fn, timeout: float = _UI_CALL_TIMEOUT):
        """Runs ``fn`` on the Qt main thread and returns its result."""
        if QThread.currentThread() == self.thread():
            return fn()
        if self._shutting_down:
            raise RuntimeError("Agent 正在关闭，UI 操作未执行。")
        signal = getattr(self, "_callRequested", None)
        if signal is None:
            # A dispatcher without the bridge cannot safely touch Qt widgets.
            raise RuntimeError("UI 线程调用通道不可用。")
        box = {
            "call": fn,
            "event": threading.Event(),
            "result": None,
            "error": None,
            "stale": False,
        }
        signal.emit(box)
        if not box["event"].wait(timeout):
            box["stale"] = True
            raise TimeoutError("UI 操作超时。")
        if box["error"] is not None:
            raise box["error"]
        return box["result"]

    def _run_ui_call(self, box: dict) -> None:
        if box.get("stale"):
            box["event"].set()
            return
        try:
            box["result"] = box["call"]()
        except Exception as exc:  # noqa: BLE001 - handed to the waiting lane
            box["error"] = exc
        finally:
            box["event"].set()

    def _execute(self, call: ToolCall, generation: int = 0) -> ToolResult:
        if (
            generation != self._tool_generation
            or self._runtime.cancel_event.is_set()
        ):
            return self._cancelled(call)
        deadline = min(call.deadline or float("inf"), time.monotonic() + self._timeout_for(call))
        cancel = RequestCancellation(
            self._runtime.cancel_event, deadline,
            stale=lambda: generation != self._tool_generation,
        )
        if cancel.is_set():
            return self._error(call, "工具执行超时。")
        session = self.session
        workspace = self._workspace_for(call, session)
        config = getattr(self._runtime, "active_config", getattr(self, "_config", None))
        provider = getattr(config, "provider", None)
        context = ToolContext(
            self.host,
            workspace,
            read_revision=session.last_seen_revision,
            file_revisions=session.file_revisions,
            meta={
                "session_id": call.session_id or session.session_id,
                "design_constraints": getattr(session, "design_constraints", None),
                "command_id": call.command_id,
                "run_id": call.run_id,
                "call_id": call.id,
                "target_document": (
                    call.target_document or session.target_document
                ),
                "workspace_id": workspace,
                "vision": bool(getattr(provider, "supports_vision", False)),
            },
            cancel=cancel,
            artifact_store=self._artifacts,
            ui_call=self._ui_call,
            service=self._cad_service,
            run_worker=self._run_file_io,
        )
        return self._registry.execute(call, context)

    def _workspace_for(self, call: ToolCall, session) -> str:
        """Resolves the workspace without touching Qt from a worker lane."""
        if call.workspace_id:
            return call.workspace_id
        workspace = str(getattr(session, "workspace", "") or "")
        if workspace:
            return workspace
        if QThread.currentThread() == self.thread():
            return self.host.workspace_root()
        try:
            return str(self._ui_call(self.host.workspace_root) or "")
        except Exception:  # noqa: BLE001 - empty root degrades to tool errors
            return ""

    @staticmethod
    def _error(call: ToolCall, message: str) -> ToolResult:
        return ToolResult(
            call_id=call.id,
            name=call.name,
            content=message,
            is_error=True,
        )

    @staticmethod
    def _cancelled(call: ToolCall) -> ToolResult:
        return ToolResult(
            call_id=call.id,
            name=call.name,
            content=CANCELLED_REASON,
            is_error=True,
            cancelled=True,
        )
