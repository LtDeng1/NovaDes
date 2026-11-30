# -*- coding: utf-8 -*-
"""Derive a task title from the first user message, like ZCode's draft."""

from .model import DRAFT_TITLE


def title_from_prompt(text, limit=24):
    """Uses the first non-empty line, truncated for the 264px sidebar."""
    for line in (text or "").splitlines():
        line = line.strip()
        if line:
            if len(line) > limit:
                return line[: max(1, limit - 1)] + "…"
            return line
    return DRAFT_TITLE
