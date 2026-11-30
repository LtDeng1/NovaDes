# -*- coding: utf-8 -*-
"""Widget tests for the task-plan card and the prompt queue panel."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from cq_editor.agent.plan import PlanStep  # noqa: E402
from cq_editor.widgets.ai_plan_panel import PlanPanel  # noqa: E402
from cq_editor.widgets.ai_queue_panel import QueuePanel  # noqa: E402

_APP = None


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    yield _APP


def _steps():
    return [
        PlanStep("a", "读取当前脚本", "completed"),
        PlanStep("b", "生成法兰特征", "in_progress"),
        PlanStep("c", "导出 STEP", "pending"),
    ]


# ----------------------------------------------------------------------
# Plan panel
# ----------------------------------------------------------------------
def test_plan_panel_hidden_without_plan(_qapp):
    panel = PlanPanel()
    panel.set_plan([], running=False)
    assert panel.isHidden() is True


def test_plan_panel_summarises_active_step(_qapp):
    panel = PlanPanel()
    panel.set_plan(_steps(), running=True)
    assert panel.isHidden() is False
    assert panel.count_label.text() == "1/3"
    assert panel.title_label.full_text() == "生成法兰特征"
    assert panel.expanded is False
    assert panel.body.isHidden() is True


def test_plan_panel_expands_with_unfinished_steps(_qapp):
    panel = PlanPanel()
    panel.set_plan(_steps())
    panel.btn_toggle.setChecked(True)
    assert panel.body.isHidden() is False
    # A completed step is dropped: the card shows what is left to do.
    texts = [
        label.text()
        for label in panel.step_list.findChildren(QLabel, "chat_plan_text")
    ]
    assert texts == ["生成法兰特征", "导出 STEP"]


def test_plan_panel_hides_once_every_step_is_done(_qapp):
    panel = PlanPanel()
    panel.set_plan(_steps(), running=True)
    assert panel.isHidden() is False

    done = [PlanStep(step.id, step.title, "completed") for step in _steps()]
    panel.set_plan(done, running=False)
    assert panel.isHidden() is True


def test_plan_panel_stops_spinning_when_run_ends(_qapp):
    panel = PlanPanel()
    panel.set_plan(_steps(), running=True)
    assert panel._timer.isActive() is True

    panel.set_running(False)
    assert panel._timer.isActive() is False


# ----------------------------------------------------------------------
# Queue panel
# ----------------------------------------------------------------------
def _items():
    return [
        {"id": "q1", "text": "再做一个倒角", "status": "queued"},
        {"id": "q2", "text": "导出 STEP", "status": "queued"},
    ]


def test_queue_panel_lists_items(_qapp):
    panel = QueuePanel()
    assert panel.isHidden() is True
    panel.set_items(_items())
    assert panel.isHidden() is False
    assert len(panel.rows()) == 2
    assert panel.rows()[0].text_label.text() == "再做一个倒角"
    assert panel.banner.isHidden() is True


def test_queue_panel_paused_banner_and_resume(_qapp):
    panel = QueuePanel()
    resumed = []
    panel.resumeRequested.connect(lambda: resumed.append(True))
    panel.set_items(_items(), auto_drain=False, pause_reason="stopped")
    assert panel.banner.isHidden() is False
    assert "已停止" in panel.banner_label.text()
    # Reordering and send-now are disabled while the queue is paused.
    assert panel.rows()[0].btn_send.isEnabled() is False

    panel.btn_resume.click()
    assert resumed == [True]


def test_queue_panel_row_actions_emit_ids(_qapp):
    panel = QueuePanel()
    sent, removed, edited = [], [], []
    panel.sendNow.connect(sent.append)
    panel.removeRequested.connect(removed.append)
    panel.editRequested.connect(edited.append)
    panel.set_items(_items())

    row = panel.rows()[1]
    row.btn_send.click()
    row.btn_remove.click()
    row.btn_edit.click()
    assert sent == ["q2"]
    assert removed == ["q2"]
    assert edited == ["q2"]


def test_queue_panel_empties_when_queue_drains(_qapp):
    panel = QueuePanel()
    panel.set_items(_items())
    panel.set_items([])
    assert panel.isHidden() is True
    assert panel.rows() == []


def test_emptying_rows_does_not_leave_deferred_deletes_for_a_dead_panel(_qapp):
    """Rows scheduled with ``deleteLater`` outlive a panel destroyed before
    the event loop runs.  The stray delete event then crashes when a later
    event loop processes it (an access violation).  Rows are detached first,
    so nothing is left to fire against freed memory."""
    from PySide6.QtCore import QCoreApplication, QEvent

    panel = QueuePanel()
    panel.set_items(_items())
    panel.set_items([])
    del panel
    # What any later event loop would do, including in the real app's tests.
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
