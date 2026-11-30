# -*- coding: utf-8 -*-
"""Last-resort projection fitting: oversized historical tool arguments."""
from __future__ import annotations

import json

from cq_editor.agent.context_compact import fit_messages, messages_cost


def test_fit_messages_shrinks_oversized_tool_arguments_without_mutating_input():
    arguments = json.dumps({"code": "A" * 5_000, "summary": "attempt"})
    messages = [
        {"role": "user", "content": "运行"},
        {
            "role": "assistant",
            "content": "运行中",
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {
                        "name": "write_and_run",
                        "arguments": arguments,
                    },
                }
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": '{"ok": true}'},
    ]

    fitted = fit_messages(messages, 1_200)

    assert messages_cost(fitted) <= 1_200
    assert [item["role"] for item in fitted] == ["user", "assistant", "tool"]
    compact = json.loads(fitted[1]["tool_calls"][0]["function"]["arguments"])
    assert compact["_truncated"] is True
    assert compact["_chars"] == len(arguments)
    assert messages[1]["tool_calls"][0]["function"]["arguments"] == arguments