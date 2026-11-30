# -*- coding: utf-8 -*-
"""Summary-layer compaction: replace old rounds and keep the current turn.

Split from :mod:`context_budget` so the accounting module stays small enough
to read; the public entry point is re-exported there.
"""
from __future__ import annotations

from typing import Any

from .context_compact import fit_messages, message_cost, messages_cost
from .context_limits import MIN_MESSAGE_CHARS
from .context_summary import build_history_summary

MIN_SUMMARY_CHARS = 1_500
MAX_SUMMARY_CHARS = 12_000


def _summary_start(body: list[dict[str, Any]], keep_budget: int) -> int:
    """Finds the earliest message that fits beside the current user turn."""
    last_user = -1
    for index, message in enumerate(body):
        if message.get("role") == "user":
            last_user = index
    tail_start = last_user if last_user >= 0 else 0
    size = messages_cost(body[tail_start:])
    start = tail_start
    while start > 0:
        cost = message_cost(body[start - 1])
        if size + cost > keep_budget:
            break
        start -= 1
        size += cost
    # Never begin the kept slice at a tool result: its assistant call would
    # have been summarized away.
    while start < tail_start and body[start].get("role") not in ("user", "assistant"):
        start += 1
    return start


def compact_with_summary(
    body: list[dict[str, Any]],
    budget: int,
    plan: list[Any] | None = None,
    context: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], int, int]:
    """Replaces older rounds with a summary and keeps the current turn."""
    summary_limit = min(
        MAX_SUMMARY_CHARS, max(60, min(MIN_SUMMARY_CHARS, int(budget) // 3))
    )
    keep_budget = max(MIN_MESSAGE_CHARS, int(budget) - summary_limit)
    start = _summary_start(body, keep_budget)
    if start <= 0:
        return fit_messages(body, budget), 0, 0
    dropped = body[:start]
    kept = fit_messages(body[start:], keep_budget)
    if not kept:
        # A large tool-call argument can exceed keep_budget by itself.  Never
        # summarize away the latest request: keep it and let the final fit
        # clip the rest of the turn instead.
        last_user = max(
            (i for i, m in enumerate(body) if m.get("role") == "user"),
            default=-1,
        )
        kept = body[last_user:] if last_user >= 0 else []
    summary = build_history_summary(
        dropped, summary_limit, plan=plan, context=context
    )
    combined = [{"role": "user", "content": summary}, *kept]
    return fit_messages(combined, budget), len(summary), len(dropped)


__all__ = [
    "MAX_SUMMARY_CHARS",
    "MIN_SUMMARY_CHARS",
    "compact_with_summary",
]