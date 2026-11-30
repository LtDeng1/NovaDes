# -*- coding: utf-8 -*-
"""Suite separation, replay and metric tests for the capability eval."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from cq_editor.agent.contracts import AgentConfig, ProviderConfig
from evals import run_agent_eval as cli
from evals.agent_metrics import metrics, summarize
from evals.agent_suite import case_from_replay, load_suite

ROOT = Path(__file__).resolve().parents[2]
REQUIRED = {
    "dimension",
    "ambiguous_dimension",
    "local_modification",
    "assembly",
    "sheet_metal",
    "failure_recovery",
    "cancel_recovery",
    "visual_reference",
    "multi_turn_workflow",
}


def _sample(
    case="case",
    passed=True,
    first=None,
    repaired=False,
    skipped=False,
    attempts=None,
    steps=(2.0,),
    tokens=(10.0,),
    duration=10,
    cancel=False,
    recovered=False,
):
    attempts = list(attempts or [])
    if not attempts:
        attempts = [
            {
                "index": 0,
                "kind": "initial",
                "status": "incomplete",
                "tool_steps": step,
                "tokens": token,
                "evaluation": {"ok": passed},
            }
            for step, token in zip(steps, tokens)
        ]
    return {
        "case": case,
        "category": "test",
        "model": "model",
        "seed": 0,
        "case_spec": {
            "prompt": "prompt",
            "checks": [{"kind": "solid_count", "value": 1}],
            "clearances": [],
            "assets": [],
        },
        "attempts": attempts,
        "first_pass": bool(passed if first is None else first),
        "repaired_pass": repaired,
        "passed": passed,
        "skipped": skipped,
        "cancel_triggered": cancel,
        "cancel_recovered": recovered,
        "repair_attempts": 1 if repaired else 0,
        "duration_ms": duration,
        "final_evaluation": {
            "ok": passed,
            "acceptance": {"failures": [] if passed else ["尺寸不符"]},
        },
        "final_script": "script",
        "final_model_version": {},
        "screenshot": "",
    }


def test_default_suite_covers_all_required_categories_and_separates_criteria():
    suite = load_suite()
    assert len(suite) >= 8
    assert REQUIRED <= {case["category"] for case in suite}
    raw = json.loads((ROOT / "evals" / "prompt_cases.json").read_text("utf-8"))
    acceptance = json.loads(
        (ROOT / "evals" / "prompt_acceptance.json").read_text("utf-8")
    )
    for case in raw["cases"]:
        assert "checks" not in case and "clearances" not in case
        assert acceptance["cases"][case["id"]]["checks"]
    for case in suite:
        assert case["prompt"] and case["checks"]
        assert case["category"] in REQUIRED


def test_suite_rejects_criteria_in_prompt_file_and_unknown_acceptance(tmp_path):
    cases = tmp_path / "cases.json"
    accepted = tmp_path / "acceptance.json"
    cases.write_text(
        json.dumps({"cases": [{"id": "a", "prompt": "p", "checks": []}]}),
        encoding="utf-8",
    )
    accepted.write_text(
        json.dumps({"cases": {"a": {"checks": [{"kind": "solid_count"}]}}}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="验收字段"):
        load_suite(cases, accepted)

    cases.write_text(
        json.dumps({"cases": [{"id": "a", "prompt": "p"}]}), encoding="utf-8"
    )
    accepted.write_text(json.dumps({"cases": {}}), encoding="utf-8")
    with pytest.raises(ValueError, match="缺少验收条件"):
        load_suite(cases, accepted)

    cases.write_text(
        json.dumps({"cases": [{"id": "a", "prompt": "p"}]}), encoding="utf-8"
    )
    accepted.write_text(
        json.dumps(
            {
                "cases": {
                    "a": {"checks": [{"kind": "solid_count"}]},
                    "b": {"checks": [{"kind": "solid_count"}]},
                }
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="未知案例"):
        load_suite(cases, accepted)


def test_replay_restores_prompt_criteria_source_and_assets(tmp_path):
    asset = tmp_path / "assets" / "ref" / "plate.png"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(b"png")
    payload = {
        "case": "visual",
        "category": "visual_reference",
        "prompt": "按图建模",
        "source": "from build123d import Box",
        "checks": [{"kind": "solid_count", "value": 1}],
        "clearances": [],
        "requires_vision": True,
        "assets": ["ref/plate.png"],
        "asset_files": ["assets/ref/plate.png"],
        "repair_attempts": 9,
    }
    case = cli._replay_case(payload, tmp_path / "replay.json")
    assert case["prompt"] == "按图建模"
    assert case["source"].startswith("from build123d")
    assert case["requires_vision"] is True
    assert case["repair_attempts"] == 5
    assert Path(case["asset_paths"][0]) == asset.resolve()

    payload["asset_files"] = ["assets/ref/missing.png"]
    with pytest.raises(ValueError, match="缺失"):
        cli._replay_case(payload, tmp_path / "replay.json")

    built = case_from_replay(
        {
            "case": "plain",
            "prompt": "p",
            "checks": [{"kind": "valid", "value": True}],
        }
    )
    assert built["id"] == "plain" and built["checks"]


def test_metrics_separate_first_repaired_final_and_exclude_skipped():
    first = _sample(case="a", passed=True, first=True)
    repaired = _sample(case="b", passed=True, first=False, repaired=True)
    failed = _sample(case="c", passed=False, first=False, duration=30)
    skipped = _sample(case="v", passed=False, skipped=True)
    report = metrics([first, repaired, failed, skipped])
    assert report["samples"] == 4 and report["executed"] == 3
    assert report["skipped"] == 1
    assert report["first_pass"] == 1 and report["repaired_pass"] == 1
    assert report["passed"] == 2
    assert report["first_pass_rate"] == pytest.approx(33.33, abs=0.01)
    assert report["repair_attempted"] == 1
    assert report["repaired_pass_rate"] == pytest.approx(100.0)
    assert report["final_pass_rate"] == pytest.approx(66.67, abs=0.01)
    assert report["mean_tool_steps"] == pytest.approx(2.0)
    assert report["mean_tokens"] == pytest.approx(10.0)
    assert report["mean_duration_ms"] == pytest.approx(16.67, abs=0.01)
    grouped = summarize([first, repaired, failed, skipped])
    assert set(grouped["by_case"]) == {"a", "b", "c", "v"}
    assert grouped["by_model"]["model"]["executed"] == 3


def test_cancel_rate_and_vision_skip_are_counted():
    recovered = _sample(passed=True, first=False, cancel=True, recovered=True)
    not_recovered = _sample(passed=False, cancel=True)
    report = metrics([recovered, not_recovered])
    assert report["cancel_triggered"] == 2
    assert report["cancel_recovered"] == 1
    assert report["cancel_recovery_rate"] == 50.0
    skipped = metrics([_sample(skipped=True)])
    assert skipped["executed"] == 0 and skipped["final_pass_rate"] == 0.0
    forced = _sample(passed=False, first=False, cancel=True)
    forced["forced_cancel"] = True
    clean = _sample(passed=True, first=True)
    separated = metrics([forced, clean])
    assert separated["first_pass"] == 1
    assert separated["first_pass_evaluable"] == 1
    assert separated["first_pass_rate"] == 100.0


def test_seeded_provider_only_adds_a_recorded_seed():
    provider = cli.SeededProvider(7)
    payload = provider._payload([], [], ProviderConfig(base_url="http://x", model="m"))
    assert payload["seed"] == 7
    assert "seed" not in cli.SeededProvider(None)._payload(
        [], [], ProviderConfig(base_url="http://x", model="m")
    )
    assert cli._parse_seeds("0, 2") == [0, 2]
    assert cli._parse_seeds("none") == [None]
    assert cli._parse_models("", "active") == ["active"]
    assert cli._parse_models("a, b", "") == ["a", "b"]


def test_cli_dry_run_never_calls_models_or_run_suite(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        cli.AgentConfigStore,
        "load",
        lambda self: AgentConfig(
            provider=ProviderConfig(base_url="http://x", model="active")
        ),
    )

    def forbidden(*args, **kwargs):
        raise AssertionError("run_suite must not run without --live")

    monkeypatch.setattr(cli, "run_suite", forbidden)
    code = cli.main(
        ["--dry-run", "--models", "m", "--seeds", "0", "--filter", "two_equal_holes"]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "未调用真实模型" in out and "1 案例" in out

    code = cli.main(["--models", "m", "--filter", "two_equal_holes"])
    assert code == 2
    assert "未加 --live" in capsys.readouterr().err


def test_cli_live_wires_suite_artifacts_and_report(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        cli.AgentConfigStore,
        "load",
        lambda self: AgentConfig(
            provider=ProviderConfig(base_url="http://x", model="active")
        ),
    )
    seen = {}

    def fake_run_suite(suite, config, models, seeds, factory, **kwargs):
        seen.update({"models": models, "seeds": seeds, "cases": len(suite)})
        sample = _sample()
        sample["workspace"] = str(tmp_path)
        kwargs["on_sample"](sample, tmp_path)
        return [sample]

    monkeypatch.setattr(cli, "run_suite", fake_run_suite)
    out = tmp_path / "out"
    code = cli.main(
        [
            "--live",
            "--models",
            "m",
            "--seeds",
            "0",
            "--out",
            str(out),
            "--filter",
            "two_equal_holes",
        ]
    )
    assert code == 0
    assert seen == {"models": ["m"], "seeds": [0], "cases": 1}
    report = json.loads((out / "report.json").read_text("utf-8"))
    assert report["summary"]["overall"]["final_pass_rate"] == 100.0
    assert (out / "summary.txt").is_file()
    assert (out / "failures.json").is_file()
    assert report["samples"][0]["artifacts"]
    assert "首次通过率" in capsys.readouterr().out