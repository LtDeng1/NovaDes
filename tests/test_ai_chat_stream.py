# -*- coding: utf-8 -*-
"""Tests for the chat stream surfaces added in the ZCode replication.

Covers Markdown answers, message actions and the turn rail.  The thinking
block lives in ``test_ai_reasoning_block``; both stay under the 300-line limit.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from cq_editor.theme import tokens_for  # noqa: E402
from cq_editor.widgets.ai_chat_view import ChatView  # noqa: E402
from cq_editor.widgets.ai_markdown import render_markdown  # noqa: E402

_APP = None


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    yield _APP


# ----------------------------------------------------------------------
# Message actions and Markdown
# ----------------------------------------------------------------------
def test_message_time_and_edit_action(_qapp):
    view = ChatView()
    edits = []
    view.editRequested.connect(edits.append)
    row = view.append_message("画一个盒子", True, created_at=1700000000)
    assert row.actions.time_label.text() != ""
    row.actions.btn_edit.click()
    assert edits == ["画一个盒子"]

    assistant = view.append_message("好的", False)
    assert assistant.actions.time_label.text() == ""
    view.deleteLater()


def test_markdown_renders_structure(_qapp):
    tokens = tokens_for("Dark")
    html = render_markdown(
        "## 结果\n\n已添加 4 个孔：\n\n- `Ø8` 通孔\n- 分布圆 Ø64\n\n"
        "```python\nBox(10, 20, 30)\n```\n",
        tokens,
    )
    assert "<b>" not in html  # no stray bold markers leaked
    assert "##" not in html
    assert "结果" in html
    assert "<li" in html
    assert "<pre" in html
    assert "Box(10, 20, 30)" in html
    assert tokens["accent"] not in html or "<a" not in html


def test_markdown_escapes_html(_qapp):
    html = render_markdown("用 <script>alert(1)</script> 试试", tokens_for("Dark"))
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_assistant_row_keeps_source_text(_qapp):
    view = ChatView()
    row = view.append_message("**加粗** 与 `代码`", False)
    assert row.text() == "**加粗** 与 `代码`"
    assert "<b>加粗</b>" in row.label.text()
    row.actions._copy()
    assert row.actions.btn_copy.toolTip() == "已复制"
    view.deleteLater()


# ----------------------------------------------------------------------
# Turn rail
# ----------------------------------------------------------------------
def test_turn_rail_lists_user_questions(_qapp):
    view = ChatView()
    assert view.turn_rail.isHidden() is True
    view.append_message("第一个问题", True)
    # A single turn has nothing to navigate between.
    assert view.turn_rail.isHidden() is True

    view.append_message("第二个问题", True)
    assert view.turn_rail.isHidden() is False
    assert view.turn_rail.turns == ["第一个问题", "第二个问题"]
    assert view.turn_rail._active == 1
    view.deleteLater()


def test_turn_rail_click_scrolls_to_turn(_qapp):
    view = ChatView()
    view.resize(420, 320)
    for index in range(4):
        view.append_message("问题 {}".format(index), True)
        view.append_message("回答 {}".format(index), False)
    view.show()
    _qapp.processEvents()

    view.scroll_to_turn(0)
    assert view.turn_rail._active == 0
    # The question sits just under the viewport top, so the offset is small.
    assert view.scroll.verticalScrollBar().value() < 20

    view.turn_rail.turnActivated.emit(2)
    _qapp.processEvents()
    assert view.turn_rail._active == 2
    assert view.scroll.verticalScrollBar().value() > 20
    view.close()


def test_clear_messages_resets_turn_rail(_qapp):
    view = ChatView()
    view.append_message("一", True)
    view.append_message("二", True)
    view.clear_messages()
    assert view.turn_rail.turns == []
    assert view.turn_rail.isHidden() is True
    view.deleteLater()


# ----------------------------------------------------------------------
# Sticky bottom
# ----------------------------------------------------------------------
def _filled_view(_qapp):
    view = ChatView()
    view.resize(360, 240)
    for index in range(10):
        view.append_message("第 {} 行 ".format(index) + "内容 " * 20, False)
    view.show()
    _qapp.processEvents()
    return view


def test_chat_stays_at_bottom_when_range_grows_late(_qapp):
    # Rows are laid out after the zero-delay scroll request, so the range
    # grows once the event loop runs.  That late growth used to leave the
    # reader a few hundred pixels above the newest message.
    view = _filled_view(_qapp)
    bar = view.scroll.verticalScrollBar()
    assert bar.value() == bar.maximum()

    view.chat_area.setMinimumHeight(view.chat_area.height() + 300)
    _qapp.processEvents()
    assert bar.value() == bar.maximum()
    view.close()


def test_manual_scroll_up_stops_following(_qapp):
    view = _filled_view(_qapp)
    bar = view.scroll.verticalScrollBar()
    bar.setValue(0)
    _qapp.processEvents()
    assert view._follow_bottom is False

    view.chat_area.setMinimumHeight(view.chat_area.height() + 300)
    _qapp.processEvents()
    assert bar.value() == 0
    view.close()