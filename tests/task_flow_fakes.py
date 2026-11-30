# -*- coding: utf-8 -*-
"""Shared fakes for the task / project sidebar tests."""

from types import SimpleNamespace

from PySide6.QtWidgets import QPushButton, QWidget

from cq_editor.projects import ProjectStore
from cq_editor.tasks import TaskStore
from cq_editor.widgets.task_sidebar import TaskSidebar


class _Session:
    def __init__(self, session_id):
        self.session_id = session_id


class FakeController:
    def __init__(self, busy=False):
        self.busy = busy
        self.is_configured = True
        self.session = _Session("sess_initial")
        self.created = 0
        self.loaded = []

    def new_session(self):
        if self.busy:
            return False
        self.created += 1
        self.session = _Session("sess_new_{}".format(self.created))
        return True

    def load_session(self, session_id):
        if self.busy:
            return False
        self.loaded.append(session_id)
        self.session = _Session(session_id)
        return True


class _Chat:
    def __init__(self):
        self.notices = []

    def append_notice(self, text, kind="info"):
        self.notices.append((text, kind))


class FakePanel(QWidget):
    """Minimal stand-in for ``AIAssistantPanel`` plus its presenter."""

    def __init__(self, busy=False):
        super().__init__()
        self.presenter = SimpleNamespace(controller=FakeController(busy))
        self.chat_view = _Chat()
        self.is_collapsed = False
        self.focused = []
        self.project = None
        self.selected_project = "选择项目"
        self.main_window = None
        self.btn_project = QPushButton("选择项目 ▾", self)
        self.chat_cleared = 0

    def toggle_collapse(self):
        self.is_collapsed = not self.is_collapsed

    def focus_prompt(self, text=None):
        self.focused.append(text)

    def set_project_label(self, name):
        self.project = name
        self.selected_project = name

    def clear_chat(self, **kwargs):
        if not self.presenter.controller.new_session():
            return False
        self.chat_cleared += 1
        return True


class _Editor:
    def __init__(self):
        self.text = ""
        self.filename = ""

    def toPlainText(self):
        return self.text

    def set_text(self, text):
        self.text = text

    def reset_modified(self):
        self.modified = False


class FakeWindow:
    def __init__(self, panel):
        self.area_bottom_right = panel
        self.components = {"editor": _Editor()}
        self.rendered = []

    def render_code(self, code):
        self.rendered.append(code)


def task_items(sidebar):
    """Task rows only: the grouped list also holds workspace headers."""
    from PySide6.QtCore import Qt

    items = []
    for index in range(sidebar.task_list.count()):
        item = sidebar.task_list.item(index)
        data = item.data(Qt.UserRole) or {}
        if data.get("task_id"):
            items.append(item)
    return items


def workspace_items(sidebar):
    from PySide6.QtCore import Qt

    items = []
    for index in range(sidebar.task_list.count()):
        item = sidebar.task_list.item(index)
        data = item.data(Qt.UserRole) or {}
        if data.get("row_type") == "workspace":
            items.append(item)
    return items


def make_sidebar(tmp_path, busy=False):
    """Builds a sidebar with isolated task/project stores under ``tmp_path``."""
    panel = FakePanel(busy)
    window = FakeWindow(panel)
    panel.main_window = window
    store = TaskStore(tmp_path / "tasks.json")
    sidebar = TaskSidebar(
        main_window=window,
        task_store=store,
        project_store=ProjectStore(tmp_path / "projects.json"),
    )
    window.area_left = sidebar
    return sidebar, window, panel, store
