# -*- coding: utf-8 -*-
"""Structured design constraints: extraction, merging and persistence."""
from __future__ import annotations

import threading

from cq_editor.agent.context_budget import project_request
from cq_editor.agent.contracts import (
    AgentConfig,
    ApprovalMode,
    ProviderConfig,
    ToolContext,
)
from cq_editor.agent.design_constraints import (
    merge_constraints,
    normalize,
    render_constraints,
)
from cq_editor.agent.events import EventLog, EventSink
from cq_editor.agent.loop import AgentLoop
from cq_editor.agent.policy import ApprovalPolicy
from cq_editor.agent.prompt import build_system_prompt
from cq_editor.agent.provider import ProviderDelta, ProviderDone
from cq_editor.agent.session import AgentSession
from cq_editor.agent.tools.registry import build_default_registry


def _dimensions(data):
    return {item["label"]: item["value"] for item in data["dimensions"]}


def test_extracts_units_dimensions_prohibitions_and_corrections():
    data, changed = merge_constraints(
        {},
        "单位用毫米。长100、宽80、高20 mm，壁厚3mm。不要倒角。",
    )

    assert data["units"] == "mm"
    assert _dimensions(data) == {
        "长": "100",
        "宽": "80",
        "高": "20",
        "壁厚": "3",
    }
    assert any("倒角" in note for note in data["prohibitions"])
    assert {"units", "dimensions", "prohibitions"} <= set(changed)


def test_a_correction_replaces_the_dimension_and_stays_as_a_note():
    data, _ = merge_constraints({}, "长100 mm，壁厚3 mm。")
    data, changed = merge_constraints(
        data, "长改成120 mm。厚度不是3mm，应该是4mm。"
    )

    assert _dimensions(data)["长"] == "120"
    assert "dimensions" in changed
    assert any("120" in note for note in data["corrections"])
    assert any("4mm" in note for note in data["corrections"])


def test_unknown_units_and_malformed_payloads_are_ignored():
    data = normalize(
        {
            "units": "furlong",
            "dimensions": [{"label": "长", "value": "10", "unit": "??"}],
            "corrections": ["ok", {"bad": True}],
            "prohibitions": "not-a-list",
        }
    )
    assert data["units"] == ""
    assert data["dimensions"] == [
        {"label": "长", "value": "10", "unit": ""}
    ]
    assert data["corrections"] == ["ok"]
    assert data["prohibitions"] == []
    assert merge_constraints({}, "")[1] == []


def test_constraints_are_persisted_with_the_session():
    session = AgentSession()
    session.append_user("单位毫米，壁厚3mm。不要倒角。")
    assert session.merge_design_constraints("单位毫米，壁厚3mm。不要倒角。")

    restored = AgentSession.from_dict(session.to_dict())
    assert restored.design_constraints == session.design_constraints
    lines = restored.design_constraint_lines()
    assert any("单位：mm" in line for line in lines)
    assert any("壁厚=3" in line for line in lines)
    assert any("倒角" in line for line in lines)


def test_constraints_are_injected_into_the_system_prompt():
    session = AgentSession()
    session.merge_design_constraints("单位毫米，长100mm，壁厚3mm。不要倒角。")
    prompt = build_system_prompt(
        {
            "filename": "model.py",
            "workspace_root": "D:/work",
            "code": "x" * 30_000,
            "design_constraints": session.design_constraints,
        },
        [],
        max_chars=2_000,
    )

    assert "设计约束" in prompt
    assert "长=100" in prompt
    assert "壁厚=3" in prompt
    assert "不要倒角" in prompt


def test_compaction_summary_keeps_the_structured_constraints():
    session = AgentSession()
    session.append_user("旧任务：" + "尺寸说明。" * 5_000)
    session.append_assistant("旧回复：" + "y" * 30_000)
    session.merge_design_constraints("单位mm，壁厚3mm。不要倒角。")
    session.append_user("继续")

    projection = project_request(
        session.messages,
        "系统提示",
        max_chars=20_000,
        max_output_tokens=4_096,
        context={"design_constraints": session.design_constraints},
    )

    summary = projection.messages[1]["content"]
    assert "历史上下文摘要" in summary
    assert "结构化设计约束" in summary
    assert "壁厚=3" in summary
    assert "不要倒角" in summary
    assert render_constraints(session.design_constraints) == [
        "- 单位：mm",
        "- 关键尺寸：壁厚=3 mm",
        "- 禁止事项：不要倒角",
    ]


