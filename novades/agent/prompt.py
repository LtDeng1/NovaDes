# -*- coding: utf-8 -*-
"""Prompt assembly and ``@file`` attachment expansion."""
from __future__ import annotations

import json
from typing import Any

from .attachments import ATTACHMENT_LIMIT, expand_attachments
from .design_constraints import render_constraints
from .prompt_base import (
    BASE_SYSTEM_PROMPT,
    CHECK_GUIDANCE,
    FILE_GUIDANCE,
    RESULT_GUIDANCE,
)
from .prompt_budget import PromptBlock, PromptFit, fit_prompt
from .prompt_skills import skill_block

CODE_CONTEXT_LIMIT = 20_000
INSTRUCTIONS_LIMIT = 12_000


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n...[已截断 {} 字符]".format(len(text) - limit)


def _format_objects(objects: list[dict[str, Any]]) -> str:
    if not objects:
        return "（当前没有模型对象）"
    lines = []
    for item in objects[:60]:
        depth = int(item.get("depth") or 0)
        lines.append(
            "{}- {} [{}]".format(
                "  " * depth, item.get("name", "?"), item.get("type", "?")
            )
        )
    if len(objects) > 60:
        lines.append("... 共 {} 个对象".format(len(objects)))
    return "\n".join(lines)


def _format_interrupted(effects: list[dict[str, Any]]) -> str:
    lines = [
        "## 中断恢复警告",
        "上一轮任务没有正常结束。以下工具调用没有保存结果，属于「执行结果未知」：",
    ]
    if effects:
        for item in effects[:20]:
            kind = "可能已改变工作区" if item.get("side_effect") else "只读"
            lines.append(
                "- {}（call_id={}，{}）".format(
                    item.get("tool") or "?", item.get("call_id") or "?", kind
                )
            )
    else:
        lines.append("- 运行状态停在 running/interrupted，部分结果可能缺失。")
    lines.append(
        "对于可能写入、运行或导出的调用，必须先调用 get_workspace_state / "
        "get_editor_code 读取当前 revision、脚本和对象，确认它是否已经生效，"
        "再决定是否重试；不要直接重复执行，以免重复写入或重复导出。"
    )
    return "\n".join(lines)


def _plan_block(plan: list[Any] | None) -> str:
    if not plan:
        return ""
    lines = [
        "- [{}] {}".format(
            getattr(step, "status", "pending"), getattr(step, "title", "")
        )
        for step in plan
    ]
    return "## 当前任务计划\n{}".format("\n".join(lines))


