# -*- coding: utf-8 -*-
"""Local edits stay the preferred path for small changes.

The prompt and tool descriptions are part of the model interface, so a
regression that tells the model to rewrite the whole script for a one-line
change is a product regression, not just wording.
"""
from __future__ import annotations

from cq_editor.agent.prompt_base import BASE_SYSTEM_PROMPT, CHECK_GUIDANCE
from cq_editor.agent.tools.registry import build_default_registry


def _specs():
    return {item["name"]: item for item in build_default_registry().describe()}


def test_edit_code_description_prefers_precise_replacement():
    edit = _specs()["edit_code"]
    description = edit["description"]
    assert "局部修改优先" in description
    assert "expected_revision" in description
    assert "整份重写" in description
    assert "old_string" in description
    assert "expected_revision" in edit["parameters"]["properties"]


def test_whole_script_tools_warn_that_they_are_for_rewrites():
    specs = _specs()
    write_and_run = specs["write_and_run"]["description"]
    write_code = specs["write_code"]["description"]
    assert "只用于新建脚本" in write_and_run
    assert "局部修改先 edit_code" in write_and_run
    assert "整份重写" in write_code
    assert "局部修改优先用 edit_code" in write_code


def test_system_prompt_keeps_the_same_edit_policy():
    assert "只有新建脚本或整份重写" in BASE_SYSTEM_PROMPT
    assert "不要为小改动重写整份长脚本" in BASE_SYSTEM_PROMPT
    assert "summary.text" in CHECK_GUIDANCE
    assert "未检查" in CHECK_GUIDANCE