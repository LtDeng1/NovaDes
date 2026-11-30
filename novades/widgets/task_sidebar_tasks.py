# -*- coding: utf-8 -*-
"""Task lifecycle: activation, deletion, restore and the draft helpers.

Draft creation and first-message promotion live in ``task_sidebar_drafts``.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt

from ..tasks import DRAFT_TITLE, STATUS_DRAFT
from .task_sidebar_agent import (
    agent_busy,
    notify,
    panel,
    set_new_task_state,
)
from .task_sidebar_drafts import (  # noqa: F401 - re-exported
    promote_active_task,
    start_new_task,
    sync_project_label,
)
from .task_sidebar_groups import (
    add_task_row,
    find_item,
    refresh_workspace_count,
    remove_task_row,
)
from .task_sidebar_records import (
    active_record,
    record_data,
    save_active_snapshot,
)

LOG = logging.getLogger(__name__)

__all__ = [
    "activate_item",
    "active_record",
    "add_task",
    "delete_task",
    "promote_active_task",
    "restore_last_task",
    "set_new_task_state",
    "start_new_task",
]


# ----------------------------------------------------------------------
# Rows
# ----------------------------------------------------------------------
def add_task(sidebar, name, status=STATUS_DRAFT, code=None, project=None,
             workspace_id=None):
    """Compatibility helper: creates the record and its row together."""
    default = sidebar.selected_project_record()
    if workspace_id is None and default is not None:
        workspace_id = default.project_id
    if project is None:
        project = default.name if default is not None else ""
    record = sidebar.task_store.create(
        title=name, status=status, code=code, project=project,
        workspace_id=workspace_id or "",
    )
    return add_task_row(sidebar, record)


# ----------------------------------------------------------------------
# Activation
# ----------------------------------------------------------------------
def activate_item(sidebar, item):
    """Switches to a task: save the outgoing script, restore session + code."""
    if item is None:
        return False
    data = item.data(Qt.UserRole) or {}
    if data.get("row_type") == "workspace":
        # Clicking a workspace header selects it instead of opening a task.
        sidebar._on_project_clicked(item)
        return False
    record = sidebar.task_store.get(data.get("task_id"))
    if record is None:
        record = _adopt_row(sidebar, data)
        item.setData(Qt.UserRole, record_data(record))

    if sidebar.active_task_id == record.task_id:
        return True
    if agent_busy(sidebar):
        notify(sidebar, "请等待当前任务结束再切换任务。", "warning")
        return False

    save_active_snapshot(sidebar)
    sidebar.active_task_id = record.task_id
    sidebar.task_store.set_last_active(record.task_id)
    sidebar._set_active_task(item)
    sidebar._record_history(record_data(record))

    _ensure_session(sidebar, record)
    sidebar._activate_code(record.code)
    sync_project_label(sidebar, record)
    sidebar.taskActivated.emit(record.title, record.code)
    return True


def _adopt_row(sidebar, data):
    """Creates a missing record for a row that outlived its JSON entry."""
    default = sidebar.selected_project_record()
    return sidebar.task_store.create(
        title=data.get("name") or DRAFT_TITLE,
        status=data.get("status") or STATUS_DRAFT,
        code=data.get("code"),
        project=default.name if default is not None else "",
        workspace_id=default.project_id if default is not None else "",
    )


def _ensure_session(sidebar, record):
    """Binds the task to its agent session; a missing file gets a fresh one."""
    from .task_sidebar_agent import presenter

    controller = getattr(presenter(sidebar), "controller", None)
    if controller is None:
        return
    current = getattr(getattr(controller, "session", None), "session_id", "")
    if record.session_id and record.session_id == current:
        return
    try:
        if record.session_id and controller.load_session(record.session_id):
            return
        if controller.new_session():
            record.session_id = getattr(controller.session, "session_id", "")
            record.touch()
            sidebar.task_store.save()
    except Exception:  # noqa: BLE001 - task switching must not crash the app
        LOG.exception("Failed to bind agent session for task %s", record.task_id)


# ----------------------------------------------------------------------
# Persistence helpers
# ----------------------------------------------------------------------
def restore_last_task(sidebar):
    """Reopens the task that was active when the app last closed."""
    record = sidebar.task_store.last_active()
    if record is None:
        return False
    item = find_item(sidebar, record.task_id)
    if item is None:
        return False
    return activate_item(sidebar, item)


def delete_task(sidebar, item):
    """Removes a task; deleting the open task returns to a blank workspace.

    Handing the active slot to a sibling made the list decide which old
    conversation to open, which reads as an unexpected jump.  The deleted
    task's workspace stays selected and the editor, chat and viewport go back
    to the same blank state the app starts with.  Deleting a task that is not
    open leaves the current task alone.
    """
    data = item.data(Qt.UserRole) or {}
    task_id = data.get("task_id")
    if not task_id:
        return
    was_active = sidebar.active_task_id == task_id
    # Deleting the running task would orphan its agent session, which the
    # switch/new-task guards already refuse; keep the same rule here.
    if was_active and agent_busy(sidebar):
        notify(sidebar, "请等待当前任务结束再删除。", "warning")
        return

    workspace = None
    if was_active:
        header = _workspace_header(sidebar, item)
        header_data = (header.data(Qt.UserRole) or {}) if header is not None else {}
        workspace = sidebar.project_store.get(header_data.get("project_id"))
        clear = getattr(panel(sidebar), "clear_chat", None)
        if callable(clear):
            try:
                if not clear(blank_document=True, workspace=getattr(workspace, "path", None)):
                    return
            except Exception:  # noqa: BLE001
                LOG.exception("Failed to reset the chat before task deletion")
                return
    sidebar.task_store.remove(task_id)
    remove_task_row(sidebar, task_id)
    # The row helper reads the record to find the workspace; after a store
    # removal that lookup is gone, so recount every group explicitly.
    refresh_workspace_count(sidebar)
    if not was_active:
        return
    sidebar.active_task_id = None
    _show_blank_workspace(sidebar, workspace)


def _workspace_header(sidebar, item):
    """The workspace header row that owns ``item``, if any."""
    index = sidebar.task_list.row(item)
    while index >= 0:
        candidate = sidebar.task_list.item(index)
        data = candidate.data(Qt.UserRole) or {}
        if data.get("row_type") == "workspace":
            return candidate
        index -= 1
    return None


def _show_blank_workspace(sidebar, workspace):
    """Clears the editor and viewport after the conversation was reset.

    Deleting the open task should look like a fresh workspace, not like
    opening somebody else's task.  The composer keeps pointing at the
    workspace that just lost its task, and typing there starts fresh content.
    """
    from ..main_window_tasks import blank_workspace

    if workspace is not None:
        sidebar.select_project(workspace)
    window = sidebar.main_window
    if window is not None:
        try:
            blank_workspace(window)
        except Exception:  # noqa: BLE001 - deletion must not crash the UI
            LOG.exception("Failed to blank the workspace after task deletion")
