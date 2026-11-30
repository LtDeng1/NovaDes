# -*- coding: utf-8 -*-
"""Skill frontmatter and section loading (P0)."""
from __future__ import annotations

import json

from cq_editor.agent.contracts import ToolContext
from cq_editor.agent.skill_files import (
    RESOURCE_CONTENT_LIMIT,
    SKILL_CONTENT_LIMIT,
    read_section,
    section_titles,
)
from cq_editor.agent.skills import SkillCatalog
from cq_editor.agent.tools.skills import LoadSkillTool


def _skill(root, name, text, resources=None):
    folder = root / ".novades" / "skills" / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "SKILL.md").write_text(text, encoding="utf-8")
    for path, content in (resources or {}).items():
        target = folder / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return folder


def _catalog(root):
    return SkillCatalog(str(root), user_root="")


def test_frontmatter_overrides_name_title_description_and_license(tmp_path):
    _skill(
        tmp_path,
        "folder_name",
        """\
---
name: fixture_contract
title: 夹具契约
description: >
  用于测试的
  夹具说明。
license: MIT
metadata:
  version: "1.0"
  author: test
---
# 正文标题

正文第一段。
""",
    )
    skill = _catalog(tmp_path).load("fixture_contract")
    assert skill is not None
    assert skill.name == "fixture_contract"
    assert skill.title == "夹具契约"
    assert skill.description == "用于测试的 夹具说明。"
    assert skill.license == "MIT"
    assert skill.extra == {"version": "1.0", "author": "test"}
    assert "name: fixture_contract" not in skill.content
    assert skill.content.startswith("# 正文标题")
    info = skill.metadata()
    assert info["license"] == "MIT"
    assert info["metadata"]["version"] == "1.0"


def test_invalid_or_missing_frontmatter_falls_back_to_heading(tmp_path):
    _skill(
        tmp_path,
        "loose",
        "# 松散技能\n\n没有 frontmatter 的技能。",
    )
    _skill(
        tmp_path,
        "broken",
        "---\n这不是合法的键值\n---\n# 坏块\n\n按正文处理。",
    )
    catalog = _catalog(tmp_path)
    loose = catalog.load("loose")
    assert loose.title == "松散技能"
    assert loose.description == "没有 frontmatter 的技能。"
    broken = catalog.load("broken")
    assert broken.title == "坏块"
    assert "这不是合法的键值" in broken.content


def test_unclosed_frontmatter_is_content_not_metadata(tmp_path):
    _skill(tmp_path, "unclosed", "---\nname: x\n# 标题\n\n正文")
    skill = _catalog(tmp_path).load("unclosed")
    assert skill.name == "unclosed"
    assert "name: x" in skill.content


def test_section_lookup_ignores_code_fences_and_includes_subsections():
    text = """\
# 技能

## 检查

检查正文。

### 子项

子项正文。

## 报告

报告正文。

## 示例

```python
# 这不是标题
```
"""
    assert section_titles(text) == ("技能", "检查", "子项", "报告", "示例")
    section = read_section(text, "检查")
    assert section is not None
    assert "检查正文" in section and "子项正文" in section
    assert "报告正文" not in section
    assert read_section(text, "# 检查") == section
    assert read_section(text, "不存在") is None


def test_load_skill_returns_sections_and_one_section(tmp_path):
    _skill(
        tmp_path,
        "sectioned",
        """\
---
name: sectioned
description: 章节测试。
---
# 技能

## 检查
检查正文。

## 报告
报告正文。
""",
    )
    tool = LoadSkillTool()
    ctx = ToolContext(None, str(tmp_path))
    full = json.loads(tool.run({"name": "sectioned"}, ctx).content)
    assert full["ok"] is True
    assert full["sections"] == ["技能", "检查", "报告"]
    assert "报告正文" in full["content"]

    one = json.loads(
        tool.run({"name": "sectioned", "section": "检查"}, ctx).content
    )
    assert one["ok"] is True
    assert one["section"] == "检查"
    assert "检查正文" in one["content"]
    assert "报告正文" not in one["content"]

    missing = json.loads(
        tool.run({"name": "sectioned", "section": "不存在"}, ctx).content
    )
    assert missing["ok"] is False
    assert missing["error"] == "unknown_section"


def test_resource_section_is_read_from_the_resource(tmp_path):
    _skill(
        tmp_path,
        "with_notes",
        "---\nname: with_notes\ndescription: 资源测试。\n---\n# 技能\n",
        {
            "notes.md": "# 笔记\n\n## 尺寸\n尺寸正文。\n\n## 其他\n其他正文。\n"
        },
    )
    tool = LoadSkillTool()
    ctx = ToolContext(None, str(tmp_path))
    payload = json.loads(
        tool.run(
            {
                "name": "with_notes",
                "resource": "notes.md",
                "section": "尺寸",
            },
            ctx,
        ).content
    )
    assert payload["ok"] is True
    assert payload["resource"]["content"].startswith("## 尺寸")
    assert "尺寸正文" in payload["resource"]["content"]
    assert "其他正文" not in payload["resource"]["content"]


def test_content_limits_cover_full_workflow_documents():
    assert SKILL_CONTENT_LIMIT >= 30_000
    assert RESOURCE_CONTENT_LIMIT >= 20_000


def test_new_builtin_guides_are_listed_and_loaded(tmp_path):
    catalog = _catalog(tmp_path)
    names = {item["name"] for item in catalog.metadata()}
    assert {"model_contract", "inspection", "snapshot_review", "manufacturing"} <= names
    inspection = catalog.load("inspection")
    assert inspection is not None
    assert "未检查" in inspection.content
    assert "check_acceptance" in inspection.content
    assert "load_skill" not in inspection.content