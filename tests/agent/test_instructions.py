# -*- coding: utf-8 -*-
"""Instruction scope, hash and change notification (readagent item 7)."""
from __future__ import annotations

from cq_editor.agent.events import EventType
from cq_editor.agent.instructions import (
    SCOPE_PROJECT,
    SCOPE_USER,
    apply_instruction_snapshot,
    instruction_hash,
    load_instructions,
    load_project_instructions,
    load_user_instructions,
)
from cq_editor.agent.prompt import build_system_prompt
from cq_editor.agent.session import AgentSession

from minimal_loop import make_loop, text_script


def test_project_file_carries_scope_hash_and_mtime(tmp_path):
    (tmp_path / "NOVADES.md").write_text("单位：毫米\n", encoding="utf-8")
    info = load_instructions(str(tmp_path), user_root="")
    assert info["scope"] == SCOPE_PROJECT
    assert info["path"] == "NOVADES.md"
    assert info["hash"] == instruction_hash("单位：毫米\n")
    assert len(info["hash"]) == 16
    assert info["mtime"] > 0
    assert load_project_instructions(str(tmp_path))["hash"] == info["hash"]


def test_user_file_is_the_fallback_and_can_be_disabled(tmp_path):
    home = tmp_path / "home"
    folder = home / ".novades"
    folder.mkdir(parents=True)
    (folder / "instructions.md").write_text("公司标准：6061", encoding="utf-8")
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    info = load_instructions(str(workspace), user_root=str(home))
    assert info["scope"] == SCOPE_USER
    assert info["path"] == "~/.novades/instructions.md"
    assert load_user_instructions(str(home))["hash"] == info["hash"]
    assert load_instructions(str(workspace), user_root="") is None


def test_project_file_wins_over_user_file(tmp_path):
    (tmp_path / "NOVADES.md").write_text("项目规则", encoding="utf-8")
    home = tmp_path / "home"
    folder = home / ".novades"
    folder.mkdir(parents=True)
    (folder / "instructions.md").write_text("用户规则", encoding="utf-8")
    info = load_instructions(str(tmp_path), user_root=str(home))
    assert info["scope"] == SCOPE_PROJECT
    assert "项目规则" in info["content"]


def test_snapshot_detects_content_changes():
    session = AgentSession()
    first = {"hash": "aaa", "path": "NOVADES.md"}
    assert apply_instruction_snapshot(session, first) is False
    assert apply_instruction_snapshot(session, dict(first)) is False
    assert session.instructions_hash == "aaa"
    assert apply_instruction_snapshot(
        session, {"hash": "bbb", "path": "NOVADES.md"}
    ) is True
    assert session.instructions_hash == "bbb"
    assert session.instructions_path == "NOVADES.md"


def test_session_round_trip_keeps_instructions_and_budget_pause():
    session = AgentSession()
    session.set_instructions("abc", "NOVADES.md")
    session.set_budget_stop("run_1", "time", {"seconds": 3})
    loaded = AgentSession.from_dict(session.to_dict())
    assert loaded.instructions_hash == "abc"
    assert loaded.instructions_path == "NOVADES.md"
    assert loaded.budget_stop["run_id"] == "run_1"
    assert loaded.budget_stop["budget"] == {"seconds": 3}


def test_prompt_labels_user_rules_and_warns_about_changes():
    user = {
        "scope": SCOPE_USER,
        "path": "~/.novades/instructions.md",
        "content": "用户级单位：毫米",
    }
    prompt = build_system_prompt({"project_instructions": user})
    assert "用户规范（~/.novades/instructions.md）" in prompt
    assert "用户级单位：毫米" in prompt

    changed = build_system_prompt(
        {
            "project_instructions": {"path": "NOVADES.md", "content": "v2"},
            "instructions_changed": {"path": "NOVADES.md"},
        }
    )
    assert "规范文件在上次运行后已修改" in changed
    assert "不要沿用上一轮对话中的旧要求" in changed


def test_loop_notifies_when_the_instruction_file_changes(tmp_path):
    path = tmp_path / "NOVADES.md"
    path.write_text("版本一", encoding="utf-8")
    loop, session, provider, events = make_loop(
        tmp_path, [text_script("a"), text_script("b")]
    )

    loop.run(session, "第一次")
    assert session.instructions_hash == instruction_hash("版本一")
    assert not [e for e in events if e.type == EventType.INSTRUCTIONS_CHANGED]

    path.write_text("版本二", encoding="utf-8")
    loop.run(session, "第二次")

    notices = [e for e in events if e.type == EventType.INSTRUCTIONS_CHANGED]
    assert notices and notices[0].data["path"] == "NOVADES.md"
    assert session.instructions_hash == instruction_hash("版本二")
    prompt = provider.requests[-1][0]["content"]
    assert "规范文件在上次运行后已修改" in prompt