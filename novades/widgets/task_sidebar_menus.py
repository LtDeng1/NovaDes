# -*- coding: utf-8 -*-
"""Default data and popup menus for the ZCode-style task sidebar."""

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QInputDialog, QMenu
import qtawesome as qta

from ..projects import KIND_WORKSPACE
from ..theme import current_tokens


def _icon(name, role="text_secondary"):
    return qta.icon(name, color=current_tokens()[role])


def _exec(menu, anchor, pos=None):
    if pos is None:
        pos = anchor.mapToGlobal(anchor.rect().bottomLeft())
    return menu.exec(pos)


def show_filter_menu(sidebar):
    """ZCode-style view menu for filtering task rows by status."""
    menu = QMenu(sidebar)
    menu.setToolTipsVisible(True)
    options = (
        ("全部任务", None, "fa5s.list"),
        ("已完成", "已完成", "fa5s.check"),
        ("进行中", "进行中", "fa5s.circle-notch"),
    )
    actions = []
    for label, value, icon_name in options:
        action = menu.addAction(_icon(icon_name), label)
        action.setCheckable(True)
        action.setChecked(getattr(sidebar, "_status_filter", None) == value)
        actions.append((action, value))

    chosen = _exec(menu, sidebar.btn_filter)
    for action, value in actions:
        if chosen == action:
            sidebar._status_filter = value
            _apply_status_filter(sidebar)
            break


def _apply_status_filter(sidebar):
    # Deferred call keeps ``groups -> menus`` a one-way import.
    applier = getattr(sidebar, "apply_filters", None)
    if callable(applier):
        applier()


def show_task_context_menu(sidebar, pos):
    """List-level right-click entry point (tasks and workspace headers)."""
    item = sidebar.task_list.itemAt(pos)
    if item is None:
        return
    data = item.data(Qt.UserRole) or {}
    if data.get("row_type") == "workspace":
        show_project_menu(sidebar, item, sidebar.task_list.mapToGlobal(pos))
    else:
        show_task_menu_for_item(sidebar, item, sidebar.task_list.mapToGlobal(pos))


def show_task_menu_for_item(sidebar, item, pos=None):
    """Per-task menu shared by right-click and the hover ellipsis."""
    tokens = current_tokens()
    menu = QMenu(sidebar)
    act_run = menu.addAction(qta.icon("fa5s.play", color=tokens["success"]), "执行此任务")
    act_done = menu.addAction(qta.icon("fa5s.check", color=tokens["success"]), "标记为已完成")
    menu.addSeparator()
    act_rename = menu.addAction(qta.icon("fa5s.pen", color=tokens["text_secondary"]), "重命名")
    act_del = menu.addAction(qta.icon("fa5s.trash", color=tokens["danger"]), "删除任务")

    if pos is None:
        row = sidebar.task_list.itemWidget(item)
        pos = row.mapToGlobal(row.rect().bottomLeft()) if row else None
    selected = menu.exec(pos) if pos is not None else None
    mw = sidebar.main_window
    if selected == act_run:
        sidebar._on_task_clicked(item)
        if mw and "debugger" in mw.components:
            mw.components["debugger"]._actions["Run"][0].triggered.emit()
    elif selected == act_done:
        sidebar.set_task_status(item, "已完成")
    elif selected == act_rename:
        data = item.data(Qt.UserRole) or {}
        new_name, ok = QInputDialog.getText(
            sidebar, "重命名任务", "请输入新名称：", text=data.get("name", "")
        )
        if ok and new_name.strip():
            sidebar.rename_task(item, new_name)
    elif selected == act_del:
        sidebar.delete_task(item)


def show_project_menu(sidebar, item, pos=None):
    """Project/file row menu: open, start a task in it, or remove it."""
    tokens = current_tokens()
    data = item.data(Qt.UserRole) or {}
    menu = QMenu(sidebar)
    act_open = menu.addAction(
        qta.icon("fa5s.file-alt", color=tokens["text_secondary"]),
        "打开项目文件",
    )
    act_folder = menu.addAction(
        qta.icon("fa5s.folder-open", color=tokens["accent"]),
        "打开项目文件夹",
    )
    menu.addSeparator()
    act_new = menu.addAction(
        qta.icon("fa5s.comment-medical", color=tokens["text_secondary"]),
        "在此项目中新建任务",
    )
    act_remove = menu.addAction(qta.icon("fa5s.trash", color=tokens["danger"]), "从列表移除")
    if pos is None:
        row = sidebar.project_list.itemWidget(item)
        pos = row.mapToGlobal(row.rect().bottomLeft()) if row else None
    selected = menu.exec(pos) if pos is not None else None
    if selected == act_open:
        sidebar._on_project_clicked(item)
    elif selected == act_folder:
        _open_project_folder(data)
    elif selected == act_new:
        sidebar.start_new_task(project=data.get("name", ""))
    elif selected == act_remove:
        sidebar.remove_project(item)


def _open_project_folder(data):
    """Opens the workspace folder (or a file's parent) in the system browser."""
    path = Path(data.get("path") or "")
    if data.get("kind") != KIND_WORKSPACE:
        path = path.parent
    if path.is_dir():
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def show_footer_menu(sidebar):
    """Appearance and preferences menu behind the footer profile chip."""
    menu = QMenu(sidebar)
    appearance = menu.addMenu(_icon("fa5s.palette"), "外观")
    act_dark = appearance.addAction("深色主题")
    act_light = appearance.addAction("浅色主题")
    current = getattr(sidebar, "_theme", "Dark")
    act_dark.setCheckable(True)
    act_light.setCheckable(True)
    act_dark.setChecked(current == "Dark")
    act_light.setChecked(current == "Light")
    menu.addSeparator()
    act_settings = menu.addAction(_icon("fa5s.cog"), "首选项设置…")

    selected = _exec(menu, sidebar.footer.profile_button)
    if selected == act_dark:
        sidebar._set_theme("Dark")
    elif selected == act_light:
        sidebar._set_theme("Light")
    elif selected == act_settings:
        sidebar._open_preferences()
