# -*- coding: utf-8 -*-
"""Submission identity, queue payload and the checkpoint document guard."""
from __future__ import annotations

import json

from cq_editor.agent.prompt_queue import PromptQueue, QueueItem
from cq_editor.agent.session import AgentSession
from cq_editor.agent.task_identity import TaskIdentity, submission_identity
from task_identity_support import CheckpointHost, SubmitHost


# ----------------------------------------------------------------------
# Identity capture / admission
# ----------------------------------------------------------------------
def test_submission_identity_snapshots_the_live_editor():
    session = AgentSession(
        session_id="sess_1",
        workspace="C:/Old",
        target_document="C:/Old/a.py",
    )
    identity = submission_identity(session, SubmitHost())
    assert identity.command_id.startswith("cmd_")
    assert identity.session_id == "sess_1"
    assert identity.workspace_id == "C:/Work"
    assert identity.document_id == "C:/Work/a.py"
    assert identity.revision == "rev-1"


def test_identity_refuses_another_document_workspace_or_session():
    identity = TaskIdentity(
        command_id="cmd_1",
        session_id="s1",
        workspace_id="C:/Work",
        document_id="C:/Work/a.py",
    )
    assert (
        identity.mismatch(
            session_id="s1",
            workspace="c:/work",
            document="C:\\WORK\\A.py",
        )
        == ""
    )
    assert "文档" in identity.mismatch(
        session_id="s1", workspace="C:/Work", document="C:/Work/b.py"
    )
    assert "工作区" in identity.mismatch(
        session_id="s1", workspace="D:/Other", document="C:/Work/a.py"
    )
    assert "会话" in identity.mismatch(
        session_id="s2", workspace="C:/Work", document="C:/Work/a.py"
    )
    # Unknown live values are not enforced (headless dispatchers).
    assert identity.mismatch(session_id="s1") == ""


def test_revision_mismatch_is_reported_but_does_not_block():
    identity = TaskIdentity(command_id="cmd_1", revision="r1")
    assert identity.revision_mismatch("r1") is None
    assert identity.revision_mismatch("") is None
    assert identity.revision_mismatch("r2") == {
        "submitted": "r1",
        "current": "r2",
    }


# ----------------------------------------------------------------------
# Queue persistence
# ----------------------------------------------------------------------
def test_queue_item_round_trip_keeps_identity():
    identity = TaskIdentity(
        command_id="cmd_1",
        session_id="s1",
        workspace_id="C:/Work",
        document_id="C:/Work/a.py",
        revision="r1",
    )
    queue = PromptQueue()
    item = queue.add("继续", identity)
    assert item.id == "cmd_1"

    payload = json.loads(json.dumps(item.to_dict()))
    restored = QueueItem.from_dict(payload)
    assert restored is not None
    assert restored.identity == identity
    assert restored.status == "queued"

    other = PromptQueue()
    assert other.restore([payload, payload]) == 1
    assert other.snapshot()[0].identity.document_id == "C:/Work/a.py"


# ----------------------------------------------------------------------
# Checkpoint restore
# ----------------------------------------------------------------------
def test_restore_checkpoint_obeys_the_document_guard(tmp_path):
    host = CheckpointHost(str(tmp_path / "a.py"), tmp_path / "cp")
    checkpoint = host.checkpoint_store.record(
        "s1", "old script", summary="旧版"
    )
    host._editor_obj.text = "current script"

    refused = host.restore_checkpoint(
        checkpoint["checkpoint_id"],
        {"session_id": "s1", "target_document": str(tmp_path / "b.py")},
    )
    assert refused["ok"] is False
    assert refused["error"] == "document_changed"
    assert host._editor_obj.text == "current script"

    allowed = host.restore_checkpoint(
        checkpoint["checkpoint_id"],
        {
            "session_id": "s1",
            "target_document": str(tmp_path / "a.py"),
            "command_id": "cmd_restore",
        },
    )
    assert allowed["ok"] is True
    assert host._editor_obj.text == "old script"
    assert allowed["saved_before_restore"]["command_id"] == "cmd_restore"