# -*- coding: utf-8 -*-
"""Skill catalog and instruction re-exports.

Only skill metadata enters the system prompt.  A skill's full text is fetched
through the ``load_skill`` tool, which keeps the fixed prompt small while still
giving the model a precise checklist for gears, sheet metal, assemblies and
fillet repair.

Roots are layered lowest to highest priority: built-ins, the user root
(``~/.novades/skills``), the workspace's ``.agents/skills`` and finally
``.novades/skills``.  A later root overrides an earlier skill with the same
name.  Instruction helpers live in :mod:`instructions` and are re-exported so
existing imports keep working.
"""
from __future__ import annotations

from pathlib import Path

from .instructions import (  # noqa: F401 - re-exported public API
    INSTRUCTIONS_LIMIT,
    INSTRUCTION_FILES,
    load_project_instructions,
)
from .skill_files import (
    SKILL_CONTENT_LIMIT,
    SKILL_DESCRIPTION_LIMIT,
    USER_SKILLS_DIR,
    WORKSPACE_SKILLS_DIRS,
    Skill,
    read_resource,
    read_section,
    scan_skills,
    section_titles,
)

WORKSPACE_SKILLS_DIR = Path(".novades") / "skills"


def _user_root(user_root: str | None) -> Path | None:
    """``None`` means the real home; an empty string disables user skills."""
    if user_root is None:
        return Path.home()
    text = str(user_root).strip()
    return Path(text).expanduser() if text else None


class SkillCatalog:
    """Built-ins plus user and workspace overrides, resolved by name."""

    def __init__(self, workspace_root: str = "", user_root: str | None = None):
        self.workspace_root = str(workspace_root or "")
        self.user_root = user_root
        self._skills: dict[str, Skill] | None = None

    def _roots(self) -> list[tuple[Path, Path, str, str]]:
        roots: list[tuple[Path, Path, str, str]] = []
        home = _user_root(self.user_root)
        if home is not None:
            roots.append((home, USER_SKILLS_DIR, "user", "user"))
        if self.workspace_root:
            try:
                base = Path(self.workspace_root).expanduser().resolve()
            except (OSError, ValueError):
                base = None
            if base is not None and base.is_dir():
                for relative in WORKSPACE_SKILLS_DIRS:
                    roots.append((base, relative, "workspace", "project"))
        return roots

    def _load(self) -> dict[str, Skill]:
        if self._skills is not None:
            return self._skills
        from .skill_data import builtin_skills

        skills: dict[str, Skill] = {}
        for skill in builtin_skills():
            skills[skill.name.lower()] = skill
        for root, relative, source, scope in self._roots():
            for skill in scan_skills(root, relative, source, scope):
                skills[skill.name.lower()] = skill
        self._skills = skills
        return skills

    def skills(self) -> list[Skill]:
        return list(self._load().values())

    def metadata(self) -> list[dict[str, object]]:
        return [skill.metadata() for skill in self.skills()]

    def load(self, name: str) -> Skill | None:
        key = str(name or "").strip().lower()
        if not key:
            return None
        skills = self._load()
        if key in skills:
            return skills[key]
        normalized = key.replace(" ", "-").replace("_", "-")
        for candidate_key, skill in skills.items():
            if candidate_key.replace(" ", "-").replace("_", "-") == normalized:
                return skill
        return None

    def resource(self, name: str, resource: str) -> tuple[Skill | None, dict | None]:
        """Loads a skill and one of its resource files."""
        skill = self.load(name)
        if skill is None:
            return None, None
        return skill, read_resource(skill, resource)


__all__ = [
    "INSTRUCTIONS_LIMIT",
    "INSTRUCTION_FILES",
    "SKILL_CONTENT_LIMIT",
    "SKILL_DESCRIPTION_LIMIT",
    "Skill",
    "SkillCatalog",
    "WORKSPACE_SKILLS_DIR",
    "load_project_instructions",
    "read_resource",
    "read_section",
    "section_titles",
]