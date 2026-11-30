# -*- coding: utf-8 -*-
"""Background agent runtime: command inbox, worker thread and approvals."""
from __future__ import annotations

import logging
import threading
import time
from copy import deepcopy
from typing import Any, Callable

from .contracts import AgentConfig
from .events import EventSink, EventType
from .loop import AgentLoop
from .model_contract import blocking_issues, validate_provider
from .policy import ApprovalPolicy
from .prompt_queue import PAUSE_STOPPED, PromptQueue, QueueItem
from .providers.openai_compat import OpenAICompatibleProvider
from .runtime_approvals import ApprovalBridgeMixin
from .runtime_identity import TaskIdentityMixin
from .runtime_queue import QueueCommandsMixin
from .runtime_tools import ToolBridgeMixin
from .session import AgentSession
from .storage import SessionStore
from .task_identity import TaskIdentity
from .tools.registry import build_default_registry
from .trace import RunTrace, span

LOG = logging.getLogger(__name__)
_MAX_QUEUE = 5


class AgentRuntime(
    TaskIdentityMixin, ApprovalBridgeMixin, ToolBridgeMixin, QueueCommandsMixin
):
    def __init__(
        self,
        config: AgentConfig,
        session: AgentSession,
        dispatcher: Any,
        provider: Any = None,
        store: SessionStore | None = None,
        on_event: Callable[[Any], None] | None = None,
        registry: Any = None,
    ):
        self._config = deepcopy(config)
        self._active_config: AgentConfig | None = None
        self._session = session
        self._dispatcher = dispatcher
        self._provider = provider or OpenAICompatibleProvider()
        self._store = store or SessionStore()
        self._on_event = on_event
        self._registry = registry or build_default_registry()
        self._queue = PromptQueue()
        self._lock = threading.RLock()
        self._cancel = threading.Event()
        self._shutdown = threading.Event()
        self._busy = threading.Event()
        self._approvals: dict[str, Any] = {}
        self._trace: RunTrace | None = None
        self._thread: threading.Thread | None = None
        self._attach_persistence(session)
        # Queue changes (add/remove/reorder/claim) persist the waiting list;
        # pending tasks from a previous process are restored paused.
        self._queue.on_change = self._persist_queue
        self._restore_queue()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._shutdown.clear()
        self._thread = threading.Thread(
            target=self._worker, name="novades-agent", daemon=True
        )
        self._thread.start()

    def shutdown(self, timeout: float = 3.0) -> None:
        self._shutdown.set()
        self._cancel.set()
        self._release_approvals(False)
        self._queue.close()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)

    @property
    def busy(self) -> bool:
        return self._busy.is_set()

    @property
    def session(self) -> AgentSession:
        return self._session

    @property
    def config(self) -> AgentConfig:
        return self._config

    @property
    def active_config(self) -> AgentConfig:
        """Configuration pinned to the current run, or ready for the next."""
        with self._lock:
            return self._active_config or self._config

    @property
    def cancel_event(self) -> threading.Event:
        """Shared stop flag; long-running host work polls it."""
        return self._cancel

    def is_configured(self) -> bool:
        # A declared protocol the adapter cannot speak is a blocking model
        # issue even though base_url/model look complete.
        return self._config.provider.is_configured and not blocking_issues(
            validate_provider(self._config.provider)
        )

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def submit_prompt(
        self, text: str, identity: TaskIdentity | None = None
    ) -> str:
        text = (text or "").strip()
        if not text:
            return "empty"
        with self._lock:
            if self._shutdown.is_set():
                return "stopped"
            if not self.is_configured():
                return "unconfigured"
            if len(self._queue) >= _MAX_QUEUE:
                return "rejected"
            idle = not self._busy.is_set() and self._queue.is_idle
            queued = not idle
            if idle:
                # A previous stop paused the queue; an explicit new prompt in
                # an otherwise idle runtime is a request to run again.
                self._queue.resume()
            if identity is None:
                identity = self._default_identity()
            self._queue.add(text, identity)
        if queued:
            # The panel renders this list, so a waiting prompt is visible
            # immediately instead of only after the current run ends.
            self._emit_queue()
        return "queued" if queued else "started"

    def cancel(self) -> None:
        self._cancel.set()
        self._release_approvals(False)
        # ZCode's stop pauses the queue rather than silently dropping it: the
        # panel shows the waiting items with a 「继续」 entry, and the user
        # decides whether they still matter.
        self._queue.pause(PAUSE_STOPPED)
        self._emit_queue()

    def set_config(self, config: AgentConfig) -> None:
        with self._lock:
            self._config = deepcopy(config)

    def set_session(self, session: AgentSession) -> bool:
        with self._lock:
            if self._busy.is_set() or not self._queue.is_idle:
                return False
            self._session.on_change = None
            self._session = session
            self._attach_persistence(session)
            # A session may carry tasks recovered from disk; load them paused
            # so they are visible but never run under the wrong document.
            self._restore_queue()
            return True

    def _attach_persistence(self, session: AgentSession) -> None:
        """Saves after every user/tool/assistant/plan change.

        ZCode persists incrementally instead of waiting for the run to end, so
        a crash loses at most the in-flight step.  ``on_change`` is excluded
        from serialization and every save is atomic in :class:`SessionStore`.
        """

        def persist(session=session) -> None:
            try:
                with span(self._trace, "storage.session"):
                    self._store.save(session, include_events=False)
            except Exception:  # noqa: BLE001 - never break the agent run
                LOG.exception("Incremental session save failed")

        session.on_change = persist

    # ------------------------------------------------------------------
    # Worker
    # ------------------------------------------------------------------
    def _worker(self) -> None:
        while not self._shutdown.is_set():
            item = self._queue.take(0.2)
            if item is None:
                continue
            with self._lock:
                self._active_config = deepcopy(self._config)
                self._busy.set()
            self._emit_queue()
            try:
                self._run(item)
            except Exception:  # noqa: BLE001 - worker must survive
                LOG.exception("Agent run crashed")
            finally:
                self._queue.settle(item)
                with self._lock:
                    self._active_config = None
                    self._busy.clear()
                self._emit_queue()

    def _run(self, item: QueueItem) -> None:
        self._cancel.clear()
        # The item was bound to a document when the user submitted it.  If the
        # live editor no longer matches, the task is requeued and paused
        # instead of being rebound to the wrong document.
        if not self._accept_task(item):
            return
        text = item.text
        with self._lock:
            config = self.active_config
            session = self._session
            sink = EventSink(session.event_log, self._on_event)
            policy = ApprovalPolicy(config.approval_mode)
        loop = AgentLoop(
            provider=self._provider,
            registry=self._registry,
            config=config,
            sink=sink,
            policy=policy,
            execute_tool=self._execute_tool,
            request_approval=self._request_approval,
            context_provider=self._read_context,
            cancel=self._cancel,
        )
        run_id = sink.new_run_id()
        trace = RunTrace(run_id)
        self._trace = trace
        try:
            session.model = config.provider.model
            session.set_run_state("running")
            result = loop.run(
                session, text, task=item.identity, run_id=run_id, trace=trace
            )
            session.set_run_state(str(result.get("status") or "failed"))
        except Exception as exc:  # noqa: BLE001 - fatal run boundary
            session.set_run_state("failed")
            LOG.exception("Agent loop failed")
            sink.emit(
                EventType.RUN_FAILED,
                run_id,
                error="Agent 运行失败：{}".format(exc),
            )
            sink.status(run_id, "error", "出错了")
        finally:
            session.updated_at = time.time()
            with span(trace, "storage.session", final=True):
                self._store.save(session)
            sink.emit(EventType.SESSION_UPDATED, "session", summary=session.summary())
            sink.emit(EventType.TRACE_SUMMARY, run_id, trace=trace.to_dict())
            self._trace = None
