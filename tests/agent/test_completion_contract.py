# -*- coding: utf-8 -*-
"""Unit tests for the completion contract: tracker evidence and verdicts."""
from __future__ import annotations

import json

from cq_editor.agent.completion import (
    CompletionTracker,
    completed_line,
    completion_nudge,
    evaluate_completion,
)
from cq_editor.agent.contracts import ToolResult

REV = "rev-1"
CONTEXT = {"revision": REV, "last_success_revision": REV}
DIMS = {"dimensions": [{"label": "长", "value": "10", "unit": "mm"}]}
COMPLETE_NOTICE = "任务完成 · 生成成功 · 几何通过 · 用户约束通过"


def _version(current: bool = True, verified: bool = True) -> dict:
    return {
        "script_revision": REV if current else "rev-2",
        "model_revision": REV,
        "model_current": current,
        "version_verified": verified,
    }


def _observe(tracker, name, payload, is_error=False, cancelled=False):
    tracker.observe(
        name,
        ToolResult(
            call_id="call",
            name=name,
            content=json.dumps(payload, ensure_ascii=False),
            is_error=is_error,
            cancelled=cancelled,
        ),
    )


def _modified(tracker, revision=REV):
    _observe(tracker, "write_and_run", {"ok": True, "revision": revision})


def _geometry(tracker, version=None, findings=None):
    _observe(
        tracker,
        "check_geometry",
        {
            "ok": True,
            "objects": [{"name": "part"}],
            "has_findings": findings or [],
            "errors": [],
            "truncated": False,
            "model_version": version or _version(),
        },
    )


def _acceptance(tracker, ok=True, version=None, totals=None, stale=False):
    payload = {
        "ok": ok,
        "acceptance": {"ok": ok, "total": 2, "passed": 2 if ok else 1},
        "totals": totals if totals is not None else {"valid": 1},
        "truncated": False,
        "model_version": version or _version(),
    }
    if stale:
        payload["stale_model"] = True
    _observe(tracker, "check_acceptance", payload, is_error=not ok)


# ----------------------------------------------------------------------
# Exemptions
# ----------------------------------------------------------------------
def test_chat_only_run_is_exempt_but_statuses_stay_visible():
    report = evaluate_completion(CompletionTracker(), CONTEXT, DIMS)
    assert report["required"] is False
    assert report["ok"] is True
    assert report["generation"]["state"] == "not_required"
    assert report["geometry"]["state"] == "not_required"
    # The user's dimensions still show up as unverified, but they do not gate
    # a run that never changed the model.
    assert report["constraints"]["state"] == "not_checked"
    assert report["missing"] == []
    assert report["notice"] == ""
    assert report["message"] == ""


def test_denied_write_is_not_a_modification():
    tracker = CompletionTracker()
    _observe(
        tracker,
        "write_code",
        {"ok": False, "error": "denied", "message": "用户拒绝该操作"},
    )
    assert tracker.modified is False
    assert evaluate_completion(tracker, CONTEXT, DIMS)["required"] is False


def test_write_that_did_not_change_the_script_is_not_a_modification():
    tracker = CompletionTracker()
    _observe(tracker, "write_code", {"ok": True, "changed": False})
    assert tracker.modified is False


# ----------------------------------------------------------------------
# Passing path
# ----------------------------------------------------------------------
def test_run_geometry_and_acceptance_are_three_separate_passes():
    tracker = CompletionTracker()
    _modified(tracker)
    _geometry(tracker)
    _acceptance(tracker)
    report = evaluate_completion(tracker, CONTEXT, DIMS)
    assert report["required"] is True
    assert report["ok"] is True
    assert report["generation"]["state"] == "passed"
    assert report["geometry"]["state"] == "passed"
    assert report["constraints"]["state"] == "passed"
    assert report["geometry"]["source"] == "check_geometry"
    assert report["missing"] == []
    assert report["notice"] == COMPLETE_NOTICE
    assert completed_line(
        report["generation"], report["geometry"], report["constraints"]
    ) == COMPLETE_NOTICE


def test_acceptance_totals_supply_geometry_when_no_check_was_run():
    tracker = CompletionTracker()
    _modified(tracker)
    _acceptance(tracker)
    report = evaluate_completion(tracker, CONTEXT, DIMS)
    assert report["geometry"]["state"] == "passed"
    assert report["geometry"]["source"] == "check_acceptance"
    assert report["ok"] is True


