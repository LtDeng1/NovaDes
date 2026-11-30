# -*- coding: utf-8 -*-
"""Closed-loop eval against the real AgentLoop and an isolated CAD host."""
from __future__ import annotations

from pathlib import Path

import pytest

from cq_editor.agent.contracts import AgentConfig, ProviderConfig, ToolCall
from cq_editor.agent.provider import ProviderDelta, ProviderDone, ProviderToolCalls
from evals.agent_eval import run_sample
from evals.agent_host import EvalCadHost

BOX = """from build123d import Box
part = Box(20, 30, 5)
show_object(part, name="part")
"""

SMALL = """from build123d import Box
part = Box(10, 30, 5)
show_object(part, name="part")
"""

CHECKS = [
    {"kind": "solid_count", "value": 1},
    {"kind": "size", "axis": "x", "value": 20, "tolerance": 0.05},
    {"kind": "size", "axis": "y", "value": 30, "tolerance": 0.05},
    {"kind": "size", "axis": "z", "value": 5, "tolerance": 0.05},
    {"kind": "valid", "value": True},
]


class ScriptedProvider:
    def __init__(self, scripts):
        self.scripts = scripts
        self.calls = 0
        self.requests = []

    def stream(self, messages, tools, config, cancel):
        self.requests.append(list(messages))
        index = min(self.calls, len(self.scripts) - 1)
        self.calls += 1
        yield from self.scripts[index]


def _tool(name, arguments):
    return [
        ProviderToolCalls([ToolCall(id="call_" + name, name=name, arguments=arguments)]),
        ProviderDone("tool_calls"),
    ]


def _write(code, call_id="call_write"):
    return [
        ProviderToolCalls(
            [ToolCall(id=call_id, name="write_and_run", arguments={"code": code})]
        ),
        ProviderDone("tool_calls"),
    ]


def _stop(text="完成。"):
    return [ProviderDelta(text), ProviderDone("stop")]


def _case(**overrides):
    case = {
        "id": "unit_box",
        "category": "dimension",
        "prompt": "创建 20×30×5 的盒子",
        "source": "",
        "checks": list(CHECKS),
        "clearances": [],
        "repair_attempts": 0,
        "requires_vision": False,
        "cancel_on_tool": "",
        "recovery_prompt": "",
        "assets": [],
        "asset_paths": [],
    }
    case.update(overrides)
    return case


def _config():
    return AgentConfig(
        provider=ProviderConfig(base_url="http://fake", model="fake-model"),
        max_steps=6,
    )


def _run(tmp_path, case, scripts, provider=None, **kwargs):
    provider = provider or ScriptedProvider(scripts)
    return run_sample(
        case,
        _config(),
        provider,
        tmp_path,
        "fake-model",
        0,
        snapshot=False,
        deep=kwargs.pop("deep", True),
        **kwargs,
    )


def test_sample_uses_real_agent_loop_tools_and_independent_acceptance(tmp_path):
    provider = ScriptedProvider([_write(BOX), _stop(), _stop()])
    sample = _run(tmp_path, _case(), None, provider=provider)
    first = sample["attempts"][0]
    assert first["tool_names"] == ["write_and_run"]
    assert first["tool_steps"] == 1
    assert first["tokens"] >= 0
    assert len(first["messages"]) >= 3
    assert sample["first_pass"] is True
    assert sample["passed"] is True
    evaluation = sample["final_evaluation"]
    assert evaluation["acceptance"]["passed"] + evaluation["acceptance"]["failed"] == 5
    assert evaluation["acceptance"]["ok"] is True
    assert evaluation["version_ok"] is True
    assert evaluation["deep"]["summary"]["unsound"] == []
    assert "Box(20, 30, 5)" in sample["final_script"]
    assert sample["final_model_version"]["model_current"] is True


