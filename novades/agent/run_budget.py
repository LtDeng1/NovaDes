# -*- coding: utf-8 -*-
"""Long-task budget: wall clock and token limits with a resumable pause.

The loop's own ``max_steps`` range stays authoritative for step counts; this
object adds the two dimensions a long modeling task needs — elapsed time and
cumulative token usage — and records enough progress (steps, tool calls, plan)
for the prompt to tell the model how to continue after a pause.  Token usage is
counted as billable spend: prompt-cache reads are discounted instead of being
charged like fresh input.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

REASON_TIME = "time"
REASON_TOKENS = "tokens"
REASON_STEPS = "steps"
REASON_OUTPUT_LENGTH = "output_length"

_REASON_LABELS = {
    REASON_TIME: "运行时间",
    REASON_TOKENS: "token 用量",
    REASON_STEPS: "工具步数",
    REASON_OUTPUT_LENGTH: "模型输出长度限制",
}


# Prompt-cache reads cost a fraction of fresh input (10% on DeepSeek, 25-50%
# elsewhere).  The token budget stands in for spend, so cache hits are weighed
# instead of counted at full price; otherwise a long task pauses several times
# earlier than its real cost warrants.
CACHE_HIT_WEIGHT = 0.1


def _amount(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)) and value > 0:
        return int(value)
    return 0


def _cache_reads(usage: dict[str, Any]) -> tuple[int, bool]:
    """Returns ``(cached_tokens, already_in_prompt_total)``.

    OpenAI/DeepSeek include cached prompt tokens in ``prompt_tokens``;
    Anthropic reports ``cache_read_input_tokens`` beside ``input_tokens``.
    Mixing the two conventions would double-count the cache or drop it.
    """
    for key in ("prompt_tokens_details", "input_tokens_details"):
        details = usage.get(key)
        if isinstance(details, dict):
            cached = _amount(details.get("cached_tokens"))
            if cached:
                return cached, True
    cached = _amount(usage.get("prompt_cache_hit_tokens"))
    if cached:
        return cached, True
    cached = _amount(usage.get("cache_read_input_tokens"))
    if cached:
        return cached, False
    return 0, False


def usage_tokens(usage: Any) -> int:
    """Billable tokens for one turn, with prompt-cache hits discounted.

    Providers without cache fields keep the old contract: ``total_tokens`` is
    returned as-is.  With a cache split, fresh prompt tokens and the
    completion count fully while cached reads count at
    :data:`CACHE_HIT_WEIGHT`; a long task re-sends the same prefix every step,
    and charging that prefix at full price exhausts the run budget far too
    early.
    """
    if not isinstance(usage, dict):
        return 0
    total = _amount(usage.get("total_tokens")) or _amount(usage.get("total"))
    completion = _amount(usage.get("completion_tokens")) or _amount(
        usage.get("output_tokens")
    )
    prompt = _amount(usage.get("prompt_tokens")) or _amount(
        usage.get("input_tokens")
    )
    cached, included = _cache_reads(usage)
    creation = _amount(usage.get("cache_creation_input_tokens"))
    if cached <= 0 and creation <= 0:
        if total > 0:
            return total
        return prompt + completion

    if not prompt and total > completion:
        prompt = total - completion
    miss = _amount(usage.get("prompt_cache_miss_tokens"))
    if not miss:
        miss = max(0, prompt - cached) if included else prompt + creation
    if not completion and total > prompt:
        completion = total - prompt
    return max(0, int(round(miss + completion + cached * CACHE_HIT_WEIGHT)))


@dataclass
class RunBudget:
    """One run's limits and observed progress."""

    max_seconds: float = 0.0
    max_tokens: int = 0
    max_steps: int = 0
    steps: int = 0
    tokens: int = 0
    tool_calls: int = 0
    plan_total: int = 0
    plan_done: int = 0
    _started: float = field(default_factory=time.monotonic, repr=False)

    @classmethod
    def from_config(cls, config: Any) -> "RunBudget":
        # Step enforcement belongs to the loop's ``range(max_steps)``; setting
        # it here too would stop one step earlier than the existing contract.
        return cls(
            max_seconds=float(getattr(config, "max_run_seconds", 0) or 0),
            max_tokens=max(0, int(getattr(config, "max_run_tokens", 0) or 0)),
        )

    def elapsed(self) -> float:
        return max(0.0, time.monotonic() - self._started)

    @property
    def deadline(self) -> float:
        return self._started + self.max_seconds if self.max_seconds else float("inf")

    def check(self) -> str | None:
        if self.max_seconds and self.elapsed() >= self.max_seconds:
            return REASON_TIME
        if self.max_tokens and self.tokens >= self.max_tokens:
            return REASON_TOKENS
        return None

    def start_step(self) -> str | None:
        """Call before each model request; returns a stop reason, if any."""
        self.steps += 1
        if self.max_steps and self.steps > self.max_steps:
            return REASON_STEPS
        return self.check()

    def record_turn(self, usage: Any) -> None:
        self.tokens += usage_tokens(usage)

    def record_tools(self, count: int) -> None:
        self.tool_calls += max(0, int(count))

    def observe_plan(self, plan: list[Any] | None) -> None:
        steps = list(plan or [])
        self.plan_total = len(steps)
        self.plan_done = sum(
            1
            for step in steps
            if str(getattr(step, "status", "")) == "completed"
        )

    def snapshot(self) -> dict[str, Any]:
        return {
            "seconds": round(self.elapsed(), 1),
            "max_seconds": self.max_seconds,
            "tokens": self.tokens,
            "max_tokens": self.max_tokens,
            "steps": self.steps,
            "max_steps": self.max_steps,
            "tool_calls": self.tool_calls,
            "plan": {"total": self.plan_total, "completed": self.plan_done},
        }


