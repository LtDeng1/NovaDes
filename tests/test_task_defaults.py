# -*- coding: utf-8 -*-
"""New tasks start blank; the old sample cube is not carried forward."""

from __future__ import annotations

import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from cq_editor.main_window_actions import render_code  # noqa: E402
from cq_editor.tasks import (  # noqa: E402
    default_task_code,
    is_legacy_starter_code,
)
from cq_editor.widgets.task_sidebar_actions import activate_code  # noqa: E402

from task_flow_fakes import make_sidebar  # noqa: E402

LEGACY_STARTER = """# 未命名任务
from build123d import *

with BuildPart() as part:
    Box(20, 20, 20)

show_object(part)
"""

_APP = None


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    yield _APP


def test_default_task_code_is_empty():
    assert default_task_code() == ""
    assert default_task_code("任意标题") == ""


def test_old_sample_cube_is_detected():
    assert is_legacy_starter_code(LEGACY_STARTER) is True
    assert is_legacy_starter_code("") is False
    assert is_legacy_starter_code("Box(20, 20, 20)\n") is False


def test_new_task_renders_a_blank_script(tmp_path):
    sidebar, window, _panel, store = make_sidebar(tmp_path)
    assert sidebar.start_new_task() is True
    draft = store.draft()
    assert draft is not None
    assert draft.code == ""
    assert window.rendered[-1] == ""


def test_reused_legacy_draft_drops_the_sample_cube(tmp_path):
    sidebar, window, _panel, store = make_sidebar(tmp_path)
    sidebar.start_new_task()
    draft = store.draft()
    draft.code = LEGACY_STARTER
    store.save()
    window.rendered.clear()

    assert sidebar.start_new_task() is True
    assert store.draft().code == ""
    # The reused draft is already active, so it must be re-rendered in place.
    assert window.rendered == [""]


def test_empty_activation_clears_the_previous_script():
    class _Editor:
        def __init__(self):
            self.text = "old model"
            self.modified = True

        def toPlainText(self):
            return self.text

        def set_text(self, text):
            self.text = text
            self.modified = True

        def reset_modified(self):
            self.modified = False

    class _Debugger:
        def __init__(self):
            self.script = "old model"
            self.rendered = False

        def set_script(self, code, path=None):
            self.script = code

        def render(self):
            self.rendered = True

    class _Window:
        def __init__(self):
            self.components = {"editor": _Editor(), "debugger": _Debugger()}

        def render_code(self, code):
            render_code(self, code)

    window = _Window()
    activate_code(SimpleNamespace(main_window=window), "")

    assert window.components["editor"].text == ""
    assert window.components["editor"].modified is False
    assert window.components["debugger"].script == ""
    assert window.components["debugger"].rendered is True