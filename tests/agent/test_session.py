# -*- coding: utf-8 -*-
from __future__ import annotations

import time

from cq_editor.agent.contracts import ChatMessage, Role, ToolCall, ToolResult
from cq_editor.agent.events import EventType
from cq_editor.agent.session import AgentSession
from cq_editor.agent.storage import SessionStore


def test_title_comes_from_first_prompt():
    session = AgentSession()
    session.append_user("画一个法兰盘\n带六个孔")
    assert session.title == "画一个法兰盘"
    session.append_user("再改一下")
    assert session.title == "画一个法兰盘"


def test_provider_messages_shape():
    session = AgentSession()
    session.append_user("你好")
    session.append_assistant(
        "",
        [ToolCall(id="call_1", name="get_workspace_state", arguments={})],
    )
    session.append_tool_result(
        ToolResult(call_id="call_1", name="get_workspace_state", content="{}")
    )
    session.append_assistant("完成")
    messages = session.provider_messages("系统提示")
    assert messages[0] == {"role": "system", "content": "系统提示"}
    assert messages[1] == {"role": "user", "content": "你好"}
    assert messages[2]["role"] == "assistant"
    assert messages[2]["tool_calls"][0]["id"] == "call_1"
    assert messages[3]["role"] == "tool"
    assert messages[3]["tool_call_id"] == "call_1"
    assert "name" not in messages[3]
    assert messages[4]["content"] == "完成"


def test_trim_keeps_system_and_never_starts_with_orphan_tool():
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "c1"}]},
        {"role": "tool", "tool_call_id": "c1", "content": "x" * 500},
        {"role": "assistant", "content": "final"},
    ]
    trimmed = AgentSession._trim(messages, 100)
    assert [m["role"] for m in trimmed] == ["system", "assistant"]
    assert trimmed[1]["content"] == "final"


def test_trim_with_only_tool_messages_keeps_system():
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "tool", "tool_call_id": "c1", "content": "x" * 500},
    ]
    trimmed = AgentSession._trim(messages, 50)
    assert trimmed == [{"role": "system", "content": "sys"}]


def test_trim_fallback_never_keeps_unpaired_tool_calls():
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "old"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"id": "c1", "function": {"name": "x", "arguments": "{}"}}],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "x" * 500},
    ]
    trimmed = AgentSession._trim(messages, 50)
    assert [m["role"] for m in trimmed] == ["system", "user"]
    assert not any(m.get("tool_calls") for m in trimmed[1:])


def test_trim_keeps_recent_pair_within_budget():
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "old"},
        {"role": "assistant", "content": "old answer"},
        {"role": "user", "content": "new"},
        {"role": "assistant", "content": "new answer"},
    ]
    trimmed = AgentSession._trim(messages, 20)
    assert trimmed[0]["role"] == "system"
    assert trimmed[-1]["content"] == "new answer"
    assert "old" not in [m.get("content") for m in trimmed]


def test_empty_messages_are_skipped():
    session = AgentSession()
    session.append_message(ChatMessage(role=Role.ASSISTANT.value, content=""))
    session.append_user("hi")
    assert [m["role"] for m in session.provider_messages("s")] == ["system", "user"]


def test_store_round_trip(tmp_path):
    session = AgentSession(workspace=str(tmp_path), model="m")
    session.append_user("建模")
    session.append_assistant(
        "调用工具",
        [ToolCall(id="c1", name="write_code", arguments={"code": "x"})],
        meta={"finish_reason": "tool_calls"},
    )
    session.append_tool_result(
        ToolResult(call_id="c1", name="write_code", content='{"ok": true}')
    )
    session.event_log.append(EventType.RUN_STARTED, "run_1", text="建模")

    store = SessionStore(tmp_path / "agent")
    path = store.save(session)
    assert path is not None and path.is_file()
    loaded = store.load(session.session_id)
    assert loaded is not None
    assert loaded.title == session.title
    assert loaded.workspace == session.workspace
    assert [m.role for m in loaded.messages] == ["user", "assistant", "tool"]
    assert loaded.messages[1].tool_calls[0].arguments == {"code": "x"}
    assert loaded.event_log.snapshot()[0].type == EventType.RUN_STARTED
    assert store.latest().session_id == session.session_id
    assert store.list_sessions()[0]["messages"] == 3
    assert store.delete(session.session_id)
    assert store.load(session.session_id) is None


def test_store_rejects_unsafe_ids(tmp_path):
    store = SessionStore(tmp_path)
    session = AgentSession(session_id="../../evil")
    assert store.save(session) is None
    assert store.load("../../evil") is None


def test_summary_contains_no_message_content(tmp_path):
    session = AgentSession(workspace=str(tmp_path))
    session.append_user("secret prompt")
    summary = session.summary()
    assert summary["messages"] == 1
    assert set(summary) == {
        "session_id",
        "title",
        "updated_at",
        "messages",
        "workspace",
        "target_document",
        "run_state",
    }
    assert summary["updated_at"] <= time.time()
