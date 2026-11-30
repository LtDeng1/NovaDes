# -*- coding: utf-8 -*-
"""On-demand skills and project instruction files (readagent.md item 8)."""
from __future__ import annotations

import json

from cq_editor.agent.contracts import ToolContext
from cq_editor.agent.prompt import build_system_prompt
from cq_editor.agent.skills import SkillCatalog, load_project_instructions
from cq_editor.agent.tools.registry import build_default_registry
from cq_editor.agent.tools.skills import LoadSkillTool


def _workspace_skill(root, stem, title, body, description):
    folder = root / ".novades" / "skills"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "{}.md".format(stem)).write_text(
        "# {}\n\n{}\n\n{}".format(title, description, body), encoding="utf-8"
    )


def test_builtin_skills_are_listed_and_loaded_on_demand(tmp_path):
    catalog = SkillCatalog(str(tmp_path))
    names = {item["name"] for item in catalog.metadata()}
    assert {"gears", "sheet_metal", "assembly", "fillet_repair"} <= names

    tool = LoadSkillTool()
    ctx = ToolContext(None, str(tmp_path))
    result = tool.run({"name": "gears"}, ctx)
    payload = json.loads(result.content)
    assert payload["ok"] is True
    assert "中心距" in payload["content"]
    assert payload["source"] == "builtin"

    missing = tool.run({"name": "not-a-skill"}, ctx)
    error = json.loads(missing.content)
    assert error["ok"] is False and error["error"] == "unknown_skill"
    assert {item["name"] for item in error["available"]} >= {"gears"}


def test_workspace_skills_extend_and_override_builtins(tmp_path):
    _workspace_skill(
        tmp_path,
        "fixture",
        "自定义夹具",
        "- 使用定位销，先定基准面。",
        "快速夹紧夹具的参数和定位规则。",
    )
    _workspace_skill(
        tmp_path, "gears", "公司齿轮规范", "- 统一使用 20° 压力角。", "公司齿轮规范。"
    )
    catalog = SkillCatalog(str(tmp_path))
    custom = catalog.load("fixture")
    assert custom is not None and custom.title == "自定义夹具"
    assert custom.source == "workspace"
    assert "定位销" in custom.content
    gears = catalog.load("gears")
    assert gears.source == "workspace" and "20°" in gears.content


def test_project_instructions_prefer_novades_md_and_truncate(tmp_path):
    (tmp_path / "NOVADES.md").write_text(
        "# 项目规范\n单位：毫米\n导出：STEP\n", encoding="utf-8"
    )
    (tmp_path / "AGENTS.md").write_text("另一个规范", encoding="utf-8")
    info = load_project_instructions(str(tmp_path))
    assert info["path"] == "NOVADES.md"
    assert "单位：毫米" in info["content"]
    assert info["truncated"] is False

    truncated = load_project_instructions(str(tmp_path), limit=5)
    assert truncated["truncated"] is True
    assert truncated["content"].startswith("# 项目")


def test_instructions_live_in_nested_novades_folder(tmp_path):
    folder = tmp_path / ".novades"
    folder.mkdir()
    (folder / "instructions.md").write_text("材料：6061 铝", encoding="utf-8")
    info = load_project_instructions(str(tmp_path))
    assert info["path"] == ".novades/instructions.md"
    assert "6061" in info["content"]
    assert load_project_instructions(str(tmp_path / "missing")) is None


def test_prompt_contains_skill_metadata_without_full_text(tmp_path):
    _workspace_skill(tmp_path, "fixture", "夹具", "完整规则正文", "夹具说明。")
    catalog = SkillCatalog(str(tmp_path))
    (tmp_path / "NOVADES.md").write_text("单位：毫米", encoding="utf-8")
    prompt = build_system_prompt(
        {
            "workspace_root": str(tmp_path),
            "skills": catalog.metadata(),
            "project_instructions": load_project_instructions(str(tmp_path)),
        }
    )
    assert "可用建模技能" in prompt
    assert "gears" in prompt and "夹具" in prompt
    assert "完整规则正文" not in prompt
    assert "项目规范（NOVADES.md）" in prompt
    assert "单位：毫米" in prompt
    assert "load_skill" in prompt
    assert "inspect_geometry" in prompt


def test_default_registry_exposes_skill_and_geometry_tools():
    registry = build_default_registry()
    assert registry.get("load_skill") is not None
    assert registry.get("inspect_geometry") is not None
    assert registry.get("inspect_geometry").spec.risk.value == "read"