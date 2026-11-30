# -*- coding: utf-8 -*-
"""Persistent model-state states: modified, failed, restored and accepted."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from cq_editor import main_window_model_status as wiring
from cq_editor.agent.model_status import build_model_status, status_tooltip
from cq_editor.agent.model_version import version_info
from cq_editor.agent.revisions import code_revision
from cq_editor.widgets.ai_cad_host_versions import ModelVersionMixin

CODE_A = "from build123d import *\npart = Box(10, 10, 5)\nshow_object(part)\n"
CODE_B = "from build123d import *\npart = Box(12, 10, 5)\nshow_object(part)\n"
CODE_C = "from build123d import *\npart = Box(8, 10, 5)\nshow_object(part)\n"


class _Signal:
    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def emit(self, *args):
        for slot in list(self.slots):
            slot(*args)


class _Debugger:
    def __init__(self):
        self.sigRendered = _Signal()


class _Editor:
    def __init__(self, text=""):
        self.text = text
        self.filename = ""
        self.textChanged = _Signal()

    def toPlainText(self):
        return self.text


class _Window:
    def __init__(self):
        self.statuses = []

    def update_model_status(self, status):
        self.statuses.append(status)


class _StatusHost(ModelVersionMixin):
    def __init__(self, text=""):
        self.editor = _Editor(text)
        self.debugger = _Debugger()
        self.window = _Window()
        self._init_model_version()

    def _component(self, name):
        return self.debugger if name == "debugger" else None

    @property
    def _editor(self):
        return self.editor


def _render(host, code):
    host.editor.text = code
    host.debugger.sigRendered.emit({})


def test_status_states_are_distinct_and_ordered():
    host = _StatusHost()
    assert host.model_status()["state"] == "never_run"

    _render(host, CODE_A)
    assert host.model_status()["state"] == "current"

    host.editor.text = CODE_B
    modified = host.model_status()
    assert modified["state"] == "script_modified"
    assert modified["tone"] == "warning"
    assert modified["script_revision"] == code_revision(CODE_B)
    assert modified["model_revision"] == code_revision(CODE_A)

    host.record_run_failure(code_revision(CODE_B), "ValueError: bad geometry")
    failed = host.model_status()
    assert failed["state"] == "run_failed"
    assert failed["tone"] == "error"
    assert "ValueError" in failed["detail"]

    # A restore without a rerun keeps the old canvas: restore wins over the
    # generic "script modified" label.
    _render(host, CODE_A)
    host.editor.text = CODE_C
    host.record_checkpoint_restore(code_revision(CODE_C), None, "cp-1")
    restored = host.model_status()
    assert restored["state"] == "checkpoint_restored"
    assert "未重跑" in restored["label"]
    assert "cp-1" in restored["detail"]

    # Resume the same restore with a successful rerun.
    _render(host, CODE_C)
    assert host.model_status()["state"] == "current"
    host.record_checkpoint_restore(code_revision(CODE_C), True, "cp-1")
    assert "已重跑" in host.model_status()["label"]

    current = host.model_version()
    host.record_acceptance(
        {
            "ok": True,
            "model_version": current,
            "summary": {"complete": True, "text": "壁厚：通过"},
        }
    )
    accepted = host.model_status()
    assert accepted["state"] == "accepted"
    assert accepted["tone"] == "ok"
    assert "壁厚：通过" in accepted["detail"]

    # Editing after acceptance invalidates the accepted revision.
    host.editor.text = CODE_B
    assert host.model_status()["state"] == "script_modified"

    states = [item["state"] for item in host.window.statuses]
    # Manual edits are detected by the window's textChanged refresh rather
    # than by a host event, so the push stream covers the event-driven states.
    for state in ("current", "run_failed", "checkpoint_restored", "accepted"):
        assert state in states


def test_restore_rerun_failure_is_shown_as_both_restore_and_error():
    host = _StatusHost(CODE_A)
    _render(host, CODE_A)
    host.editor.text = CODE_B
    host.record_checkpoint_restore(code_revision(CODE_B), None, "cp-2")
    host.record_run_failure(code_revision(CODE_B), "RuntimeError: rerun failed")
    status = host.model_status()
    assert status["state"] == "checkpoint_restored"
    assert status["tone"] == "error"
    assert "重跑失败" in status["label"]
    assert status["restored"] is True


def test_acceptance_for_a_stale_revision_is_not_accepted():
    host = _StatusHost(CODE_A)
    _render(host, CODE_A)
    old = host.model_version()
    host.editor.text = CODE_B
    host.record_acceptance(
        {"ok": True, "model_version": old, "summary": {"complete": True, "text": "x"}}
    )
    status = host.model_status()
    assert status["state"] == "script_modified"
    assert status["accepted"] is False


def test_acceptance_records_the_target_part_for_the_delivery_dialog():
    host = _StatusHost(CODE_A)
    _render(host, CODE_A)
    host.record_acceptance(
        {
            "ok": False,
            "model_version": host.model_version(),
            "summary": {"complete": True, "text": "plate 总长：未通过"},
            "acceptance": {
                "ok": False,
                "failed": 1,
                "unchecked": 0,
                "total": 1,
                "criteria": [
                    {
                        "kind": "object_size",
                        "label": "plate 总长 X=10",
                        "status": "failed",
                        "target": 10,
                        "actual": 12,
                        "tolerance": 0.1,
                        "criterion": {
                            "kind": "object_size",
                            "object": "plate",
                            "axis": 0,
                            "value": 10,
                            "tolerance": 0.1,
                        },
                    }
                ],
            },
        }
    )
    delivery = host.model_status()["delivery"]
    assert delivery["state"] == "failed"
    assert delivery["rows"][0]["object"] == "plate"
    assert delivery["rows"][0]["deviation"] == pytest.approx(2.0)


def test_delivery_shows_design_requirements_without_evidence():
    host = _StatusHost(CODE_A)
    _render(host, CODE_A)
    host.record_acceptance({
        "ok": False,
        "model_version": host.model_version(),
        "acceptance": {"unchecked": 0, "total": 0},
        "summary": {
            "complete": False,
            "unchecked": 1,
            "unchecked_criteria": [{
                "label": "X 向长", "status": "not_checked", "object": "plate",
                "target": 60.0, "tolerance": 0.1,
            }],
        },
    })
    delivery = host.model_status()["delivery"]
    assert delivery["state"] == "unchecked"
    assert delivery["unchecked"] == delivery["total"] == 1
    assert delivery["rows"][0]["target"] == 60.0
    assert delivery["rows"][0]["object"] == "plate"


def test_tooltip_carries_versions_and_the_acceptance_summary():
    version = version_info(code_revision(CODE_A), code_revision(CODE_A), 2, 1.0)
    status = build_model_status(
        version,
        accepted={
            "revision": code_revision(CODE_A),
            "accepted": True,
            "summary": "2 个 Ø6 通孔：通过；孔距：未检查（未检查不等于符合要求）",
        },
    )
    tip = status_tooltip(status)
    assert "模型状态：模型已验收" in tip
    assert "脚本版本：" + code_revision(CODE_A)[:8] in tip
    assert "成功运行：2 次" in tip
    assert "孔距：未检查" in tip


class _Badge:
    def __init__(self):
        self.status = None

    def set_status(self, status):
        self.status = status


def test_window_wiring_refreshes_the_badge_on_manual_edit():
    host = _StatusHost(CODE_A)
    _render(host, CODE_A)
    badge = _Badge()
    win = SimpleNamespace(
        components={"editor": host.editor},
        model_status_badge=badge,
        area_bottom_right=SimpleNamespace(
            presenter=SimpleNamespace(
                controller=SimpleNamespace(host=host)
            )
        ),
    )
    wiring.prepare(win)
    assert badge.status["state"] == "current"

    host.editor.text = CODE_B
    host.editor.textChanged.emit()
    assert badge.status["state"] == "script_modified"
    assert badge.status["tone"] == "warning"
