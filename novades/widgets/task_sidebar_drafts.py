# -*- coding: utf-8 -*-
"""Draft task creation: workspace targeting, prefill and first-message naming.

ZCode's "new task" opens one reusable, unnamed draft and only names it on the
first message.  The draft is placed inside the target workspace group so a
task created from a workspace shows up under that workspace.
"""

from __future__ import annotations

from ..tasks import (
    DRAFT_TITLE,
    STATUS_ACTIVE,
    STATUS_DONE,
    STATUS_DRAFT,
    STATUS_FAILED,
    STATUS_INCOMPLETE,
    default_task_code,
    is_legacy_starter_code,
    title_from_prompt,
)
from .task_sidebar_agent import agent_busy, notify, panel, session
from .task_sidebar_groups import (
    add_task_row,
    find_item,
    move_task_row,
    refresh_workspace_count,
)
from .task_sidebar_records import active_record, save_active_snapshot, update_row


# ----------------------------------------------------------------------
# New task
# ----------------------------------------------------------------------
def start_new_task(sidebar, prompt=None, project=None):
    """Opens the reusable draft (no name dialog), optionally prefilled."""
    if agent_busy(sidebar):
        notify(sidebar, "请先停止当前任务，再新建任务。", "warning")
        return False
    # A hidden draft (status search/filter) would make the click look dead.
    _clear_list_filters(sidebar)
    save_active_snapshot(sidebar)
    workspace, project = target_workspace(sidebar, project)

    store = sidebar.task_store
    record = store.draft()
    item = find_item(sidebar, record.task_id) if record is not None else None
    if record is None or item is None:
        record = store.create(
            title=DRAFT_TITLE,
            status=STATUS_DRAFT,
            code=default_task_code(DRAFT_TITLE),
            project=project,
            workspace_id=workspace_id(workspace),
            draft=True,
        )
        item = add_task_row(sidebar, record)
    else:
        # Drafts created before this change embedded a sample cube.  Clear it
        # when the same reusable draft is opened again.
        if record.draft and is_legacy_starter_code(record.code):
            record.code = default_task_code(record.title)
            record.touch()
            store.save()
            if sidebar.active_task_id == record.task_id:
                # The draft is already on screen; replace the cube now instead
                # of waiting for the next task switch.
                sidebar._activate_code(record.code)
        if (record.project != project
                or record.workspace_id != workspace_id(workspace)):
            record.project = project
            record.workspace_id = workspace_id(workspace)
            record.touch()
            store.save()
            move_task_row(sidebar, record)
            # ``move_task_row`` recreates the row instead of reusing it.
            item = find_item(sidebar, record.task_id)
        update_row(sidebar, record)

    from .task_sidebar_tasks import activate_item

    if sidebar.active_task_id != record.task_id:
        activate_item(sidebar, item)
    focus_composer(sidebar, record, prompt)
    return True


def workspace_id(workspace):
    return workspace.project_id if workspace is not None else ""


def target_workspace(sidebar, project):
    """An explicit workspace name wins; otherwise use the composer's choice."""
    for name in (project, _composer_project(sidebar)):
        if not name:
            continue
        match = next(
            (p for p in sidebar.project_store.projects if p.name == name), None
        )
        if match is not None:
            return match, match.name
    default = sidebar.selected_project_record()
    if default is not None:
        return default, default.name
    return None, project or ""


def _composer_project(sidebar):
    name = getattr(panel(sidebar), "selected_project", "")
    return name if name and name != "选择项目" else ""


def _clear_list_filters(sidebar):
    sidebar._status_filter = None
    edit = getattr(sidebar, "search_edit", None)
    if edit is not None and edit.text():
        edit.clear()
    apply_filter = getattr(sidebar, "_filter_tasks", None)
    if callable(apply_filter):
        apply_filter("")


# ----------------------------------------------------------------------
# Composer
# ----------------------------------------------------------------------
def focus_composer(sidebar, record, prompt):
    widget = panel(sidebar)
    if widget is None:
        return
    if getattr(widget, "is_collapsed", False):
        try:
            widget.toggle_collapse()
        except Exception:  # noqa: BLE001 - focus is best-effort
            pass
    sync_project_label(sidebar, record)
    focus = getattr(widget, "focus_prompt", None)
    if callable(focus):
        focus(prompt)


def sync_project_label(sidebar, record):
    workspace = workspace_record(sidebar, record)
    if workspace is not None:
        sidebar.select_project(workspace)
    setter = getattr(panel(sidebar), "set_project_label", None)
    if callable(setter):
        setter(project_name(sidebar, record))


def workspace_record(sidebar, task):
    """The project group a task belongs to, if it still exists."""
    if task is None:
        return None
    store = sidebar.project_store
    record = store.get(task.workspace_id)
    if record is not None:
        return record
    if task.project:
        return next(
            (p for p in store.projects if p.name == task.project), None
        )
    return None


def project_name(sidebar, record):
    if record is not None and record.project:
        return record.project
    default = sidebar.selected_project_record()
    return default.name if default is not None else ""


# ----------------------------------------------------------------------
# Promotion
# ----------------------------------------------------------------------
def promote_active_task(sidebar, prompt):
    """First message turns the draft into a real, named task."""
    record = active_record(sidebar)
    if record is None:
        return
    if record.draft:
        if record.title in ("", DRAFT_TITLE):
            record.title = title_from_prompt(prompt)
        record.draft = False
    record.status = STATUS_ACTIVE
    current = session(sidebar)
    if current is not None:
        record.session_id = getattr(current, "session_id", "") or record.session_id
    record.touch()
    sidebar.task_store.save()
    update_row(sidebar, record)
    refresh_workspace_count(sidebar)


# Run lifecycle -> task status.  ZCode's sidebar dot must stop spinning once
# a conversation turn is over; "进行中" only lasts while a run is active.
RUN_STATUS = {
    "paused": STATUS_INCOMPLETE,
    "running": STATUS_ACTIVE,
    "completed": STATUS_DONE,
    "incomplete": STATUS_INCOMPLETE,
    "failed": STATUS_FAILED,
    "cancelled": STATUS_DRAFT,
}


def apply_run_state(sidebar, state):
    """Mirrors the agent run state onto the active task row."""
    status = RUN_STATUS.get(state)
    if status is None:
        return
    record = active_record(sidebar)
    if record is None or record.status == status:
        return
    record.status = status
    record.touch()
    sidebar.task_store.save()
    update_row(sidebar, record)
