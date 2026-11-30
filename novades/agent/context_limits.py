# -*- coding: utf-8 -*-
"""Unified model-window arithmetic for one provider request.

The provider window is shared by prompt and completion.  NovaDes accounts in
characters (four per token).  ``max_context_chars`` caps the *prompt* working
set (system prompt + tool definitions + messages); the output cap is derived
from the declared model window, so a smaller working set does not silently
turn ``max_tokens`` into a few thousand tokens.  Without a declared window the
configured character budget is the whole request and the output keeps the
conservative one-third share.

``BudgetSplit.total_chars`` is the accounting total: the prompt budget plus
the output reserve.  The output token count returned here is the one the
request must carry.
"""
from __future__ import annotations

from dataclasses import dataclass

CHARS_PER_TOKEN = 4

MIN_TOTAL_CHARS = 8_000
# Target conversation budget.  It is a goal, not a hard floor: when the fixed
# prompt is large the output reserve shrinks first, and the conversation gets
# whatever is left instead of pushing the request past the window.
MIN_MESSAGE_BUDGET = 2_000
# Hard floor: one clipped message (``fit_messages`` keeps at least this much).
MIN_MESSAGE_CHARS = 80
MIN_OUTPUT_TOKENS = 64
# Without a declared model window, the output may never reserve more than a
# third of the configured total; the rest is input space.
OUTPUT_SHARE = 3


class ContextBudgetError(RuntimeError):
    """The configured window cannot hold the fixed prompt plus one exchange."""


@dataclass(frozen=True)
class BudgetSplit:
    total_chars: int
    input_chars: int
    fixed_chars: int
    output_tokens: int
    output_reserve_chars: int
    message_budget_chars: int

    @property
    def fits(self) -> bool:
        return (
            self.fixed_chars
            + self.message_budget_chars
            + self.output_reserve_chars
            <= self.total_chars
        )


def effective_budget_chars(
    max_chars: int, context_window_tokens: int = 0
) -> int:
    """Returns the prompt budget: the model window capped by ``max_chars``.

    The configured value is the input working set, not the output cap.  A 500k
    token fallback window used to turn the default 120k-character budget into
    a 2,000,000-character request, so a 40-step run burned its whole token
    budget without ever compacting.  ``max_chars <= 0`` deliberately keeps the
    declared window unchanged.
    """
    window = int(context_window_tokens or 0)
    configured = max(0, int(max_chars or 0))
    if window > 0:
        capacity = window * CHARS_PER_TOKEN
        if configured > 0:
            capacity = min(capacity, configured)
        return max(MIN_TOTAL_CHARS, capacity)
    return max(MIN_TOTAL_CHARS, configured)


def split_budget(
    max_chars: int,
    max_output_tokens: int,
    system_chars: int,
    tool_chars: int,
    context_window_tokens: int = 0,
) -> BudgetSplit:
    """Splits the model window into a prompt budget and an output reserve.

    ``max_chars`` caps the prompt.  With a declared window the output may use
    the rest of that window (or at least a third of it) instead of being
    capped by the prompt budget; without a window the configured budget is
    the whole request and the old conservative split applies.
    """
    window = int(context_window_tokens or 0)
    configured = max(0, int(max_chars or 0))
    fixed = max(0, int(system_chars or 0)) + max(0, int(tool_chars or 0))
    requested = max(1, int(max_output_tokens or 1))
    floor_tokens = min(MIN_OUTPUT_TOKENS, requested)

    if window > 0:
        return _split_declared_window(
            window, configured, fixed, requested, floor_tokens
        )
    return _split_configured_total(
        configured, fixed, requested, floor_tokens
    )


