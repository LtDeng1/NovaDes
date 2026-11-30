# -*- coding: utf-8 -*-
"""Connects the Qt panel to the background agent controller."""
from __future__ import annotations

from PySide6.QtCore import QObject, Slot
from PySide6.QtWidgets import QApplication, QDialog

from ..agent.contracts import ApprovalMode
from . import ai_presenter_views as views
from .ai_agent_controller import AgentController
from .ai_agent_settings import AgentSettingsDialog
from .ai_presenter_events import PresenterEventMixin


class AgentPresenter(PresenterEventMixin, QObject):
    def __init__(self, panel, main_window):
        super().__init__(panel)
        self.panel = panel
        self.controller = AgentController(main_window)
        self._approval_dialog = None
        self._shutdown = False

        self.controller.eventReceived.connect(self._on_event)
        self.controller.busyChanged.connect(self._on_busy)
        self.controller.sessionChanged.connect(lambda _session: self._render_history())
        self.controller.configurationRequired.connect(lambda: self.open_settings())
        self.controller.noticeRequested.connect(
            lambda text, kind: panel.chat_view.append_notice(text, kind)
        )
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.shutdown)

        self._render_history()
        self._sync_model_label()
        self.panel.set_busy(False)
        if self.controller.is_configured:
            self.panel.set_status("ready", "就绪")
        else:
            self.panel.set_status("config", "请配置模型")

    # ------------------------------------------------------------------
    # Commands from the panel
    # ------------------------------------------------------------------
    def submit(self, text: str) -> bool:
        if self._shutdown:
            return False
        if not self.controller.is_configured:
            if not self.open_settings():
                self.panel.set_status("config", "请配置模型")
                return False
        if not self.controller.submit(text):
            return False
        self.panel.set_busy(True)
        self.panel.set_status("busy", "思考中…")
        return True

    def cancel(self) -> None:
        self.controller.cancel()
        self.panel.set_status("busy", "正在停止…")

    def new_conversation(self, *, blank_document=False, workspace=None) -> bool:
        if not self.controller.new_session(blank_document=blank_document, workspace=workspace):
            self.panel.chat_view.append_notice("请先处理当前任务或排队任务。", "warning")
            return False
        self.panel.set_busy(False)
        self.panel.end_working()
        self.panel.set_status(
            "ready" if self.controller.is_configured else "config",
            "就绪" if self.controller.is_configured else "请配置模型",
        )
        return True

    def edit_design_parameters(self) -> None:
        from ..agent.design_constraints import normalize
        from .ai_design_parameters import DesignParametersDialog

        if self.controller.busy:
            return
        session = self.controller.session
        dialog = DesignParametersDialog(
            normalize(session.design_constraints)["dimensions"], self.panel
        )
        if (
            dialog.exec() == QDialog.DialogCode.Accepted
            and self.controller.session is session
            and not self.controller.busy
        ):
            session.set_design_dimensions(dialog.dimensions())
            if dialog.rebuild:
                self.submit("按当前设计参数表更新并重建模型，然后执行几何验收。")

    def open_settings(self, preset_key: str | None = None) -> bool:
        dialog = AgentSettingsDialog(
            self.panel,
            self.controller.config,
            self.controller.config_store,
            preset_key=preset_key,
        )
        if dialog.exec() != QDialog.Accepted or dialog.result_config is None:
            return bool(self.controller.is_configured)
        self.controller.apply_config(dialog.result_config)
        self._sync_model_label()
        self._show_config_activation()
        return True

    def activate_model(self, profile_id: str, model: str) -> bool:
        """Composer model menu: switch provider/model without opening settings."""
        if not self.controller.activate_model(profile_id, model):
            return False
        self._sync_model_label()
        self._show_config_activation()
        return True

    def activate_reasoning(self, level: str) -> bool:
        """Composer effort slider / chip: change the thinking level."""
        if not self.controller.activate_reasoning(level):
            return False
        self._sync_model_label()
        self._show_config_activation()
        return True

    def _show_config_activation(self) -> None:
        if self.controller.busy:
            self.panel.chat_view.append_notice(
                "当前任务继续使用启动时的设置。新设置将在下一项任务开始时生效。", "info"
            )
        else:
            self.panel.set_status("ready", "就绪")

    def set_approval_mode(self, mode: ApprovalMode) -> None:
        self.controller.set_approval_mode(mode)
        confirm = mode == ApprovalMode.ASK
        self.panel.confirm_before_change = confirm
        # The settings dialog can change this too, so keep the composer chip
        # label in sync instead of only updating it from its own menu.
        button = getattr(self.panel, "btn_confirm", None)
        if button is not None:
            button.setText("变更前确认 ▾" if confirm else "直接自动应用 ▾")
        if self.controller.busy:
            self._show_config_activation()

    # ------------------------------------------------------------------
    # Controller signals
    # ------------------------------------------------------------------
    def _emit_run_state(self, state: str) -> None:
        """Relays the run lifecycle to the shell (task status indicator)."""
        signal = getattr(self.panel, "agentRunState", None)
        if signal is not None:
            signal.emit(state)

    @Slot(bool)
    def _on_busy(self, busy: bool) -> None:
        if not self._shutdown:
            self.panel.set_busy(busy)
            self._sync_model_label(show_running=busy)

    # ------------------------------------------------------------------
    # Approvals
    # ------------------------------------------------------------------
    def _handle_approval(self, data: dict) -> None:
        views.handle_approval(self, data)

    # ------------------------------------------------------------------
    # History / labels
    # ------------------------------------------------------------------
    def _render_history(self) -> None:
        views.render_history(self)

    def _sync_model_label(self, show_running: bool = True) -> None:
        config = self.controller.config
        provider = config.provider
        label = provider.model.strip() or "配置模型"
        if len(label) > 26:
            label = label[:24] + "…"
        running = self.controller.active_config if show_running and self.controller.busy else config
        if (
            running.provider != provider
            or running.approval_mode != config.approval_mode
            or running.script_sandbox != config.script_sandbox
        ):
            self.panel.set_model_label(label, provider.base_url, running_model=running.provider.model)
        else:
            self.panel.set_model_label(label, provider.base_url)
        self._sync_thought_label()

    def _sync_thought_label(self) -> None:
        """Projects the active profile's level scale onto the composer chip."""
        setter = getattr(self.panel, "set_thought", None)
        if callable(setter):
            setter(
                self.controller.thinking_levels(),
                self.controller.current_reasoning(),
            )

    @staticmethod
    def _call_headline(call: dict) -> str:
        return views.call_headline(call)

    # ------------------------------------------------------------------
    def shutdown(self) -> None:
        if self._shutdown:
            return
        self._shutdown = True
        if self._approval_dialog is not None:
            try:
                self._approval_dialog.reject()
            except Exception:
                pass
        self.controller.shutdown()
