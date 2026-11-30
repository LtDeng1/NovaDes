# -*- coding: utf-8 -*-
"""Network retry -> tool settlement -> interrupted-session recovery.

Each piece has a unit test; this one runs the whole chain through the real
``AgentLoop`` and ``SessionStore``.  A transient stream disconnect is retried,
the retried batch is cancelled after its first call, and every remaining call
is settled before the session is persisted.  A later process must therefore
recover a complete tool history instead of "unknown effects".
"""
from __future__ import annotations

import json

from cq_editor.agent.events import EventType
from cq_editor.agent.provider import (
    ProviderDelta,
    ProviderDone,
    ProviderError,
    ProviderToolCalls,
)
from cq_editor.agent.contracts import ToolCall, ToolContext
from cq_editor.agent.retry import NETWORK
from cq_editor.agent.session import AgentSession
from cq_editor.agent.storage import SessionStore
from retry_support import _Provider, _make_loop


def _probe_calls(count):
    return [
        ToolCall(
            id="c{}".format(index),
            name="bad_write",
            arguments={"code": "probe {}".format(index)},
        )
        for index in range(1, count + 1)
    ]


def test_network_retry_batch_cancellation_survives_a_restart(tmp_path):
    provider = _Provider(
        [
            [ProviderError("模型响应流中断：connection reset", retryable=True)],
            [ProviderToolCalls(_probe_calls(3)), ProviderDone("tool_calls")],
        ]
    )
    loop, events = _make_loop(provider, tmp_path)
    cancel = loop.cancel
    registry = loop.registry

    def execute(item):
        result = registry.execute(item, ToolContext(None, str(tmp_path)))
        cancel.set()  # the user stops after c1 while c2/c3 are still queued
        return result

    loop.execute_tool = execute
    session = AgentSession(workspace=str(tmp_path))
    result = loop.run(session, "运行三个探针")

    assert result["status"] == "cancelled"
    assert provider.calls == 2
    retries = [event for event in events if event.type == EventType.RETRY_SCHEDULED]
    assert len(retries) == 1
    assert retries[0].data["attempt"] == 1
    assert retries[0].data["kind"] == NETWORK

    # The retried batch is fully settled: one result per declared call, with
    # the not-yet-started calls explicitly marked cancelled.
    tool_messages = [item for item in session.messages if item.role == "tool"]
    assert [item.tool_call_id for item in tool_messages] == ["c1", "c2", "c3"]
    assert tool_messages[0].meta.get("cancelled") is not True
    assert json.loads(tool_messages[0].content)["error"] == "script_error"
    for item in tool_messages[1:]:
        assert item.meta["cancelled"] is True
        assert "停止" in item.content

    # Simulate the process dying before the runtime recorded the terminal
    # status: the persisted state still says "running".
    session.set_run_state("running")
    store = SessionStore(tmp_path / "agent")
    assert store.save(session) is not None
    restored = store.load(session.session_id)

    assert restored is not None
    assert restored.run_state == "interrupted"
    assert restored.interrupted_run is True
    # Settlement means there is nothing for the recovery repair to invent and
    # no unknown write effect to warn the model about.
    assert restored.repair_tool_results() == 0
    assert restored.unknown_effects == []
    assert [item.tool_call_id for item in restored.messages if item.role == "tool"] == [
        "c1",
        "c2",
        "c3",
    ]
    assert all("missing_result" not in item.meta for item in restored.messages)

    resume = _Provider([[ProviderDelta("恢复完成"), ProviderDone("stop")]])
    resumed_loop, _events = _make_loop(resume, tmp_path)
    resumed = resumed_loop.run(restored, "继续")

    assert resumed["status"] == "completed"
    assert restored.interrupted_run is False
    assert "中断恢复警告" in resume.prompts[0]
    assert "上一轮任务没有正常结束" in resume.prompts[0]