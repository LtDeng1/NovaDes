# -*- coding: utf-8 -*-
"""Session isolation, incremental persistence and interrupted runs (item 6)."""
from __future__ import annotations

import json
import time

from cq_editor.agent.contracts import AgentConfig, ProviderConfig, ToolCall
from cq_editor.agent.events import EventLog, EventSink
from cq_editor.agent.loop import AgentLoop
from cq_editor.agent.plan import PlanStep
from cq_editor.agent.policy import ApprovalMode, ApprovalPolicy
from cq_editor.agent.provider import ProviderDelta, ProviderDone
from cq_editor.agent.runtime import AgentRuntime
from cq_editor.agent.session import AgentSession
from cq_editor.agent.storage import (
    SessionStore,
    document_key,
    same_document,
    workspace_key,
)
from cq_editor.agent.tools.base import ToolRegistry
from cq_editor.widgets.ai_cad_host_editing import EditingMixin


class _Editor:
    def __init__(self, filename="C:/work/model.py", text="show_object(Box(1,1,1))"):
        self.filename = filename
        self.text = text

    def toPlainText(self):
        return self.text

    def set_text(self, text):
        self.text = text


class _GuardHost(EditingMixin):
    def __init__(self, filename):
        self._editor_obj = _Editor(filename)
        self.last_agent_revision = ""
        self.last_success_revision = ""
        self.status = []
        self._checkpoint_store = None

    @property
    def _editor(self):
        return self._editor_obj

    def _record_checkpoint(self, *args, **kwargs):
        return None

    def _status(self, text):
        self.status.append(text)


class _DoneProvider:
    def __init__(self):
        self.prompts = []

    def stream(self, messages, tools, config, cancel):
        self.prompts.append(messages[0]["content"])
        yield ProviderDelta("完成")
        yield ProviderDone("stop")


def _loop(tmp_path, provider, document):
    return AgentLoop(
        provider=provider,
        registry=ToolRegistry(),
        config=AgentConfig(
            provider=ProviderConfig(base_url="http://fake", model="fake")
        ),
        sink=EventSink(EventLog()),
        policy=ApprovalPolicy(ApprovalMode.AUTO),
        execute_tool=lambda call: None,
        request_approval=lambda run_id, call, spec: True,
        context_provider=lambda: {
            "workspace_root": str(tmp_path),
            "document_id": str(tmp_path / document),
        },
        cancel=None,
    )


def test_store_restores_only_the_matching_workspace_and_document(tmp_path):
    store = SessionStore(tmp_path / "agent")
    first = AgentSession(
        workspace=str(tmp_path),
        target_document=str(tmp_path / "a.py"),
        title="A",
    )
    second = AgentSession(
        workspace=str(tmp_path),
        target_document=str(tmp_path / "b.py"),
        title="B",
    )
    store.save(first)
    time.sleep(0.02)
    store.save(second)

    assert store.latest().title == "B"
    found = store.latest_for(str(tmp_path), str(tmp_path / "a.py"))
    assert found is not None and found.title == "A"
    assert store.latest_for(str(tmp_path), str(tmp_path / "c.py")) is None
    other_workspace = store.latest_for(str(tmp_path / "other"), str(tmp_path / "a.py"))
    assert other_workspace is None
    summaries = store.list_sessions(document=str(tmp_path / "a.py"))
    assert [item["title"] for item in summaries] == ["A"]


def test_document_identity_normalizes_paths_and_untitled():
    assert same_document("C:/Work/Model.py", "C:\\Work\\Model.py")
    assert same_document("C:/Work/Model.py", "c:/work/model.py")
    assert document_key("") == "untitled"
    assert document_key("__untitled__") == "untitled"
    assert workspace_key("") == ""


