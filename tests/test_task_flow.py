# -*- coding: utf-8 -*-
"""Draft-first task flow: naming, session binding and persistence."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from cq_editor.projects import ProjectStore  # noqa: E402
from cq_editor.tasks import TaskStore, title_from_prompt  # noqa: E402
from cq_editor.widgets.task_sidebar import TaskSidebar  # noqa: E402
from task_flow_fakes import (
    FakeController,
    make_sidebar,
    task_items,
    workspace_items,
)  # noqa: E402

_APP = None


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    yield _APP


# ----------------------------------------------------------------------
# Tests
# ----------------------------------------------------------------------
def test_first_run_has_no_tasks_and_one_workspace(tmp_path):
    sidebar, _window, _panel, store = make_sidebar(tmp_path)
    assert task_items(sidebar) == []
    assert (tmp_path / "projects.json").is_file()
    assert len(workspace_items(sidebar)) == 1
    assert sidebar.project_records()[0].kind == "workspace"

    again = TaskSidebar(
        task_store=TaskStore(store.path),
        project_store=ProjectStore(tmp_path / "projects.json"),
    )
    assert task_items(again) == []
    assert len(workspace_items(again)) == 1


def test_new_task_opens_one_reusable_draft(tmp_path):
    sidebar, _window, panel, store = make_sidebar(tmp_path)
    assert sidebar.start_new_task() is True
    assert len(task_items(sidebar)) == 1
    draft = store.draft()
    assert draft is not None and draft.title == "未命名任务"
    assert sidebar.active_task_id == draft.task_id
    assert panel.focused[-1] is None

    assert sidebar.start_new_task() is True
    assert len(task_items(sidebar)) == 1
    assert store.draft().task_id == draft.task_id


def test_first_prompt_promotes_and_persists(tmp_path):
    sidebar, _window, _panel, store = make_sidebar(tmp_path)
    sidebar.start_new_task()
    draft = store.draft()

    sidebar.promote_active_task("画一个 M8 法兰盘\n带四个孔")

    # A fresh store means a restart: no run survives, so the stale
    # "进行中" is settled to "已完成" instead of spinning forever.
    reloaded = TaskStore(store.path).get(draft.task_id)
    assert reloaded.title == "画一个 M8 法兰盘"
    assert reloaded.status == "已完成"
    assert reloaded.draft is False
    assert reloaded.session_id.startswith("sess_new")
    row = sidebar.task_list.itemWidget(task_items(sidebar)[0])
    assert row.name_label.full_text() == "画一个 M8 法兰盘"


def test_switching_persists_code_and_binds_session(tmp_path):
    sidebar, window, panel, store = make_sidebar(tmp_path)
    sidebar.start_new_task()
    first = task_items(sidebar)[0]
    first_id = sidebar.active_task_id
    first_session = store.get(first_id).session_id
    assert first_session.startswith("sess_new")

    window.components["editor"].text = "# edited by the user\n"
    sidebar.promote_active_task("第二个任务")
    sidebar.start_new_task()
    second_id = sidebar.active_task_id
    assert store.get(first_id).code == "# edited by the user\n"
    assert second_id != first_id

    sidebar._on_task_clicked(first)
    assert window.rendered[-1] == "# edited by the user\n"
    assert first_session in panel.presenter.controller.loaded


def test_restore_last_task_reopens_previous(tmp_path):
    sidebar, window, _panel, store = make_sidebar(tmp_path)
    sidebar.start_new_task()
    sidebar.promote_active_task("要恢复的任务")
    active_id = sidebar.active_task_id
    sidebar.save_active_snapshot()

    reopened = TaskSidebar(
        main_window=window,
        task_store=TaskStore(store.path),
        project_store=ProjectStore(tmp_path / "projects.json"),
    )
    assert reopened.restore_last_task() is True
    assert reopened.active_task_id == active_id


def test_workspace_new_task_lands_in_that_workspace(tmp_path):
    sidebar, _window, panel, store = make_sidebar(tmp_path)
    folder = tmp_path / "bracket_project"
    folder.mkdir()
    workspace = sidebar.add_project_path(str(folder))

    assert sidebar.start_new_task(project=workspace.name) is True
    draft = store.draft()
    assert draft.project == workspace.name
    assert draft.workspace_id == workspace.project_id
    assert panel.project == workspace.name

    header = sidebar.workspace_items[workspace.project_id]
    row = sidebar.task_list.row(header)
    task_item = sidebar.task_list.item(row + 1)
    assert (task_item.data(Qt.UserRole) or {}).get("task_id") == draft.task_id


def test_busy_agent_blocks_new_task(tmp_path):
    sidebar, _window, panel, _store = make_sidebar(tmp_path, busy=True)
    assert sidebar.start_new_task() is False
    assert task_items(sidebar) == []
    assert "请先停止当前任务" in panel.chat_view.notices[-1][0]

    sidebar.set_new_task_state(False, "请先停止当前任务")
    assert sidebar.btn_new_task.isEnabled() is False
    sidebar.set_new_task_state(True, "新建任务")
    assert sidebar.btn_new_task.isEnabled() is True


def test_run_state_stops_the_spinner(tmp_path):
    """A finished turn must not leave the task row spinning "进行中"."""
    sidebar, _window, _panel, store = make_sidebar(tmp_path)
    sidebar.start_new_task()
    sidebar.promote_active_task("画一个盒子")
    record = sidebar.active_record()
    assert record.status == "进行中"
    row = sidebar.task_list.itemWidget(task_items(sidebar)[0])
    assert row.indicator._status == "active"

    sidebar.apply_run_state("running")
    assert sidebar.active_record().status == "进行中"

    sidebar.apply_run_state("completed")
    record = sidebar.active_record()
    assert record.status == "已完成"
    row = sidebar.task_list.itemWidget(task_items(sidebar)[0])
    assert row.indicator._status == "done"
    assert row.meta_label.text() == "已完成"
    assert TaskStore(store.path).get(record.task_id).status == "已完成"

    sidebar.apply_run_state("incomplete")
    record = sidebar.active_record()
    assert record.status == "未完成"
    assert row.indicator._status == "warning"
    assert TaskStore(store.path).get(record.task_id).status == "未完成"

    sidebar.apply_run_state("failed")
    assert sidebar.active_record().status == "失败"
    assert row.indicator._status == "error"


def test_stale_running_status_settles_on_load(tmp_path):
    """A crash or kill leaves "进行中" on disk; nothing runs after a restart."""
    sidebar, _window, _panel, store = make_sidebar(tmp_path)
    sidebar.start_new_task()
    sidebar.promote_active_task("没跑完的任务")
    task_id = sidebar.active_task_id
    store.update(task_id, status="进行中")
    store.save()

    reloaded = TaskStore(store.path)
    assert reloaded.get(task_id).status == "已完成"
    assert reloaded.draft() is None


def test_blank_workspace_clears_the_startup_sample(tmp_path):
    from types import SimpleNamespace

    from cq_editor import main_window_tasks

    class _Editor:
        def __init__(self):
            self.text = "from build123d import *\n"
            self.filename = "flange_model.py"

        def set_text(self, text):
            self.text = text

        def reset_modified(self):
            self.modified = False

    class _Debugger:
        def __init__(self):
            self.script = "from build123d import *\n"

        def set_script(self, code, path=None):
            self.script = code

    class _Tree:
        def __init__(self):
            self.cleared = False

        def removeObjects(self):  # noqa: N802 - Qt API name
            self.cleared = True

    class _Viewer:
        def __init__(self):
            self.cleared = False
            self.redrawn = False

        def clear(self):
            self.cleared = True

        def redraw(self):
            self.redrawn = True

    editor, debugger, tree, viewer = _Editor(), _Debugger(), _Tree(), _Viewer()
    titles, removed = [], []
    win = SimpleNamespace(
        components={
            "editor": editor,
            "debugger": debugger,
            "object_tree": tree,
            "viewer": viewer,
        },
        settings=SimpleNamespace(remove=removed.append),
        handle_filename_change=titles.append,
    )
    main_window_tasks.blank_workspace(win)
    assert editor.text == ""
    assert editor.filename == ""
    assert titles == [""]
    assert removed == ["代码编辑器/state"]
    assert debugger.script == ""
    assert tree.cleared is True
    assert viewer.cleared is True and viewer.redrawn is True


def test_title_from_prompt():
    assert title_from_prompt("  画一个盒子\n第二行") == "画一个盒子"
    assert title_from_prompt("") == "未命名任务"
    assert title_from_prompt("x" * 40).endswith("…")
    assert len(title_from_prompt("x" * 40)) == 24


def test_new_task_action_follows_busy_state():
    from types import SimpleNamespace

    from PySide6.QtGui import QAction

    from cq_editor import main_window_tasks

    controller = FakeController()
    panel = SimpleNamespace(presenter=SimpleNamespace(controller=controller))
    states = []
    sidebar = SimpleNamespace(
        set_new_task_state=lambda enabled, reason: states.append((enabled, reason)),
    )
    action = QAction("新建任务")
    win = SimpleNamespace(
        area_bottom_right=panel, area_left=sidebar, action_new_task=action,
    )

    main_window_tasks.refresh_new_task_state(win)
    assert action.isEnabled() is True
    assert states[-1][0] is True

    controller.busy = True
    main_window_tasks.refresh_new_task_state(win)
    assert action.isEnabled() is False
    assert "请先停止当前任务" in action.toolTip()
    assert states[-1][0] is False
