# -*- coding: utf-8 -*-
"""Project scaffold tool (P2)."""
from __future__ import annotations

import json

from cq_editor.agent.contracts import ToolContext
from cq_editor.agent.tools.registry import build_default_registry
from cq_editor.agent.tools.scaffold import ScaffoldProjectTool


def _run(root, **arguments):
    tool = ScaffoldProjectTool()
    result = tool.run(arguments, ToolContext(None, str(root)))
    return result, json.loads(result.content)


def test_scaffold_creates_the_standard_layout(tmp_path):
    result, payload = _run(tmp_path, starter=True)
    assert result.is_error is False
    assert payload["ok"] is True
    for relative in (
        "src",
        "src/lib",
        "vendor",
        "STEP",
        "STL",
        "GLB",
        "3MF",
        "DXF",
        "tmp",
    ):
        assert (tmp_path / relative).is_dir(), relative
    assert (tmp_path / ".gitignore").is_file()
    assert "/STEP/" in (tmp_path / ".gitignore").read_text(encoding="utf-8")
    starter = (tmp_path / "src/model.py").read_text(encoding="utf-8")
    assert "show_object" in starter
    assert "def build_plate" in starter
    assert "src/model.py" in payload["created"]


def test_scaffold_never_overwrites_existing_files(tmp_path):
    _run(tmp_path)
    edited = "# 用户改过的脚本\nshow_object(Box(1, 1, 1), name='x')\n"
    (tmp_path / "src/model.py").write_text(edited, encoding="utf-8")

    _, payload = _run(tmp_path)

    assert payload["ok"] is True
    assert "src/model.py" in payload["skipped"]
    assert (tmp_path / "src/model.py").read_text(encoding="utf-8") == edited


def test_scaffold_can_skip_the_starter_and_stays_inside_the_workspace(tmp_path):
    folder = tmp_path / "project"
    _, payload = _run(folder, starter=False)
    assert payload["ok"] is True
    assert (folder / "src/lib").is_dir()
    assert not (folder / "src/model.py").exists()

    outside_result, outside = _run(tmp_path, path="../escape")
    assert outside_result.is_error is True
    assert outside["error"] == "path_outside_workspace"


def test_scaffold_reports_a_path_conflict(tmp_path):
    (tmp_path / "src").write_text("not a directory", encoding="utf-8")
    result, payload = _run(tmp_path)
    assert result.is_error is True
    assert payload["error"] == "path_conflict"


def test_scaffold_is_registered_on_the_worker_lane():
    tool = build_default_registry().get("scaffold_project")
    assert tool is not None
    assert tool.spec.execution.value == "worker"