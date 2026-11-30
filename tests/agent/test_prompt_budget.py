# -*- coding: utf-8 -*-
"""Priority-based system-prompt fitting (readagent1.md item 3)."""
from __future__ import annotations

from cq_editor.agent.prompt import (
    build_system_prompt,
    build_system_prompt_with_fit,
)


def _context(code_size: int = 20_000) -> dict:
    return {
        "filename": "model.py",
        "workspace_root": "D:/work",
        "code": "y" * code_size,
        "line_count": 500,
        "revision": "rev-1",
        "objects": [
            {"name": "Box{}".format(index), "type": "Solid", "depth": 0}
            for index in range(60)
        ],
        "skills": [
            {
                "name": "gear_{}".format(index),
                "title": "齿轮",
                "description": "齿轮建模说明。" * 20,
            }
            for index in range(20)
        ],
        "project_instructions": {
            "path": "NOVADES.md",
            "content": "项目规范。" * 2_000,
        },
        "design_constraints": {
            "units": "mm",
            "dimensions": [
                {"label": "壁厚", "value": "3", "unit": "mm"},
            ],
            "corrections": [],
            "prohibitions": ["不要倒角"],
        },
        "document_switch": {"from": "D:/work/a.py", "to": "D:/work/b.py"},
        "revision_since_submit": {"submitted": "r1", "current": "r2"},
        "error": {"summary": "ValueError: bad geometry", "traceback": "x" * 4_000},
    }


def test_budget_clips_the_workspace_snapshot_first():
    context = _context()
    fit = build_system_prompt_with_fit(context, [], max_chars=12_000)

    assert fit.before > fit.after
    assert len(fit.text) <= 12_000
    assert any(item.startswith("snapshot.code") for item in fit.reductions)
    assert "get_editor_code" in fit.text
    # Safety notes and structured constraints are never the first to go.
    assert "本会话历史来自文档" in fit.text
    assert "设计约束" in fit.text
    assert "壁厚=3 mm" in fit.text


def test_tiny_budget_drops_the_snapshot_but_keeps_constraints():
    fit = build_system_prompt_with_fit(_context(), [], max_chars=2_000)

    assert len(fit.text) <= 2_000
    assert any(item.startswith("snapshot.") for item in fit.reductions)
    assert "设计约束" in fit.text
    assert "壁厚=3 mm" in fit.text
    assert "本会话历史来自文档" in fit.text


def test_default_prompt_keeps_the_full_snapshot():
    code = "y" * 15_000
    prompt = build_system_prompt(_context(code_size=len(code)))
    assert code in prompt
    assert "设计约束" in prompt


def test_impossible_prompt_reports_it_does_not_fit():
    fit = build_system_prompt_with_fit(_context(), [], max_chars=200)
    assert fit.fits is False
    assert fit.text


def test_default_prompt_carries_the_check_loop():
    prompt = build_system_prompt(_context())
    assert "建模与检查循环" in prompt
    assert "未检查" in prompt
    assert "model_current=false" in prompt


def test_tight_budget_keeps_every_skill_name_while_lower_blocks_can_shrink():
    context = _context()
    context["skills"] = [
        {"name": "skill_{}".format(index), "title": "标题", "description": "说明" * 20}
        for index in range(20)
    ]
    fit = build_system_prompt_with_fit(context, [], max_chars=18_000)
    # The runtime error (rank 70) is cut before the catalogue (rank 65).
    assert "runtime.error:clipped" in fit.reductions
    assert not any(item.startswith("skills") for item in fit.reductions)
    assert "skill_19 — 标题" in fit.text

    # Once the catalogue is compacted it stays whole: the project rules
    # (rank 50) shrink instead, and no name is cut mid-word.
    for limit in (15_000, 9_000):
        fit = build_system_prompt_with_fit(context, [], max_chars=limit)
        assert len(fit.text) <= limit
        assert "skills:compacted" in fit.reductions
        assert "skills:clipped" not in fit.reductions
        assert "instructions:clipped" in fit.reductions
        assert all("skill_{}".format(index) in fit.text for index in range(20))
        assert "skill_19 — 标题" not in fit.text
        assert "load_skill" in fit.text


def test_compact_form_is_cut_only_after_every_optional_block_is_at_its_floor():
    context = _context()
    context["skills"] = [
        {"name": "skill_{}".format(index), "title": "标题", "description": "说明"}
        for index in range(20)
    ]
    fit = build_system_prompt_with_fit(context, [], max_chars=5_000)
    assert fit.fits
    assert "设计约束" in fit.text and "壁厚=3 mm" in fit.text


def test_catalogue_reports_skills_beyond_the_listed_limit():
    context = _context()
    context["skills"] = [
        {"name": "skill_{}".format(index), "title": "t", "description": "d"}
        for index in range(23)
    ]
    text = build_system_prompt(context)
    assert "skill_19" in text and "skill_20" not in text
    assert "另有 3 个技能未列出" in text