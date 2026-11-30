# -*- coding: utf-8 -*-
"""Workspace projects: default project, added folders and the composer menu."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog  # noqa: E402

from cq_editor.widgets import ai_panel_menus  # noqa: E402
from task_flow_fakes import make_sidebar, workspace_items  # noqa: E402

_APP = None


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    yield _APP


def test_default_project_reaches_the_composer(tmp_path):
    from cq_editor import main_window_tasks

    sidebar, window, panel, _store = make_sidebar(tmp_path)
    main_window_tasks.prepare_task_wiring(window)
    assert panel.selected_project == sidebar.default_project().name

    sidebar.start_new_task()
    assert panel.project == sidebar.default_project().name


def test_added_workspace_appears_in_project_list(tmp_path):
    sidebar, _window, panel, _store = make_sidebar(tmp_path)
    folder = tmp_path / "my_workspace"
    folder.mkdir()

    record = sidebar.add_project_path(str(folder))
    assert len(workspace_items(sidebar)) == 2
    assert record.kind == "workspace"
    assert sidebar.add_project_path(str(folder)) is record
    assert len(workspace_items(sidebar)) == 2

    row = sidebar.task_list.itemWidget(workspace_items(sidebar)[1])
    assert row.name_label.full_text() == "my_workspace"
    assert row.meta_label.text() == "0 个任务"

    sidebar._on_project_clicked(workspace_items(sidebar)[1])
    assert panel.selected_project == "my_workspace"


def test_composer_project_menu_adds_workspace(tmp_path, monkeypatch):
    sidebar, _window, panel, _store = make_sidebar(tmp_path)
    folder = tmp_path / "designs"
    folder.mkdir()
    monkeypatch.setattr(
        QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(folder))
    )

    def fake_exec(menu, button):
        # Pick the "添加工作区…" entry, as a click would.
        for action in menu.actions():
            if action.text() == "添加工作区…":
                return action
        return None

    monkeypatch.setattr(ai_panel_menus, "_exec_at", fake_exec)
    ai_panel_menus.choose_project(panel)

    assert len(workspace_items(sidebar)) == 2
    assert panel.selected_project == "designs"
    row = sidebar.task_list.itemWidget(workspace_items(sidebar)[1])
    assert row.name_label.full_text() == "designs"


def test_composer_menu_lists_projects_and_marks_current(tmp_path, monkeypatch):
    sidebar, _window, panel, _store = make_sidebar(tmp_path)
    default = sidebar.default_project()
    panel.set_project_label(default.name)

    seen = {}

    def fake_exec(menu, button):
        seen["labels"] = [a.text() for a in menu.actions()]
        seen["checked"] = [
            a.text() for a in menu.actions() if a.isCheckable() and a.isChecked()
        ]
        return None

    monkeypatch.setattr(ai_panel_menus, "_exec_at", fake_exec)
    ai_panel_menus.choose_project(panel)

    assert "{}（工作区）".format(default.name) in seen["labels"]
    assert seen["checked"] == ["{}（工作区）".format(default.name)]
    assert "添加工作区…" in seen["labels"]


def test_task_created_in_selected_workspace_is_grouped_there(tmp_path, monkeypatch):
    """Selecting a workspace in the composer routes new tasks into its group."""
    sidebar, _window, panel, store = make_sidebar(tmp_path)
    folder = tmp_path / "second_ws"
    folder.mkdir()
    workspace = sidebar.add_project_path(str(folder))

    def fake_exec(menu, button):
        for action in menu.actions():
            if action.text() == "{}（工作区）".format(workspace.name):
                return action
        return None

    monkeypatch.setattr(ai_panel_menus, "_exec_at", fake_exec)
    ai_panel_menus.choose_project(panel)
    assert panel.selected_project == workspace.name

    sidebar.start_new_task()
    sidebar.promote_active_task("第二个工作区的任务")

    draft = store.draft() or store.tasks[0]
    assert draft.workspace_id == workspace.project_id
    header = sidebar.workspace_items[workspace.project_id]
    header_row = sidebar.task_list.row(header)
    next_data = sidebar.task_list.item(header_row + 1).data(Qt.UserRole) or {}
    assert next_data.get("task_id") == draft.task_id
    assert sidebar.task_list.itemWidget(header).meta_label.text() == "1 个任务"

    # The default workspace must stay empty.
    default_id = sidebar.default_project().project_id
    default_header = sidebar.workspace_items[default_id]
    assert sidebar.task_list.itemWidget(default_header).meta_label.text() == "0 个任务"


def test_remove_workspace_regroups_tasks_and_keeps_active_task(tmp_path):
    """Removing a workspace rebuilds the list instead of moving rows in place."""
    sidebar, _window, panel, store = make_sidebar(tmp_path)
    folder = tmp_path / "removable"
    folder.mkdir()
    workspace = sidebar.add_project_path(str(folder))
    sidebar.start_new_task(project=workspace.name)
    sidebar.promote_active_task("要迁移的任务")
    task_id = sidebar.active_task_id
    header = sidebar.workspace_items[workspace.project_id]

    sidebar.remove_project(header)

    fallback = sidebar.project_store.active()
    moved = store.get(task_id)
    assert sidebar.project_store.get(workspace.project_id) is None
    assert workspace.project_id not in sidebar.workspace_items
    assert fallback is not None and fallback.project_id != workspace.project_id
    assert moved.workspace_id == fallback.project_id
    assert moved.project == fallback.name
    # The task survives and stays open; its row is rebuilt and re-highlighted.
    assert sidebar.active_task_id == task_id
    assert task_id in sidebar.task_items
    assert panel.selected_project == fallback.name
    row = sidebar.task_list.itemWidget(sidebar.task_items[task_id])
    assert row.property("active") is True
    fallback_header = sidebar.workspace_items[fallback.project_id]
    assert sidebar.task_list.itemWidget(fallback_header).meta_label.text() == "1 个任务"


def test_moving_a_draft_keeps_the_new_row_active(tmp_path):
    """The recreated row still carries the active highlight."""
    sidebar, _window, _panel, store = make_sidebar(tmp_path)
    folder = tmp_path / "target_ws"
    folder.mkdir()
    workspace = sidebar.add_project_path(str(folder))

    sidebar.start_new_task()
    draft = store.draft()
    sidebar.start_new_task(project=workspace.name)

    assert store.draft().task_id == draft.task_id
    item = sidebar.task_items[draft.task_id]
    data = item.data(Qt.UserRole) or {}
    assert data.get("workspace_id") == workspace.project_id
    assert sidebar.task_list.itemWidget(item).property("active") is True
    header_row = sidebar.task_list.row(
        sidebar.workspace_items[workspace.project_id]
    )
    assert sidebar.task_list.item(header_row + 1) is item
