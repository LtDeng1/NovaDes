# -*- coding: utf-8 -*-
"""ZCode-style left sidebar (Col 1 of the main three-column layout).

The shell mirrors ZCode's workspace sidebar: a quiet navigation group, a
searchable task list, a project/file group and a profile footer.  Layout code
lives in ``task_sidebar_layout.py``; row widgets in ``task_sidebar_items.py``.
"""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QWidget
import qtawesome as qta

from .collapsible import SplitterCollapsibleMixin
from . import (
    task_sidebar_actions,
    task_sidebar_drafts,
    task_sidebar_groups,
    task_sidebar_layout,
    task_sidebar_records,
    task_sidebar_tasks,
)
from ..projects import ProjectStore
from ..tasks import TaskStore
from ..theme import tokens_for
from .task_sidebar_footer import FAKE_ACCOUNT_EMAIL, FAKE_ACCOUNT_NAME
from .task_sidebar_theme import apply_sidebar_theme
from .task_sidebar_nav import (
    PAGE_AUTOMATIONS,
    PAGE_PLUGINS,
    bind_page_host,
    open_page,
)


class TaskSidebar(QWidget, SplitterCollapsibleMixin):
    """Left sidebar for Col 1: navigation, tasks, projects and profile."""

    taskActivated = Signal(str, str)  # Emits (task_name, code)
    projectActivated = Signal(str)     # Emits file_path

    EXPANDED_MIN_WIDTH = 240
    EXPANDED_MAX_WIDTH = 460
    DEFAULT_WIDTH = 264

    def __init__(self, main_window=None, parent=None, task_store=None,
                 project_store=None):
        super(TaskSidebar, self).__init__(parent)
        self.main_window = main_window
        self.task_store = task_store or TaskStore()
        self.project_store = project_store or ProjectStore()
        self.active_task_id = None
        self.task_items = {}
        self.workspace_items = {}
        self._collapsed_workspaces = set()
        self._search_query = ""
        self.setObjectName("task_sidebar")
        self.setAttribute(Qt.WA_StyledBackground, True)

        self._history = []
        self._history_idx = -1
        self._theme = "Dark"
        self._status_filter = None
        self.is_collapsed = False
        self._saved_width = self.DEFAULT_WIDTH

        self._init_ui()
        self._populate_defaults()
        self._sync_footer()
        bind_page_host(self)

    # -----------------------------------------------------------------
    # UI construction
    # -----------------------------------------------------------------
    def _init_ui(self):
        task_sidebar_layout.build_ui(self)

    def _populate_defaults(self):
        task_sidebar_actions.populate_defaults(self)

    def _sync_footer(self):
        """Keeps the footer on the signed-in account, not the workspace."""
        self.footer.set_account(FAKE_ACCOUNT_NAME, FAKE_ACCOUNT_EMAIL)

    def selected_project_record(self):
        """The workspace currently driving the composer and the agent root."""
        return self.project_store.active()

    def active_project(self):
        return self.selected_project_record()

    def select_project(self, record, persist=True):
        """Selects a workspace and makes it the persisted default for new tasks."""
        if record is None:
            return
        self.project_store.set_active(record.project_id, save=persist)
        self._sync_footer()
        panel = getattr(self.main_window, "area_bottom_right", None)
        setter = getattr(panel, "set_project_label", None)
        if callable(setter):
            setter(record.name)

    # --- Theme / collapse hooks ---
    def apply_theme(self, theme_name):
        """Refreshes icon colours and all per-row icon pixmaps."""
        apply_sidebar_theme(self, theme_name)

    def _set_theme(self, theme_name):
        mw = self.main_window
        if mw is not None and hasattr(mw, "preferences"):
            try:
                mw.preferences["Light/Dark Theme"] = theme_name
            except Exception:
                pass
        if mw is not None and hasattr(mw, "apply_theme"):
            mw.apply_theme(theme_name)
        else:
            self.apply_theme(theme_name)

    def _open_preferences(self):
        mw = self.main_window
        if mw is not None and hasattr(mw, "edit_preferences"):
            mw.edit_preferences()

    def _apply_collapsed(self, visible):
        self.content_widget.setVisible(visible)
        self.footer.setVisible(visible)
        self.rail_icon.setVisible(not visible)

    def _update_collapse_tooltips(self, collapsed):
        tokens = tokens_for(self._theme)
        name = "fa5s.angle-double-right" if collapsed else "fa5s.angle-double-left"
        self.btn_collapse.setIcon(qta.icon(name, color=tokens["text_secondary"]))
        self.btn_collapse.setIconSize(QSize(14, 14))
        self.btn_collapse.setToolTip("展开任务栏" if collapsed else "收起任务栏")

    # --- History navigation (kept for keyboard/programmatic use) ---
    def _record_history(self, task_data):
        self._history = self._history[: self._history_idx + 1]
        self._history.append(task_data)
        self._history_idx = len(self._history) - 1

    # --- Actions (delegating to task_sidebar_actions / _tasks) ---
    def add_task(self, name, status="草稿", code=None):
        return task_sidebar_actions.add_task(self, name, status, code)

    def _on_new_task(self):
        task_sidebar_tasks.start_new_task(self)

    # --- Task lifecycle hooks used by menus and the main window ---
    def start_new_task(self, prompt=None, project=None):
        return task_sidebar_tasks.start_new_task(self, prompt, project)

    def promote_active_task(self, prompt):
        task_sidebar_drafts.promote_active_task(self, prompt)

    def apply_run_state(self, state):
        task_sidebar_drafts.apply_run_state(self, state)

    def save_active_snapshot(self):
        task_sidebar_records.save_active_snapshot(self)

    def restore_last_task(self):
        return task_sidebar_tasks.restore_last_task(self)

    def active_record(self):
        return task_sidebar_tasks.active_record(self)

    def rename_task(self, item, title):
        return task_sidebar_records.rename_task(self, item, title)

    def set_task_status(self, item, status):
        task_sidebar_records.set_task_status(self, item, status)

    def delete_task(self, item):
        task_sidebar_tasks.delete_task(self, item)

    def set_new_task_state(self, enabled, reason=""):
        task_sidebar_tasks.set_new_task_state(self, enabled, reason)

    def _on_automation(self):
        open_page(self, PAGE_AUTOMATIONS)

    def _on_plugins(self):
        open_page(self, PAGE_PLUGINS)

    def _toggle_search(self):
        task_sidebar_actions.toggle_search(self)

    def _filter_tasks(self, query):
        task_sidebar_actions.filter_tasks(self, query)

    def apply_filters(self):
        task_sidebar_groups.apply_visibility(self)

    def _on_task_clicked(self, item):
        task_sidebar_tasks.activate_item(self, item)

    # --- Workspace group state ---
    def workspace_expanded(self, project_id):
        return project_id not in self._collapsed_workspaces

    def set_workspace_expanded(self, project_id, expanded):
        if expanded:
            self._collapsed_workspaces.discard(project_id)
        else:
            self._collapsed_workspaces.add(project_id)

    def toggle_workspace(self, project_id):
        task_sidebar_groups.toggle_workspace(self, project_id)

    def _set_active_task(self, active_item):
        for i in range(self.task_list.count()):
            item = self.task_list.item(i)
            widget = self.task_list.itemWidget(item)
            if hasattr(widget, "set_active"):
                widget.set_active(item is active_item)

    def _on_project_clicked(self, item):
        task_sidebar_actions.activate_project(self, item)

    def _on_add_project_file(self):
        task_sidebar_actions.add_project_file(self)

    # --- Project hooks used by the composer menu ---
    def project_records(self):
        return list(self.project_store.projects)

    def default_project(self):
        return self.project_store.default()

    def add_project_path(self, path, kind=None):
        return task_sidebar_actions.add_project_path(self, path, kind)

    def remove_project(self, item):
        task_sidebar_actions.remove_project(self, item)

    def _activate_code(self, code):
        task_sidebar_actions.activate_code(self, code)
