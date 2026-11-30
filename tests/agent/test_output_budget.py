# -*- coding: utf-8 -*-
"""Output budgeting: max_context_chars caps the prompt, not max_tokens."""
from __future__ import annotations

import pytest

from cq_editor.agent.context_budget import ContextBudgetError, project_request
from cq_editor.agent.context_limits import (
    BudgetSplit,
    MIN_MESSAGE_BUDGET,
    split_budget,
)
from cq_editor.agent.session import AgentSession
from cq_editor.agent.tools.registry import build_default_registry


def test_a_declared_window_keeps_the_requested_output_cap():
    # The reported failure: 120k characters of working set used to clamp a
    # 256k-token output request to 10k tokens.  With a 500k-token window the
    # prompt stays at 120k characters and the output keeps its own cap.
    split = split_budget(120_000, 256_000, 10_000, 20_000, 500_000)
    assert split.input_chars == 120_000
    assert split.message_budget_chars == 90_000
    assert split.output_tokens == 256_000
    assert split.output_reserve_chars == 1_024_000
    assert split.total_chars == 1_144_000
    assert split.fits is True


def test_output_uses_the_rest_of_a_smaller_window():
    split = split_budget(120_000, 256_000, 8_000, 4_000, 128_000)
    assert split.input_chars == 120_000
    assert split.message_budget_chars == 108_000  # 120k - system(8k) - tools(4k)
    assert split.output_tokens == 98_000  # (512k - 120k) / 4
    assert split.total_chars == 512_000
    assert (
        split.fixed_chars
        + split.message_budget_chars
        + split.output_reserve_chars
        == split.total_chars
    )


def test_a_small_window_reserves_a_third_for_output():
    split = split_budget(120_000, 256_000, 8_000, 4_000, 20_000)
    assert split.total_chars == 80_000
    assert split.output_tokens == 20_000 // 3
    assert split.message_budget_chars >= MIN_MESSAGE_BUDGET
    assert (
        split.fixed_chars
        + split.message_budget_chars
        + split.output_reserve_chars
        == split.total_chars
    )
    assert split.fits is True


def test_without_a_declared_window_the_old_conservative_split_applies():
    split = split_budget(120_000, 256_000, 10_000, 20_000)
    assert split.total_chars == 120_000
    assert split.input_chars == 80_000
    assert split.output_tokens == 10_000
    assert split.message_budget_chars == 50_000


def test_a_fixed_prompt_that_cannot_fit_raises_instead_of_overrunning():
    with pytest.raises(ContextBudgetError) as caught:
        split_budget(120_000, 256_000, 79_950, 0, 20_000)
    assert "上下文预算不足" in str(caught.value)


def test_projection_keeps_the_input_cap_and_a_large_output_reserve():
    session = AgentSession()
    session.append_user("画一个盒子")
    projection = project_request(
        session.messages,
        "系统提示",
        tools=build_default_registry().specs(),
        max_chars=120_000,
        max_output_tokens=256_000,
        context_window_tokens=500_000,
    )
    stats = projection.stats
    assert stats.context_window_tokens == 500_000
    assert stats.input_chars == 120_000
    assert stats.output_tokens == 256_000
    assert stats.budget_chars == (
        stats.input_chars + stats.output_reserve_chars
    )
    assert (
        stats.fixed_chars
        + stats.message_chars_after
        + stats.output_reserve_chars
        <= stats.budget_chars
    )


def test_budget_split_is_still_a_plain_value():
    split = split_budget(120_000, 4_096, 1_000, 4_000)
    assert isinstance(split, BudgetSplit)
    assert split.input_chars + split.output_reserve_chars == split.total_chars