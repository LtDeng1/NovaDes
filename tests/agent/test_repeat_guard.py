# -*- coding: utf-8 -*-
"""Unit tests for the repeated-no-progress guard."""
from __future__ import annotations

import json

from cq_editor.agent.contracts import ToolCall, ToolResult, ToolRisk
from cq_editor.agent.retry import RepeatGuard


def _failing_result():
    return ToolResult(
        call_id="",
        name="",
        content=json.dumps(
            {
                "ok": False,
                "summary": "ValueError: bad geometry",
                "line": 2,
                "revision": "abc123",
            }
        ),
        is_error=True,
    )


def test_repeat_guard_warns_then_stops_and_ignores_revision_only_changes():
    guard = RepeatGuard(warn_at=2, stop_at=3)
    first = ToolCall(
        id="a", name="write_and_run", arguments={"code": "BAD", "expected_revision": "r1"}
    )
    second = ToolCall(
        id="b", name="write_and_run", arguments={"code": "BAD", "expected_revision": "r2"}
    )
    verdict1 = guard.observe(first, _failing_result(), ToolRisk.EXECUTE)
    verdict2 = guard.observe(second, _failing_result(), ToolRisk.EXECUTE)
    verdict3 = guard.observe(first, _failing_result(), ToolRisk.EXECUTE)

    assert (verdict1.count, verdict1.warn, verdict1.stop) == (1, False, False)
    assert (verdict2.count, verdict2.warn, verdict2.stop) == (2, True, False)
    assert (verdict3.count, verdict3.warn, verdict3.stop) == (3, True, True)
    assert "write_and_run" in verdict3.message
    assert "后续工具调用未执行" in verdict3.message

    changed = ToolCall(id="c", name="write_and_run", arguments={"code": "OTHER"})
    assert guard.observe(changed, _failing_result(), ToolRisk.EXECUTE).count == 1
    assert guard.last_warning == ""

    ok = ToolResult(call_id="", name="", content='{"ok": true}', is_error=False)
    assert guard.observe(changed, ok, ToolRisk.WRITE).progress is True
    assert guard.last_warning == ""
    assert guard.observe(changed, _failing_result(), ToolRisk.EXECUTE).count == 1


def test_repeat_guard_ignores_reads_and_user_denials():
    guard = RepeatGuard()
    read_call = ToolCall(id="r", name="get_model_objects", arguments={})
    for _ in range(4):
        verdict = guard.observe(read_call, _failing_result(), ToolRisk.READ)
        assert verdict.count == 0 and verdict.warn is False

    denial = ToolResult(
        call_id="", name="", content="用户拒绝执行此操作。", is_error=True
    )
    write_call = ToolCall(id="w", name="bad_write", arguments={"code": "BAD"})
    for _ in range(4):
        verdict = guard.observe(write_call, denial, ToolRisk.WRITE)
        assert verdict.count == 0 and verdict.warn is False


def test_repeat_guard_distinguishes_a_new_failure_signature():
    guard = RepeatGuard(warn_at=2, stop_at=3)
    call = ToolCall(id="a", name="write_code", arguments={"code": "BAD"})
    first = _failing_result()
    second = ToolResult(
        call_id="",
        name="",
        content=json.dumps({"ok": False, "summary": "NameError: x", "line": 9}),
        is_error=True,
    )
    assert guard.observe(call, first, ToolRisk.WRITE).count == 1
    assert guard.observe(call, first, ToolRisk.WRITE).warn is True
    changed = guard.observe(call, second, ToolRisk.WRITE)
    assert changed.count == 1 and changed.warn is False
    assert guard.last_warning == ""