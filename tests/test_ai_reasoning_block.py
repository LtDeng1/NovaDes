# -*- coding: utf-8 -*-
"""Reasoning-block rendering and streaming tests.

Split out of ``test_ai_chat_stream`` so both modules stay under the 300-line
limit; the shared QApplication fixture is duplicated on purpose.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from cq_editor.widgets.ai_chat_message import AssistantMessageView  # noqa: E402
from cq_editor.widgets.ai_chat_view import ChatView  # noqa: E402
from cq_editor.widgets.ai_reasoning_body import (  # noqa: E402
    STREAM_TAIL_CHARS,
    TRUNCATED_NOTICE,
)
from cq_editor.widgets.ai_reasoning_fit import CONTENT_MAX_HEIGHT  # noqa: E402
from cq_editor.widgets.ai_reasoning_row import (  # noqa: E402
    SUMMARY_TAIL_CHARS,
    ReasoningRow,
)

_APP = None


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    yield _APP


def test_reasoning_block_collapses_after_completion(_qapp):
    view = ChatView()
    row = view.begin_reasoning()
    view.append_reasoning_delta("先检查现有脚本。\n")
    view.append_reasoning_delta("再决定是否重写法兰特征。")
    assert row.label.text() == "思考中"
    assert row.summary_label.full_text() == "再决定是否重写法兰特征。"
    assert row.content.isHidden() is True

    view.end_reasoning()
    assert row.label.text().startswith("思考 · ")
    assert row.summary_label.isHidden() is True
    assert view._reasoning_row is None
    view.deleteLater()


def test_reasoning_user_expansion_survives_completion(_qapp):
    view = ChatView()
    row = view.begin_reasoning()
    view.append_reasoning_delta("步骤一")
    row.btn_toggle.setChecked(True)
    assert row.content.isHidden() is False

    view.end_reasoning("步骤一\n步骤二")
    assert row.btn_toggle.isChecked() is True
    assert row.content.isHidden() is False
    assert row.body.toPlainText() == "步骤一\n步骤二"
    view.deleteLater()


def test_reasoning_body_is_not_rewritten_for_every_delta(_qapp):
    view = ChatView()
    row = view.begin_reasoning()
    row.btn_toggle.setChecked(True)
    for index in range(200):
        view.append_reasoning_delta("思考片段{}。".format(index))
    # Updating a long body costs a full wrapped layout, so token deltas only
    # grow the string; the visible editor is refreshed on a timer.
    assert row.body.toPlainText() == ""
    assert row.text.endswith("思考片段199。")
    row._sync_body()
    assert row.body.toPlainText() == row.text
    view.deleteLater()


def test_reasoning_summary_only_keeps_the_visible_tail(_qapp):
    view = ChatView()
    row = view.begin_reasoning()
    line = "甲" * 1_000 + "结尾"
    view.append_reasoning_delta(line)
    assert row.summary_label.full_text() == line[-SUMMARY_TAIL_CHARS:]
    view.deleteLater()


def test_streaming_body_renders_only_the_tail_until_finished(_qapp):
    view = ChatView()
    row = view.begin_reasoning()
    row.btn_toggle.setChecked(True)
    reasoning = "".join("第{}段思考。".format(i) for i in range(10_000))
    assert len(reasoning) > STREAM_TAIL_CHARS
    view.append_reasoning_delta(reasoning)
    row._sync_body()
    shown = row.body.toPlainText()
    assert shown.startswith(TRUNCATED_NOTICE)
    assert shown.endswith(reasoning[-STREAM_TAIL_CHARS:])
    assert len(shown) < len(reasoning)

    view.end_reasoning()
    assert row.body.toPlainText() == reasoning
    view.deleteLater()


def test_opening_a_finished_block_shows_and_scrolls_the_whole_text(_qapp):
    view = ChatView()
    row = view.begin_reasoning()
    reasoning = "".join("第{}行思考内容。\n".format(i) for i in range(2_000))
    view.append_reasoning_delta(reasoning)
    view.end_reasoning()
    assert row.body.toPlainText() == ""

    row.btn_toggle.setChecked(True)
    row._sync_body()  # the zero-delay refresh timer would run it in the app
    assert row.body.toPlainText() == reasoning
    assert row.body.height() <= CONTENT_MAX_HEIGHT
    bar = row.body.verticalScrollBar()
    assert bar.value() == bar.maximum()
    view.deleteLater()


def test_reasoning_starts_a_new_block_after_answer(_qapp):
    view = ChatView()
    view.begin_reasoning()
    view.append_reasoning_delta("第一轮")
    view.end_reasoning()
    view.begin_assistant()
    view.append_assistant_delta("答案")
    view.end_assistant()

    second = view.begin_reasoning()
    view.append_reasoning_delta("第二轮")
    assert second.text == "第二轮"
    view.deleteLater()


def test_late_reasoning_does_not_split_the_answer(_qapp):
    view = ChatView()
    first = view.begin_reasoning()
    view.append_reasoning_delta("先想")
    view.append_assistant_delta("我先")

    # Some providers interleave one more reasoning delta after the answer
    # starts.  It belongs to the first block and must not finalise "我先" as a
    # separate message.
    assert view.begin_reasoning() is first
    view.append_reasoning_delta("再确认")
    view.append_assistant_delta("按最常见理解建模")
    view.end_reasoning()
    view.end_assistant("我先按最常见理解建模")

    rows = []
    for index in range(view.messages_layout.count()):
        host = view.messages_layout.itemAt(index).widget()
        content = getattr(host, "content", None)
        if isinstance(content, (AssistantMessageView, ReasoningRow)):
            rows.append(content)
    assert [type(row) for row in rows] == [ReasoningRow, AssistantMessageView]
    assert rows[0].text == "先想再确认"
    assert rows[1].text() == "我先按最常见理解建模"
    assert view._answer_reasoning_row is None
    view.deleteLater()