def _split_declared_window(
    window: int,
    configured: int,
    fixed: int,
    requested: int,
    floor_tokens: int,
) -> BudgetSplit:
    """Prompt is capped by ``max_chars``; output uses the rest of the window."""
    window_chars = window * CHARS_PER_TOKEN
    prompt_cap = min(configured, window_chars) if configured > 0 else window_chars
    # The output may use whatever the prompt cap leaves, but never less than
    # a third of the window: a small prompt cap must not starve reasoning.
    available = max(0, (window_chars - prompt_cap) // CHARS_PER_TOKEN)
    share = max(1, window // OUTPUT_SHARE)
    output_tokens = max(floor_tokens, min(requested, max(available, share)))
    # A huge fixed prompt shrinks the output before it fails the request.
    max_reserve = window_chars - fixed - MIN_MESSAGE_CHARS
    if max_reserve < floor_tokens * CHARS_PER_TOKEN:
        raise ContextBudgetError(
            _window_error(window_chars, fixed, floor_tokens)
        )
    output_tokens = min(output_tokens, max_reserve // CHARS_PER_TOKEN)
    reserve = output_tokens * CHARS_PER_TOKEN
    message_budget = min(prompt_cap - fixed, window_chars - fixed - reserve)
    if message_budget < MIN_MESSAGE_CHARS:
        raise ContextBudgetError(
            _window_error(window_chars, fixed, floor_tokens)
        )
    input_chars = fixed + message_budget
    return BudgetSplit(
        total_chars=input_chars + reserve,
        input_chars=input_chars,
        fixed_chars=fixed,
        output_tokens=output_tokens,
        output_reserve_chars=reserve,
        message_budget_chars=message_budget,
    )


def _split_configured_total(
    configured: int,
    fixed: int,
    requested: int,
    floor_tokens: int,
) -> BudgetSplit:
    """No declared window: ``max_chars`` is the whole request budget."""
    total = effective_budget_chars(configured, 0)
    share_cap = max(1, total // (CHARS_PER_TOKEN * OUTPUT_SHARE))
    # Prefer keeping the normal message budget; give the rest to output.
    output_with_floor = (total - fixed - MIN_MESSAGE_BUDGET) // CHARS_PER_TOKEN
    if output_with_floor >= floor_tokens:
        output_tokens = max(
            floor_tokens, min(requested, share_cap, output_with_floor)
        )
    else:
        # The fixed prompt leaves less than the target conversation budget.
        # Shrink output to its minimum and give the remainder to messages.
        if total - fixed - floor_tokens * CHARS_PER_TOKEN < MIN_MESSAGE_CHARS:
            raise ContextBudgetError(
                "上下文预算不足：总预算 {} 字符，系统提示与工具定义占 {} 字符，"
                "至少还需要 {} 字符用于输出和一轮对话。请增大模型上下文窗口或"
                " max_context_chars，或减少工具与固定提示。".format(
                    total,
                    fixed,
                    floor_tokens * CHARS_PER_TOKEN + MIN_MESSAGE_CHARS,
                )
            )
        output_tokens = max(1, min(requested, share_cap, floor_tokens))
    reserve = output_tokens * CHARS_PER_TOKEN
    message_budget = total - fixed - reserve
    if message_budget < MIN_MESSAGE_CHARS:
        raise ContextBudgetError(
            "上下文预算不足：总预算 {} 字符，系统提示与工具定义占 {} 字符，"
            "输出预留 {} 字符后只剩 {} 字符。请增大模型上下文窗口或"
            " max_context_chars。".format(
                total, fixed, reserve, max(0, message_budget)
            )
        )
    input_chars = total - reserve
    return BudgetSplit(
        total_chars=input_chars + reserve,
        input_chars=input_chars,
        fixed_chars=fixed,
        output_tokens=output_tokens,
        output_reserve_chars=reserve,
        message_budget_chars=message_budget,
    )


def _window_error(window_chars: int, fixed: int, floor_tokens: int) -> str:
    return (
        "上下文预算不足：模型窗口只有 {} 字符，系统提示与工具定义占 {} 字符，"
        "至少还需要 {} 字符用于输出和一轮对话。请增大模型上下文窗口或"
        " max_context_chars，或减少工具与固定提示。".format(
            window_chars,
            fixed,
            floor_tokens * CHARS_PER_TOKEN + MIN_MESSAGE_CHARS,
        )
    )