# ----------------------------------------------------------------------
# Failing / stale paths
# ----------------------------------------------------------------------
def test_failed_acceptance_keeps_geometry_pass_and_blocks_completion():
    tracker = CompletionTracker()
    _modified(tracker)
    _geometry(tracker)
    _acceptance(tracker, ok=False)
    report = evaluate_completion(tracker, CONTEXT, DIMS)
    assert report["generation"]["state"] == "passed"
    assert report["geometry"]["state"] == "passed"
    assert report["constraints"]["state"] == "failed"
    assert report["missing"] == ["constraints"]
    assert report["ok"] is False
    assert report["notice"] == ""
    assert report["message"].startswith("任务未完成：")
    assert "用户约束验收未通过" in report["message"]
    assert "不要导出" in report["message"]


def test_invalid_acceptance_criteria_fail_instead_of_looking_stale():
    tracker = CompletionTracker()
    _modified(tracker)
    _observe(
        tracker,
        "check_acceptance",
        {
            "ok": False,
            "error": "invalid_criteria",
            "message": "验收条件无效：缺少 axis",
        },
        is_error=True,
    )
    report = evaluate_completion(tracker, CONTEXT, DIMS)
    assert report["constraints"]["state"] == "failed"
    assert "版本过期" not in report["constraints"]["message"]


def test_stale_acceptance_version_is_not_a_pass():
    tracker = CompletionTracker()
    _modified(tracker)
    _geometry(tracker)
    _acceptance(tracker, ok=False, version=_version(current=False), stale=True)
    report = evaluate_completion(tracker, CONTEXT, DIMS)
    assert report["constraints"]["state"] == "stale"
    assert report["missing"] == ["constraints"]


def test_unverified_version_cannot_prove_geometry():
    tracker = CompletionTracker()
    _modified(tracker)
    _geometry(tracker, version=_version(verified=False))
    report = evaluate_completion(tracker, CONTEXT, DIMS)
    assert report["geometry"]["state"] == "stale"


def test_geometry_findings_fail_the_check():
    tracker = CompletionTracker()
    _modified(tracker)
    _geometry(tracker, findings=["self_intersection"])
    report = evaluate_completion(tracker, CONTEXT, DIMS)
    assert report["geometry"]["state"] == "failed"
    assert report["geometry"]["ok"] is False


def test_revision_changed_after_the_run_makes_generation_stale():
    tracker = CompletionTracker()
    _modified(tracker)
    context = {"revision": "rev-2", "last_success_revision": REV}
    report = evaluate_completion(tracker, context, DIMS)
    assert report["generation"]["state"] == "stale"
    assert report["generation"]["message"].startswith("运行后脚本又被修改")


def test_failed_run_blocks_generation():
    tracker = CompletionTracker()
    _modified(tracker)
    _observe(
        tracker,
        "write_and_run",
        {"ok": False, "revision": REV, "error": "ValueError"},
        is_error=True,
    )
    report = evaluate_completion(tracker, CONTEXT, DIMS)
    assert report["generation"]["state"] == "failed"


def test_guard_refusal_is_not_a_run_attempt():
    tracker = CompletionTracker()
    _observe(tracker, "write_code", {"ok": True, "changed": True})
    _observe(
        tracker,
        "run_current_script",
        {"ok": False, "error": "stale_revision", "message": "脚本已变更"},
        is_error=True,
    )
    assert tracker.run_evidence is None
    report = evaluate_completion(tracker, CONTEXT, DIMS)
    assert report["generation"]["state"] == "not_run"


def test_user_dimensions_without_acceptance_are_not_checked():
    tracker = CompletionTracker()
    _modified(tracker)
    _geometry(tracker)
    report = evaluate_completion(tracker, CONTEXT, DIMS)
    assert report["constraints"]["state"] == "not_checked"
    assert report["missing"] == ["constraints"]
    nudge = completion_nudge(
        report["generation"], report["geometry"], report["constraints"]
    )
    assert "完成契约检查" in nudge
    assert "check_acceptance" in nudge


def test_no_user_dimensions_makes_constraints_not_required():
    tracker = CompletionTracker()
    _modified(tracker)
    _geometry(tracker)
    report = evaluate_completion(tracker, CONTEXT, {})
    assert report["constraints"]["state"] == "not_required"
    assert report["ok"] is True
    assert report["notice"] == "任务完成 · 生成成功 · 几何通过 · 用户约束不适用"