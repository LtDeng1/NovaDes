# -*- coding: utf-8 -*-
"""The skill catalogue line in the system prompt.

Only skill metadata is listed; the full text is fetched with ``load_skill``.
When the prompt budget gets tight the block swaps to a compact form that
keeps every skill name and drops titles and descriptions, so the model still
knows which skills exist and can load one to read what it covers.
"""
from __future__ import annotations

from typing import Any

from .prompt_budget import PromptBlock

MAX_LISTED_SKILLS = 20
_HEADER = "## 可用建模技能（需要全文时调用 load_skill）"


def _item(item: Any) -> dict[str, Any]:
    return item if isinstance(item, dict) else {}


def render_skills(skills: list[Any]) -> str:
    lines = [_HEADER]
    for item in skills[:MAX_LISTED_SKILLS]:
        item = _item(item)
        lines.append(
            "- {name} — {title}：{description}".format(
                name=item.get("name") or "?",
                title=item.get("title") or "",
                description=item.get("description") or "",
            )
        )
    return _close(lines, skills)


def render_skills_compact(skills: list[Any]) -> str:
    """Names only: the smallest form that still names every skill."""
    lines = [_HEADER]
    names = [
        str(_item(item).get("name") or "?") for item in skills[:MAX_LISTED_SKILLS]
    ]
    lines.append("、".join(names))
    return _close(lines, skills)


def _close(lines: list[str], skills: list[Any]) -> str:
    hidden = len(skills) - MAX_LISTED_SKILLS
    if hidden > 0:
        lines.append("…另有 {} 个技能未列出。".format(hidden))
    return "\n".join(lines)


def skill_block(skills: list[Any]) -> PromptBlock:
    return PromptBlock(
        "skills",
        render_skills(skills),
        # Kept past the runtime error (70) and the project rules (50): the
        # catalogue is the only way the model learns that skills exist.
        rank=65,
        min_chars=160,
        compact=render_skills_compact(skills),
    )


__all__ = ["MAX_LISTED_SKILLS", "skill_block"]
