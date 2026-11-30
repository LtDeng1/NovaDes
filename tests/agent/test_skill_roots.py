# -*- coding: utf-8 -*-
"""Skill roots, SKILL.md directories and resources (readagent item 7)."""
from __future__ import annotations

import json

from cq_editor.agent.contracts import ToolContext
from cq_editor.agent.skills import SkillCatalog
from cq_editor.agent.tools.skills import LoadSkillTool


def _flat(root, relative, name, text):
    folder = root / relative
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "{}.md".format(name)).write_text(text, encoding="utf-8")


def _directed(root, relative, name, text, resources=None):
    folder = root / relative / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "SKILL.md").write_text(text, encoding="utf-8")
    for path, content in (resources or {}).items():
        target = folder / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return folder


def test_user_root_and_empty_user_root(tmp_path):
    home = tmp_path / "home"
    _flat(home, ".novades/skills", "user_rule", "# 用户技能\n\n用户级规则。")
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    catalog = SkillCatalog(str(workspace), user_root=str(home))
    skill = catalog.load("user_rule")
    assert skill is not None
    assert skill.scope == "user" and skill.source == "user"

    disabled = SkillCatalog(str(workspace), user_root="")
    assert disabled.load("user_rule") is None


def test_project_roots_override_agents_with_novades(tmp_path):
    _flat(tmp_path, ".agents/skills", "company", "# 公司规范\n\nagents 版本。")
    _flat(tmp_path, ".novades/skills", "company", "# 公司规范\n\nnovades 版本。")
    catalog = SkillCatalog(str(tmp_path), user_root="")
    skill = catalog.load("company")
    assert skill.scope == "project"
    assert "novades 版本" in skill.content


def test_skill_directory_lists_and_reads_resources(tmp_path):
    _directed(
        tmp_path,
        ".novades/skills",
        "fixture",
        "# 自定义夹具\n\n定位规则。",
        {"templates/plate.py": "PLATE = 10", "notes.md": "参考说明"},
    )
    catalog = SkillCatalog(str(tmp_path), user_root="")
    skill = catalog.load("fixture")
    assert skill is not None
    assert "定位规则" in skill.content
    assert "templates/plate.py" in skill.resources
    assert "notes.md" in skill.resources
    assert "SKILL.md" not in skill.resources

    loaded, info = catalog.resource("fixture", "templates/plate.py")
    assert loaded is not None and info["content"] == "PLATE = 10"


def test_load_skill_tool_returns_resource_and_blocks_traversal(tmp_path):
    outside = tmp_path / "secret.md"
    outside.write_text("绝不外泄", encoding="utf-8")
    _directed(
        tmp_path,
        ".novades/skills",
        "fixture",
        "# 夹具\n\n定位规则。",
        {"templates/plate.py": "PLATE = 10"},
    )
    tool = LoadSkillTool()
    ctx = ToolContext(None, str(tmp_path))

    payload = json.loads(
        tool.run(
            {"name": "fixture", "resource": "templates/plate.py"}, ctx
        ).content
    )
    assert payload["ok"] is True
    assert payload["scope"] == "project"
    assert "templates/plate.py" in payload["resources"]
    assert payload["resource"]["content"] == "PLATE = 10"

    escaped = json.loads(
        tool.run({"name": "fixture", "resource": "../../secret.md"}, ctx).content
    )
    assert escaped["ok"] is False
    assert escaped["error"] == "unknown_resource"
    assert "绝不外泄" not in escaped.get("resource", {}).get("content", "")


def test_flat_and_directory_skills_coexist(tmp_path):
    _flat(tmp_path, ".novades/skills", "flat_one", "# 扁平\n\n扁平技能。")
    _directed(
        tmp_path, ".novades/skills", "dir_one", "# 目录\n\n目录技能。"
    )
    catalog = SkillCatalog(str(tmp_path), user_root="")
    names = {item["name"] for item in catalog.metadata()}
    assert {"flat_one", "dir_one"} <= names


def test_skills_without_body_are_not_listed(tmp_path):
    """Frontmatter or headings alone advertise a skill that loads as empty."""
    _directed(
        tmp_path,
        ".novades/skills",
        "meta_only",
        "---\nname: meta_only\ndescription: 只有元数据。\n---\n",
    )
    _directed(
        tmp_path, ".novades/skills", "headings_only", "# 只有标题\n\n## 小节\n"
    )
    _flat(tmp_path, ".novades/skills", "blank", "   \n\n")
    _flat(tmp_path, ".novades/skills", "real", "# 正文\n\n有正文。")
    catalog = SkillCatalog(str(tmp_path), user_root="")

    names = {item["name"] for item in catalog.metadata()}
    assert {"meta_only", "headings_only", "blank"}.isdisjoint(names)
    assert "real" in names
    assert catalog.load("meta_only") is None


def test_heading_only_skill_stays_when_it_indexes_resources(tmp_path):
    """A bare SKILL.md beside references/ is a normal catalog-style skill."""
    _directed(
        tmp_path,
        ".novades/skills",
        "index_only",
        "---\nname: index_only\ndescription: 目录型技能。\n---\n# 目录\n",
        {"references/notes.md": "# 笔记\n\n正文。"},
    )
    catalog = SkillCatalog(str(tmp_path), user_root="")

    skill = catalog.load("index_only")
    assert skill is not None
    assert skill.resources == ("references/notes.md",)
    assert catalog.resource("index_only", "references/notes.md")[1]["content"]
    # A non-skill file beside it does not count as a resource.
    _directed(
        tmp_path,
        ".novades/skills",
        "no_resources",
        "---\nname: no_resources\ndescription: 没有资源。\n---\n# 目录\n",
    )
    assert catalog.load("no_resources") is None