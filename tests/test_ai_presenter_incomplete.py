# -*- coding: utf-8 -*-
"""Presenter projection of the completion contract onto the chat panel."""
from __future__ import annotations

from types import SimpleNamespace

from cq_editor.agent.events import EventType
from cq_editor.widgets.ai_presenter_events import PresenterEventMixin


class _Chat:
    def __init__(self):
        self.notices = []
        self.ended = 0

    def end_reasoning(self):
        return None

    def end_assistant(self, text=None):
        self.ended += 1

    def append_notice(self, text, kind):
        self.notices.append((text, kind))


class _Panel:
    def __init__(self):
        self.chat_view = _Chat()
        self.busy = []
        self.working = 0
        self.status = []
        self.plans = []

    def set_busy(self, value):
        self.busy.append(value)

    def end_working(self):
        self.working += 1

    def set_status(self, state, text):
        self.status.append((state, text))

    def set_plan(self, plan, running=False):
        self.plans.append(running)


class _Presenter(PresenterEventMixin):
    def __init__(self):
        self._shutdown = False
        self.panel = _Panel()
        self.controller = SimpleNamespace(session=SimpleNamespace(plan=[]))
        self.states = []

    def _emit_run_state(self, state):
        self.states.append(state)


def _event(kind, **data):
    return SimpleNamespace(type=kind, data=data)


def test_run_incomplete_ends_with_a_warning_not_a_green_success():
    presenter = _Presenter()
    presenter._on_event(
        _event(
            EventType.RUN_INCOMPLETE,
            message="任务未完成：独立几何检查未通过。",
        )
    )
    assert presenter.panel.busy[-1] is False
    assert presenter.panel.status[-1] == ("ready", "未完成")
    assert presenter.panel.chat_view.notices == [
        ("任务未完成：独立几何检查未通过。", "warning")
    ]
    assert presenter.panel.chat_view.ended == 1
    assert presenter.states == ["incomplete"]


def test_completion_incomplete_keeps_the_run_busy():
    presenter = _Presenter()
    presenter._on_event(
        _event(
            EventType.COMPLETION_INCOMPLETE,
            message="任务未完成：用户约束未验收。",
            continuing=True,
        )
    )
    assert presenter.panel.status[-1] == ("busy", "未完成，继续修复…")
    assert presenter.panel.chat_view.notices == [
        ("任务未完成：用户约束未验收。", "warning")
    ]
    # The run is still going: no terminal state and no busy reset.
    assert presenter.panel.busy == []
    assert presenter.states == []


def test_completed_modification_shows_the_three_verdicts_separately():
    presenter = _Presenter()
    notice = "任务完成 · 生成成功 · 几何通过 · 用户约束通过"
    presenter._on_event(_event(EventType.RUN_COMPLETED, notice=notice))
    assert presenter.panel.chat_view.notices == [(notice, "success")]
    assert presenter.panel.status[-1] == ("ready", "就绪")
    assert presenter.states == ["completed"]


def test_resumable_pause_is_rendered_as_paused_instead_of_error():
    presenter = _Presenter()
    presenter._on_event(_event(EventType.RUN_FAILED, paused=True, error="发送「继续」"))
    assert presenter.panel.busy == [False]
    assert presenter.panel.status[-1] == ("ready", "已暂停（可继续）")
    assert presenter.panel.chat_view.notices == [("发送「继续」", "warning")]
    assert presenter.states == ["paused"]
    assert presenter.panel.busy[-1] is False


def test_plain_completed_run_does_not_add_a_notice():
    presenter = _Presenter()
    presenter._on_event(_event(EventType.RUN_COMPLETED, notice=""))
    assert presenter.panel.chat_view.notices == []
    assert presenter.states == ["completed"]
