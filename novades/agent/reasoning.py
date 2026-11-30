# -*- coding: utf-8 -*-
"""Thinking levels: the values the composer's effort slider moves through.

ZCode's ``thoughtLevelOptions`` keeps one ordered list per model and treats a
handful of spellings ("off", "none", "no_think"…) as the "no thinking" level.
NovaDes keeps the same vocabulary so a profile can describe any endpoint, and
maps each level onto the one request field OpenAI-compatible services share.
"""
from __future__ import annotations

from typing import Iterable

# Ordered lowest to highest, exactly like ZCode's level list.
LEVELS: tuple[str, ...] = ("off", "low", "medium", "high", "max")

LABELS: dict[str, str] = {
    "off": "关闭",
    "false": "关闭",
    "no": "关闭",
    "none": "关闭",
    "nothink": "关闭",
    "no-think": "关闭",
    "no_think": "关闭",
    "on": "开启",
    "true": "开启",
    "enable": "开启",
    "enabled": "开启",
    "minimal": "极低",
    "low": "低",
    "medium": "中",
    "high": "高",
    "extra-high": "极高",
    "xhigh": "极高",
    "max": "最高",
    "ultra": "极致",
}

_OFF_VALUES = {
    "off",
    "false",
    "no",
    "none",
    "nothink",
    "no-think",
    "no_think",
}

# ``reasoning_effort`` is the common field; services that cap the scale at
# "high" still accept it, so the highest NovaDes level folds into "high".
EFFORT_MAP: dict[str, str] = {
    "minimal": "minimal",
    "low": "low",
    "medium": "medium",
    "high": "high",
    "max": "high",
    "xhigh": "high",
    "ultra": "high",
}

# One step down the wire scale.  "max" folds into "high", so its fallback is
# "medium", not "high".  An empty value means "omit reasoning_effort".
_FALLBACK_EFFORT: dict[str, str] = {
    "high": "medium",
    "medium": "low",
    "low": "minimal",
    "minimal": "",
}


def is_off(value: str) -> bool:
    return (value or "").strip().lower() in _OFF_VALUES


def label_for(value: str) -> str:
    text = (value or "").strip()
    return LABELS.get(text.lower(), text or "关闭")


def effort_for(value: str) -> str:
    """The request value for a level; empty means "do not send the field"."""
    text = (value or "").strip().lower()
    if not text or text in _OFF_VALUES:
        return ""
    return EFFORT_MAP.get(text, text)


def fallback_effort(value: str) -> str:
    """The next lower request effort for a reasoning-length retry.

    Returns ``""`` when already off (or when the value is not on the known
    scale, in which case omitting the field is the safest recovery).
    """
    effort = effort_for(value)
    return _FALLBACK_EFFORT.get(effort, "" if effort else "")


def thinking_levels(levels: Iterable[str]) -> list[str]:
    """The levels that actually think, in order (the slider's filled stops)."""
    return [level for level in levels if not is_off(level)]


def normalize(value: str, levels: Iterable[str]) -> str:
    """Clamps a stored level to one the profile still offers."""
    levels = list(levels)
    text = (value or "").strip()
    if text in levels:
        return text
    return levels[0] if levels else "off"


def progress(value: str, levels: Iterable[str]) -> tuple[int, int]:
    """``(filled stops, thinking stops)`` for the slider's green portion.

    ZCode counts only thinking levels, so the "off" stop sits at zero progress
    instead of looking like the first step of the scale.
    """
    levels = list(levels)
    thinking = thinking_levels(levels)
    text = (value or "").strip()
    if is_off(text) or text not in thinking:
        return 0, max(1, len(thinking))
    return thinking.index(text) + 1, max(1, len(thinking))


def next_level(value: str, levels: Iterable[str]) -> str:
    """Cycles forward, wrapping at the end — ZCode's Ctrl+T behaviour."""
    levels = list(levels)
    if not levels:
        return "off"
    text = (value or "").strip()
    index = levels.index(text) if text in levels else -1
    return levels[(index + 1) % len(levels)]


__all__ = [
    "EFFORT_MAP",
    "LABELS",
    "LEVELS",
    "effort_for",
    "fallback_effort",
    "is_off",
    "label_for",
    "next_level",
    "normalize",
    "progress",
    "thinking_levels",
]
