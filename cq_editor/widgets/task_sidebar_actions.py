# -*- coding: utf-8 -*-
"""Behavior half of TaskSidebar: workspaces, grouped tasks and filters.

Kept apart from the widget so each file stays within the 300-line limit.
"""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog

from ..projects import (
    KIND_FILE,
    KIND_WORKSPACE,
    default_workspace_path,
)
from .task_sidebar_groups import (
    add_task_row,
    add_workspace_row,
    apply_visibility,
    rebuild_task_list,
    refresh_workspace_count,
)
from .task_sidebar_tasks import add_task

__all__ = [
    "add_task",
    "add_task_row",
    "add_project_path",
    "populate_defaults",
]


def populate_defaults(sidebar):
    """Builds workspace groups, then places persisted tasks inside them."""
    store = sidebar.project_store
    if not store.projects:
        store.ensure_default(default_workspace_path())
    store.ensure_active()
    for record in store.projects:
        add_workspace_row(sidebar, record)
    for record in sidebar.task_store.tasks:
        add_task_row(sidebar, record)
    refresh_workspace_count(sidebar)
    apply_visibility(sidebar)


# ----------------------------------------------------------------------
# Workspaces
# ----------------------------------------------------------------------
def add_project_path(sidebar, path, kind=None):
    """Adds a local folder/file once (deduplicated by absolute path)."""
    path = str(path)
    record = sidebar.project_store.find_by_path(path)
    if record is not None:
        return record
    resolved = Path(path)
    if kind is None:
        # A folder added from the composer is a workspace, like the default.
        kind = KIND_FILE if resolved.is_file() else KIND_WORKSPACE
    record = sidebar.project_store.create(
        resolved.name or path, path, kind
    )
    add_workspace_row(sidebar, record)
    return record


def add_project_file(sidebar):
    """The [+] button adds one workspace folder; files come from the composer."""
    record = sidebar.selected_project_record()
    start = record.path if record is not None and record.path else str(
        default_workspace_path()
    )
    folder = QFileDialog.getExistingDirectory(sidebar, "添加工作区", start)
    if not folder:
        return
    record = add_project_path(sidebar, folder, KIND_WORKSPACE)
    sidebar.select_project(record)


def activate_project(sidebar, item):
    """Selects the workspace for the composer and opens Python files."""
    data = item.data(Qt.UserRole) or {}
    record = sidebar.project_store.get(data.get("project_id"))
    if record is None:
        return
    sidebar.projectActivated.emit(record.name)
    sidebar.select_project(record)
    if record.path.lower().endswith(".py"):
        loader = getattr(sidebar.main_window, "load_script_file", None)
        if callable(loader):
            loader(record.path)


def remove_project(sidebar, item):
    """Removes a workspace group; its tasks fall back to the default one."""
    data = item.data(Qt.UserRole) or {}
    record = sidebar.project_store.get(data.get("project_id"))
    if record is None:
        return
    sidebar.project_store.remove(record.project_id)
    fallback = sidebar.project_store.active()
    for task in sidebar.task_store.tasks:
        if task.workspace_id == record.project_id or (
            not task.workspace_id and task.project == record.name
        ):
            task.workspace_id = fallback.project_id if fallback else ""
            task.project = fallback.name if fallback else ""
            task.touch()
    sidebar.task_store.save()

    sidebar._collapsed_workspaces.discard(record.project_id)
    # Moving rows in place reused their item widgets; recreating them avoids
    # the Qt crash and keeps the grouping order deterministic.
    rebuild_task_list(sidebar)

    panel = _panel(sidebar)
    if getattr(panel, "selected_project", "") == record.name:
        _set_panel_project(sidebar, fallback.name if fallback else "")


def _set_panel_project(sidebar, name):
    setter = getattr(_panel(sidebar), "set_project_label", None)
    if callable(setter):
        setter(name)


def _panel(sidebar):
    main_window = sidebar.main_window
    return getattr(main_window, "area_bottom_right", None) if main_window else None


# ----------------------------------------------------------------------
# Search / filters and misc menus
# ----------------------------------------------------------------------
def toggle_search(sidebar):
    """Shows/hides the task-name filter input."""
    if sidebar.search_host.isHidden():
        sidebar.search_host.show()
        sidebar.search_edit.setFocus()
    else:
        sidebar.search_host.hide()
        sidebar.search_edit.clear()
        filter_tasks(sidebar, "")


def filter_tasks(sidebar, query):
    """Filters grouped tasks by name and status."""
    sidebar._search_query = query
    apply_visibility(sidebar)


def activate_code(sidebar, code):
    """Sends code to the main window for rendering."""
    mw = sidebar.main_window
    if mw:
        if hasattr(mw, "render_code"):
            mw.render_code(code)
        elif "debugger" in mw.components:
            mw.components["debugger"].render(code)
        if not code:
            editor = getattr(mw, "components", {}).get("editor")
            reset = getattr(editor, "reset_modified", None)
            if callable(reset):
                # Writing an empty script marks the document modified; a fresh
                # task has no unsaved user edit.
                reset()
