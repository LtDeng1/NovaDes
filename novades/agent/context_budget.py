# -*- coding: utf-8 -*-
"""Per-request context budgeting and two-layer auto compaction.

ZCode recomputes its budget before every model request and compacts in two
layers: old tool results are cleared first, then older rounds are replaced by
a summary.  NovaDes budgets in characters (``max_context_chars``) because
providers expose different tokenisers, but the accounting is the same:
system prompt + tool definitions + output reserve + conversation.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from .context_compact import (
    CHARS_PER_TOKEN,
    estimate_tools_chars,
    fit_messages,
    message_cost,
    messages_cost,
    microcompact_tool_history,
    normalize_tool_messages,
)
from .context_compaction import (
    MAX_SUMMARY_CHARS,
    MIN_SUMMARY_CHARS,
    compact_with_summary,
)
from .context_limits import (
    MIN_MESSAGE_BUDGET,
    MIN_MESSAGE_CHARS,
    MIN_TOTAL_CHARS,
    BudgetSplit,
    ContextBudgetError,
    effective_budget_chars,
    split_budget,
)
from .images import MAX_IMAGES, PLANNING_TOKENS_PER_IMAGE, attach_images

# Recent rounds kept verbatim before older tool results are digested.  Two
# rounds carry the current state (last result, last error); older rounds are
# better represented by the structured digest than by full scripts.
DEFAULT_KEEP_RECENT_TOOL_GROUPS = 2
# Compact at this share of the message budget instead of at 100%.  The
# headroom lets the next turns run before the history has to be summarized
# again, and keeps requests away from the provider's hard window.
COMPACT_TRIGGER_RATIO = 0.75


@dataclass
class ContextStats:
    budget_chars: int = 0
    output_reserve_chars: int = 0
    output_tokens: int = 0
    input_chars: int = 0
    fixed_chars: int = 0
    context_window_tokens: int = 0
    force_compact_level: int = 0
    tool_chars: int = 0
    system_chars: int = 0
    message_budget_chars: int = 0
    compact_trigger_chars: int = 0
    message_chars_before: int = 0
    message_chars_after: int = 0
    cleared_tool_results: int = 0
    cleared_tool_snapshots: int = 0
    summarized_messages: int = 0
    summary_chars: int = 0
    usage_prompt_tokens: int = 0
    image_count: int = 0
    image_tokens: int = 0
    image_skipped_budget: int = 0
    usage_pressure: bool = False
    compacted: bool = False
    trigger: str = ""
    system_reductions: list[str] = field(default_factory=list)
    system_fits: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "budget_chars": self.budget_chars,
            "output_reserve_chars": self.output_reserve_chars,
            "output_tokens": self.output_tokens,
            "input_chars": self.input_chars,
            "fixed_chars": self.fixed_chars,
            "context_window_tokens": self.context_window_tokens,
            "force_compact_level": self.force_compact_level,
            "tool_chars": self.tool_chars,
            "system_chars": self.system_chars,
            "message_budget_chars": self.message_budget_chars,
            "compact_trigger_chars": self.compact_trigger_chars,
            "message_chars_before": self.message_chars_before,
            "message_chars_after": self.message_chars_after,
            "cleared_tool_results": self.cleared_tool_results,
            "cleared_tool_snapshots": self.cleared_tool_snapshots,
            "summarized_messages": self.summarized_messages,
            "summary_chars": self.summary_chars,
            "usage_prompt_tokens": self.usage_prompt_tokens,
            "image_count": self.image_count,
            "image_tokens": self.image_tokens,
            "image_skipped_budget": self.image_skipped_budget,
            "usage_pressure": self.usage_pressure,
            "compacted": self.compacted,
            "trigger": self.trigger,
            "system_reductions": list(self.system_reductions),
            "system_fits": self.system_fits,
        }


@dataclass
class ContextProjection:
    messages: list[dict[str, Any]] = field(default_factory=list)
    stats: ContextStats = field(default_factory=ContextStats)


def _as_openai(message: Any) -> dict[str, Any] | None:
    if isinstance(message, dict):
        return message
    to_openai = getattr(message, "to_openai", None)
    if callable(to_openai):
        return to_openai()
    return None


def usage_prompt_tokens(usage: Any) -> int:
    if not isinstance(usage, dict):
        return 0
    for key in ("prompt_tokens", "input_tokens"):
        value = usage.get(key)
        if isinstance(value, (int, float)) and value > 0:
            return int(value)
    total = usage.get("total_tokens")
    output = usage.get("completion_tokens", usage.get("output_tokens"))
    if isinstance(total, (int, float)) and isinstance(output, (int, float)) and total > output >= 0:
        return int(total - output)
    return 0


def project_request(
    messages: Iterable[Any],
    system_prompt: str,
    tools: Any = (),
    max_chars: int = 120_000,
    max_output_tokens: int = 4_096,
    keep_recent_tool_results: int = DEFAULT_KEEP_RECENT_TOOL_GROUPS,
    usage: dict[str, Any] | None = None,
    plan: list[Any] | None = None,
    context: dict[str, Any] | None = None,
    vision: bool = False,
    context_window_tokens: int = 0,
    force_compact: int = 0,
    previous_chars: int = 0,
) -> ContextProjection:
    """Builds the message projection the provider may send right now."""
    body: list[dict[str, Any]] = []
    for message in messages:
        payload = _as_openai(message)
        if payload is None:
            continue
        if (
            not payload.get("content")
            and not payload.get("tool_calls")
            and not payload.get("_images")
        ):
            continue
        body.append(payload)

    # A cancelled or crashed run must never send a partial tool batch.  The
    # session repair covers persisted copies; this covers live projections.
    body = normalize_tool_messages(body)

    system_message = {"role": "system", "content": system_prompt}
    system_chars = message_cost(system_message)
    tool_chars = estimate_tools_chars(tools)
    split = split_budget(
        max_chars,
        max_output_tokens,
        system_chars,
        tool_chars,
        context_window_tokens,
    )
    total = split.total_chars
    reserve = split.output_reserve_chars
    output_tokens = split.output_tokens
    message_budget = split.message_budget_chars
    if force_compact:
        # The provider rejected a request our estimate thought was safe.
        # Every retry must be strictly smaller: shrink the output reservation
        # and the conversation window (the system prompt is fitted separately).
        level = max(0, int(force_compact))
        output_tokens = max(
            1, int(output_tokens * (0.75 if level == 1 else 0.5))
        )
        reserve = output_tokens * CHARS_PER_TOKEN
        available = total - system_chars - tool_chars - reserve
        message_budget = max(
            MIN_MESSAGE_CHARS,
            min(int(message_budget * (0.6 if level == 1 else 0.35)), available),
        )
        if previous_chars > 0:
            # Proactive compaction may already have shrunk the projection
            # below this budget; the rejected request still overflowed, so
            # the retry must beat its actual size, not just the budget.
            message_budget = min(
                message_budget,
                max(
                    MIN_MESSAGE_CHARS,
                    int(previous_chars * (0.6 if level == 1 else 0.35)),
                ),
            )
    # Compact before the hard limit: the body that remains after a summary
    # must have room for the next turns, otherwise every request summarizes
    # the same history again.
    compact_trigger = max(
        MIN_MESSAGE_CHARS, int(message_budget * COMPACT_TRIGGER_RATIO)
    )
    image_chars = PLANNING_TOKENS_PER_IMAGE * CHARS_PER_TOKEN
    image_candidates = sum(
        len(message.get("_images") or ()) for message in body if message.get("role") == "user"
    ) if vision else 0
    reserve_images = min(
        image_candidates,
        MAX_IMAGES,
        max(0, (message_budget - MIN_MESSAGE_BUDGET) // image_chars),
    )
    image_reserve = reserve_images * image_chars
    text_budget = message_budget - image_reserve
    text_trigger = max(MIN_MESSAGE_CHARS, compact_trigger - image_reserve)
    before = messages_cost(body)
    usage_tokens = usage_prompt_tokens(usage)
    usage_pressure = (
        usage_tokens > 0
        and usage_tokens * CHARS_PER_TOKEN > max(0, total - reserve)
    )
    local_pressure = before > text_trigger
    cleared_results = 0
    cleared_snapshots = 0
    summarized = 0
    summary_chars = 0
    trigger = ""

    if local_pressure or usage_pressure or force_compact:
        body, cleared_results, cleared_snapshots = microcompact_tool_history(
            body, keep_recent=keep_recent_tool_results
        )
        after_micro = messages_cost(body)
        if force_compact or usage_pressure or after_micro > text_trigger:
            # Overflow recovery already has a reduced budget; use all of it.
            target = text_budget if force_compact else text_trigger
            body, summary_chars, summarized = compact_with_summary(
                body, target, plan=plan, context=context
            )
            if summarized:
                trigger = (
                    "overflow"
                    if force_compact
                    else ("usage" if usage_pressure else "summary")
                )
        elif cleared_results or cleared_snapshots:
            trigger = "tool_results"
    if force_compact and not trigger:
        trigger = "overflow"

    body = fit_messages(body, text_budget)
    after = messages_cost(body)
    # Images are attached last: the base64 payload is request-only and must
    # not participate in history compaction or the stored session.  Budget
    # accounting is separate from the per-image context allowance.
    image_limit = max(0, (message_budget - after) // image_chars)
    body, image_count, image_skipped = attach_images(
        body, bool(vision), image_limit=min(MAX_IMAGES, image_limit),
    )
    projected_text = messages_cost(body)
    if not trigger and before != after:
        trigger = "budget"
    stats = ContextStats(
        budget_chars=total,
        output_reserve_chars=reserve,
        output_tokens=output_tokens,
        input_chars=total - reserve,
        fixed_chars=split.fixed_chars,
        context_window_tokens=int(context_window_tokens or 0),
        force_compact_level=int(force_compact or 0),
        tool_chars=tool_chars,
        system_chars=system_chars,
        message_budget_chars=message_budget,
        compact_trigger_chars=compact_trigger,
        message_chars_before=before,
        message_chars_after=projected_text,
        cleared_tool_results=cleared_results,
        cleared_tool_snapshots=cleared_snapshots,
        summarized_messages=summarized,
        summary_chars=summary_chars,
        usage_prompt_tokens=usage_tokens,
        image_count=image_count,
        image_tokens=image_count * PLANNING_TOKENS_PER_IMAGE,
        image_skipped_budget=image_skipped,
        usage_pressure=usage_pressure,
        compacted=bool(
            cleared_results
            or cleared_snapshots
            or summarized
            or before != after
            or force_compact
        ),
        trigger=trigger,
    )
    return ContextProjection([system_message, *body], stats)
