# -*- coding: utf-8 -*-
"""Long-task budgets: pause, snapshot, resume (readagent item 7)."""
from __future__ import annotations

from cq_editor.agent.events import EventType
from cq_editor.agent.plan import PlanStep
from cq_editor.agent.run_budget import (
    REASON_STEPS,
    REASON_TIME,
    REASON_TOKENS,
    RunBudget,
    budget_pause_message,
    budget_resume_text,
    usage_tokens,
)

from minimal_loop import make_loop, text_script, tool_script


def test_usage_tokens_prefers_total_and_sums_parts():
    assert usage_tokens({"total_tokens": 42, "prompt_tokens": 1}) == 42
    assert usage_tokens({"prompt_tokens": 30, "completion_tokens": 12}) == 42
    assert usage_tokens({"input_tokens": 5, "output_tokens": 7}) == 12
    assert usage_tokens(None) == 0
    assert usage_tokens({"unexpected": 9}) == 0


def test_usage_tokens_discounts_prompt_cache_hits():
    # DeepSeek: prompt_tokens includes the cache hit.
    assert usage_tokens(
        {
            "prompt_tokens": 1_000,
            "completion_tokens": 100,
            "total_tokens": 1_100,
            "prompt_cache_hit_tokens": 800,
        }
    ) == 380

    # OpenAI: cached tokens are nested inside the prompt total.
    assert usage_tokens(
        {
            "prompt_tokens": 1_000,
            "completion_tokens": 100,
            "total_tokens": 1_100,
            "prompt_tokens_details": {"cached_tokens": 800},
        }
    ) == 380

    # Anthropic: cache reads are separate from input_tokens.
    assert usage_tokens(
        {
            "input_tokens": 200,
            "output_tokens": 100,
            "cache_read_input_tokens": 800,
        }
    ) == 380

    # Cache writes stay at full weight.
    assert usage_tokens(
        {
            "input_tokens": 200,
            "output_tokens": 100,
            "cache_read_input_tokens": 800,
            "cache_creation_input_tokens": 50,
        }
    ) == 430

    # An explicit miss count wins over the subtraction.
    assert usage_tokens(
        {
            "prompt_tokens": 1_000,
            "completion_tokens": 100,
            "prompt_cache_hit_tokens": 800,
            "prompt_cache_miss_tokens": 200,
        }
    ) == 380


def test_cached_turns_do_not_exhaust_the_run_budget_like_raw_totals():
    budget = RunBudget(max_tokens=2_000)
    budget.record_turn(
        {
            "prompt_tokens": 10_000,
            "completion_tokens": 100,
            "total_tokens": 10_100,
            "prompt_cache_hit_tokens": 9_800,
        }
    )
    assert budget.tokens == 1_280  # 200 fresh + 100 output + 980 cached
    assert budget.check() is None  # the raw 10,100 total would have paused


def test_time_and_token_checks():
    budget = RunBudget(max_seconds=5.0)
    budget._started -= 10.0
    assert budget.check() == REASON_TIME

    tokens = RunBudget(max_tokens=100)
    tokens.record_turn({"total_tokens": 60})
    assert tokens.check() is None
    tokens.record_turn({"total_tokens": 40})
    assert tokens.check() == REASON_TOKENS


def test_steps_limit_applies_only_when_configured():
    budget = RunBudget(max_steps=2)
    assert budget.start_step() is None
    assert budget.start_step() is None
    assert budget.start_step() == REASON_STEPS


def test_snapshot_reports_plan_and_tool_progress():
    budget = RunBudget(max_seconds=10, max_tokens=1000)
    budget.record_tools(3)
    budget.observe_plan(
        [
            PlanStep(id="a", title="a", status="completed"),
            PlanStep(id="b", title="b", status="in_progress"),
        ]
    )
    snap = budget.snapshot()
    assert snap["tool_calls"] == 3
    assert snap["max_steps"] == 0  # step counting is the loop's range cap
    assert snap["plan"] == {"total": 2, "completed": 1}


def test_pause_and_resume_text_explain_how_to_continue():
    message = budget_pause_message(REASON_TOKENS, {"max_tokens": 10, "tokens": 12})
    assert "token 用量" in message and "继续" in message

    text = budget_resume_text(
        {
            "reason": REASON_TIME,
            "budget": {"seconds": 9, "tokens": 50, "steps": 2,
                       "plan": {"total": 4, "completed": 1}},
        }
    )
    assert "上次运行已暂停" in text
    assert "计划 1/4 步已完成" in text
    assert "不要重复已完成的建模" in text
    assert budget_resume_text({}) == ""


def test_loop_pauses_on_token_budget_and_resumes_on_next_prompt(tmp_path):
    loop, session, provider, events = make_loop(
        tmp_path,
        [tool_script({"total_tokens": 50}), text_script("继续完成")],
        max_run_tokens=10,
    )

    result = loop.run(session, "开始长任务")

    assert result["status"] == "paused"
    assert result["budget"]["tokens"] == 50
    assert session.budget_stop["reason"] == REASON_TOKENS
    paused = [e for e in events if e.type == EventType.RUN_PROGRESS]
    assert paused and paused[0].data["stage"] == "paused"
    failed = [e for e in events if e.type == EventType.RUN_FAILED]
    assert failed and failed[0].data["retryable"] is True

    resumed = loop.run(session, "继续")

    assert resumed["status"] == "completed"
    assert session.budget_stop == {}
    follow_up = provider.requests[-1][0]["content"]
    assert "上次运行已暂停" in follow_up
    assert "继续执行" in follow_up


def test_loop_uses_configured_time_budget(tmp_path):
    loop, session, _, _ = make_loop(
        tmp_path, [text_script("x")], max_run_seconds=0.0001
    )
    result = loop.run(session, "马上暂停")
    assert result["status"] == "paused"
    assert session.budget_stop["reason"] == REASON_TIME