# -*- coding: utf-8 -*-
"""Headless model corpus and eval runner (P2)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from evals import runner
from evals import run_models as cli

BOX_SCRIPT = """\
from build123d import *
show_object(Box(10, 20, 30), name="box")
"""


def _manifest(path: Path, models: list) -> Path:
    target = path / "models.json"
    target.write_text(
        json.dumps({"version": 1, "models": models}, ensure_ascii=False),
        encoding="utf-8",
    )
    return target


def test_manifest_keeps_only_entries_with_a_file(tmp_path):
    manifest = _manifest(
        tmp_path,
        [
            {"name": "box", "file": "box.py", "checks": []},
            {"name": "missing"},
            "junk",
        ],
    )
    assert [item["name"] for item in runner.load_manifest(manifest)] == ["box"]

    plain = tmp_path / "plain.json"
    plain.write_text(
        json.dumps([{"file": "a.py"}, {"file": ""}]),
        encoding="utf-8",
    )
    assert [item["file"] for item in runner.load_manifest(plain)] == ["a.py"]
    with pytest.raises(ValueError):
        runner.load_manifest(_manifest(tmp_path, {"not": "a list"}))


def test_model_path_rejects_escape_and_missing_files(tmp_path):
    (tmp_path / "parts").mkdir()
    script = tmp_path / "parts" / "box.py"
    script.write_text(BOX_SCRIPT, encoding="utf-8")
    assert runner.model_path(tmp_path, "parts/box.py") == script.resolve()
    with pytest.raises(ValueError):
        runner.model_path(tmp_path, "../escape.py")
    with pytest.raises(FileNotFoundError):
        runner.model_path(tmp_path, "parts/missing.py")


def test_run_model_imports_the_brep_and_evaluates_checks(tmp_path):
    (tmp_path / "box.py").write_text(BOX_SCRIPT, encoding="utf-8")
    result = runner.run_model(
        {
            "name": "box",
            "file": "box.py",
            "checks": [
                {"kind": "size", "axis": "z", "value": 30.0, "tolerance": 0.01},
                {"kind": "solid_count", "value": 1, "tolerance": 0},
                {"kind": "volume", "value": 6000.0, "tolerance": 0.01},
            ],
        },
        tmp_path,
        deep=True,
    )

    assert result["ok"] is True, result
    assert result["object_count"] == 1
    assert result["solid_count"] == 1
    assert result["volume"] == 6000.0
    assert result["acceptance"]["passed"] == 3
    assert result["deep"]["ok"] is True
    assert result["deep"]["summary"]["unsound"] == []
    assert result["import_errors"] == []


def test_run_model_reports_failed_criteria_and_script_errors(tmp_path):
    (tmp_path / "box.py").write_text(BOX_SCRIPT, encoding="utf-8")
    failed = runner.run_model(
        {
            "file": "box.py",
            "checks": [
                {"kind": "size", "axis": "x", "value": 11.0, "tolerance": 0.1}
            ],
        },
        tmp_path,
    )
    assert failed["ok"] is False
    assert failed["acceptance"]["failed"] == 1
    assert "overall_size_x" in failed["acceptance"]["failures"][0]

    bad = tmp_path / "bad.py"
    bad.write_text("raise RuntimeError('boom')\n", encoding="utf-8")
    broken = runner.run_model({"file": "bad.py", "checks": []}, tmp_path)
    assert broken["ok"] is False
    assert "boom" in broken["error"]


def test_run_model_rejects_invalid_checks(tmp_path):
    (tmp_path / "box.py").write_text(BOX_SCRIPT, encoding="utf-8")
    result = runner.run_model(
        {"file": "box.py", "checks": [{"kind": "nope"}]}, tmp_path
    )
    assert result["ok"] is False
    assert result["error"].startswith("invalid_checks")


def test_run_model_cleans_the_process_temp_directory(tmp_path, monkeypatch):
    from build123d import Box, export_brep

    temp = tmp_path / "run"
    temp.mkdir()
    export_brep(Box(10, 10, 10), str(temp / "0000.brep"))
    outcome = {
        "ok": True,
        "objects": [{"name": "box", "brep": str(temp / "0000.brep")}],
        "temp_dir": str(temp),
    }
    (tmp_path / "box.py").write_text(BOX_SCRIPT, encoding="utf-8")
    monkeypatch.setattr(
        runner, "run_script_process", lambda *args, **kwargs: outcome
    )

    result = runner.run_model(
        {
            "file": "box.py",
            "checks": [{"kind": "volume", "value": 1000.0, "tolerance": 0.01}],
        },
        tmp_path,
    )

    assert result["ok"] is True, result
    assert temp.exists() is False


def test_cli_filters_models_and_sets_the_exit_code(tmp_path, monkeypatch, capsys):
    manifest = _manifest(
        tmp_path,
        [
            {"name": "box", "file": "box.py"},
            {"name": "bad", "file": "bad.py"},
        ],
    )
    (tmp_path / "models").mkdir()
    seen = []

    def fake_run(model, models_dir, deep=False, timeout=300.0):
        seen.append((model["file"], Path(models_dir).name, deep))
        return {
            "file": model["file"],
            "ok": model["file"] == "box.py",
            "duration_ms": 1,
            "acceptance": {"failures": []},
            "import_errors": [],
        }

    monkeypatch.setattr(cli, "run_model", fake_run)
    code = cli.main(
        [
            "--manifest",
            str(manifest),
            "--filter",
            "box",
            "--deep",
            "--json",
        ]
    )

    assert code == 0
    assert seen == [("box.py", "models", True)]
    report = json.loads(capsys.readouterr().out)
    assert report["passed"] == 1

    code = cli.main(["--manifest", str(manifest), "--filter", "bad"])
    assert code == 1
    assert "bad" in capsys.readouterr().out


def test_the_shipped_corpus_is_valid_and_covers_several_shapes():
    manifest = Path(__file__).resolve().parents[2] / "evals" / "models.json"
    models = runner.load_manifest(manifest)
    assert len(models) >= 8
    assert {"plate", "bracket", "flange", "assembly", "enclosure"} <= {
        item["name"] for item in models
    }
    for item in models:
        assert item.get("checks"), item["name"]
        assert runner.model_path(manifest.parent / "models", item["file"])

def test_prompt_eval_shim_delegates_to_the_closed_loop_cli(monkeypatch):
    from evals import run_prompt_eval

    seen = []

    def fake_main(argv=None):
        seen.append(list(argv or []))
        return 3

    monkeypatch.setattr(run_prompt_eval, "agent_main", fake_main)
    assert run_prompt_eval.main(["--list"]) == 3
    assert seen == [["--list"]]
