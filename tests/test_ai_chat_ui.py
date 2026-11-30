# -*- coding: utf-8 -*-
"""Smoke tests for the ZCode-style AI conversation panel."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QFrame, QLabel  # noqa: E402

from cq_editor.widgets.ai_agent_presenter import AgentPresenter  # noqa: E402
from cq_editor.widgets.ai_assistant_panel import AIAssistantPanel  # noqa: E402
from cq_editor.widgets.ai_chat_view import ChatView  # noqa: E402
from cq_editor.widgets.ai_input_card import AIInputCard  # noqa: E402

_APP = None


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    yield _APP


def test_message_stream_and_streaming(_qapp):
    view = ChatView()
    view.append_message("画一个 M8 法兰盘", True)

    bubbles = view.findChildren(QLabel, "chat_bubble")
    assert len(bubbles) == 1
    assert bubbles[0].property("role") == "user"
    assert bubbles[0].text() == "画一个 M8 法兰盘"
    assert view.empty_state.isHidden() is True

    view.begin_assistant()
    view.append_assistant_delta("先读取")
    view.append_assistant_delta("当前脚本。")
    texts = view.findChildren(QLabel, "chat_text")
    # Assistant answers render as Markdown, so the label holds rich text; the
    # row keeps the source string for copying.
    assert "先读取当前脚本。" in texts[-1].text()
    assert view._stream_view.text() == "先读取当前脚本。"
    view.end_assistant()

    row = view.append_message("完成。", False)
    assert row.actions.btn_copy.isHidden() is True
    row.actions.reveal(True)
    assert row.actions.btn_copy.isHidden() is False
    row.actions._copy()
    assert row.actions.btn_copy.toolTip() == "已复制"
    view.deleteLater()


def test_tool_rows_and_detail(_qapp):
    view = ChatView()
    row = view.append_tool_event(
        "call-1", "write_and_run", "running", headline="24 行 · 法兰"
    )
    assert row.status_label.text() == "执行中…"
    assert row.status_label.property("state") == "running"
    assert row.title_label.full_text() == "写入并运行脚本 · 24 行 · 法兰"
    assert row.detail_view.isHidden() is True
    assert row.btn_detail.isHidden() is True

    updated = view.append_tool_event(
        "call-1", "write_and_run", "done", content='{"ok": true}'
    )
    assert updated is row
    assert row.status_label.text() == "完成"
    assert row.btn_detail.isHidden() is False
    assert '"ok": true' in row.detail_view.toPlainText()

    row.btn_detail.setChecked(True)
    assert row.detail_view.isHidden() is False
    assert row.btn_detail.icon().isNull() is False
    view.deleteLater()


def test_error_tool_row_auto_expands(_qapp):
    view = ChatView()
    row = view.append_tool_event("call-2", "write_code", "error", content="boom")
    assert row.status_label.property("state") == "error"
    assert row.detail_view.isHidden() is False
    view.deleteLater()


def test_notice_and_clear(_qapp):
    view = ChatView()
    view.append_notice("运行失败", "error")
    notices = view.findChildren(QFrame, "chat_notice")
    assert len(notices) == 1
    assert notices[0].property("kind") == "error"

    view.clear_messages()
    assert view.empty_state.isHidden() is False
    # 1 = welcome state, 1 = trailing stretch that keeps rows top-aligned.
    assert view.messages_layout.count() == 2
    assert view._tool_rows == {}
    view.deleteLater()


def test_task_chat_reset_discards_timeline_draft_and_late_events(_qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QWidget

    from cq_editor.agent.events import AgentEvent, EventType

    monkeypatch.setenv("NOVADES_AGENT_HOME", str(tmp_path / "agent"))
    window = QWidget()
    window.components = {}
    panel = AIAssistantPanel(window)
    controller = panel.presenter.controller
    try:
        previous = controller.session
        panel.chat_view.append_message("旧任务", True)
        panel.chat_view.begin_reasoning().append_text("旧思考")
        panel.text_input.setPlainText("旧草稿")
        panel.last_error_context = {"summary": "旧错误"}
        controller._forward_event(AgentEvent(
            EventType.ASSISTANT_DELTA, "old", 1, {"text": "迟到的旧回答"},
        ))

        assert panel.clear_chat(blank_document=True, workspace=str(tmp_path))
        _qapp.processEvents()
        assert controller.session is not previous
        assert controller.session.target_document == "__untitled__"
        assert panel.chat_view.messages_layout.count() == 2
        assert panel.chat_view._reasoning_row is None
        assert panel.text_input.toPlainText() == ""
        assert panel.last_error_context is None
    finally:
        panel.presenter.shutdown()
        window.deleteLater()


def test_composer_busy_and_send_state(_qapp):
    card = AIInputCard()
    assert card.btn_send.property("active") is False
    card.text_input.setPlainText("做一个盒子")
    assert card.btn_send.property("active") is True

    card.set_busy(True)
    assert card.btn_send.toolTip() == "停止生成 (Esc)"
    assert card.btn_send.property("active") is True
    assert card.btn_model.isEnabled()
    assert card.btn_confirm.isEnabled()

    card.set_busy(False)
    card.text_input.clear()
    assert card.btn_send.property("active") is False
    assert card.btn_send.toolTip().startswith("发送指令")
    assert card.text_input.height() >= 56
    card.deleteLater()


def test_model_settings_can_be_saved_during_a_run(_qapp, monkeypatch):
    from types import SimpleNamespace
    from PySide6.QtWidgets import QDialog

    from cq_editor.widgets import ai_agent_presenter

    class Controller:
        busy = True
        config = "current"
        config_store = object()

        def apply_config(self, config):
            self.config = config

    class Dialog:
        result_config = "next"

        def __init__(self, panel, config, store, preset_key=None):
            assert config == "current"

        def exec(self):
            return QDialog.Accepted

    notices = []
    monkeypatch.setattr(ai_agent_presenter, "AgentSettingsDialog", Dialog)
    presenter = SimpleNamespace(
        controller=Controller(),
        panel=SimpleNamespace(
            chat_view=SimpleNamespace(append_notice=lambda text, kind: notices.append(text))
        ),
        _sync_model_label=lambda: None,
    )
    presenter._show_config_activation = lambda: AgentPresenter._show_config_activation(presenter)
    assert AgentPresenter.open_settings(presenter)
    assert presenter.controller.config == "next"
    assert "下一项任务开始时生效" in notices[0]


def test_call_headline_omits_tool_label():
    details = AgentPresenter._call_headline(
        {
            "name": "write_and_run",
            "arguments": {"code": "a\nb", "summary": "法兰盘"},
        }
    )
    assert details == "2 行 · 法兰盘"
    export = AgentPresenter._call_headline(
        {"name": "export_model", "arguments": {"format": "step", "path": "out/x.step"}}
    )
    assert export == "STEP → out/x.step"


def test_panel_header_and_collapse(_qapp):
    panel = AIAssistantPanel(main_window=None)
    assert panel.title_label.text() == "AI 助手"
    assert panel.chat_view is not None
    assert panel.card is not None

    panel.toggle_collapse()
    assert panel.is_collapsed is True
    assert panel.header_bar.isHidden() is True
    assert panel.content_widget.isHidden() is True

    panel.toggle_collapse()
    assert panel.content_widget.isHidden() is False
    panel.apply_theme("Light")
    panel.apply_theme("Dark")
    panel.deleteLater()


def test_jump_button_follows_scroll_position(_qapp):
    view = ChatView()
    view.resize(320, 200)
    view.show()
    for index in range(120):
        view.append_message("消息 {}".format(index), True)
    # Layout settles over two event turns (the deferred scroll-to-bottom runs
    # after the rows are polished), so let both pass before measuring.
    _qapp.processEvents()
    _qapp.processEvents()

    bar = view.scroll.verticalScrollBar()
    assert bar.maximum() > 0
    # The deferred scroll-to-bottom can run before the layout knows the new
    # maximum, so the test pins the position instead of trusting it.
    bar.setValue(bar.maximum())
    view.jump_button.sync()
    assert view.jump_button.isHidden() is True

    bar.setValue(0)
    view.jump_button.sync()
    assert view.jump_button.isHidden() is False

    view.jump_button._jump()
    assert bar.value() == bar.maximum()
    view.hide()
    view.deleteLater()


def test_working_clock_text_and_reset(_qapp):
    panel = AIAssistantPanel(main_window=None)
    panel.begin_working()
    assert panel.card.working_label.isHidden() is False
    assert panel.card.working_label.text().startswith("工作中 ")
    assert panel.working_seconds() >= 1

    panel.end_working()
    assert panel.card.working_label.isHidden() is True
    assert panel.working_seconds() == 0
    panel.deleteLater()
