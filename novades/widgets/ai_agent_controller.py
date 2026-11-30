# -*- coding: utf-8 -*-
"""Qt binding for the agent runtime.

The controller owns the background :class:`AgentRuntime`, marshals tool calls
onto the Qt main thread, and turns runtime events into Qt signals.  Widgets
never talk to the worker thread directly.
"""
from __future__ import annotations

from PySide6.QtCore import QObject, Qt, Signal, Slot

from ..agent.config import AgentConfigStore
from ..agent.contracts import AgentConfig
from ..agent.events import EventType
from ..agent.profiles import activate_model as switch_profile_model
from ..agent.profiles import activate_reasoning as switch_profile_reasoning
from ..agent.profiles import active_profile
from ..agent.runtime import AgentRuntime
from ..agent.session import AgentSession
from ..agent.storage import SessionStore, same_document, workspace_key
from ..agent.task_identity import submission_identity
from ..agent.tools.registry import build_default_registry
from .ai_agent_tool_dispatch import ToolDispatchMixin
from .ai_cad_host import NovadesCadHost

class AgentController(QObject, ToolDispatchMixin):
    eventReceived = Signal(object)
    busyChanged = Signal(bool)
    sessionChanged = Signal(object)
    configurationRequired = Signal()
    noticeRequested = Signal(str, str)  # (text, kind)

    _toolRequested = Signal(object)
    _callRequested = Signal(object)
    _runtimeEvent = Signal(object, str)

    def __init__(self, main_window, config_store=None, session_store=None):
        super().__init__(main_window)
        self.host = NovadesCadHost(main_window)
        self.config_store = config_store or AgentConfigStore()
        self.session_store = session_store or SessionStore()
        self._config = self.config_store.load()
        self._registry = build_default_registry()
        self._shutting_down = False
        self._init_tool_dispatch()

        session = self.session_store.latest_for(
            self.host.workspace_root(), self.host.current_document()
        )
        if session is None:
            session = AgentSession(
                workspace=self.host.workspace_root(),
                target_document=self.host.current_document(),
                model=self._config.provider.model,
            )
        else:
            session.workspace = self.host.workspace_root()
            if not session.target_document:
                session.target_document = self.host.current_document()
        self._runtime = AgentRuntime(
            config=self._config,
            session=session,
            dispatcher=self,
            store=self.session_store,
            on_event=self._forward_event,
            registry=self._registry,
        )
        self.host.script_sandbox_resolver = lambda: self.active_config.script_sandbox
        self._toolRequested.connect(self._run_tool_on_ui, Qt.QueuedConnection)
        self._callRequested.connect(self._run_ui_call, Qt.QueuedConnection)
        self._runtimeEvent.connect(self._dispatch_event, Qt.QueuedConnection)
        self._runtime.start()
    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------
    @property
    def config(self) -> AgentConfig:
        return self._config

    @property
    def active_config(self) -> AgentConfig:
        return self._runtime.active_config

    @property
    def session(self) -> AgentSession:
        return self._runtime.session

    @property
    def is_configured(self) -> bool:
        return self._runtime.is_configured()

    @property
    def busy(self) -> bool:
        return self._runtime.busy

    # ------------------------------------------------------------------
    # Queue projection / commands (delegated to the runtime)
    # ------------------------------------------------------------------
    def queue_items(self) -> list[dict]:
        return self._runtime.queue_items()

    @property
    def queue_paused(self) -> bool:
        return self._runtime.queue_paused

    @property
    def queue_pause_reason(self) -> str:
        return self._runtime.queue_pause_reason

    def remove_queued(self, item_id: str) -> bool:
        return self._runtime.remove_queued(item_id)

    def move_queued(self, item_id: str, before_id) -> bool:
        return self._runtime.move_queued(item_id, before_id)

    def send_queued_now(self, item_id: str) -> bool:
        return self._runtime.send_queued_now(item_id)

    def resume_queue(self) -> bool:
        return self._runtime.resume_queue()

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def submit(self, text: str) -> bool:
        return self.submit_task(text) is not None

    def submit_task(self, text: str):
        if self._shutting_down or not text.strip():
            return None
        if not self.is_configured:
            self.configurationRequired.emit()
            return None
        if not self._ensure_document_session():
            return None
        identity = submission_identity(self.session, self.host)
        status = self._runtime.submit_prompt(text, identity)
        if status in ("empty", "stopped"):
            return None
        if status == "unconfigured":
            self.configurationRequired.emit()
            return None
        if status == "rejected":
            self.noticeRequested.emit(
                "已有多个任务在排队，请等待当前任务完成。", "warning"
            )
            return None
        if status == "queued":
            self.noticeRequested.emit(
                "已加入队列，当前任务结束后开始。", "info"
            )
        self.busyChanged.emit(True)
        return identity

    def cancel(self) -> None:
        # Wake queued tool boxes and bump the generation first: a tool that has
        # not started yet must not run after the user pressed stop.  The
        # runtime flag then asks the running child process to exit.
        self._cancel_pending_tools()
        self._runtime.cancel()

    def resolve_approval(self, request_id: str, approved: bool) -> bool:
        return self._runtime.resolve_approval(request_id, approved)

    def apply_config(self, config: AgentConfig) -> bool:
        self._config = config
        self._runtime.set_config(config)
        saved = self.config_store.save(config)
        if not saved:
            self.noticeRequested.emit("模型设置无法写入配置文件。", "warning")
        return saved

    def activate_model(self, profile_id: str, model: str) -> bool:
        """Switches the connection to one profile/model from the composer menu."""
        if not switch_profile_model(self._config, profile_id, model):
            return False
        return self.apply_config(self._config)

    def activate_reasoning(self, level: str) -> bool:
        """Sets the active model's thinking level from the composer."""
        if not switch_profile_reasoning(self._config, level):
            return False
        return self.apply_config(self._config)

    def thinking_levels(self) -> list[str]:
        """The ordered levels of the active profile (empty: endpoint has none)."""
        profile = active_profile(self._config)
        return list(profile.reasoning_levels) if profile is not None else []

    def current_reasoning(self) -> str:
        profile = active_profile(self._config)
        return profile.current_reasoning if profile is not None else ""

    def set_approval_mode(self, mode) -> None:
        self._config.approval_mode = mode
        self._runtime.set_config(self._config)
        self.config_store.save(self._config)

    def _ensure_document_session(self) -> bool:
        """Keeps history isolated to the document the user is editing.

        A session is reused only when its pinned target document matches the
        editor.  Otherwise the controller switches to that document's newest
        session (or creates a fresh one) before a prompt is queued, so tool
        results and revision state never leak across files.
        """
        session = self.session
        workspace = self.host.workspace_root()
        document = self.host.current_document()
        if not session.target_document:
            session.set_target_document(document)
            session.workspace = workspace
            return True
        if same_document(session.target_document, document):
            if workspace_key(session.workspace) != workspace_key(workspace):
                session.workspace = workspace
            return True
        if self._runtime.busy or self._runtime.queue_items():
            self.noticeRequested.emit(
                "编辑器已切换到其他文档，但当前会话仍有运行或排队的任务。"
                "请先处理队列（继续或移除），再在新文档中发送消息。",
                "warning",
            )
            return False
        if not session.messages:
            session.set_target_document(document)
            session.workspace = workspace
            self.session_store.save(session)
            return True

        replacement = self.session_store.latest_for(workspace, document)
        if replacement is None:
            replacement = AgentSession(
                workspace=workspace,
                target_document=document,
                model=self._config.provider.model,
            )
            note = "当前文档没有历史会话，已新建会话；原会话仍保留。"
        else:
            replacement.workspace = workspace
            note = "已切换到当前文档对应的会话；原会话仍保留。"
        if not self._runtime.set_session(replacement):
            self.noticeRequested.emit(
                "无法切换到当前文档的会话：仍有任务在运行。", "warning"
            )
            return False
        self.session_store.save(replacement)
        self.sessionChanged.emit(replacement)
        self.noticeRequested.emit(note, "info")
        return True

    def new_session(self, *, blank_document=False, workspace=None) -> bool:
        if self._runtime.busy:
            return False
        session = AgentSession(
            workspace=workspace or self.host.workspace_root(),
            target_document="__untitled__" if blank_document else self.host.current_document(),
            model=self._config.provider.model,
        )
        if not self._runtime.set_session(session):
            return False
        self.session_store.save(session)
        self.sessionChanged.emit(session)
        return True

    def load_session(self, session_id: str) -> bool:
        if self._runtime.busy:
            return False
        session = self.session_store.load(session_id)
        if session is None:
            return False
        session.workspace = self.host.workspace_root()
        if not self._runtime.set_session(session):
            return False
        if not same_document(session.target_document, self.host.current_document()):
            self.noticeRequested.emit(
                "该会话属于其他文档；发送新消息时会把会话目标绑定到当前文档。",
                "info",
            )
        self.sessionChanged.emit(session)
        return True

    def shutdown(self) -> None:
        if self._shutting_down:
            return
        self._shutting_down = True
        self._cancel_pending_tools()
        self._runtime.shutdown()
        self._shutdown_tool_dispatch()

    # ------------------------------------------------------------------
    # Runtime events -> Qt signals
    # ------------------------------------------------------------------
    def _forward_event(self, event) -> None:
        runtime = getattr(self, "_runtime", None)
        if runtime is not None:
            self._runtimeEvent.emit(event, runtime.session.session_id)

    @Slot(object, str)
    def _dispatch_event(self, event, session_id: str) -> None:
        if self._shutting_down or session_id != self.session.session_id:
            return
        if event.type == EventType.RUN_STARTED:
            self.busyChanged.emit(True)
        elif event.type in (
            EventType.RUN_COMPLETED,
            EventType.RUN_INCOMPLETE,
            EventType.RUN_FAILED,
            EventType.RUN_CANCELLED,
        ):
            self.busyChanged.emit(False)
        self.eventReceived.emit(event)