def budget_pause_message(reason: str, snapshot: dict[str, Any]) -> str:
    if reason == REASON_OUTPUT_LENGTH:
        return (
            "模型达到输出长度上限，未能生成可用的回复。任务已暂停，"
            "当前脚本、会话和任务计划已保留。发送「继续」可从未完成步骤接着执行。"
        )
    label = _REASON_LABELS.get(reason, "预算")
    limit = {
        REASON_TIME: snapshot.get("max_seconds"),
        REASON_TOKENS: snapshot.get("max_tokens"),
        REASON_STEPS: snapshot.get("max_steps"),
    }.get(reason)
    used = "{} 秒、{} 计费 token、{} 步".format(
        snapshot.get("seconds", 0),
        snapshot.get("tokens", 0),
        snapshot.get("steps", 0),
    )
    return (
        "已达到{}上限（{}），运行已暂停。已用 {}；工作区和会话状态都已保存。"
        "发送「继续」即可从当前进度接着执行。".format(
            label, limit if limit else "配置值", used
        )
    )


def budget_resume_text(state: Any) -> str:
    """Prompt block shown on the run that continues a paused task."""
    if not isinstance(state, dict) or not state:
        return ""
    snapshot = state.get("budget") or {}
    plan = snapshot.get("plan") or {}
    lines = [
        "## 上次运行已暂停",
        "上次运行因{}暂停（已用 {} 秒、{} 计费 token、{} 步）。".format(
            _REASON_LABELS.get(state.get("reason"), "预算"),
            snapshot.get("seconds", 0),
            snapshot.get("tokens", 0),
            snapshot.get("steps", 0),
        ),
        "本次是继续执行：先调用 get_workspace_state / get_editor_code 确认已经"
        "完成的修改，再从计划中未完成的步骤继续；不要重复已完成的建模、运行"
        "或导出。",
    ]
    if plan.get("total"):
        lines.append(
            "进度：计划 {}/{} 步已完成。".format(
                plan.get("completed", 0), plan.get("total", 0)
            )
        )
    if state.get("reason") == REASON_OUTPUT_LENGTH:
        lines.append("每轮只推进一个未完成步骤，优先发出一个完整的工具调用，正文保持简短。")
    return "\n".join(lines)


def pause_run(loop: Any, session: Any, run_id: str, reason: str) -> dict[str, Any]:
    """Persists a resumable stop and emits the events the UI needs."""
    from .events import EventType

    snapshot = loop.budget.snapshot()
    session.set_budget_stop(run_id, reason, snapshot)
    message = budget_pause_message(reason, snapshot)
    loop.sink.emit(
        EventType.RUN_PROGRESS,
        run_id,
        stage="paused",
        reason=reason,
        budget=snapshot,
    )
    loop.sink.emit(
        EventType.RUN_FAILED, run_id, error=message, retryable=True, paused=True
    )
    loop.sink.status(run_id, "ready", "已暂停（可继续）")
    return {"status": "paused", "run_id": run_id, "budget": snapshot, "reason": reason}


__all__ = [
    "REASON_STEPS",
    "REASON_OUTPUT_LENGTH",
    "REASON_TIME",
    "REASON_TOKENS",
    "RunBudget",
    "budget_pause_message",
    "budget_resume_text",
    "pause_run",
    "usage_tokens",
]
