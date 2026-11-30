# -*- coding: utf-8 -*-
"""Task and template cards for the automations page."""

from datetime import datetime

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMenu,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta

from ..theme import current_tokens
from .elided import ElidedLabel
from .primitives import Card, IconButton, icon, label

CARD_HEIGHT = 132
CARD_MIN_WIDTH = 300


def _status_role(lifecycle):
    return {
        "active": "success",
        "paused": "text_muted",
        "completed": "text_muted",
        "failed": "danger",
    }.get(lifecycle, "text_muted")


def format_next_run(timestamp):
    """``下次运行 今天 18:00``-style summary for the active card."""
    if not timestamp:
        return ""
    moment = datetime.fromtimestamp(timestamp)
    today = datetime.now().date()
    delta = (moment.date() - today).days
    if delta == 0:
        day = "今天"
    elif delta == 1:
        day = "明天"
    else:
        day = "{}月{}日".format(moment.month, moment.day)
    return "{} {}".format(day, moment.strftime("%H:%M"))


class AutomationCard(Card):
    """132px task card: title, two-line prompt, status badge, run count, menu."""

    editRequested = Signal(str)
    runRequested = Signal(str)
    toggleRequested = Signal(str, bool)
    deleteRequested = Signal(str)

    def __init__(self, record, parent=None):
        super(AutomationCard, self).__init__(parent, height=CARD_HEIGHT)
        self.record = record
        self.setObjectName("automation_card")
        self.setProperty("lifecycle", record.lifecycle)
        self.setMinimumWidth(CARD_MIN_WIDTH)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        self.title_label = label(record.title or "未命名定时任务", "automation_card_title", self)
        self.title_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        top.addWidget(self.title_label, stretch=1)
        self.menu_button = IconButton("fa5s.ellipsis-h", "更多操作", self)
        self.menu_button.clicked.connect(self._show_menu)
        top.addWidget(self.menu_button)
        layout.addLayout(top)

        self.prompt_label = label(record.prompt_summary(), "automation_card_prompt", self)
        self.prompt_label.setWordWrap(True)
        self.prompt_label.setFixedHeight(36)
        self.prompt_label.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )
        layout.addWidget(self.prompt_label)
        layout.addStretch(1)

        meta = QHBoxLayout()
        meta.setContentsMargins(0, 0, 0, 0)
        meta.setSpacing(8)
        self.status_badge = StatusBadge(record, self)
        meta.addWidget(self.status_badge, stretch=1)
        self.count_label = label(
            "已运行 {} 次".format(record.run_count), "automation_card_count", self
        )
        meta.addWidget(self.count_label)
        layout.addLayout(meta)

    # ------------------------------------------------------------------
    def mousePressEvent(self, event):  # noqa: N802 - Qt override
        # The ellipsis button owns its own clicks; anything else opens edit.
        if event.button() == Qt.MouseButton.LeftButton:
            self.editRequested.emit(self.record.automation_id)
            return
        super(AutomationCard, self).mousePressEvent(event)

    def _show_menu(self):
        menu = QMenu(self)
        act_run = menu.addAction(icon("fa5s.play", "success"), "立即运行")
        act_edit = menu.addAction(icon("fa5s.pen", "text_secondary"), "编辑任务")
        act_toggle = menu.addAction(
            icon("fa5s.pause", "text_secondary")
            if self.record.enabled
            else icon("fa5s.play-circle", "text_secondary"),
            "暂停" if self.record.enabled else "继续",
        )
        menu.addSeparator()
        act_delete = menu.addAction(icon("fa5s.trash", "danger"), "删除任务")
        chosen = menu.exec(
            self.menu_button.mapToGlobal(self.menu_button.rect().bottomLeft())
        )
        if chosen == act_run:
            self.runRequested.emit(self.record.automation_id)
        elif chosen == act_edit:
            self.editRequested.emit(self.record.automation_id)
        elif chosen == act_toggle:
            self.toggleRequested.emit(self.record.automation_id, not self.record.enabled)
        elif chosen == act_delete:
            self.deleteRequested.emit(self.record.automation_id)

    def apply_theme(self, theme_name=None):
        tokens = current_tokens()
        self.menu_button.setIcon(qta.icon("fa5s.ellipsis-h", color=tokens["text_muted"]))
        self.status_badge.refresh()
        self.style().unpolish(self)
        self.style().polish(self)


class StatusBadge(QWidget):
    """Lifecycle chip: dot + label, plus the next-run text when active."""

    def __init__(self, record, parent=None):
        super(StatusBadge, self).__init__(parent)
        self.record = record
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.icon_label = QLabel(self)
        self.icon_label.setFixedSize(16, 16)
        layout.addWidget(self.icon_label)
        self.text_label = label("", "automation_card_status", self)
        layout.addWidget(self.text_label)
        # The schedule line is the first thing to give way on a narrow card.
        self.schedule_label = ElidedLabel("", self)
        self.schedule_label.setObjectName("automation_card_schedule")
        self.schedule_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        layout.addWidget(self.schedule_label, stretch=1)
        self.refresh()

    def refresh(self):
        tokens = current_tokens()
        record = self.record
        role = _status_role(record.lifecycle)
        self.text_label.setText(record.last_run_label() or record.status_label())
        self.text_label.setToolTip(str(record.runs[0].get("detail") or "") if record.runs else "")
        self.text_label.setProperty("role", role)
        self.text_label.style().unpolish(self.text_label)
        self.text_label.style().polish(self.text_label)
        if record.lifecycle == "failed":
            name = "fa5s.exclamation-triangle"
        elif record.lifecycle == "active":
            name = "fa5s.clock"
        elif record.lifecycle == "completed":
            name = "fa5s.check"
        else:
            name = "fa5s.pause"
        self.icon_label.setPixmap(
            qta.icon(name, color=tokens[role]).pixmap(13, 13)
        )
        if record.enabled:
            text = record.schedule.describe()
            when = format_next_run(record.next_run_at)
            if when:
                text = "{} · 下次运行 {}".format(text, when)
        elif record.lifecycle in ("paused", "completed"):
            text = record.schedule.describe()
        else:
            text = ""
        self.schedule_label.setText(text)
        self.schedule_label.setToolTip(text)


class TemplateCard(Card):
    """114px template card: icon, title, description and the schedule line."""

    chosen = Signal(str)

    def __init__(self, template, parent=None):
        super(TemplateCard, self).__init__(parent, object_name="template_card", height=114)
        self.template = template
        self.setMinimumWidth(260)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(4)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(6)
        self.icon_label = QLabel(self)
        self.icon_label.setFixedSize(16, 16)
        top.addWidget(self.icon_label)
        self.title_label = label(template.title, "template_card_title", self)
        top.addWidget(self.title_label, stretch=1)
        layout.addLayout(top)

        self.desc_label = label(template.description, "template_card_desc", self)
        self.desc_label.setWordWrap(True)
        self.desc_label.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )
        layout.addWidget(self.desc_label, stretch=1)

        self.schedule_label = label(template.schedule.describe(), "template_card_schedule", self)
        layout.addWidget(self.schedule_label)

    def mousePressEvent(self, event):  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self.chosen.emit(self.template.key)
            return
        super(TemplateCard, self).mousePressEvent(event)

    def apply_theme(self, theme_name=None):
        tokens = current_tokens()
        self.icon_label.setPixmap(
            qta.icon(self.template.icon, color=tokens["text_secondary"]).pixmap(14, 14)
        )
