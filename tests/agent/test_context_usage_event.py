# -*- coding: utf-8 -*-
"""Every provider request reports the projection it is about to send."""
from __future__ import annotations

from cq_editor.agent.contracts import ToolCall
from cq_editor.agent.events import EventType
from cq_editor.agent.provider import (
    ProviderDelta,
    ProviderDone,
    ProviderToolCalls,
)

from loop_support import make_loop


def test_every_request_reports_the_projection_it_sends(tmp_path):
    call = ToolCall(id="c1", name="get_editor_code", arguments={})
    loop, _host, session, events, provider = make_loop(
        tmp_path,
        [
            [ProviderToolCalls([call]), ProviderDone("tool_calls")],
            [ProviderDelta("完成"), ProviderDone("stop", usage={"prompt_tokens": 9_400})],
        ],
        max_steps=4,
    )
    loop.config.max_context_chars = 25_000
    loop.config.provider.context_window_tokens = 500_000

    result = loop.run(session, "读取脚本")

    assert result["status"] == "completed"
    usage = [
        event.data["stats"]
        for event in events
        if event.type == EventType.CONTEXT_USAGE
    ]
    assert len(usage) == len(provider.requests) == 2
    assert usage[0]["system_chars"] > 0
    assert usage[0]["tool_chars"] > 0
    assert usage[0]["message_chars_after"] > 0
    assert usage[0]["context_window_tokens"] == 500_000
    assert usage[0]["message_chars_after"] <= usage[0]["message_budget_chars"]
    assert usage[0]["request_id"] != usage[1]["request_id"]
    measured = [event.data for event in events if event.type == EventType.CONTEXT_MEASURED]
    assert measured == [
        {"request_id": usage[0]["request_id"], "input_tokens": 0},
        {"request_id": usage[1]["request_id"], "input_tokens": 9_400},
    ]
