# -*- coding: utf-8 -*-
"""Artifact tree, replay record and report tests for the capability eval."""
from __future__ import annotations

import json
from pathlib import Path

from evals.agent_report import load_replay, replay_command, write_sample
from evals.agent_summary import format_summary, write_report


def _record(index, kind, ok, screenshot=""):
    return {
        "index": index,
        "kind": kind,
        "user_text": "prompt" if index == 0 else "独立验收未通过：尺寸不符",
        "status": "incomplete",
        "completion": {"status": "incomplete"},
        "cancelled": False,
        "cancel_triggered": False,
        "tool_steps": 2,
        "tool_names": ["write_and_run", "check_geometry"],
        "tokens": 123,
        "usage": {"total_tokens": 123},
        "duration_ms": 5,
        "trace": {"run_id": "run_1", "phases": {"model": 1.0}},
        "events": [
            {"type": "run.started", "data": {}},
            {"type": "tool.result", "data": {"name": "write_and_run"}},
        ],
        "messages": [
            {"role": "user", "content": "prompt"},
            {"role": "assistant", "content": "", "tool_calls": []},
        ],
        "evaluation": {
            "ok": ok,
            "acceptance": {"ok": ok, "failures": [] if ok else ["尺寸不符"]},
            "clearances": [
                {"objects": ["base", "cover"], "actual": 3, "passed": True}
            ],
            "deep": {"ok": True, "summary": {"unsound": []}},
            "version_ok": ok,
            "model_version": {"model_current": ok, "version_verified": True},
        },
        "script": "from build123d import Box\n",
        "runtime_error": None,
        "model_version": {
            "script_revision": "rev",
            "model_revision": "rev",
            "model_current": ok,
            "version_verified": True,
        },
        "last_run": {"ok": ok},
        "screenshot": screenshot,
    }


def _sample(workspace, screenshot, passed):
    evaluation = _record(0, "initial", passed, screenshot)["evaluation"]
    return {
        "case": "plate",
        "category": "dimension",
        "model": "vendor/model",
        "seed": 3,
        "case_spec": {
            "id": "plate",
            "category": "dimension",
            "prompt": "创建安装板",
            "source": "from build123d import Box\n",
            "assets": ["ref/top.png"],
            "checks": [{"kind": "solid_count", "value": 1}],
            "clearances": [],
            "repair_attempts": 1,
            "requires_vision": True,
            "cancel_on_tool": "",
            "recovery_prompt": "",
        },
        "workspace": str(workspace),
        "attempts": [
            _record(0, "initial", False, screenshot),
            _record(1, "repair", passed, screenshot),
        ],
        "first_pass": False,
        "repaired_pass": passed,
        "passed": passed,
        "cancel_triggered": False,
        "cancel_recovered": False,
        "repair_attempts": 1,
        "final_evaluation": evaluation,
        "final_script": "from build123d import Box\npart = Box(30, 20, 6)\n",
        "final_model_version": {"model_current": passed, "version_verified": True},
        "screenshot": screenshot,
        "duration_ms": 42,
        "skipped": False,
    }


def _workspace(tmp_path):
    workspace = tmp_path / "workspace"
    asset = workspace / "ref" / "top.png"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(b"png")
    shot = workspace / "shot.png"
    shot.write_bytes(b"png")
    return workspace, shot


def test_write_sample_saves_conversation_geometry_script_and_replay(tmp_path):
    workspace, shot = _workspace(tmp_path)
    sample = _sample(workspace, str(shot), True)
    folder = write_sample(tmp_path / "out", sample)
    expected = {
        "acceptance.json",
        "clearances.json",
        "conversation.json",
        "events.jsonl",
        "final_script.py",
        "geometry.json",
        "model_version.json",
        "replay.json",
        "sample.json",
        "screenshot.png",
        "assets",
        "attempt-0-initial",
        "attempt-1-repair",
    }
    assert expected <= {item.name for item in folder.iterdir()}
    assert folder == tmp_path / "out" / "samples" / "vendor_model" / "plate" / "seed-3"
    assert (folder / "assets" / "ref" / "top.png").is_file()
    assert (folder / "screenshot.png").read_bytes() == b"png"
    conversation = json.loads((folder / "conversation.json").read_text("utf-8"))
    assert conversation[0]["role"] == "user"
    events = (folder / "events.jsonl").read_text("utf-8").splitlines()
    assert len(events) == 2
    geometry = json.loads((folder / "geometry.json").read_text("utf-8"))
    assert "acceptance" not in geometry and geometry["version_ok"] is True
    acceptance = json.loads((folder / "acceptance.json").read_text("utf-8"))
    assert acceptance["ok"] is True
    assert (folder / "final_script.py").read_text("utf-8").startswith("from build123d")
    attempt = json.loads(
        (folder / "attempt-0-initial" / "result.json").read_text("utf-8")
    )
    assert attempt["tool_names"] == ["write_and_run", "check_geometry"]
    assert attempt["tool_steps"] == 2

    replay = load_replay(folder / "replay.json")
    assert replay["case"] == "plate"
    assert replay["checks"] == [{"kind": "solid_count", "value": 1}]
    assert replay["source"].startswith("from build123d")
    assert replay["assets"] == ["ref/top.png"]
    assert replay["asset_files"] == ["assets/ref/top.png"]
    assert replay["model"] == "vendor/model" and replay["seed"] == 3
    assert replay["requires_vision"] is True
    assert "--live --replay" in replay["command"]
    assert "x.json" in replay_command("x.json")
    saved = json.loads((folder / "sample.json").read_text("utf-8"))
    assert saved["artifacts"] == str(folder)
    assert [item["kind"] for item in saved["attempts"]] == ["initial", "repair"]
    assert "messages" not in saved["attempts"][0]


def test_write_report_lists_failures_but_skips_vision_skips(tmp_path):
    workspace, shot = _workspace(tmp_path)
    failed = _sample(workspace, str(shot), False)
    failed["artifact_dir"] = str(tmp_path / "failed")
    failed["export_check"] = {
        "ok": False,
        "stage": "measurement",
        "acceptance": {"failures": ["导出孔径不符"]},
        "compare": {"ok": False},
    }
    passed = _sample(workspace, str(shot), True)
    passed["artifact_dir"] = str(tmp_path / "passed")
    skipped = _sample(workspace, str(shot), True)
    skipped["skipped"] = True
    report = write_report(
        tmp_path / "out",
        [failed, passed, skipped],
        {
            "started_at": "2026-01-02T03:04:05Z",
            "models": ["vendor/model"],
            "seeds": [3],
            "case_count": 1,
            "output": str(tmp_path / "out"),
        },
    )
    assert (tmp_path / "out" / "report.json").is_file()
    failures = json.loads((tmp_path / "out" / "failures.json").read_text("utf-8"))
    assert len(failures["failures"]) == 1
    entry = failures["failures"][0]
    assert "尺寸不符" in entry["reason"]
    assert "版本不一致" in entry["reason"]
    assert "导出复测失败" in entry["reason"]
    assert "导出孔径不符" in entry["reason"]
    assert entry["replay"].endswith("replay.json")
    assert [item["kind"] for item in entry["attempts"]] == ["initial", "repair"]
    assert report["summary"]["overall"]["executed"] == 2
    assert report["summary"]["overall"]["skipped"] == 1
    assert report["summary"]["overall"]["final_pass_rate"] == 50.0
    text = (tmp_path / "out" / "summary.txt").read_text("utf-8")
    assert "最终通过率" in text and "失败样本 1 个" in text
    assert "首次通过率" in format_summary(report)