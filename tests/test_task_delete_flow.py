# -*- coding: utf-8 -*-
"""Deleting a task: which task takes the active slot afterwards."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from task_flow_fakes import make_sidebar, task_items  # noqa: E402

_APP = None


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    yield _APP


def _new_task(sidebar, title, project=None):
    """Creates and names a task, returning its id."""
    assert sidebar.start_new_task(project=project) is True
    sidebar.promote_active_task(title)
    return sidebar.active_task_id


def _new_workspace(sidebar, tmp_path, name):
    folder = tmp_path / name
    folder.mkdir()
    return sidebar.add_project_path(str(folder))


def test_delete_active_task_returns_to_blank_state(tmp_path):
    """Deleting the open task must not open a sibling or another workspace."""
    sidebar, window, panel, store = make_sidebar(tmp_path)
    workspace = _new_workspace(sidebar, tmp_path, "bracket_project")

    first_id = _new_task(sidebar, "工作区任务一", workspace.name)
    second_id = _new_task(sidebar, "工作区任务二", workspace.name)

    editor = window.components["editor"]
    editor.text = "# second task\n"
    sidebar.save_active_snapshot()
    controller = panel.presenter.controller
    session_before = controller.session.session_id
    rendered_before = list(window.rendered)

    sidebar.delete_task(sidebar.task_items[second_id])

    assert sidebar.active_task_id is None
    assert store.get(second_id) is None
    # The sibling survives in the list, but it is not opened.
    assert store.get(first_id) is not None
    assert first_id in sidebar.task_items
    assert sidebar.project_store.active().project_id == workspace.project_id
    assert editor.text == ""
    assert window.rendered == rendered_before
    assert panel.chat_cleared == 1
    assert controller.session.session_id != session_before


def test_delete_last_task_in_workspace_blanks_in_place(tmp_path):
    """An emptied workspace stays selected instead of opening another one."""
    sidebar, window, panel, store = make_sidebar(tmp_path)
    workspace = _new_workspace(sidebar, tmp_path, "empty_project")
    other_id = _new_task(sidebar, "别的工作区的任务")
    only_id = _new_task(sidebar, "唯一任务", workspace.name)

    editor = window.components["editor"]
    editor.text = "# stale script\n"
    sidebar.save_active_snapshot()
    controller = panel.presenter.controller
    session_before = controller.session.session_id

    sidebar.delete_task(sidebar.task_items[only_id])

    assert sidebar.active_task_id is None
    assert sidebar.active_task_id != other_id
    assert store.get(only_id) is None
    assert sidebar.project_store.active().project_id == workspace.project_id
    assert editor.text == ""
    assert panel.chat_cleared == 1
    assert controller.session.session_id != session_before


def test_delete_inactive_task_keeps_the_current_task(tmp_path):
    sidebar, _window, panel, store = make_sidebar(tmp_path)
    first_id = _new_task(sidebar, "第一个")
    second_id = _new_task(sidebar, "第二个")
    assert sidebar.active_task_id == second_id

    sidebar.delete_task(sidebar.task_items[first_id])

    assert sidebar.active_task_id == second_id
    assert store.get(first_id) is None
    assert panel.chat_cleared == 0


def test_delete_refreshes_the_workspace_count(tmp_path):
    sidebar, _window, _panel, _store = make_sidebar(tmp_path)
    workspace = _new_workspace(sidebar, tmp_path, "counted_project")
    task_id = _new_task(sidebar, "计数任务", workspace.name)

    header = sidebar.workspace_items[workspace.project_id]
    row_widget = sidebar.task_list.itemWidget(header)
    assert row_widget.meta_label.text() == "1 个任务"

    sidebar.delete_task(sidebar.task_items[task_id])

    assert row_widget.meta_label.text() == "0 个任务"
    assert task_items(sidebar) == []


def test_delete_active_task_blocked_while_agent_runs(tmp_path):
    """Deleting the running task would orphan its agent session."""
    sidebar, _window, panel, store = make_sidebar(tmp_path)
    task_id = _new_task(sidebar, "运行中的任务")
    panel.presenter.controller.busy = True

    sidebar.delete_task(sidebar.task_items[task_id])

    assert store.get(task_id) is not None
    assert sidebar.active_task_id == task_id
    assert task_id in sidebar.task_items
    assert "请等待当前任务结束" in panel.chat_view.notices[-1][0]


def test_delete_keeps_the_task_when_the_agent_cannot_switch_sessions(tmp_path, monkeypatch):
    sidebar, window, panel, store = make_sidebar(tmp_path)
    task_id = _new_task(sidebar, "已有排队任务")
    window.components["editor"].text = "# current script"
    session = panel.presenter.controller.session
    monkeypatch.setattr(panel.presenter.controller, "new_session", lambda: False)

    sidebar.delete_task(sidebar.task_items[task_id])

    assert store.get(task_id) is not None
    assert sidebar.active_task_id == task_id
    assert window.components["editor"].text == "# current script"
    assert panel.presenter.controller.session is session
