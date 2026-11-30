# -*- coding: utf-8 -*-
"""Runtime admission: queued tasks stay bound to their submission document."""
from __future__ import annotations

from cq_editor.agent.runtime import AgentRuntime
from cq_editor.agent.session import AgentSession
from cq_editor.agent.storage import SessionStore
from cq_editor.agent.task_identity import TaskIdentity
from task_identity_support import (
    ContextDispatcher,
    GateProvider,
    RecordingProvider,
    config,
    wait,
)


def test_queued_task_never_runs_in_another_document(tmp_path):
    provider = GateProvider()
    dispatcher = ContextDispatcher(tmp_path, "a.py")
    session = AgentSession(
        session_id="sess_a",
        workspace=str(tmp_path),
        target_document=str(tmp_path / "a.py"),
    )
    runtime = AgentRuntime(
        config=config(),
        session=session,
        dispatcher=dispatcher,
        provider=provider,
        store=SessionStore(tmp_path / "store"),
    )
    runtime.start()
    try:
        first = TaskIdentity(
            command_id="cmd_first",
            session_id="sess_a",
            workspace_id=str(tmp_path),
            document_id=str(tmp_path / "a.py"),
        )
        assert runtime.submit_prompt("第一件事", first) == "started"
        assert provider.started.wait(3)
        second = TaskIdentity(
            command_id="cmd_second",
            session_id="sess_a",
            workspace_id=str(tmp_path),
            document_id=str(tmp_path / "a.py"),
        )
        assert runtime.submit_prompt("第二件事", second) == "queued"

        dispatcher.document = "b.py"
        provider.release.set()
        assert wait(lambda: runtime.queue_paused and not runtime.busy)
        assert provider.calls == 1
        items = runtime.queue_items()
        assert [item["text"] for item in items] == ["第二件事"]
        assert items[0]["identity"]["document_id"] == str(tmp_path / "a.py")
        stored = SessionStore(tmp_path / "store").load("sess_a")
        assert [
            task["identity"]["command_id"] for task in stored.pending_tasks
        ] == ["cmd_second"]

        # Resuming while B is still open refuses again instead of rebinding.
        runtime.resume_queue()
        assert wait(lambda: runtime.queue_paused and not runtime.busy)
        assert provider.calls == 1

        # Switching back to A lets the bound task run.
        dispatcher.document = "a.py"
        runtime.resume_queue()
        assert wait(lambda: provider.calls == 2)
        assert wait(lambda: not runtime.busy)
        assert runtime.queue_items() == []
    finally:
        provider.release.set()
        runtime.shutdown()


def test_pending_tasks_survive_restart_and_restore_paused(tmp_path):
    store = SessionStore(tmp_path / "store")
    identity = TaskIdentity(
        command_id="cmd_saved",
        session_id="sess_saved",
        workspace_id=str(tmp_path),
        document_id=str(tmp_path / "a.py"),
        revision="rev-1",
    )
    session = AgentSession(
        session_id="sess_saved",
        workspace=str(tmp_path),
        target_document=str(tmp_path / "a.py"),
    )
    session.pending_tasks = [
        {
            "id": "cmd_saved",
            "text": "恢复后继续",
            "status": "queued",
            "created_at": 1.0,
            "identity": identity.to_dict(),
        }
    ]
    store.save(session)
    loaded = store.load("sess_saved")
    assert loaded is not None
    assert loaded.pending_tasks[0]["identity"]["command_id"] == "cmd_saved"

    provider = RecordingProvider()
    runtime = AgentRuntime(
        config=config(),
        session=loaded,
        dispatcher=ContextDispatcher(tmp_path, "a.py"),
        provider=provider,
        store=store,
    )
    try:
        assert runtime.queue_paused is True
        assert runtime.queue_items()[0]["text"] == "恢复后继续"
        assert runtime.queue_items()[0]["identity"]["revision"] == "rev-1"

        runtime.start()
        runtime.resume_queue()
        assert wait(lambda: provider.prompts)
        assert wait(lambda: not runtime.busy)
        assert provider.prompts == ["恢复后继续"]
        assert runtime.queue_items() == []
        assert store.load("sess_saved").pending_tasks == []
    finally:
        runtime.shutdown()


def test_session_switch_is_refused_while_an_item_is_in_flight(tmp_path):
    provider = GateProvider()
    session = AgentSession(
        session_id="sess_a",
        workspace=str(tmp_path),
        target_document=str(tmp_path / "a.py"),
    )
    runtime = AgentRuntime(
        config=config(),
        session=session,
        dispatcher=ContextDispatcher(tmp_path, "a.py"),
        provider=provider,
        store=SessionStore(tmp_path / "store"),
    )
    runtime.start()
    try:
        assert runtime.submit_prompt("执行中") == "started"
        assert provider.started.wait(3)
        replacement = AgentSession(
            session_id="sess_b",
            workspace=str(tmp_path),
            target_document=str(tmp_path / "b.py"),
        )
        assert runtime.set_session(replacement) is False

        provider.release.set()
        assert wait(lambda: not runtime.busy)
        assert runtime.set_session(replacement) is True
        assert runtime.session.session_id == "sess_b"
    finally:
        provider.release.set()
        runtime.shutdown()