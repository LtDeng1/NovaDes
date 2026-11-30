# -*- coding: utf-8 -*-
"""End-to-end multi-turn eval: generate, edit, re-check, export, re-import.

The scripted provider drives the real ``AgentLoop`` and default tool registry,
so this covers the same path a user takes: create the plate, edit only its
length, verify the surviving hole pattern and thickness, export STEP, then
re-import that file independently.  The shipped case is loaded from the real
eval files instead of being repeated here.
"""
from __future__ import annotations

import json
from pathlib import Path

from cq_editor.agent.contracts import AgentConfig, ProviderConfig, ToolCall
from cq_editor.agent.provider import ProviderDelta, ProviderDone, ProviderToolCalls
from evals.agent_eval import run_sample
from evals.agent_suite import load_suite
from evals.export_verify import verify_export

PLATE_60 = """\
from build123d import *

LENGTH = 60.0
WIDTH = 40.0
THICKNESS = 6.0

plate = Box(LENGTH, WIDTH, THICKNESS)
for x in (-22, 22):
    for y in (-12, 12):
        plate -= Pos(x, y, 0) * Cylinder(3, THICKNESS + 2)
show_object(plate, name="plate")
"""


class ScriptedProvider:
    def __init__(self, scripts):
        self.scripts = scripts
        self.calls = 0

    def stream(self, messages, tools, config, cancel):
        index = min(self.calls, len(self.scripts) - 1)
        self.calls += 1
        yield from self.scripts[index]


def _batch(*calls):
    return [
        ProviderToolCalls(list(calls)),
        ProviderDone("tool_calls"),
    ]


def _stop(text="完成。"):
    return [ProviderDelta(text), ProviderDone("stop")]


def _checks(length):
    return [
        {"kind": "size", "axis": "x", "value": length, "tolerance": 0.1},
        {"kind": "size", "axis": "y", "value": 40, "tolerance": 0.1},
        {"kind": "size", "axis": "z", "value": 6, "tolerance": 0.1},
        {"kind": "hole_diameter", "value": 6, "count": 4,
         "count_mode": "exact", "through": True},
    ]


def _call(index, name, arguments=None):
    return ToolCall(
        id="call_{}_{}".format(index, name), name=name, arguments=arguments or {}
    )


def _case():
    suite = load_suite(filter_text="multi_turn_modify_export")
    assert len(suite) == 1
    return suite[0]


def _config():
    return AgentConfig(
        provider=ProviderConfig(base_url="http://fake", model="fake-model"),
        max_steps=8,
    )


def _scripts():
    acceptance_60 = {"criteria": _checks(60)}
    acceptance_70 = {"criteria": _checks(70)}
    return [
        _batch(
            _call(1, "write_and_run", {"code": PLATE_60, "summary": "plate"}),
            _call(1, "inspect_geometry"),
            _call(1, "check_acceptance", acceptance_60),
        ),
        _stop(),
        _batch(
            _call(2, "edit_code", {
                "old_string": "LENGTH = 60.0",
                "new_string": "LENGTH = 70.0",
            }),
            _call(2, "run_current_script"),
            _call(2, "inspect_geometry"),
            _call(2, "check_acceptance", acceptance_70),
        ),
        _stop(),
        _batch(
            _call(3, "inspect_geometry"),
            _call(3, "check_acceptance", acceptance_70),
            _call(3, "export_model", {
                "format": "step", "path": "out/plate.step",
            }),
        ),
        _stop(),
    ]


def test_multi_turn_generate_modify_recheck_export_reimport(tmp_path):
    case = _case()
    sample = run_sample(
        case,
        _config(),
        ScriptedProvider(_scripts()),
        tmp_path,
        "fake-model",
        0,
        snapshot=False,
        deep=True,
    )
    assert sample["passed"] is True, json.dumps(
        sample.get("final_evaluation"), ensure_ascii=False
    )
    assert sample["steps_ok"] is True
    assert sample["first_pass"] is True
    assert [item["kind"] for item in sample["attempts"]] == [
        "turn_1", "turn_2", "turn_3"
    ]
    for attempt in sample["attempts"]:
        assert attempt["evaluation"]["ok"] is True, attempt["evaluation"]
    assert "LENGTH = 70.0" in sample["final_script"]
    assert (tmp_path / "out" / "plate.step").is_file()
    exported = sample["export_check"]
    assert exported["ok"] is True
    assert exported["compare"]["size_ok"] is True
    assert exported["compare"]["volume_ok"] is True
    assert exported["acceptance"]["ok"] is True
    assert sample["final_evaluation"]["export_check"]["ok"] is True


def test_export_after_editing_the_script_is_rejected_as_stale(tmp_path):
    from evals.agent_host import EvalCadHost

    host = EvalCadHost(tmp_path, PLATE_60)
    assert host.run_code()["ok"] is True
    host.write_code(PLATE_60.replace("LENGTH = 60.0", "LENGTH = 70.0"))
    result = verify_export(host, {
        "format": "step",
        "path": "out/stale.step",
        "checks": [{"kind": "size", "axis": "x", "value": 70, "tolerance": 0.1}],
    })
    assert result["ok"] is False
    assert result["stage"] == "export"
    assert result["export"]["error"] == "model_stale"
    assert not (tmp_path / "out" / "stale.step").exists()


def test_the_flow_rejects_a_wrong_final_length_and_export(tmp_path):
    # The "model" edits X to 75 mm instead of the requested 70 mm.  Each
    # failing turn triggers one completion nudge, so the script has two extra
    # stops per bad turn.
    scripts = [
        _batch(
            _call(1, "write_and_run", {"code": PLATE_60, "summary": "plate"}),
            _call(1, "inspect_geometry"),
            _call(1, "check_acceptance", {"criteria": _checks(60)}),
        ),
        _stop(),
        _batch(
            _call(2, "edit_code", {
                "old_string": "LENGTH = 60.0",
                "new_string": "LENGTH = 75.0",
            }),
            _call(2, "run_current_script"),
            _call(2, "inspect_geometry"),
            _call(2, "check_acceptance", {"criteria": _checks(70)}),
        ),
        _stop(),
        _stop(),
        _batch(
            _call(3, "inspect_geometry"),
            _call(3, "check_acceptance", {"criteria": _checks(70)}),
            _call(3, "export_model", {
                "format": "step", "path": "out/plate.step",
            }),
        ),
        _stop(),
        _stop(),
    ]
    case = {**_case(), "repair_attempts": 0}
    sample = run_sample(
        case,
        _config(),
        ScriptedProvider(scripts),
        tmp_path,
        "fake-model",
        0,
        snapshot=False,
        deep=True,
    )
    assert sample["passed"] is False
    assert sample["steps_ok"] is False
    assert sample["first_pass"] is False
    assert "LENGTH = 75.0" in sample["final_script"]
    assert sample["final_evaluation"]["acceptance"]["ok"] is False
    assert sample["export_check"]["ok"] is False
    assert sample["export_check"]["acceptance"]["ok"] is False
    assert (tmp_path / "out" / "plate.step").is_file()