# -*- coding: utf-8 -*-
"""Markdown section lookup for skills and resources.

A large skill is read in pieces: ``load_skill(section="检查循环")`` returns one
heading and its subsections instead of the whole document.  Headings inside
fenced code blocks are ignored, so an example that contains ``# comment`` does
not become a section.
"""
from __future__ import annotations

import re

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def _clean(text: str) -> str:
    return " ".join(str(text or "").split()).casefold()


def section_titles(text: str) -> tuple[str, ...]:
    """Lists Markdown headings outside fenced code blocks."""
    titles: list[str] = []
    fenced = False
    for line in str(text or "").splitlines():
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced:
            continue
        match = _HEADING.match(stripped)
        if match:
            titles.append(match.group(2).strip())
    return tuple(titles)


def read_section(text: str, heading: str) -> str | None:
    """Returns one heading's section, including its subsections."""
    target = _clean(str(heading or "").lstrip("#"))
    if not target:
        return None
    lines = str(text or "").splitlines()
    fenced = False
    start = None
    level = 0
    end = len(lines)
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced:
            continue
        match = _HEADING.match(stripped)
        if not match:
            continue
        current = len(match.group(1))
        if start is None:
            if _clean(match.group(2)) == target:
                start, level = index, current
        elif current <= level:
            end = index
            break
    if start is None:
        return None
    return "\n".join(lines[start:end]).strip()


__all__ = ["read_section", "section_titles"]