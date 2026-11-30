# -*- coding: utf-8 -*-
"""Smoke tests for the automations store, schedule rules and the page."""

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from cq_editor.automations import (  # noqa: E402
    KIND_DAILY,
    KIND_INTERVAL,
    KIND_WEEKLY,
    AutomationStore,
    Schedule,
)

_APP = None


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    yield _APP


def test_schedule_describes_and_advances():
    daily = Schedule(kind=KIND_DAILY, time="09:30")
    assert daily.describe() == "每天 09:30"
    assert daily.next_run(time.time()) > time.time()

    weekly = Schedule(kind=KIND_WEEKLY, time="18:00", weekdays=[4])
    assert "周五" in weekly.describe()

    interval = Schedule(kind=KIND_INTERVAL, minutes=15)
    assert interval.describe() == "每 15 分钟"
    assert interval.next_run(1000.0) == 1000.0 + 900.0


def test_store_roundtrip_and_run_history(tmp_path):
    path = tmp_path / "automations.json"
    store = AutomationStore(path)
    record = store.create("夜间导出", "导出全部模型", Schedule(time="23:00"), "proj_1", "设计")
    assert record.next_run_at > 0
    record.add_run("completed")
    store.save_record(record)

    reloaded = AutomationStore(path)
    assert len(reloaded.automations) == 1
    saved = reloaded.automations[0]
    assert saved.title == "夜间导出"
    assert saved.run_count == 1
    assert saved.runs[0]["status"] == "completed"
    assert saved.workspace_name == "设计"


def test_due_automation_records_only_the_corresponding_run(_qapp, tmp_path, monkeypatch):
    from types import SimpleNamespace as NS

    from PySide6.QtCore import QObject, Signal

    from cq_editor.agent.events import AgentEvent, EventType
    from cq_editor.pages import automation_runner

    store = AutomationStore(tmp_path / "automations.json")
    record = store.create("Check", "Inspect geometry", Schedule(), "target")
    first = NS(project_id="other", path=str(tmp_path / "other"), name="Same name")
    target = NS(project_id="target", path=str(tmp_path), name=first.name)
    sidebar = NS(
        project_store={"other": first, "target": target},
        selected_project_record=lambda: first, active_task_id="",
    )
    opened = []

    def add_task(sidebar, name, **values):
        opened.append(values["workspace_id"])
        return "new task"

    monkeypatch.setattr(automation_runner, "add_task", add_task)
    monkeypatch.setattr(automation_runner, "activate_item", lambda *args: True)
    monkeypatch.setattr(automation_runner, "blank_workspace", lambda win: None)

    class Controller(QObject):
        eventReceived = Signal(object)
        is_configured = True
        busy = False
        host = NS(workspace_root=lambda: target.path)

        def queue_items(self):
            return []

        def submit_task(self, text):
            return NS(session_id="session", command_id="command")

    host = QObject()
    host.main_window = NS(components={}, area_left=sidebar)
    host.automations_page = NS(reload=lambda: None)
    host._notify = lambda text: None
    runner = automation_runner.AutomationRunner(host, store, Controller(host))
    record.next_run_at = time.time() - 1
    runner.tick()
    assert opened == ["target"]
    assert record.runs[0]["status"] == "queued"
    runner.on_event(AgentEvent(EventType.RUN_STARTED, "run", 1, {"command_id": "command"}))
    assert record.runs[0]["status"] == "running"
    runner.on_event(AgentEvent(EventType.RUN_COMPLETED, "other_run", 2))
    assert record.runs[0]["status"] == "running"
    runner.on_event(AgentEvent(EventType.RUN_INCOMPLETE, "run", 3, {"message": "Missing dimensions"}))
    saved = AutomationStore(store.path).get(record.automation_id)
    assert saved.run_count == 1
    assert saved.runs[0]["agent_run_id"] == "run"
    assert saved.runs[0]["status"] == "incomplete"
    assert saved.runs[0]["detail"] == "Missing dimensions"
    assert saved.next_run_at > time.time()


def test_page_lists_creates_and_filters(_qapp, tmp_path):
    from cq_editor.pages import AutomationsPage

    store = AutomationStore(tmp_path / "automations.json")
    page = AutomationsPage(store, [])
    assert page.empty_state.isVisibleTo(page) is True
    assert page._cards == {}

    page.show_form(None)
    page.form_view.title_edit.setText("批量截图")
    page.form_view.prompt_edit.setPlainText("渲染四个标准视角")
    page.form_view._on_submit()

    assert len(store.automations) == 1
    assert len(page._cards) == 1
    assert page.form_view.isVisibleTo(page) is False

    page.set_status_filter("failed")
    assert len(page._cards) == 0
    assert page.empty_state.message.text() == "没有符合条件的任务"

    page.set_status_filter("active")
    assert len(page._cards) == 1
    page.deleteLater()


def test_template_prefills_a_new_record(_qapp, tmp_path):
    from cq_editor.pages import AutomationsPage

    store = AutomationStore(tmp_path / "automations.json")
    page = AutomationsPage(store, [])
    page.show_draft("模板标题", "模板指令", Schedule(time="08:00"))
    assert page.form_view.title_edit.text() == "模板标题"
    page.form_view._on_submit()
    assert len(store.automations) == 1
    assert store.automations[0].title == "模板标题"
    page.deleteLater()
