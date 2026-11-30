# -*- coding: utf-8 -*-
"""The 「自动化」 page: scheduled task cards, filters and template grid.

Layout follows ZCode's automations page: a large title, a one-line description,
status filter pills, a two-column card grid (or one large empty card) and a
template section below a hairline divider.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from ..automations import LIFECYCLE_ACTIVE, LIFECYCLE_COMPLETED, LIFECYCLE_FAILED
from ..automations import TEMPLATES
from . import automation_actions as actions
from .automation_cards import AutomationCard, TemplateCard
from .automation_form import AutomationForm
from .primitives import EmptyState, PageButton, PillButton, SectionHeader, label

STATUS_FILTERS = (
    ("all", "全部", None),
    ("active", "进行中", (LIFECYCLE_ACTIVE,)),
    ("completed", "已完成", (LIFECYCLE_COMPLETED,)),
    ("failed", "失败", (LIFECYCLE_FAILED,)),
)

TITLE = "自动化"
DESCRIPTION = "创建定时任务，让助手按计划自动执行建模、导出与检查工作。"
DESCRIPTION_POPULATED = "按计划运行任务，或在需要时随时执行。"


class AutomationsPage(QWidget):
    """List view plus the create/edit form, stacked in one page widget."""

    openSessionRequested = Signal(str)  # prompt for a new agent turn
    runRequested = Signal(object)  # AutomationRecord
    statusMessage = Signal(str)
    crumbChanged = Signal(str)  # breadcrumb suffix for the page header

    def __init__(self, store, workspaces=(), parent=None):
        super(AutomationsPage, self).__init__(parent)
        self.setObjectName("automations_page")
        self.store = store
        self._workspaces = list(workspaces)
        self._status_filter = "all"
        self._cards = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.list_view = QWidget(self)
        list_layout = QVBoxLayout(self.list_view)
        list_layout.setContentsMargins(0, 0, 0, 0)
        list_layout.setSpacing(14)

        self.title_label = label(TITLE, "page_title", self.list_view)
        list_layout.addWidget(self.title_label)
        self.desc_label = label(DESCRIPTION, "page_description", self.list_view)
        self.desc_label.setWordWrap(True)
        list_layout.addWidget(self.desc_label)

        list_layout.addLayout(self._build_toolbar())
        self.created_header = SectionHeader("已创建任务", self.list_view)
        list_layout.addWidget(self.created_header)

        self.cards_host = QWidget(self.list_view)
        self.cards_layout = QGridLayout(self.cards_host)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.cards_layout.setHorizontalSpacing(14)
        self.cards_layout.setVerticalSpacing(14)
        list_layout.addWidget(self.cards_host)

        self.empty_state = EmptyState("还没有定时任务", self.list_view)
        self.empty_state.add_action(
            self._make_empty_action("手动创建", lambda: self.show_form(None))
        )
        self.empty_state.add_action(
            self._make_empty_action(
                "去会话中创建", lambda: actions.create_via_chat(self)
            )
        )
        list_layout.addWidget(self.empty_state)

        self.divider = QFrame(self.list_view)
        self.divider.setObjectName("page_divider")
        self.divider.setFixedHeight(1)
        list_layout.addWidget(self.divider)

        self.templates_header = SectionHeader("定时任务模板", self.list_view)
        list_layout.addWidget(self.templates_header)
        self.templates_host = QWidget(self.list_view)
        self.templates_layout = QGridLayout(self.templates_host)
        self.templates_layout.setContentsMargins(0, 0, 0, 0)
        self.templates_layout.setHorizontalSpacing(14)
        self.templates_layout.setVerticalSpacing(14)
        list_layout.addWidget(self.templates_host)
        list_layout.addStretch(1)

        self.form_view = AutomationForm(self.store, self._workspaces, self)
        self.form_view.submitted.connect(lambda record: actions.on_form_submitted(self, record))
        self.form_view.cancelled.connect(self.show_list)
        self.form_view.deleteRequested.connect(
            lambda automation_id: actions.delete_record(self, automation_id)
        )
        self.form_view.hide()

        outer.addWidget(self.list_view)
        outer.addWidget(self.form_view)

        self._build_templates()
        self.reload()

    # ------------------------------------------------------------------
    def _build_toolbar(self):
        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(0, 0, 0, 0)
        toolbar.setSpacing(6)
        self.filter_row = QWidget(self.list_view)
        filter_layout = QHBoxLayout(self.filter_row)
        filter_layout.setContentsMargins(0, 0, 0, 0)
        filter_layout.setSpacing(6)
        self.filter_buttons = []
        for key, text, _statuses in STATUS_FILTERS:
            button = PillButton(text, self.filter_row, small=True)
            button.clicked.connect(
                lambda _checked=False, k=key: self.set_status_filter(k)
            )
            filter_layout.addWidget(button)
            self.filter_buttons.append((key, button))
        filter_layout.addStretch(1)
        toolbar.addWidget(self.filter_row)
        toolbar.addStretch(1)

        self.btn_refresh = PageButton("刷新", "fa5s.sync-alt", parent=self.list_view)
        self.btn_refresh.clicked.connect(self.refresh)
        toolbar.addWidget(self.btn_refresh)
        self.btn_create = PageButton(
            "创建定时任务", "fa5s.plus", primary=True, parent=self.list_view
        )
        self.btn_create.clicked.connect(lambda: self.show_form(None))
        toolbar.addWidget(self.btn_create)
        self.btn_create_chat = PageButton("去会话中创建", parent=self.list_view)
        self.btn_create_chat.clicked.connect(lambda: actions.create_via_chat(self))
        toolbar.addWidget(self.btn_create_chat)
        return toolbar

    def _make_empty_action(self, text, handler):
        button = PageButton(text, parent=self.empty_state)
        button.clicked.connect(handler)
        return button

    def _build_templates(self):
        for index, template in enumerate(TEMPLATES):
            card = TemplateCard(template, self.templates_host)
            card.chosen.connect(lambda key: actions.use_template(self, key))
            self.templates_layout.addWidget(card, index // 2, index % 2)

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def set_workspaces(self, workspaces):
        self._workspaces = list(workspaces)
        self.form_view.set_workspaces(self._workspaces)

    def reload(self):
        """Rebuilds the card grid from the store."""
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # Hide first: deleteLater only runs on the next event-loop turn,
                # and a still-visible card would overlap the new grid until then.
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self._cards = {}

        records = list(self.store.automations)
        visible = self._filtered(records)
        for index, record in enumerate(visible):
            card = AutomationCard(record, self.cards_host)
            card.editRequested.connect(
                lambda automation_id: actions.edit_by_id(self, automation_id)
            )
            card.runRequested.connect(
                lambda automation_id: actions.run_by_id(self, automation_id)
            )
            card.toggleRequested.connect(
                lambda automation_id, enabled: actions.toggle_by_id(
                    self, automation_id, enabled
                )
            )
            card.deleteRequested.connect(
                lambda automation_id: actions.delete_record(self, automation_id)
            )
            self.cards_layout.addWidget(card, index // 2, index % 2)
            self._cards[record.automation_id] = card

        has_any = bool(records)
        self.empty_state.setVisible(not has_any or not visible)
        self.cards_host.setVisible(has_any)
        self.created_header.setVisible(has_any)
        self.filter_row.setVisible(has_any)
        self.divider.setVisible(has_any)
        self.templates_header.setVisible(has_any)
        self.templates_host.setVisible(has_any)
        self.desc_label.setText(DESCRIPTION_POPULATED if has_any else DESCRIPTION)
        if not has_any:
            self.empty_state.message.setText("还没有定时任务")
        elif not visible:
            self.empty_state.message.setText("没有符合条件的任务")
        for key, button in self.filter_buttons:
            button.setChecked(key == self._status_filter)

    def _filtered(self, records):
        statuses = next(
            (
                statuses
                for key, _text, statuses in STATUS_FILTERS
                if key == self._status_filter
            ),
            None,
        )
        if statuses is None:
            return records
        return [record for record in records if record.lifecycle in statuses]

    # ------------------------------------------------------------------
    # Filters / navigation
    # ------------------------------------------------------------------
    def set_status_filter(self, key):
        self._status_filter = key
        self.reload()

    def refresh(self):
        self.reload()
        self.statusMessage.emit("自动化列表已刷新。")

    def show_form(self, record):
        self.list_view.hide()
        self.form_view.show()
        self.form_view.set_record(record)
        self.crumbChanged.emit("编辑任务" if record is not None else "新建任务")
        self.form_view.title_edit.setFocus()

    def show_draft(self, title, prompt, schedule):
        """Template prefill: creates a new record when saved."""
        self.list_view.hide()
        self.form_view.show()
        self.form_view.set_draft(title, prompt, schedule)
        self.crumbChanged.emit("新建任务")
        self.form_view.title_edit.setFocus()

    def show_list(self):
        self.form_view.hide()
        self.list_view.show()
        self.crumbChanged.emit("")
        self.reload()

    # ------------------------------------------------------------------
    def apply_theme(self, theme_name=None):
        for card in self._cards.values():
            card.apply_theme(theme_name)
        for index in range(self.templates_layout.count()):
            widget = self.templates_layout.itemAt(index).widget()
            if widget is not None and hasattr(widget, "apply_theme"):
                widget.apply_theme(theme_name)
