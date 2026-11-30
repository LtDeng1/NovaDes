# -*- coding: utf-8 -*-
"""Record helpers shared by the task lifecycle and the row menus."""

from __future__ import annotations

from PySide6.QtCore import Qt

from ..tasks import STATUS_DRAFT


def record_data(record):
    """Item payload kept in ``Qt.UserRole``; menus still read ``name``."""
    data = record.to_dict()
    data["name"] = record.title
    return data


def active_record(sidebar):
    return sidebar.task_store.get(sidebar.active_task_id)


def find_item(sidebar, task_id):
    """Row lookup shared by the record helpers (no groups import needed)."""
    if not task_id:
        return None
    return getattr(sidebar, "task_items", {}).get(task_id)


def update_row(sidebar, record):
    item = find_item(sidebar, record.task_id)
    if item is None:
        return
    item.setData(Qt.UserRole, record_data(record))
    row = sidebar.task_list.itemWidget(item)
    if row is not None:
        if hasattr(row, "set_name"):
            row.set_name(record.title)
        if hasattr(row, "set_status"):
            row.set_status(record.status)

def save_active_snapshot(sidebar):
    """Stores the current editor text on the active record."""
    record = active_record(sidebar)
    editor = _editor(sidebar)
    if record is None or editor is None:
        return
    try:
        code = editor.toPlainText()
    except Exception:  # noqa: BLE001 - closing must still work
        return
    if code and code != record.code:
        record.code = code
        record.touch()
        sidebar.task_store.save()


def rename_task(sidebar, item, title):
    title = (title or "").strip()
    if not title:
        return False
    data = item.data(Qt.UserRole) or {}
    record = sidebar.task_store.get(data.get("task_id"))
    if record is not None:
        record.title = title
        record.touch()
        sidebar.task_store.save()
    data["name"] = title
    item.setData(Qt.UserRole, data)
    row = sidebar.task_list.itemWidget(item)
    if hasattr(row, "set_name"):
        row.set_name(title)
    return True


def set_task_status(sidebar, item, status):
    data = item.data(Qt.UserRole) or {}
    record = sidebar.task_store.get(data.get("task_id"))
    if record is not None:
        record.status = status
        if status != STATUS_DRAFT:
            record.draft = False
        record.touch()
        sidebar.task_store.save()
    data["status"] = status
    item.setData(Qt.UserRole, data)
    row = sidebar.task_list.itemWidget(item)
    if hasattr(row, "set_status"):
        row.set_status(status)


def _editor(sidebar):
    main_window = sidebar.main_window
    components = getattr(main_window, "components", None) or {}
    return components.get("editor")
