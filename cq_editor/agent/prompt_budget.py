# -*- coding: utf-8 -*-
"""Priority-aware fitting for the system prompt.

The workspace snapshot is the largest and most reproducible part of the
prompt, so it is shrunk first (the model can call ``get_editor_code`` again).
Safety warnings, structured design constraints and the base instructions are
ranked ``0`` and are never clipped or dropped.  The caller passes the input
budget that remains after the output reserve and the tool definitions.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .context_compact import clip_middle

SEPARATOR = "\n\n"


@dataclass
class PromptBlock:
    key: str
    text: str
    # 0 = essential.  Higher ranks are clipped, then dropped, first.
    rank: int = 0
    # >0: clip to this many characters before considering a full drop.
    min_chars: int = 0
    # Optional shorter wording with the same facts.  It replaces ``text``
    # before any character clipping, so nothing in it is cut mid-line.
    compact: str = ""


@dataclass
class PromptFit:
    text: str
    reductions: list[str] = field(default_factory=list)
    before: int = 0
    after: int = 0
    fits: bool = True


def _join(blocks: list[PromptBlock]) -> str:
    return SEPARATOR.join(block.text for block in blocks if block.text)


def _clip_to_floor(
    block: PromptBlock, limit: int, items: list[PromptBlock], reductions: list[str]
) -> None:
    """Clips one block by the overflow, but never below its floor."""
    if not block.min_chars or len(block.text) <= block.min_chars:
        return
    overflow = len(_join(items)) - limit
    if overflow <= 0:
        return
    target = max(block.min_chars, len(block.text) - overflow)
    if target < len(block.text):
        block.text = clip_middle(block.text, target)
        reductions.append(block.key + ":clipped")


def fit_prompt(
    blocks: list[PromptBlock], max_chars: int | None
) -> PromptFit:
    """Clips then drops optional blocks until the prompt fits ``max_chars``."""
    items = [
        PromptBlock(b.key, b.text, b.rank, b.min_chars, b.compact) for b in blocks
    ]
    joined = _join(items)
    before = len(joined)
    if max_chars is None:
        return PromptFit(joined, [], before, before, True)
    limit = max(0, int(max_chars))
    if before <= limit:
        return PromptFit(joined, [], before, before, True)

    reductions: list[str] = []
    # Workspace snapshot first: code has the highest rank, then objects.
    ordered = sorted(
        (block for block in items if block.rank > 0),
        key=lambda block: -block.rank,
    )
    # Pass 1 clips every optional block no further than its floor.  A block
    # with a compact form swaps to it here, and that is its whole reduction:
    # the result is whole lines, so it is not cut again while lower-ranked
    # blocks are still untouched.
    for block in ordered:
        if len(_join(items)) <= limit:
            break
        if block.compact and len(block.compact) < len(block.text):
            block.text = block.compact
            block.compact = ""
            reductions.append(block.key + ":compacted")
            continue
        _clip_to_floor(block, limit, items, reductions)
    # Pass 2: still over budget, so clip below the floors.
    if len(_join(items)) > limit:
        for block in ordered:
            if len(_join(items)) <= limit:
                break
            if block.text and len(block.text) > 120:
                overflow = len(_join(items)) - limit
                target = max(120, len(block.text) - overflow)
                if target < len(block.text):
                    block.text = clip_middle(block.text, target)
                    reductions.append(block.key + ":clipped")
    # If clipping was not enough, drop optional blocks in the same order.
    for block in ordered:
        if len(_join(items)) <= limit:
            break
        if block.text:
            block.text = ""
            reductions.append(block.key + ":dropped")
    text = _join(items)
    return PromptFit(
        text=text,
        reductions=reductions,
        before=before,
        after=len(text),
        fits=len(text) <= limit,
    )