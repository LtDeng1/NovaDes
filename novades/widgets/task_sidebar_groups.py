# -*- coding: utf-8 -*-
"""Grouped task list: one workspace header followed by its tasks.

The sidebar shows ZCode's grouped layout: every workspace is a header row and
the tasks created inside it appear directly beneath.  Tasks without a
workspace id (older records) fall back to their project name, then to the
default workspace, so nothing silently disappears.
"""

from __future__ import annotations

from PySide6.QtCore import Qt

from ..projects import KIND_WORKSPACE
from .task_sidebar_items import TaskRow, row_item
from .task_sidebar_menus import show_project_menu, show_task_menu_for_item
from .task_sidebar_records import record_data
from .task_sidebar_workspace_row import WorkspaceRow

__all__ = [
    "KIND_WORKSPACE",
    "add_task_row",
    "add_workspace_row",
    "apply_visibility",
    "find_item",
    "move_task_row",
    "rebuild_task_list",
    "refresh_workspace_count",
    "remove_task_row",
    "task_row_index",
    "toggle_workspace",
    "workspace_item",
    "workspace_of",
]

HEADER_HEIGHT = 34
TASK_HEIGHT = 34
TASK_INDENT = 18


# ----------------------------------------------------------------------
# Workspace header rows
# ----------------------------------------------------------------------
def add_workspace_row(sidebar, record):
    """Adds a workspace header row and remembers its expanded state."""
    item = row_item(HEADER_HEIGHT)
    item.setData(Qt.UserRole, _workspace_payload(record))
    widget = WorkspaceRow(
        record.name,
        count=_task_count(sidebar, record.project_id),
        kind=record.kind,
        expanded=sidebar.workspace_expanded(record.project_id),
        parent=sidebar.task_list,
    )
    widget.menuRequested.connect(
        lambda item=item: show_project_menu(sidebar, item)
    )
    widget.toggleRequested.connect(
        lambda pid=record.project_id: toggle_workspace(sidebar, pid)
    )
    widget.newTaskRequested.connect(
        lambda name=record.name: sidebar.start_new_task(project=name)
    )
    sidebar.task_list.addItem(item)
    sidebar.task_list.setItemWidget(item, widget)
    sidebar.workspace_items[record.project_id] = item
    return item


def _workspace_payload(record):
    return {
        "row_type": "workspace",
        "project_id": record.project_id,
        "name": record.name,
        "path": record.path,
        "kind": record.kind,
    }


def workspace_item(sidebar, project_id):
    return sidebar.workspace_items.get(project_id)


def _task_count(sidebar, project_id):
    return sum(
        1
        for record in sidebar.task_store.tasks
        if _record_workspace_id(sidebar, record) == project_id
    )


def refresh_workspace_count(sidebar, project_id=None):
    """Updates the "N 个任务" label after a task is added or removed."""
    if project_id is None:
        for pid in list(sidebar.workspace_items):
            _refresh_one(sidebar, pid)
        return
    _refresh_one(sidebar, project_id)


def _refresh_one(sidebar, project_id):
    item = workspace_item(sidebar, project_id)
    if item is None:
        return
    widget = sidebar.task_list.itemWidget(item)
    if hasattr(widget, "set_count"):
        widget.set_count(_task_count(sidebar, project_id))


def toggle_workspace(sidebar, project_id):
    expanded = not sidebar.workspace_expanded(project_id)
    sidebar.set_workspace_expanded(project_id, expanded)
    item = workspace_item(sidebar, project_id)
    widget = sidebar.task_list.itemWidget(item) if item is not None else None
    if hasattr(widget, "set_expanded"):
        widget.set_expanded(expanded)
    apply_visibility(sidebar)


# ----------------------------------------------------------------------
# Task placement
# ----------------------------------------------------------------------
def _record_workspace_id(sidebar, record):
    """Resolves a task's workspace, falling back for legacy records."""
    if record.workspace_id:
        return record.workspace_id
    if record.project:
        match = next(
            (p for p in sidebar.project_store.projects if p.name == record.project),
            None,
        )
        if match is not None:
            return match.project_id
    default = sidebar.selected_project_record()
    return default.project_id if default is not None else ""


def task_row_index(sidebar, record):
    """Index for a task row: right below its workspace header's last task."""
    project_id = _record_workspace_id(sidebar, record)
    header = workspace_item(sidebar, project_id)
    if header is None:
        return sidebar.task_list.count()
    start = sidebar.task_list.row(header)
    index = start + 1
    last = index
    while index < sidebar.task_list.count():
        data = sidebar.task_list.item(index).data(Qt.UserRole) or {}
        if data.get("row_type") == "workspace":
            break
        if data.get("task_id"):
            last = index + 1
        index += 1
    return last