def _prompt_blocks(
    context: dict[str, Any] | None, plan: list[Any] | None
) -> list[PromptBlock]:
    """Builds the prompt as ranked blocks; ranks drive budget reduction."""
    context = context or {}
    blocks = [
        PromptBlock("base", BASE_SYSTEM_PROMPT),
        PromptBlock("workflow.checks", CHECK_GUIDANCE, rank=35, min_chars=220),
        PromptBlock("workspace.files", FILE_GUIDANCE, rank=40, min_chars=160),
        PromptBlock("results.artifacts", RESULT_GUIDANCE, rank=45, min_chars=140),
    ]
    if context.get("output_length_recovery"):
        blocks.append(PromptBlock(
            "recovery.output_length",
            "## 输出长度恢复\n"
            "只推进当前任务的一个未完成步骤。需要操作时优先给出一个完整的工具调用。"
            "修改已有脚本时优先精确修改相关部分。正文保持简短，"
            "其余步骤留待后续工具结果返回后继续。保留原有设计约束。",
        ))
    constraints = render_constraints(context.get("design_constraints"))
    if constraints:
        blocks.append(
            PromptBlock(
                "constraints",
                "## 设计约束（结构化保存，压缩后仍然有效）\n{}\n"
                "除非用户明确修改，不要改变单位、关键尺寸或违反禁止事项。"
                .format("\n".join(constraints)),
            )
        )
    plan_text = _plan_block(plan)
    if not context:
        if plan_text:
            blocks.append(PromptBlock("plan", plan_text, rank=60, min_chars=160))
        return blocks

    original_code = str(context.get("code") or "")
    code = _clip(original_code, CODE_CONTEXT_LIMIT)
    line_count = context.get("line_count") or len(original_code.splitlines())
    blocks.append(
        PromptBlock(
            "snapshot.header",
            "## 当前工作区快照\n文件：{}\n工作区根目录：{}".format(
                context.get("filename") or "（未保存脚本）",
                context.get("workspace_root") or "（未知）",
            ),
            rank=95,
            min_chars=200,
        )
    )
    blocks.append(
        PromptBlock(
            "snapshot.code",
            "脚本（{} 行，revision {}；过长时会按预算截断，"
            "完整内容请调用 get_editor_code）：\n```python\n{}\n```".format(
                line_count,
                context.get("revision") or "（未知）",
                code or "（空）",
            ),
            rank=100,
            min_chars=240,
        )
    )
    if context.get("differs_from_last_success"):
        blocks.append(
            PromptBlock(
                "snapshot.stale",
                "注意：当前脚本与最近一次成功运行的版本不同，"
                "界面上的模型可能已过期。",
                rank=30,
            )
        )
    if context.get("target_document"):
        blocks.append(
            PromptBlock(
                "snapshot.target",
                "本次运行绑定的目标文档：{}".format(context["target_document"]),
            )
        )
    switched = context.get("document_switch")
    if isinstance(switched, dict) and switched.get("from"):
        blocks.append(
            PromptBlock(
                "safety.document_switch",
                "注意：本会话历史来自文档 {}，本次运行已绑定到当前文档 {}。"
                "不要假设旧文档的对象或 revision 仍然有效；修改前先读取当前状态，"
                "如果用户其实想继续改旧文档，请让用户切回该文件后重新发送。".format(
                    switched.get("from"), switched.get("to") or "当前文档"
                ),
            )
        )
    revision_changed = context.get("revision_since_submit")
    if isinstance(revision_changed, dict):
        blocks.append(
            PromptBlock(
                "safety.revision",
                "注意：该任务提交后脚本已被修改（提交时 revision {}，当前 {}）。"
                "动手前先读取当前脚本和 revision，不要覆盖用户在这段时间做的修改。"
                .format(
                    revision_changed.get("submitted") or "未知",
                    revision_changed.get("current") or "未知",
                ),
            )
        )
    if context.get("interrupted_run") or context.get("unknown_effects"):
        blocks.append(
            PromptBlock(
                "safety.interrupted",
                _format_interrupted(context.get("unknown_effects") or []),
            )
        )
    if context.get("repeat_warning"):
        blocks.append(
            PromptBlock(
                "safety.repeat",
                "## 重复无效调用警告\n{}\n"
                "不要再用相同参数重试同一操作；先读取状态或改变方案。".format(
                    context["repeat_warning"]
                ),
            )
        )
    error = context.get("error") or None
    if error:
        blocks.append(
            PromptBlock(
                "runtime.error",
                "最近一次运行错误：\n{}".format(
                    _clip(
                        json.dumps(error, ensure_ascii=False, indent=2), 8_000
                    )
                ),
                rank=70,
                min_chars=300,
            )
        )
    else:
        blocks.append(
            PromptBlock("runtime.ok", "最近一次运行：成功或尚未运行。")
        )
    blocks.append(
        PromptBlock(
            "snapshot.objects",
            "当前模型对象：\n{}".format(
                _format_objects(context.get("objects") or [])
            ),
            rank=90,
            min_chars=200,
        )
    )
    instructions = context.get("project_instructions")
    if isinstance(instructions, dict) and instructions.get("content"):
        label = (
            "用户规范" if instructions.get("scope") == "user" else "项目规范"
        )
        blocks.append(
            PromptBlock(
                "instructions",
                "## {}（{}）\n{}".format(
                    label,
                    instructions.get("path") or "项目文件",
                    _clip(instructions.get("content") or "", INSTRUCTIONS_LIMIT),
                ),
                rank=50,
                min_chars=400,
            )
        )
    changed = context.get("instructions_changed")
    if isinstance(changed, dict):
        blocks.append(
            PromptBlock(
                "safety.instructions",
                "注意：规范文件在上次运行后已修改（{}）。旧规则可能已经失效；"
                "以本次提示中的规范为准，不要沿用上一轮对话中的旧要求。".format(
                    changed.get("path") or "项目规范"
                ),
            )
        )
    resume = context.get("budget_resume")
    if resume:
        blocks.append(
            PromptBlock(
                "safety.budget_resume", resume, rank=25, min_chars=120
            )
        )
    if context.get("skills"):
        blocks.append(skill_block(context["skills"]))
    if plan_text:
        blocks.append(PromptBlock("plan", plan_text, rank=60, min_chars=160))
    return blocks


def build_system_prompt_with_fit(
    context: dict[str, Any] | None = None,
    plan: list[Any] | None = None,
    max_chars: int | None = None,
) -> PromptFit:
    """Builds the prompt and reduces the workspace snapshot to fit a budget."""
    return fit_prompt(_prompt_blocks(context, plan), max_chars)


def build_system_prompt(
    context: dict[str, Any] | None = None,
    plan: list[Any] | None = None,
    max_chars: int | None = None,
) -> str:
    """Appends the current CAD workspace snapshot and plan to the base prompt."""
    return build_system_prompt_with_fit(context, plan, max_chars).text