class _Host:
    def __init__(self, root):
        self.root = str(root)

    def get_state(self):
        return {
            "filename": "m.py",
            "code": "show_object(Box(1, 1, 1))",
            "line_count": 1,
            "workspace_root": self.root,
            "error": None,
            "objects": [],
            "revision": "r1",
        }

    def get_code(self):
        return {"filename": "m.py", "code": ""}

    def get_runtime_error(self):
        return None

    def get_objects(self):
        return []

    def workspace_root(self):
        return self.root

    def focus_line(self, line):
        pass


class _Provider:
    def __init__(self):
        self.prompts = []

    def stream(self, messages, tools, config, cancel):
        self.prompts.append(messages[0]["content"])
        yield ProviderDelta("好")
        yield ProviderDone("stop")


def test_loop_extracts_persists_and_injects_constraints(tmp_path):
    host = _Host(tmp_path)
    provider = _Provider()
    registry = build_default_registry()
    session = AgentSession(workspace=str(tmp_path))
    loop = AgentLoop(
        provider=provider,
        registry=registry,
        config=AgentConfig(
            provider=ProviderConfig(
                base_url="http://fake", model="fake-model"
            ),
            approval_mode=ApprovalMode.AUTO,
        ),
        sink=EventSink(EventLog()),
        policy=ApprovalPolicy(ApprovalMode.AUTO),
        execute_tool=lambda call: registry.execute(
            call, ToolContext(host, str(tmp_path))
        ),
        request_approval=lambda run_id, call, spec: True,
        context_provider=host.get_state,
        cancel=threading.Event(),
    )

    result = loop.run(session, "单位毫米，长100mm，壁厚3mm。不要倒角。")

    assert result["status"] == "completed"
    assert session.design_constraints["units"] == "mm"
    assert "设计约束" in provider.prompts[0]
    assert "壁厚=3" in provider.prompts[0]
    assert "不要倒角" in provider.prompts[0]

def test_retains_scoped_dimensions_and_absolute_tolerances():
    data, _ = merge_constraints({}, "底板厚度6±0.1 mm，盖板厚度2 mm。")
    data, _ = merge_constraints(data, "盖板厚度改为3 mm。")
    assert data["dimensions"] == [
        {"label": "厚度", "scope": "底板", "value": "6", "unit": "mm", "tolerance": "0.1", "source": "prompt"},
        {"label": "厚度", "scope": "盖板", "value": "3", "unit": "mm", "source": "prompt"},
    ]


def test_imperative_keeps_both_part_scopes_and_post_unit_tolerances():
    data, _ = merge_constraints(
        {}, "请把底板厚度改为 6 mm ±0.1，把立板厚度改为 8 mm ±0.02 cm。"
    )
    assert [(row["scope"], row["value"], row["tolerance"]) for row in data["dimensions"]] == [
        ("底板", "6", "0.1"), ("立板", "8", "0.2"),
    ]


def test_legacy_combination_dimensions_survive_an_axis_correction():
    data, _ = merge_constraints(
        {"dimensions": [{"label": "尺寸", "value": "60×40×6", "unit": "mm"}]},
        "只把安装板沿 X 向的长度从 60 mm 改为 70 mm。",
    )
    assert [(row["axis"], row["value"]) for row in data["dimensions"]] == [
        ("x", "70"), ("y", "40"), ("z", "6"),
    ]
    assert data["dimensions"][0]["scope"] == "安装板"


def test_manually_edited_parameter_keeps_its_source_in_the_session():
    session = AgentSession()
    session.merge_design_constraints("底板厚度6 mm。")
    session.set_design_dimensions([
        {"scope": "底板", "label": "厚度", "value": "8", "unit": "mm"}
    ])
    assert session.design_constraints["dimensions"][0]["source"] == "manual"