def test_repair_attempt_gets_independent_failure_feedback(tmp_path):
    scripts = [_write(SMALL), _stop(), _stop(), _write(BOX, "fix"), _stop(), _stop()]
    sample = _run(tmp_path, _case(repair_attempts=1), scripts)
    assert [item["kind"] for item in sample["attempts"]] == ["initial", "repair"]
    assert sample["first_pass"] is False
    assert sample["repaired_pass"] is True
    assert sample["passed"] is True
    assert sample["repair_attempts"] == 1
    first, repair = sample["attempts"]
    assert first["evaluation"]["ok"] is False
    assert first["evaluation"]["acceptance"]["failed"] >= 1
    assert "独立验收未通过" in repair["user_text"]
    assert "20.0" in repair["user_text"] or "x" in repair["user_text"]
    assert repair["tool_names"] == ["write_and_run"]


def test_cancel_then_recovery_continues_the_same_session(tmp_path):
    scripts = [
        _tool("get_workspace_state", {}),
        _write(BOX, "resume"),
        _stop(),
        _stop(),
    ]
    sample = _run(
        tmp_path,
        _case(cancel_on_tool="*", recovery_prompt="继续完成任务"),
        scripts,
    )
    assert [item["kind"] for item in sample["attempts"]] == ["initial", "recovery"]
    initial, recovery = sample["attempts"]
    assert initial["cancelled"] is True
    assert initial["cancel_triggered"] is True
    assert initial["tool_names"] == ["get_workspace_state"]
    assert initial["evaluation"]["ok"] is False
    assert sample["cancel_triggered"] is True
    assert sample["cancel_recovered"] is True
    assert sample["first_pass"] is False
    assert sample["passed"] is True
    assert sample["repaired_pass"] is False
    assert sample["repair_attempts"] == 0
    assert "write_and_run" in recovery["tool_names"]
    assert len(recovery["messages"]) > len(initial["messages"])


def test_a_broken_final_run_cannot_pass_on_the_previous_brep(tmp_path):
    host = EvalCadHost(tmp_path, BOX)
    assert host.run_code()["ok"] is True
    success_revision = host.last_success_revision
    host.write_code("raise RuntimeError('boom')\n")
    failed = host.run_code()
    assert failed["ok"] is False
    assert "boom" in failed["error"]
    assert host.items
    assert host.last_success_revision == success_revision
    evaluation = host.measure(CHECKS)
    assert evaluation["ok"] is False
    assert evaluation["version_ok"] is False
    assert evaluation["acceptance"]["ok"] is True


def test_host_records_snapshot_and_rejects_export_after_script_change(
    tmp_path, monkeypatch
):
    def fake_snapshot(shapes, target, camera="iso", size=(900, 650)):
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"fake-png")
        return {"ok": True, "format": "png", "absolute_path": str(target),
                "bytes": len(b"fake-png"), "display": "wireframe"}

    monkeypatch.setattr("evals.agent_host_io.render_snapshot", fake_snapshot)
    host = EvalCadHost(tmp_path, BOX)
    assert host.run_code()["ok"] is True
    shot = host.capture_viewport("shots/view.png", camera="top", fit=True)
    assert shot["ok"] is True
    assert Path(shot["path"]).as_posix() == "shots/view.png"
    assert shot["requested_display"] == "wireframe"
    assert Path(shot["absolute_path"]).is_file()
    assert host.snapshots == [shot["absolute_path"]]

    exported = host.export_model("brep", "out/model.brep")
    assert exported["ok"] is True, exported
    assert (tmp_path / "out" / "model.brep").is_file()

    host.write_code("from build123d import Box\nshow_object(Box(1, 1, 1))\n")
    stale = host.export_model("brep", "out/other.brep")
    assert stale["ok"] is False
    assert stale["error"] == "model_stale"
    assert not (tmp_path / "out" / "other.brep").exists()
    traced = host.export_model("brep", "../escape.brep")
    assert traced["ok"] is False
    assert traced["error"] == "model_stale" or "工作区" in traced["error"]


def test_measure_requires_geometry_and_valid_criteria(tmp_path):
    host = EvalCadHost(tmp_path, "")
    empty = host.measure(CHECKS)
    assert empty["ok"] is False and empty["error"] == "no_geometry"
    host.write_code(BOX)
    host.run_code()
    bad = host.measure([{"kind": "nope"}])
    assert bad["ok"] is False and bad["error"].startswith("invalid_checks")
    good = host.measure(CHECKS, deep=False)
    assert good["ok"] is True
    assert good["deep"]["summary"] is None