def test_running_session_restores_as_interrupted_with_unknown_effects(tmp_path):
    session = AgentSession(
        workspace=str(tmp_path),
        target_document=str(tmp_path / "model.py"),
        run_state="running",
    )
    session.append_user("生成零件")
    session.append_assistant(
        "",
        [
            ToolCall(id="c1", name="write_code", arguments={"code": "x"}),
            ToolCall(id="c2", name="get_model_objects", arguments={}),
        ],
    )
    loaded = AgentSession.from_dict(session.to_dict())

    assert loaded.run_state == "interrupted"
    assert loaded.interrupted_run is True
    effects = {item["call_id"]: item for item in loaded.unknown_effects}
    assert effects["c1"]["side_effect"] is True
    assert effects["c2"]["side_effect"] is False
    assert loaded.messages[-1].meta["missing_result"] is True


def test_every_state_change_notifies_and_is_not_serialized():
    session = AgentSession()
    changes = []
    session.on_change = lambda: changes.append(1)

    session.append_user("hi")
    session.append_assistant("ok")
    session.set_plan([PlanStep(id="1", title="draw")])
    session.set_target_document("C:/work/model.py")
    session.set_run_state("running")
    session.clear_plan()

    assert len(changes) == 6
    assert "on_change" not in session.to_dict()
    restored = AgentSession.from_dict(session.to_dict())
    assert restored.on_change is None
    assert restored.target_document == "C:/work/model.py"


def test_runtime_persists_after_each_change_and_reattaches_on_switch(tmp_path):
    store = SessionStore(tmp_path / "agent")
    session = AgentSession(
        workspace=str(tmp_path), target_document=str(tmp_path / "a.py")
    )
    runtime = AgentRuntime(
        config=AgentConfig(
            provider=ProviderConfig(base_url="http://fake", model="fake")
        ),
        session=session,
        dispatcher=None,
        provider=object(),
        store=store,
    )
    session.append_user("save me")
    stored = store.load(session.session_id)
    assert stored is not None
    assert stored.messages[0].content == "save me"

    replacement = AgentSession(
        workspace=str(tmp_path), target_document=str(tmp_path / "b.py")
    )
    assert runtime.set_session(replacement)
    assert session.on_change is None
    replacement.set_run_state("running")
    path = store.sessions_dir / "{}.json".format(replacement.session_id)
    assert json.loads(path.read_text(encoding="utf-8"))["run_state"] == "running"
    assert store.load(replacement.session_id).run_state == "interrupted"


def test_run_pins_target_document_and_warns_when_history_switches(tmp_path):
    provider = _DoneProvider()
    session = AgentSession(
        workspace=str(tmp_path),
        target_document=str(tmp_path / "old.py"),
    )
    session.append_user("旧文档的问题")
    result = _loop(tmp_path, provider, "new.py").run(session, "新文档的问题")

    assert result["status"] == "completed"
    assert session.target_document == str(tmp_path / "new.py")
    prompt = provider.prompts[0]
    assert "本会话历史来自文档" in prompt
    assert "新文档的问题" in session.messages[-2].content


def test_completed_run_clears_the_interrupted_warning(tmp_path):
    provider = _DoneProvider()
    session = AgentSession(
        workspace=str(tmp_path),
        target_document=str(tmp_path / "model.py"),
        run_state="interrupted",
        interrupted_run=True,
        unknown_effects=[
            {"call_id": "c1", "tool": "write_code", "side_effect": True}
        ],
    )
    result = _loop(tmp_path, provider, "model.py").run(session, "继续")
    assert result["status"] == "completed"
    assert session.interrupted_run is False
    assert session.unknown_effects == []


def test_host_refuses_writes_after_the_document_switches(tmp_path):
    host = _GuardHost(str(tmp_path / "target.py"))
    meta = {"target_document": str(tmp_path / "other.py")}
    result = host.write_code("show_object(Box(2,2,2))", meta=meta)
    assert result["ok"] is False
    assert result["error"] == "document_changed"
    assert host._editor.text == "show_object(Box(1,1,1))"

    edit = host.edit_code("Box(1,1,1)", "Box(3,3,3)", meta=meta)
    assert edit["error"] == "document_changed"

    missing_target = {"target_document": str(tmp_path / "target.py")}
    assert host.write_code("show_object(Box(2,2,2))", meta=missing_target)["ok"]