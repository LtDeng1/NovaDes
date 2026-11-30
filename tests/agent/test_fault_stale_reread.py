# -*- coding: utf-8 -*-
"""Manual edit -> stale Agent write refused -> re-read -> successful write.

The provider drives the real ``AgentLoop``; tool calls go through the real
runtime revision bridge, default registry and an editor-backed CAD host.  The
manual edit happens between the read and the write, so only the re-read can
unblock the final write.
"""
from __future__ import annotations

import json
import threading

from cq_editor.agent.contracts import (
    AgentConfig,
    ApprovalMode,
    ProviderConfig,
)
from cq_editor.agent.events import EventLog, EventSink
from cq_editor.agent.loop import AgentLoop
from cq_editor.agent.policy import ApprovalPolicy
from cq_editor.agent.revisions import code_revision
from cq_editor.agent.runtime import AgentRuntime
from cq_editor.agent.session import AgentSession
from cq_editor.agent.storage import SessionStore
from cq_editor.agent.tools.registry import build_default_registry
from fault_support import (
    CheckpointEvalHost,
    HostDispatcher,
    ScriptedProvider,
    call,
    calls,
    done,
)

START = "from build123d import Box\npart = Box(10, 10, 5)\nshow_object(part)\n"
MANUAL = "from build123d import Box\npart = Box(12, 10, 5)\nshow_object(part)\n"
AGENT_OLD = "from build123d import Box\npart = Box(1, 1, 1)\nshow_object(part)\n"
AGENT_NEW = "from build123d import Box\npart = Box(8, 10, 5)\nshow_object(part)\n"


def test_stale_write_is_refused_then_reread_unblocks_the_edit(tmp_path):
    host = CheckpointEvalHost(tmp_path, START)
    session = AgentSession(
        workspace=str(tmp_path),
        target_document=str(host.path),
    )
    registry = build_default_registry()
    provider = ScriptedProvider(
        [
            calls(call("read-1", "get_editor_code")),
            calls(call("write-1", "write_code", code=AGENT_OLD, summary="old")),
            calls(call("read-2", "get_editor_code")),
            calls(call("write-2", "write_and_run", code=AGENT_NEW, summary="new")),
            calls(call("geometry-1", "inspect_geometry")),
            done("已基于最新脚本修改"),
        ],
        before=lambda index: (
            host._editor_obj.set_text(MANUAL) if index == 1 else None
        ),
    )
    meta = {"session_id": session.session_id, "run_id": "run-1"}
    dispatcher = HostDispatcher(host, registry, session, meta)
    config = AgentConfig(
        provider=ProviderConfig(base_url="http://fake", model="fake"),
        approval_mode=ApprovalMode.AUTO,
        max_steps=8,
    )
    runtime = AgentRuntime(
        config=config,
        session=session,
        dispatcher=dispatcher,
        provider=provider,
        store=SessionStore(tmp_path / "agent"),
        registry=registry,
    )
    loop = AgentLoop(
        provider=provider,
        registry=registry,
        config=config,
        sink=EventSink(EventLog()),
        policy=ApprovalPolicy(ApprovalMode.AUTO),
        execute_tool=runtime._execute_tool,
        request_approval=lambda run_id, item, spec: True,
        context_provider=runtime._read_context,
        cancel=threading.Event(),
    )

    result = loop.run(session, "把盒子改小一些")

    assert result["status"] == "completed", result
    assert provider.calls == 6

    # The first write was rejected against the revision the model read; the
    # editor still contained the user's manual edit at that moment.
    stale = {
        "expected_revision": code_revision(START),
        "current_revision": code_revision(MANUAL),
    }
    payloads = [
        json.loads(item.content)
        for item in session.messages
        if item.role == "tool" and item.tool_call_id == "write-1"
    ]
    assert payloads and payloads[0]["error"] == "stale_revision"
    assert payloads[0]["expected_revision"] == stale["expected_revision"]
    assert payloads[0]["current_revision"] == stale["current_revision"]
    assert session.last_seen_revision == code_revision(AGENT_NEW)
    assert host.code == AGENT_NEW
    assert code_revision(host.code) == session.last_seen_revision

    # The stale diagnostic is visible to the next model request, and the
    # re-read result carries the manually edited script it must build on.
    stale_request = json.dumps(provider.requests[2], ensure_ascii=False)
    assert "stale_revision" in stale_request
    assert code_revision(MANUAL) in stale_request
    reread_request = json.dumps(provider.requests[3], ensure_ascii=False)
    assert "part = Box(12, 10, 5)" in reread_request

    # The successful write snapshotted the manual version, so restoring the
    # checkpoint would return the user's text, not the Agent's stale draft.
    meta_session = {"session_id": session.session_id}
    checkpoints = host.list_checkpoints(meta_session)["checkpoints"]
    manual = [item for item in checkpoints if item["revision"] == code_revision(MANUAL)]
    assert manual
    stored = host.checkpoint_store.get(session.session_id, manual[0]["checkpoint_id"])
    assert stored is not None and stored["code"] == MANUAL

    completion = result["completion"]
    assert completion["generation"]["ok"] is True
    assert completion["geometry"]["ok"] is True
    assert completion["constraints"]["state"] == "not_required"