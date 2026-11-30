# -*- coding: utf-8 -*-
"""Tool-produced images reach vision models as a synthetic user message."""
from __future__ import annotations

import copy

from cq_editor.agent.context_budget import project_request
from cq_editor.agent.contracts import ToolResult
from cq_editor.agent.session import AgentSession
from cq_editor.agent.tool_images import (
    MAX_TOOL_IMAGES,
    TOOL_IMAGE_NOTE,
    publish_tool_images,
)
from minimal_loop import make_loop, text_script, tool_script

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


def _png(tmp_path, name):
    path = tmp_path / name
    path.write_bytes(PNG)
    return str(path)


def test_publish_replaces_older_screenshots_and_caps_the_batch(tmp_path):
    session = AgentSession()
    first = [_png(tmp_path, "a.png"), _png(tmp_path, "b.png"), _png(tmp_path, "c.png")]

    assert publish_tool_images(session, first) is True
    message = session.messages[-1]
    assert message.role == "user"
    assert message.content == TOOL_IMAGE_NOTE
    assert message.images == first[-MAX_TOOL_IMAGES:]
    assert message.meta == {"tool_images": True, "synthetic": True}

    assert publish_tool_images(session, [_png(tmp_path, "d.png")]) is True
    assert len(session.messages) == 2
    assert session.messages[-2].images == []
    assert message.images == []
    assert session.messages[-1].images == [str(tmp_path / "d.png")]


def test_publish_ignores_an_empty_batch():
    session = AgentSession()
    assert publish_tool_images(session, []) is False
    assert publish_tool_images(session, ["", None]) is False
    assert session.messages == []


def test_projection_attaches_the_newest_tool_screenshot(tmp_path):
    session = AgentSession()
    session.append_user("检查外观")
    publish_tool_images(session, [_png(tmp_path, "view.png")])

    projected = project_request(
        session.messages, "系统提示", max_chars=120_000, vision=True
    )
    last = projected.messages[-1]
    assert last["role"] == "user"
    assert isinstance(last["content"], list)
    assert last["content"][0] == {"type": "text", "text": TOOL_IMAGE_NOTE}
    image = last["content"][1]
    assert image["type"] == "image_url"
    assert image["image_url"]["url"].startswith("data:image/png;base64,")

    text_only = project_request(
        session.messages, "系统提示", max_chars=120_000, vision=False
    )
    assert text_only.messages[-1]["content"] == TOOL_IMAGE_NOTE
    assert "_images" not in text_only.messages[-1]


def test_loop_publishes_the_batch_images_after_all_results(tmp_path):
    image = _png(tmp_path, "viewport.png")

    def execute(call):
        return ToolResult(
            call.id, call.name, '{"ok": true}', images=[image]
        )

    loop, session, provider, _events = make_loop(
        tmp_path,
        [tool_script(), text_script()],
        execute_tool=execute,
    )
    loop.config.provider.supports_vision = True

    result = loop.run(session, "看看外观")

    assert result["status"] == "completed"
    assert len(provider.requests) == 2
    first = provider.requests[0]
    assert all(not isinstance(item.get("content"), list) for item in first)

    second = copy.deepcopy(provider.requests[1])
    synthetic = [
        item for item in second
        if item.get("role") == "user"
        and isinstance(item.get("content"), list)
    ]
    assert len(synthetic) == 1
    parts = synthetic[0]["content"]
    assert parts[0]["text"] == TOOL_IMAGE_NOTE
    assert any(part["type"] == "image_url" for part in parts)
    tool_messages = [item for item in second if item.get("role") == "tool"]
    assert tool_messages and isinstance(tool_messages[-1]["content"], str)

    stored = [
        message
        for message in session.messages
        if (message.meta or {}).get("tool_images")
    ]
    assert len(stored) == 1
    assert stored[0].images == [image]
    # The synthetic message follows the tool result, not the user prompt.
    assert session.messages.index(stored[0]) > 0
    assert session.messages[session.messages.index(stored[0]) - 1].role == "tool"