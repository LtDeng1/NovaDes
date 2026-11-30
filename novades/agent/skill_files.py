# -*- coding: utf-8 -*-
"""Skill files: flat markdown, ``SKILL.md`` directories and safe resources.

A skill directory is ``<root>/<name>/SKILL.md`` with optional templates or
reference files beside it; a flat ``<root>/<name>.md`` stays supported for
older workspaces.  Resource reads are confined to the skill directory, so a
model-supplied ``../`` path cannot escape it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .skill_frontmatter import split_frontmatter
from .skill_sections import read_section, section_titles

# A skill's main file can be a full workflow document.  The cap is per load;
# ``load_skill(section=...)`` exists so a caller can fetch one heading instead
# of paying for the whole file.
SKILL_CONTENT_LIMIT = 32_000
SKILL_DESCRIPTION_LIMIT = 300
RESOURCE_CONTENT_LIMIT = 24_000
MAX_RESOURCES = 50
SKILL_FILE_NAME = "SKILL.md"
USER_SKILLS_DIR = Path(".novades") / "skills"
WORKSPACE_SKILLS_DIRS = (Path(".agents") / "skills", Path(".novades") / "skills")


@dataclass(frozen=True)
class Skill:
    name: str
    title: str
    description: str
    content: str
    source: str = "builtin"
    scope: str = "builtin"
    directory: str = ""
    resources: tuple[str, ...] = ()
    license: str = ""
    extra: dict[str, str] = field(default_factory=dict)

    def metadata(self) -> dict[str, Any]:
        item = {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "source": self.source,
            "scope": self.scope,
            "resources": list(self.resources),
        }
        if self.license:
            item["license"] = self.license
        if self.extra:
            item["metadata"] = dict(self.extra)
        return item


def _clip(text: str, limit: int) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[:limit] + "\n...[已截断 {} 字符]".format(len(text) - limit)


def _one_line(text: str, limit: int = SKILL_DESCRIPTION_LIMIT) -> str:
    return " ".join(text.split())[:limit]


def _title_and_description(text: str, fallback: str) -> tuple[str, str]:
    lines = text.splitlines()
    title = fallback
    start = 0
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("# "):
            title = stripped[2:].strip() or title
            start = index + 1
            break
    description = ""
    for line in lines[start:]:
        stripped = line.strip()
        if stripped and not stripped.startswith(("#", "```", "-", "*")):
            description = _one_line(stripped)
            break
    return title, description or _one_line(title)


def _has_body(text: str) -> bool:
    """True when the file says something beyond its own headings.

    Frontmatter alone, a blank file or a bare list of headings would be
    listed as a skill that loads as empty, so they are skipped.  Any other
    non-blank line (a paragraph, a list item, a table row) counts.
    """
    for line in text.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return True
    return False


def resource_paths(directory: Path) -> tuple[str, ...]:
    """Lists files beside ``SKILL.md`` as POSIX paths, bounded and safe."""
    try:
        root = directory.resolve()
        paths = sorted(path for path in root.rglob("*") if path.is_file())
    except OSError:
        return ()
    found: list[str] = []
    for path in paths:
        try:
            resolved = path.resolve()
            relative = resolved.relative_to(root).as_posix()
        except (OSError, ValueError):
            continue
        if relative == SKILL_FILE_NAME:
            continue
        found.append(relative)
        if len(found) >= MAX_RESOURCES:
            break
    return tuple(found)


def _frontmatter_fields(
    fields: dict[str, Any], fallback: str
) -> tuple[str, str, str, str, dict[str, str]]:
    """Reads name/title/description/license and the nested metadata map."""
    name = " ".join(str(fields.get("name") or fallback or "").split())[:80]
    title = " ".join(str(fields.get("title") or "").split())
    description = " ".join(str(fields.get("description") or "").split())
    license_text = str(fields.get("license") or "").strip()[:80]
    nested = fields.get("metadata")
    extra: dict[str, str] = {}
    if isinstance(nested, dict):
        for key, value in list(nested.items())[:20]:
            key_text = str(key).strip()
            if key_text:
                extra[key_text[:60]] = str(value).strip()[:300]
    return name, title, description, license_text, extra


def _parse_file(
    path: Path,
    name: str,
    source: str,
    scope: str,
    directory: Path | None = None,
) -> Skill | None:
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    fields, body = split_frontmatter(raw)
    key, meta_title, meta_description, license_text, extra = _frontmatter_fields(
        fields, str(name or path.stem).strip()
    )
    if not key:
        return None
    title, description = _title_and_description(body, key)
    resources = resource_paths(directory) if directory is not None else ()
    # A file with no text beyond its own headings is only a skill when it
    # ships resources: a bare SKILL.md that indexes references/ is a normal
    # layout, but frontmatter or headings alone would load as empty.
    if not _has_body(body) and not resources:
        return None
    return Skill(
        name=key,
        title=meta_title or title,
        description=_one_line(meta_description or description),
        content=_clip(body, SKILL_CONTENT_LIMIT),
        source=source,
        scope=scope,
        directory=str(directory) if directory is not None else "",
        resources=resources,
        license=license_text,
        extra=extra,
    )


def parse_skill_dir(folder: Path, source: str, scope: str) -> Skill | None:
    file = folder / SKILL_FILE_NAME
    if not file.is_file():
        return None
    try:
        resolved = folder.resolve()
    except OSError:
        return None
    return _parse_file(file, folder.name, source, scope, resolved)


def scan_skills(root: Path, relative: Path, source: str, scope: str) -> list[Skill]:
    """Reads one skill root: flat ``*.md`` first, then ``*/SKILL.md`` dirs."""
    try:
        base = root.resolve()
        folder = (base / relative).resolve()
        folder.relative_to(base)
    except (OSError, ValueError):
        return []
    if not folder.is_dir():
        return []
    skills: list[Skill] = []
    try:
        files = sorted(folder.glob("*.md"))
        folders = sorted(path for path in folder.iterdir() if path.is_dir())
    except OSError:
        return []
    for path in files:
        try:
            path.resolve().relative_to(base)
        except (OSError, ValueError):
            continue
        skill = _parse_file(path, path.stem, source, scope)
        if skill is not None:
            skills.append(skill)
    for path in folders:
        try:
            path.resolve().relative_to(base)
        except (OSError, ValueError):
            continue
        skill = parse_skill_dir(path, source, scope)
        if skill is not None:
            skills.append(skill)
    return skills


def read_resource(skill: Skill, name: str) -> dict[str, Any] | None:
    """Reads one resource file; ``None`` for missing or escaped paths."""
    if not skill.directory:
        return None
    relative = str(name or "").strip().replace("\\", "/").lstrip("/")
    if not relative or ".." in Path(relative).parts:
        return None
    try:
        root = Path(skill.directory).resolve()
        path = (root / relative).resolve()
        path.relative_to(root)
    except (OSError, ValueError):
        return None
    if not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    truncated = len(text) > RESOURCE_CONTENT_LIMIT
    return {
        "path": relative,
        "content": _clip(text, RESOURCE_CONTENT_LIMIT),
        "truncated": truncated,
    }


__all__ = [
    "MAX_RESOURCES",
    "RESOURCE_CONTENT_LIMIT",
    "SKILL_CONTENT_LIMIT",
    "SKILL_DESCRIPTION_LIMIT",
    "SKILL_FILE_NAME",
    "Skill",
    "USER_SKILLS_DIR",
    "WORKSPACE_SKILLS_DIRS",
    "parse_skill_dir",
    "read_resource",
    "read_section",
    "resource_paths",
    "scan_skills",
    "section_titles",
]