def add_task_row(sidebar, record, top=False):
    """Inserts a task row under its workspace header."""
    item = row_item(TASK_HEIGHT)
    item.setData(Qt.UserRole, record_data(record))
    widget = TaskRow(record.title, record.status, parent=sidebar.task_list)
    widget.set_indent(TASK_INDENT)
    widget.menuRequested.connect(
        lambda item=item: show_task_menu_for_item(sidebar, item)
    )
    index = task_row_index(sidebar, record)
    sidebar.task_list.insertItem(index, item)
    sidebar.task_list.setItemWidget(item, widget)
    sidebar.task_items[record.task_id] = item
    refresh_workspace_count(sidebar, _record_workspace_id(sidebar, record))
    apply_visibility(sidebar)
    return item


def find_item(sidebar, task_id):
    return sidebar.task_items.get(task_id)
def remove_task_row(sidebar, task_id):
    item = sidebar.task_items.pop(task_id, None)
    if item is None:
        return False
    record = sidebar.task_store.get(task_id)
    row = sidebar.task_list.row(item)
    sidebar.task_list.takeItem(row)
    if record is not None:
        refresh_workspace_count(sidebar, _record_workspace_id(sidebar, record))
    return True


def move_task_row(sidebar, record):
    """Re-places a row after its workspace changed.

    The row is recreated instead of carried across ``takeItem``/``insertItem``:
    re-attaching a widget-bearing item to a live view leaves dangling view
    state and can crash Qt during the next repaint.
    """
    item = sidebar.task_items.get(record.task_id)
    if item is None:
        return
    widget = sidebar.task_list.itemWidget(item)
    sidebar.task_items.pop(record.task_id, None)
    sidebar.task_list.takeItem(sidebar.task_list.row(item))
    if widget is not None:
        widget.deleteLater()
    new_item = add_task_row(sidebar, record)
    if sidebar.active_task_id == record.task_id:
        # The recreated row starts inactive; carry the highlight across.
        sidebar._set_active_task(new_item)


def rebuild_task_list(sidebar):
    """Recreates every row after the workspace set changed.

    Reusing existing rows through ``takeItem``/``setItemWidget`` on a live
    view leaves index widgets dangling and can crash Qt while it repaints;
    a fresh population is safe and avoids the quadratic row shuffling.
    """
    sidebar.task_list.clear()
    sidebar.task_items.clear()
    sidebar.workspace_items.clear()
    for record in sidebar.project_store.projects:
        add_workspace_row(sidebar, record)
    for record in sidebar.task_store.tasks:
        add_task_row(sidebar, record)
    refresh_workspace_count(sidebar)
    apply_visibility(sidebar)
    # The rows are new, so restore the active highlight explicitly.
    sidebar._set_active_task(sidebar.task_items.get(sidebar.active_task_id))


# ----------------------------------------------------------------------
# Visibility (search, status filter, collapsed workspaces)
# ----------------------------------------------------------------------
def apply_visibility(sidebar):
    """Hides tasks that fail the search/filter or a collapsed workspace."""
    query = getattr(sidebar, "_search_query", "").strip().lower()
    target = getattr(sidebar, "_status_filter", None)

    for index in range(sidebar.task_list.count()):
        item = sidebar.task_list.item(index)
        data = item.data(Qt.UserRole) or {}
        if data.get("row_type") == "workspace":
            continue
        name = data.get("name", "").lower()
        status = data.get("status", "")
        hidden = bool(query and query not in name)
        if target is not None:
            if isinstance(target, tuple):
                hidden = hidden or status not in target
            else:
                hidden = hidden or status != target
        item.setHidden(hidden)

    for project_id, header in sidebar.workspace_items.items():
        header.setHidden(False)
        if not sidebar.workspace_expanded(project_id):
            _hide_children(sidebar, project_id)


def _hide_children(sidebar, project_id):
    header = workspace_item(sidebar, project_id)
    if header is None:
        return
    index = sidebar.task_list.row(header) + 1
    while index < sidebar.task_list.count():
        item = sidebar.task_list.item(index)
        data = item.data(Qt.UserRole) or {}
        if data.get("row_type") == "workspace":
            break
        item.setHidden(True)
        index += 1


def workspace_of(sidebar, record):
    return _record_workspace_id(sidebar, record)
