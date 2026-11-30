# -*- coding: utf-8 -*-
"""Create / edit form for one automation (ZCode's full-page editor)."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QSpinBox,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import QTime

from ..automations import (
    KIND_DAILY,
    KIND_INTERVAL,
    KIND_WEEKLY,
    AutomationRecord,
    Schedule,
)
from ..automations.model import WEEKDAY_LABELS
from ..theme import current_tokens
from .primitives import PageButton, PillButton, label

PROMPT_PLACEHOLDER = (
    "描述希望助手执行的工作、预期结果和约束，"
    "例如：导出当前工作区的模型并汇总失败的项…"
)

_FREQUENCIES = (
    (KIND_DAILY, "每天"),
    (KIND_WEEKLY, "每周"),
    (KIND_INTERVAL, "按间隔"),
)


class AutomationForm(QWidget):
    """Editor page; emits ``submitted(record)`` and ``cancelled()``."""

    submitted = Signal(object)
    cancelled = Signal()
    deleteRequested = Signal(str)

    def __init__(self, store, workspaces=(), parent=None):
        super(AutomationForm, self).__init__(parent)
        self.store = store
        self._record = None
        self._workspaces = list(workspaces)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(14)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        self.btn_back = PageButton("返回", "fa5s.arrow-left", parent=self)
        self.btn_back.clicked.connect(self.cancelled.emit)
        top.addWidget(self.btn_back)
        top.addStretch(1)
        self.btn_delete = PageButton("删除任务", "fa5s.trash", parent=self)
        self.btn_delete.clicked.connect(self._on_delete)
        top.addWidget(self.btn_delete)
        self.btn_submit = PageButton("创建定时任务", primary=True, parent=self)
        self.btn_submit.clicked.connect(self._on_submit)
        top.addWidget(self.btn_submit)
        outer.addLayout(top)

        self.title_edit = label_title_edit = QLineEdit(self)
        label_title_edit.setObjectName("page_input")
        label_title_edit.setPlaceholderText("未命名定时任务")
        label_title_edit.setFixedHeight(38)
        outer.addWidget(label_title_edit)

        outer.addWidget(label("任务指令", "page_field_label", self))
        self.prompt_edit = QPlainTextEdit(self)
        self.prompt_edit.setObjectName("page_textarea")
        self.prompt_edit.setPlaceholderText(PROMPT_PLACEHOLDER)
        self.prompt_edit.setFixedHeight(150)
        outer.addWidget(self.prompt_edit)

        outer.addWidget(label("执行计划", "page_field_label", self))
        self.frequency = QComboBox(self)
        self.frequency.setObjectName("page_select")
        self.frequency.setFixedHeight(30)
        for key, text in _FREQUENCIES:
            self.frequency.addItem(text, key)
        self.frequency.currentIndexChanged.connect(self._sync_schedule_controls)

        schedule_row = QHBoxLayout()
        schedule_row.setContentsMargins(0, 0, 0, 0)
        schedule_row.setSpacing(8)
        schedule_row.addWidget(self.frequency)

        self.time_edit = QTimeEdit(self)
        self.time_edit.setObjectName("page_select")
        self.time_edit.setDisplayFormat("HH:mm")
        self.time_edit.setFixedHeight(30)
        self.time_edit.setFixedWidth(88)
        schedule_row.addWidget(self.time_edit)

        self.interval_spin = QSpinBox(self)
        self.interval_spin.setObjectName("page_select")
        self.interval_spin.setRange(5, 1440)
        self.interval_spin.setSingleStep(5)
        self.interval_spin.setSuffix(" 分钟")
        self.interval_spin.setFixedHeight(30)
        self.interval_spin.setFixedWidth(110)
        schedule_row.addWidget(self.interval_spin)
        schedule_row.addStretch(1)
        outer.addLayout(schedule_row)

        self.weekday_row = QWidget(self)
        weekday_layout = QHBoxLayout(self.weekday_row)
        weekday_layout.setContentsMargins(0, 0, 0, 0)
        weekday_layout.setSpacing(6)
        self.weekday_buttons = []
        for index, text in enumerate(WEEKDAY_LABELS):
            button = PillButton(text, self.weekday_row, small=True)
            button.clicked.connect(self._sync_weekday_selection)
            weekday_layout.addWidget(button)
            self.weekday_buttons.append(button)
        weekday_layout.addStretch(1)
        outer.addWidget(self.weekday_row)

        self.workspace_row = QWidget(self)
        workspace_layout = QHBoxLayout(self.workspace_row)
        workspace_layout.setContentsMargins(0, 0, 0, 0)
        workspace_layout.setSpacing(8)
        workspace_layout.addWidget(label("工作区", "page_field_label", self.workspace_row))
        self.workspace_select = QComboBox(self.workspace_row)
        self.workspace_select.setObjectName("page_select")
        self.workspace_select.setFixedHeight(30)
        self.workspace_select.setMinimumWidth(220)
        workspace_layout.addWidget(self.workspace_select)
        workspace_layout.addStretch(1)
        outer.addWidget(self.workspace_row)
        self.set_workspaces(self._workspaces)

        self.hint_label = label(
            "计划时间按本机时区计算；任务运行时会话与手动运行一致。",
            "page_hint",
            self,
        )
        self.hint_label.setWordWrap(True)
        outer.addWidget(self.hint_label)
        outer.addStretch(1)

        self.set_record(None)

    # ------------------------------------------------------------------
    def set_workspaces(self, workspaces):
        self._workspaces = list(workspaces)
        self.workspace_select.clear()
        for record in self._workspaces:
            self.workspace_select.addItem(record.name, record.project_id)
        if not self._workspaces:
            self.workspace_select.addItem("（当前工作区）", "")

    def set_schedule(self, schedule):
        """Applies a schedule to the controls (used by template prefills)."""
        index = self.frequency.findData(schedule.kind)
        self.frequency.setCurrentIndex(max(0, index))
        hour, minute = (schedule.time or "09:00").split(":")
        self.time_edit.setTime(QTime(int(hour), int(minute)))
        self.interval_spin.setValue(int(schedule.minutes))
        self._set_weekdays(schedule.weekdays)
        self._sync_schedule_controls()

    def set_draft(self, title, prompt, schedule):
        """Prefills the create form without binding it to an existing record."""
        self.set_record(None)
        self.title_edit.setText(title)
        self.prompt_edit.setPlainText(prompt)
        self.set_schedule(schedule)

    def set_record(self, record):
        """``None`` switches the form to create mode."""
        self._record = record
        editing = record is not None
        self.btn_delete.setVisible(editing)
        self.btn_submit.setText("保存" if editing else "创建定时任务")
        self.workspace_select.setEnabled(not editing)
        if not editing:
            self.title_edit.clear()
            self.prompt_edit.clear()
            self.frequency.setCurrentIndex(0)
            self.time_edit.setTime(QTime(9, 0))
            self.interval_spin.setValue(60)
            self._set_weekdays([0])
            self._sync_schedule_controls()
            return
        self.title_edit.setText(record.title)
        self.prompt_edit.setPlainText(record.prompt)
        schedule = record.schedule
        index = self.frequency.findData(schedule.kind)
        self.frequency.setCurrentIndex(max(0, index))
        hour, minute = (schedule.time or "09:00").split(":")
        self.time_edit.setTime(QTime(int(hour), int(minute)))
        self.interval_spin.setValue(int(schedule.minutes))
        self._set_weekdays(schedule.weekdays)
        position = self.workspace_select.findData(record.workspace_id)
        if position >= 0:
            self.workspace_select.setCurrentIndex(position)
        self._sync_schedule_controls()

    # ------------------------------------------------------------------
    def _set_weekdays(self, days):
        chosen = set(int(day) for day in days)
        for index, button in enumerate(self.weekday_buttons):
            button.setChecked(index in chosen)

    def _sync_weekday_selection(self):
        # At least one weekday must stay selected, like ZCode's repeat rule.
        if not any(button.isChecked() for button in self.weekday_buttons):
            self.weekday_buttons[0].setChecked(True)

    def _sync_schedule_controls(self):
        kind = self.frequency.currentData()
        is_interval = kind == KIND_INTERVAL
        self.time_edit.setVisible(not is_interval)
        self.interval_spin.setVisible(is_interval)
        self.weekday_row.setVisible(kind == KIND_WEEKLY)

    def schedule(self):
        kind = self.frequency.currentData() or KIND_DAILY
        time_text = self.time_edit.time().toString("HH:mm")
        days = [
            index
            for index, button in enumerate(self.weekday_buttons)
            if button.isChecked()
        ]
        return Schedule(
            kind=kind,
            time=time_text,
            weekdays=days or [0],
            minutes=int(self.interval_spin.value()),
        )

    # ------------------------------------------------------------------
    def _on_submit(self):
        prompt = self.prompt_edit.toPlainText().strip()
        if not prompt:
            self.prompt_edit.setFocus()
            self.hint_label.setText("请填写任务指令后再保存。")
            return
        title = self.title_edit.text().strip() or "未命名定时任务"
        schedule = self.schedule()
        workspace_id = self.workspace_select.currentData() or ""
        workspace_name = self.workspace_select.currentText()
        if self._record is None:
            record = self.store.create(
                title, prompt, schedule, workspace_id, workspace_name
            )
        else:
            record = self._record
            record.title = title
            record.prompt = prompt
            record.schedule = schedule
            if record.workspace_id != workspace_id:
                record.workspace_id = workspace_id
                record.workspace_name = workspace_name
            self.store.save_record(record)
        self.hint_label.setText("计划时间按本机时区计算；任务运行时会话与手动运行一致。")
        self.submitted.emit(record)

    def _on_delete(self):
        if self._record is not None:
            self.deleteRequested.emit(self._record.automation_id)

    def apply_theme(self, theme_name=None):
        self.update()
