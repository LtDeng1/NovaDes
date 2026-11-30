# -*- coding: utf-8 -*-
"""The restore tool reruns by default and forwards cancellation."""
from __future__ import annotations

import json
import threading

from cq_editor.agent.contracts import ToolContext
from cq_editor.agent.tools.checkpoints import RestoreCheckpointTool


class _Host:
    def __init__(self):
        self.calls = []

    def restore_checkpoint(self, checkpoint_id, meta=None, rerun=False, cancel=None):
        self.calls.append((checkpoint_id, rerun, cancel))
        return {
            "ok": True,
            "model_version": {"model_current": True},
            "model_stale": False,
        }


def test_restore_tool_reruns_by_default_and_forwards_cancellation(tmp_path):
    host = _Host()
    cancel = threading.Event()
    context = ToolContext(
        host, str(tmp_path), meta={"session_id": "s1"}, cancel=cancel
    )
    tool = RestoreCheckpointTool()

    result = tool.run({"checkpoint_id": "cp1"}, context)

    assert result.is_error is False
    assert host.calls == [("cp1", True, cancel)]
    assert json.loads(result.content)["model_stale"] is False
    tool.run({"checkpoint_id": "cp1", "rerun": False}, context)
    assert host.calls[-1] == ("cp1", False, cancel)


def test_restore_tool_declares_a_rerun_default():
    spec = RestoreCheckpointTool.spec
    assert spec.parameters["properties"]["rerun"]["default"] is True