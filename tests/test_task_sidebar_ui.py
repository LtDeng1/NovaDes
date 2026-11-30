# -*- coding: utf-8 -*-
"""Smoke tests for the ZCode-style sidebar shell."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from cq_editor.projects import ProjectStore  # noqa: E402
from cq_editor.tasks import TaskStore  # noqa: E402
from cq_editor.widgets.task_sidebar import TaskSidebar  # noqa: E402
from cq_editor.widgets.task_sidebar_footer import FAKE_ACCOUNT_NAME  # noqa: E402
from task_flow_fakes import task_items, workspace_items  # noqa: E402

_APP = None


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    yield _APP


def _sidebar(tmp_path):
    return TaskSidebar(
        task_store=TaskStore(tmp_path / "tasks.json"),
        project_store=ProjectStore(tmp_path / "projects.json"),
    )


def test_shell_has_zcode_sections(_qapp, tmp_path):
    sidebar = _sidebar(tmp_path)
    assert task_items(sidebar) == []
    headers = workspace_items(sidebar)
    assert len(headers) == 1
    header = sidebar.task_list.itemWidget(headers[0])
    assert header.meta_label.text() == "0 个任务"
    assert sidebar.footer.name_label.full_text() == FAKE_ACCOUNT_NAME
    assert sidebar.btn_new_task.sc_label.text() == "Ctrl+Shift+N"
    sidebar.deleteLater()


def test_tasks_are_grouped_under_their_workspace(_qapp, tmp_path):
    sidebar = _sidebar(tmp_path)
    sidebar.add_task("草稿任务", "草稿")
    sidebar.add_task("进行中任务", "进行中")
    sidebar.add_task("已完成任务", "已完成")

    rows = [
        sidebar.task_list.itemWidget(item) for item in task_items(sidebar)
    ]
    assert [row.indicator._status for row in rows] == ["draft", "active", "done"]

    # Every task row sits below the workspace header, not above it.
    header_row = sidebar.task_list.row(workspace_items(sidebar)[0])
    assert all(sidebar.task_list.row(item) > header_row for item in task_items(sidebar))
    assert sidebar.task_list.itemWidget(workspace_items(sidebar)[0]).meta_label.text() == "3 个任务"

    sidebar._on_task_clicked(task_items(sidebar)[1])
    assert rows[0].property("active") is False
    assert rows[1].property("active") is True
    sidebar.deleteLater()


def test_search_and_status_filter(_qapp, tmp_path):
    sidebar = _sidebar(tmp_path)
    sidebar.add_task("法兰盘建模", "已完成")
    sidebar.add_task("齿轮组件", "进行中")
    sidebar.add_task("机箱外壳", "草稿")
    sidebar._toggle_search()
    assert sidebar.search_host.isHidden() is False
    sidebar.search_edit.setText("齿轮")
    assert [item.isHidden() for item in task_items(sidebar)] == [
        True,
        False,
        True,
    ]

    sidebar.search_edit.clear()
    sidebar._toggle_search()
    sidebar._status_filter = ("进行中",)
    sidebar._filter_tasks("")
    assert [item.isHidden() for item in task_items(sidebar)] == [
        True,
        False,
        True,
    ]
    sidebar.deleteLater()


def test_workspace_collapse_hides_its_tasks(_qapp, tmp_path):
    sidebar = _sidebar(tmp_path)
    sidebar.add_task("组内任务", "进行中")
    project_id = sidebar.default_project().project_id

    assert sidebar.workspace_expanded(project_id) is True
    sidebar.toggle_workspace(project_id)
    assert sidebar.workspace_expanded(project_id) is False
    assert all(item.isHidden() for item in task_items(sidebar))
    assert workspace_items(sidebar)[0].isHidden() is False

    sidebar.toggle_workspace(project_id)
    assert all(not item.isHidden() for item in task_items(sidebar))
    sidebar.deleteLater()


def test_collapse_and_theme(_qapp, tmp_path):
    sidebar = _sidebar(tmp_path)
    sidebar.toggle_collapse()
    assert sidebar.is_collapsed is True
    assert sidebar.content_widget.isHidden() is True
    assert sidebar.rail_icon.isHidden() is False

    sidebar.toggle_collapse()
    assert sidebar.content_widget.isHidden() is False
    sidebar.apply_theme("Light")
    assert sidebar._theme == "Light"
    sidebar.apply_theme("Dark")
    assert sidebar._theme == "Dark"
    sidebar.deleteLater()
