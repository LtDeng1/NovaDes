# -*- coding: utf-8 -*-
"""AI Assistant panel: header, streaming conversation, prompt input card.

The panel is a pure view.  ``AgentPresenter`` owns the background runtime and
turns its events into chat rows; no fake CAD command templates live here.
"""
import logging

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget
from PySide6.QtCore import Qt, Signal, QEvent
from PySide6.QtGui import QTextCursor
import qtawesome as qta

from ..mixins import ComponentMixin
from ..projects import default_workspace_path
from ..theme import tokens_for
from .ai_working_clock import WorkingClockMixin
from .collapsible import SplitterCollapsibleMixin
from .ai_input_card import AIInputCard
from .ai_chat_view import ChatView
from .ai_agent_presenter import AgentPresenter
from .ai_panel_commands import PanelCommandsMixin
from .ai_panel_header import build_header
from .ai_panel_run import RunPanelsMixin
from .ai_plan_panel import PlanPanel
from .ai_queue_panel import QueuePanel

LOG = logging.getLogger(__name__)


class AIAssistantPanel(
    QWidget,
    ComponentMixin,
    SplitterCollapsibleMixin,
    PanelCommandsMixin,
    WorkingClockMixin,
    RunPanelsMixin,
):
    """Vertical AI chat column between the task sidebar and the workspace."""

    name = "AIAssistant"
    promptSubmitted = Signal(str, str)  # (prompt_text, model_name)
    agentRunState = Signal(str)  # running | completed | incomplete | failed | cancelled

    EXPANDED_MIN_WIDTH = 300
    EXPANDED_MAX_WIDTH = 560
    DEFAULT_WIDTH = 340

    def __init__(self, main_window=None, parent=None):
        QWidget.__init__(self, parent or main_window)
        ComponentMixin.__init__(self)
        self.main_window = main_window
        self.setObjectName("ai_assistant_panel")
        self.setAttribute(Qt.WA_StyledBackground, True)

        self.confirm_before_change = True
        self.selected_model = "配置模型"
        self.selected_project = "选择项目"
        self._theme = "Dark"
        self._busy = False
        self.last_error_context = None
        self.presenter = None
        self._init_working_clock()

        self.is_collapsed = False
        self._saved_width = 340

        self._init_ui()
        self.apply_theme("Dark")
        self._init_agent()

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _init_ui(self):
        self.setMinimumWidth(self.EXPANDED_MIN_WIDTH)
        self.setMaximumWidth(self.EXPANDED_MAX_WIDTH)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        self.header_bar = build_header(self)
        outer_layout.addWidget(self.header_bar)

        self.rail_icon = QLabel(self)
        self.rail_icon.setObjectName("rail_icon")
        self.rail_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rail_icon.setFixedHeight(22)
        self.rail_icon.hide()
        outer_layout.addWidget(self.rail_icon)

        self.content_widget = QWidget(self)
        content_layout = QVBoxLayout(self.content_widget)
        content_layout.setContentsMargins(12, 6, 12, 12)
        content_layout.setSpacing(8)

        self.chat_view = ChatView(self.content_widget)
        content_layout.addWidget(self.chat_view, stretch=1)

        # ZCode stacks the plan and queue directly on the composer: both are
        # run-scoped surfaces, so they belong to the input column, not the
        # scrolled timeline.
        self.plan_panel = PlanPanel(self.content_widget)
        content_layout.addWidget(self.plan_panel)

        self.queue_panel = QueuePanel(self.content_widget)
        content_layout.addWidget(self.queue_panel)

        self.card = AIInputCard(self.content_widget)
        content_layout.addWidget(self.card)
        outer_layout.addWidget(self.content_widget, stretch=1)

        self._wire_card()
        self._wire_run_panels()

    def _wire_card(self):
        card = self.card
        card.btn_project.clicked.connect(self._show_project_menu)
        card.btn_plus.clicked.connect(self._on_plus_clicked)
        card.btn_confirm.clicked.connect(self._show_confirm_menu)
        card.btn_model.clicked.connect(self._show_model_menu)
        card.btn_mic.clicked.connect(self._on_mic_clicked)
        card.btn_send.clicked.connect(self._on_send_clicked)
        card.text_input.installEventFilter(self)
        self.chat_view.suggestionSelected.connect(self._use_suggestion)
        self.chat_view.editRequested.connect(self.focus_prompt)

        self.text_input = card.text_input
        self.btn_project = card.btn_project
        self.btn_plus = card.btn_plus
        self.btn_confirm = card.btn_confirm
        self.btn_model = card.btn_model
        self.btn_mic = card.btn_mic
        self.btn_send = card.btn_send

    def _wire_run_panels(self):
        """Plan/queue actions are commands on the presenter, never local state."""
        self.plan_panel.set_plan([], running=False)
        queue = self.queue_panel
        queue.hide()
        queue.removeRequested.connect(self._on_queue_remove)
        queue.moveRequested.connect(self._on_queue_move)
        queue.sendNow.connect(self._on_queue_send_now)
        queue.editRequested.connect(self._on_queue_edit)
        queue.resumeRequested.connect(self._on_queue_resume)

    def _init_agent(self):
        if self.main_window is None:
            return
        try:
            self.presenter = AgentPresenter(self, self.main_window)
            self.card.bind_context(self.presenter.controller)
        except Exception:  # noqa: BLE001 - the app must still open
            LOG.exception("Failed to initialize the CAD agent")
            self.chat_view.append_notice(
                "Agent 初始化失败。请检查 python 环境与日志。", "error"
            )
            self.set_status("error", "Agent 不可用")

    # ------------------------------------------------------------------
    # Collapse / theme hooks
    # ------------------------------------------------------------------
    def _apply_collapsed(self, visible):
        self.header_bar.setVisible(visible)
        self.content_widget.setVisible(visible)
        self.rail_icon.setVisible(not visible)

    def _update_collapse_tooltips(self, collapsed):
        tokens = tokens_for(self._theme)
        name = "fa5s.angle-double-right" if collapsed else "fa5s.angle-double-left"
        self.btn_collapse.setIcon(qta.icon(name, color=tokens["text_secondary"]))
        self.btn_collapse.setToolTip("展开 AI 助手列" if collapsed else "收起 AI 助手列")

    def apply_theme(self, theme_name):
        self._theme = theme_name
        tokens = tokens_for(theme_name)
        self.btn_clear.setIcon(qta.icon("fa5s.broom", color=tokens["text_muted"]))
        self.rail_icon.setPixmap(
            qta.icon("fa5s.robot", color=tokens["text_muted"]).pixmap(16, 16)
        )
        self.card.apply_theme(theme_name)
        self.chat_view.apply_theme(theme_name)
        self.plan_panel.apply_theme(theme_name)
        self.queue_panel.apply_theme(theme_name)
        self._update_collapse_tooltips(self.is_collapsed)

    # ------------------------------------------------------------------
    # Chat / status
    # ------------------------------------------------------------------
    def append_chat_message(self, text, is_user=True):
        self.chat_view.append_message(text, is_user)

    def clear_chat(self, *, blank_document=False, workspace=None):
        if self.presenter is not None:
            if not self.presenter.new_conversation(blank_document=blank_document, workspace=workspace):
                return False
        else:
            self.chat_view.clear_messages()
            self.set_status("ready", "就绪")
        if blank_document:
            self.text_input.clear()
            self.last_error_context = None
        return True

    def set_status(self, state, text):
        self.status_dot.setProperty("state", state)
        self.status_dot.style().unpolish(self.status_dot)
        self.status_dot.style().polish(self.status_dot)
        self.status_text.setText(text)

    def set_busy(self, busy):
        self._busy = bool(busy)
        self.card.set_busy(self._busy)

    # The running work duration in the composer comes from ``WorkingClockMixin``
    # (``begin_working`` / ``end_working`` / ``working_seconds``).

    def set_model_label(self, label, base_url="", running_model=None):
        self.selected_model = label
        shown = running_model or label
        self.card.set_model_text("%s ▾" % shown)
        endpoint = base_url or "（未配置 Base URL）"
        if running_model is None:
            tooltip = "当前模型：{}\n{}".format(label, endpoint)
        else:
            tooltip = "当前任务模型：{}\n下一项任务模型：{}\n{}".format(running_model, label, endpoint)
        self.btn_model.setToolTip(tooltip)

    def set_thought(self, levels, value):
        """Projects the provider's thinking level onto the model label."""
        self.card.set_thought(levels, value)

    def workspace_root(self):
        if self.presenter is not None:
            try:
                return self.presenter.controller.host.workspace_root()
            except Exception:
                pass
        return str(default_workspace_path())

    def attach_error_context(self, summary, detail, code, traceback_text=""):
        """Records a runtime error and prepares a repair prompt for the agent."""
        if self.is_collapsed:
            self.toggle_collapse()
        self.last_error_context = {
            "summary": summary,
            "detail": detail,
            "code": code,
            "traceback": traceback_text,
        }
        self.chat_view.append_notice(
            "运行失败：{}\n{}。错误上下文已加入下一次提问。".format(summary, detail),
            "error",
        )
        if not self.text_input.toPlainText().strip():
            self.text_input.setPlainText("请分析当前运行错误并修复脚本")
        self.text_input.setFocus()
        cursor = self.text_input.textCursor()
        cursor.movePosition(QTextCursor.End)
        self.text_input.setTextCursor(cursor)
        if not self._busy:
            self.set_status("error", "错误已记录")

    # ------------------------------------------------------------------
    # Input
    # ------------------------------------------------------------------
    def eventFilter(self, obj, event):
        if obj == self.text_input and event.type() == QEvent.KeyPress:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                if not (event.modifiers() & Qt.ShiftModifier):
                    self._submit_prompt()
                    return True
            # ZCode binds Esc to "stop the run" from anywhere in the composer.
            if event.key() == Qt.Key_Escape and self._busy:
                self._on_send_clicked()
                return True
            # Ctrl+T cycles the thinking level, ZCode's thought-level shortcut.
            if (
                event.key() == Qt.Key_T
                and event.modifiers() & Qt.ControlModifier
            ):
                self._cycle_reasoning()
                return True
        return super(AIAssistantPanel, self).eventFilter(obj, event)

    def _use_suggestion(self, text):
        self.focus_prompt(text)

    def focus_prompt(self, text=None):
        """Brings the composer back; ``text`` prefills without sending."""
        if self.is_collapsed:
            self.toggle_collapse()
        if text:
            self.text_input.setPlainText(text)
        self.text_input.setFocus()
        cursor = self.text_input.textCursor()
        cursor.movePosition(QTextCursor.End)
        self.text_input.setTextCursor(cursor)

    def set_project_label(self, name):
        self.selected_project = name or "选择项目"
        self.btn_project.setText("%s ▾" % self.selected_project)

    def shutdown(self):
        """Stops the background agent runtime and tool services cleanly."""
        if self.presenter is not None:
            self.presenter.shutdown()

    # ------------------------------------------------------------------
    # Menus / model settings are provided by PanelCommandsMixin.
    # ------------------------------------------------------------------
