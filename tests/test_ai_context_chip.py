# -*- coding: utf-8 -*-
"""The composer chip follows the request projection, not the raw session."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from cq_editor.agent.events import EventType  # noqa: E402
from cq_editor.agent.session import AgentSession  # noqa: E402
from cq_editor.widgets.ai_context_chip import ContextStatsChip  # noqa: E402

_APP = None


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    yield _APP


class _Provider:
    context_window_tokens = 500_000


class _Config:
    provider = _Provider()


class _FakeController(QObject):
    eventReceived = Signal(object)
    sessionChanged = Signal(object)
    busyChanged = Signal(bool)

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.config = _Config()


def _stats(history=40_000, compacted=False):
    return {
        "system_chars": 1_000,
        "tool_chars": 8_000,
        "message_chars_after": history,
        "message_budget_chars": 60_000,
        "usage_prompt_tokens": 9_000,
        "compacted": compacted,
        "summarized_messages": 8 if compacted else 0,
        "cleared_tool_results": 2 if compacted else 0,
        "cleared_tool_snapshots": 0,
    }


def test_chip_shows_the_projection_instead_of_the_raw_session(_qapp):
    session = AgentSession()
    session.append_user("x" * 200_000)  # raw session is deliberately huge
    controller = _FakeController(session)
    chip = ContextStatsChip()
    chip.bind(controller)

    assert "显示会话原文" in chip.toolTip()
    chip.deleteLater()

    event = session.event_log.append(
        EventType.CONTEXT_USAGE, "run", stats=_stats(history=40_000)
    )
    controller.eventReceived.emit(event)

    # (1,000 + 8,000 + 40,000) / 4 = 12,250 tokens, not the 50,000 raw tokens.
    assert chip._used == 12_250
    assert chip.text() == "12.2k / 500k"
    assert "请求投影" in chip.toolTip()
    assert "上一条已完成请求实际输入：9,000 tokens" in chip.toolTip()
    chip.deleteLater()


def test_compaction_lowers_the_percentage(_qapp):
    session = AgentSession()
    controller = _FakeController(session)
    chip = ContextStatsChip()
    chip.bind(controller)
    first = session.event_log.append(
        EventType.CONTEXT_USAGE, "run", stats=_stats(history=100_000)
    )
    controller.eventReceived.emit(first)
    before = chip.text()

    second = session.event_log.append(
        EventType.CONTEXT_USAGE,
        "run",
        stats=_stats(history=4_000, compacted=True),
    )
    controller.eventReceived.emit(second)

    assert chip.text() != before
    assert "已压缩：8 条消息、2 个旧工具结果/脚本" in chip.toolTip()
    assert chip._used == 3_250  # (1,000 + 8,000 + 4,000) / 4
    chip.deleteLater()


def test_session_switch_drops_the_old_projection(_qapp):
    session = AgentSession()
    controller = _FakeController(session)
    chip = ContextStatsChip()
    chip.bind(controller)
    event = session.event_log.append(
        EventType.CONTEXT_USAGE, "run", stats=_stats()
    )
    controller.eventReceived.emit(event)
    assert "请求投影" in chip.toolTip()

    replacement = AgentSession()
    replacement.append_user("新会话")
    controller.session = replacement
    controller.sessionChanged.emit(replacement)

    assert "显示会话原文" in chip.toolTip()
    chip.deleteLater()


def test_measurement_is_bound_to_request_and_model(_qapp):
    from types import SimpleNamespace

    from cq_editor.agent.context_identity import context_model_key

    session = AgentSession()
    controller = _FakeController(session)
    provider = SimpleNamespace(model="large", base_url="http://model", context_window_tokens=500_000)
    controller.config = SimpleNamespace(provider=provider)
    chip = ContextStatsChip()
    chip.bind(controller)
    stats = {
        **_stats(),
        "request_id": "current",
        "model_key": context_model_key(provider),
        "context_window_tokens": 500_000,
    }
    controller.eventReceived.emit(
        session.event_log.append(EventType.CONTEXT_USAGE, "run", stats=stats)
    )
    controller.eventReceived.emit(session.event_log.append(
        EventType.CONTEXT_MEASURED, "run", request_id="older", input_tokens=20_000,
    ))
    assert "20,000 tokens" not in chip.toolTip()
    controller.eventReceived.emit(session.event_log.append(
        EventType.CONTEXT_MEASURED, "run", request_id="current", input_tokens=9_400,
    ))
    assert "本次请求实际输入：9,400 / 500,000 tokens" in chip.toolTip()
    assert chip.text() == "9.4k / 500k"
    reopened = ContextStatsChip()
    reopened.bind(controller)
    assert "本次请求实际输入：9,400 / 500,000 tokens" in reopened.toolTip()
    provider.model = "small"
    provider.context_window_tokens = 32_000
    chip.refresh()
    assert "显示会话原文" in chip.toolTip()
    assert "/" not in chip.text()
    chip.deleteLater()
    reopened.deleteLater()


def test_loaded_session_uses_its_last_projection(_qapp):
    session = AgentSession()
    session.event_log.append(
        EventType.CONTEXT_USAGE, "run", stats=_stats(history=8_000)
    )
    controller = _FakeController(session)
    chip = ContextStatsChip()

    chip.bind(controller)

    assert chip._used == 4_250  # (1,000 + 8,000 + 8,000) / 4
    assert "请求投影" in chip.toolTip()
    chip.deleteLater()
