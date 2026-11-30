# -*- coding: utf-8 -*-
"""Delivery status: generated / accepted / out-of-tolerance, plus its dialog."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from cq_editor.agent.delivery_status import (
    acceptance_rows,
    build_delivery_status,
    delivery_tooltip,
    display_value,
)
from cq_editor.agent.model_status import build_model_status
from cq_editor.agent.model_version import version_info

VERSION = version_info("model-a", "model-a", 2, 1.0)


def _criterion(status, target=60.0, actual=60.0, label="板长（参数 length）"):
    return {
        "kind": "object_size",
        "label": label,
        "status": status,
        "target": target,
        "actual": actual,
        "tolerance": 0.1,
        "origin": {"parameter": "length", "object": "plate"},
        "detail": "plate 的 x 向尺寸。",
    }


def _accepted(**overrides):
    payload = {
        "revision": "model-a",
        "accepted": True,
        "summary": "板长：通过；孔径：通过",
        "criteria": [
            _criterion("passed"),
            _criterion("passed", target=6.0, actual=6.0, label="孔径"),
        ],
        "failed": 0,
        "unchecked": 0,
        "total": 2,
    }
    payload.update(overrides)
    return payload


def test_no_verified_model_is_not_generated():
    status = build_delivery_status(version_info("", "", 0))
    assert status["state"] == "not_generated"
    assert status["label"] == "尚未生成"
    assert status["tone"] == "neutral"
    assert status["total"] == 0


def test_rendered_model_without_acceptance_is_pending():
    status = build_delivery_status(VERSION)
    assert status["state"] == "pending"
    assert status["label"] == "已生成，待验收"
    assert status["tone"] == "warning"
    assert "还没有本次验收记录" in status["detail"]


def test_passing_acceptance_for_the_current_model_is_accepted():
    status = build_delivery_status(VERSION, _accepted())
    assert status["state"] == "accepted"
    assert status["label"] == "验收通过"
    assert status["tone"] == "ok"
    assert status["stale"] is False
    assert status["total"] == 2
    assert "已通过 2 项验收" in status["detail"]


def test_failed_acceptance_reports_count_and_measurable_rows():
    accepted = _accepted(
        accepted=False,
        failed=2,
        total=2,
        criteria=[
            _criterion("failed", actual=60.2),
            _criterion("failed", target=6.0, actual=6.4, label="孔径"),
        ],
        summary="板长：未通过；孔径：未通过",
    )
    status = build_delivery_status(VERSION, accepted)
    assert status["state"] == "failed"
    assert status["label"] == "有 2 项超差"
    assert status["tone"] == "error"
    rows = acceptance_rows(accepted)
    assert rows[0]["object"] == "plate"
    assert rows[0]["parameter"] == "length"
    assert rows[0]["target"] == 60.0
    assert rows[0]["actual"] == 60.2
    assert rows[0]["deviation"] == pytest.approx(0.2)
    assert rows[0]["tolerance"] == 0.1
    assert rows[1]["status_label"] == "超差"


def test_unchecked_criteria_never_look_accepted():
    accepted = _accepted(
        accepted=False,
        failed=0,
        unchecked=1,
        total=2,
        criteria=[
            _criterion("passed"),
            _criterion("not_checked", target=None, actual=None, label="孔距"),
        ],
    )
    status = build_delivery_status(VERSION, accepted)
    assert status["state"] == "unchecked"
    assert status["label"] == "有 1 项未检查"
    assert "未检查不等于符合要求" in status["detail"]


def test_rejected_acceptance_without_itemised_failures_is_not_green():
    accepted = _accepted(
        accepted=False,
        failed=0,
        unchecked=0,
        total=1,
        criteria=[],
        error="geometry_report_truncated",
    )
    status = build_delivery_status(VERSION, accepted)
    assert status["state"] == "failed"
    assert status["label"] == "验收未通过"
    assert "geometry_report_truncated" in status["detail"]


def test_acceptance_bound_to_an_old_revision_turns_pending():
    status = build_delivery_status(VERSION, _accepted(revision="model-old"))
    assert status["state"] == "pending"
    assert status["stale"] is True
    assert "上次验收绑定 revision" in status["detail"]


def test_script_edit_after_generation_turns_pending():
    current = version_info("script-b", "model-a", 2, 1.0)
    status = build_delivery_status(current, _accepted())
    assert status["state"] == "pending"
    assert "尚未重新生成" in status["detail"]


def test_model_status_carries_delivery_and_tooltip_has_versions():
    status = build_model_status(VERSION, accepted=_accepted())
    delivery = status["delivery"]
    assert delivery["state"] == "accepted"
    tip = delivery_tooltip(delivery)
    assert "交付状态：验收通过" in tip
    assert "模型版本 model-a" in tip
    assert "验收摘要：板长：通过" in tip
    assert display_value(60.12345) == "60.12345"
    assert display_value(None) == "-"


pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QTableWidget  # noqa: E402

from cq_editor.widgets.model_delivery_dialog import (  # noqa: E402
    DeliveryStatusDialog,
)
from cq_editor.widgets.model_status_badge import DeliveryStatusBadge  # noqa: E402

_APP = None


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    yield _APP


def test_badge_shows_the_delivery_label_and_tone():
    accepted = _accepted(accepted=False, failed=2, total=2,
                         criteria=[_criterion("failed", actual=60.2)])
    status = build_model_status(VERSION, accepted=accepted)
    badge = DeliveryStatusBadge()
    badge.set_status(status)
    assert badge.text() == "交付 · 有 2 项超差"
    assert badge.property("tone") == "error"
    assert "模型版本 model-a" in badge.toolTip()


def test_clicking_the_badge_emits_and_opens_the_detail(monkeypatch):
    opened = {}
    monkeypatch.setattr(
        "cq_editor.widgets.model_delivery_dialog.show_delivery_dialog",
        lambda parent, status: opened.update(status=status),
    )
    badge = DeliveryStatusBadge()
    badge.set_status(build_model_status(VERSION, accepted=_accepted()))
    badge.resize(200, 30)
    badge.show()
    clicks = []
    badge.clicked.connect(lambda: clicks.append(True))
    QTest.mouseClick(badge, Qt.MouseButton.LeftButton)
    assert clicks == [True]
    assert opened["status"]["delivery"]["state"] == "accepted"


def test_dialog_renders_target_part_target_actual_and_tolerance():
    accepted = _accepted(accepted=False, failed=2, total=2,
                         criteria=[_criterion("failed", actual=60.2)])
    dialog = DeliveryStatusDialog(build_model_status(VERSION, accepted=accepted))
    table = dialog.findChild(QTableWidget)
    assert table is not None
    assert table.rowCount() == 1
    assert table.columnCount() == 7
    values = [table.item(0, column).text() for column in range(7)]
    assert values[0] == "板长（参数 length）"
    assert values[1] == "plate"
    assert values[2] == "超差"
    assert values[3] == "60"
    assert values[4] == "60.2"
    assert values[5] == "0.2"
    assert values[6] == "0.1"