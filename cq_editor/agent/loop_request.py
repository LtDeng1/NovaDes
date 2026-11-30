# -*- coding: utf-8 -*-
"""Budget-aware request preparation and context-overflow recovery.

Split out of :mod:`loop`: one model request is prepared from the unified
window split, the system prompt's workspace snapshot is fitted to the room
that remains, and an explicit "context window exceeded" answer triggers a
bounded compact-and-retry cycle.  The loop still owns the run lifecycle.
"""
from __future__ import annotations

from dataclasses import replace
import time
from typing import Any

from .context_budget import ContextBudgetError, effective_budget_chars, usage_prompt_tokens
from .context_identity import context_model_key
from .context_compact import estimate_tools_chars
from .context_limits import (
    CHARS_PER_TOKEN,
    MIN_MESSAGE_BUDGET,
    MIN_OUTPUT_TOKENS,
    OUTPUT_SHARE,
)
from .contracts import ProviderConfig, new_id
from .events import EventType
from .prompt import build_system_prompt_with_fit
from .provider_turn import read_turn
from .reasoning import fallback_effort, label_for
from .retry import CONTEXT_OVERFLOW
from .run_budget import REASON_OUTPUT_LENGTH, REASON_TIME, pause_run
from .trace import span

MAX_LENGTH_RETRIES = 3


class RequestCancellation:
    def __init__(self, cancel, deadline: float, stale=None):
        self.cancel = cancel
        self.deadline = deadline
        self.stale = stale

    def is_set(self):
        return bool(
            getattr(self.cancel, "is_set", lambda: False)()
            or time.monotonic() >= self.deadline
            or (self.stale is not None and self.stale())
        )

    def wait(self, seconds):
        seconds = min(seconds, max(0.0, self.deadline - time.monotonic()))
        waiter = getattr(self.cancel, "wait", None)
        if waiter is None:
            time.sleep(seconds)
        else:
            waiter(seconds)
        return self.is_set()


def _empty_reply(turn: Any) -> bool:
    """The model returned no text or complete tool-call payloads."""
    return (
        turn.status == "ok"
        and not str(turn.text or "").strip()
        and not turn.calls
    )


def _merge_usage(first: Any, second: Any) -> Any:
    """Combines the reported usage for a turn that took multiple requests."""
    if not isinstance(first, dict):
        return second
    if not isinstance(second, dict):
        return dict(first)
    merged = dict(second)
    for key, value in first.items():
        current = merged.get(key)
        if isinstance(value, dict) and isinstance(current, dict):
            merged[key] = _merge_usage(value, current)
        elif (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and isinstance(current, (int, float))
            and not isinstance(current, bool)
        ):
            merged[key] = current + value
        elif key not in merged:
            merged[key] = value
    return merged


class RequestTurnMixin:
    def _request_turn(
        self,
        session: Any,
        run_id: str,
        context: dict[str, Any],
        plan: list[Any] | None,
        tools: Any,
        vision: bool,
    ):
        """Returns ``(turn, projection, terminal_result)`` for one request."""
        attempts = max(
            0, int(getattr(self.config, "context_overflow_retries", 2))
        )
        force = 0
        previous_chars = 0
        reasoning_override: str | None = None
        carried_usage: Any = None
        length_retries = 0
        focused = False
        deadline = self.budget.deadline
        cancellation = RequestCancellation(self.cancel, deadline)
        provider = replace(self.config.provider)
        model_key = context_model_key(provider)
        if model_key != self.last_request_model_key:
            self.last_request_usage = None
            self.last_request_model_key = model_key
        vision = vision and provider.supports_vision
        while True:
            request_provider = provider
            if length_retries and self.budget.max_tokens:
                remaining = self.budget.max_tokens - self.budget.tokens
                request_provider = replace(provider, max_tokens=min(provider.max_tokens, remaining))
            try:
                prompt, fit, projection = self._project_request(
                    session, context, plan, tools, vision, force,
                    previous_chars, request_provider,
                )
            except ContextBudgetError as exc:
                if length_retries:
                    return None, None, pause_run(self, session, run_id, REASON_OUTPUT_LENGTH)
                return None, None, self._fail(run_id, str(exc))
            stats = projection.stats
            stats.system_reductions = list(fit.reductions)
            stats.system_fits = fit.fits
            stats.context_window_tokens = int(
                provider.context_window_tokens or 0
            )
            if cancellation.is_set():
                result = (
                    self._cancel(session, run_id) if self._cancelled()
                    else pause_run(self, session, run_id, REASON_TIME)
                )
                return None, None, result
            stats_payload = stats.to_dict()
            request_id = new_id("ctx")
            stats_payload.update(
                request_id=request_id,
                model_key=model_key,
                session_id=session.session_id,
            )
            # Report every projection, not only compaction: the composer
            # percentage must follow what is actually sent (system prompt +
            # tool declarations + compacted history) and drop after a summary.
            self.sink.emit(
                EventType.CONTEXT_USAGE, run_id, stats=stats_payload
            )
            if stats.compacted or fit.reductions:
                self.sink.emit(
                    EventType.CONTEXT_COMPACTED,
                    run_id,
                    stats=stats_payload,
                )
            self.sink.status(run_id, "thinking", "思考中…")
            # The request must carry exactly the output cap the budget
            # reserved; otherwise prompt + max_tokens can exceed the window.
            request_config = replace(
                request_provider,
                max_tokens=stats.output_tokens,
                timeout=min(float(provider.timeout), deadline - time.monotonic()),
                reasoning=(
                    reasoning_override
                    if reasoning_override is not None
                    else provider.reasoning
                ),
            )
            active = None
            with span(
                getattr(self, "trace", None),
                "provider.request",
                attempt=force + length_retries + 1,
                messages=len(projection.messages),
                tools=len(tools or ()),
            ) as active:
                turn = read_turn(
                    self.provider,
                    projection.messages,
                    tools,
                    request_config,
                    cancellation,
                    max_retries=self.config.provider_retries,
                    base_delay=self.config.retry_base_delay,
                    is_cancelled=cancellation.is_set,
                    emit=lambda event_type, **data: self.sink.emit(
                        event_type, run_id, **data
                    ),
                    status=lambda state, text: self.sink.status(
                        run_id, state, text
                    ),
                )
            measured = usage_prompt_tokens(turn.usage)
            self.last_request_usage = turn.usage if measured else None
            self.sink.emit(
                EventType.CONTEXT_MEASURED, run_id,
                request_id=request_id, input_tokens=measured,
            )
            if active is not None:
                active.attributes["status"] = turn.status
                active.attributes["finish_reason"] = turn.finish_reason
                if turn.usage:
                    active.attributes["usage"] = turn.usage
            empty = _empty_reply(turn)
            length_stalled = empty and turn.finish_reason == "length"
            recovery_empty = (
                length_retries > 0 and empty and turn.finish_reason in (None, "stop")
            )
            if cancellation.is_set() or length_stalled or recovery_empty:
                self.budget.record_turn(turn.usage)
                if turn.reasoning_started:
                    self.sink.emit(EventType.REASONING_DONE, run_id, text=turn.reasoning)
                if self._cancelled():
                    return None, None, self._cancel(session, run_id)
                if reason := self.budget.check():
                    return None, None, pause_run(self, session, run_id, reason)
                if focused or recovery_empty:
                    return None, None, pause_run(self, session, run_id, REASON_OUTPUT_LENGTH)

                carried_usage = _merge_usage(carried_usage, turn.usage)
                length_retries += 1
                reasoning_override = fallback_effort(request_config.reasoning)
                focused = not reasoning_override or length_retries >= MAX_LENGTH_RETRIES
                if focused:
                    reasoning_override = ""
                    context = {**context, "output_length_recovery": True}
                    message = "输出到达长度上限，改为只请求一个步骤后重试。"
                else:
                    message = "输出到达长度上限，已将思考级别降为「{}」后重试。".format(
                        label_for(reasoning_override)
                    )
                self.sink.emit(
                    EventType.RETRY_SCHEDULED, run_id,
                    attempt=length_retries,
                    max_retries=length_retries if focused else MAX_LENGTH_RETRIES,
                    kind="reasoning_length", delay=0.0, message=message,
                )
                self.sink.status(run_id, "thinking", message)
                continue
            if turn.status != "overflow":
                if carried_usage is not None:
                    turn.cumulative_usage = _merge_usage(carried_usage, turn.usage)
                return turn, projection, None
            if force >= attempts:
                return (
                    None,
                    None,
                    self._fail(run_id, self._overflow_failure(turn, attempts)),
                )
            previous_chars = stats.message_chars_after
            force += 1
            # A visible warning row: the compaction happens quickly, so a
            # status line alone would be overwritten by the next request.
            self.sink.emit(
                EventType.RETRY_SCHEDULED,
                run_id,
                attempt=force,
                max_retries=attempts,
                kind=CONTEXT_OVERFLOW,
                delay=0.0,
                error=turn.error,
                message="上下文超出模型窗口，已压缩历史后重试。",
            )
            self.sink.status(
                run_id,
                "thinking",
                "上下文超出模型窗口，正在压缩后重试（第 {}/{} 次）…".format(
                    force, attempts
                ),
            )

    def _project_request(
        self,
        session: Any,
        context: dict[str, Any],
        plan: list[Any] | None,
        tools: Any,
        vision: bool,
        force: int,
        previous_chars: int,
        provider: ProviderConfig,
    ):
        """Fits the prompt and messages to the model's shared window."""
        capacity = effective_budget_chars(
            self.config.max_context_chars,
            provider.context_window_tokens,
        )
        requested = provider.max_tokens
        provisional = min(
            requested,
            max(
                MIN_OUTPUT_TOKENS,
                capacity // (CHARS_PER_TOKEN * OUTPUT_SHARE),
            ),
        )
        system_budget = (
            capacity
            - provisional * CHARS_PER_TOKEN
            - estimate_tools_chars(tools)
            - MIN_MESSAGE_BUDGET
        )
        if force:
            system_budget = int(
                max(0, system_budget) * (0.5 if force == 1 else 0.25)
            )
        fit = build_system_prompt_with_fit(
            context, plan, max_chars=max(0, system_budget)
        )
        prompt = fit.text
        projection = session.provider_projection(
            prompt,
            tools=tools,
            max_chars=self.config.max_context_chars,
            max_output_tokens=requested,
            context_window_tokens=provider.context_window_tokens,
            keep_recent_tool_results=(
                self.config.context_keep_recent_tool_results
            ),
            usage=self.last_request_usage,
            context=context,
            vision=vision,
            force_compact=force,
            previous_chars=previous_chars,
        )
        return prompt, fit, projection

    @staticmethod
    def _overflow_failure(turn: Any, attempts: int) -> str:
        return (
            "模型上下文超出窗口，已自动压缩并重试 {} 次仍失败。"
            "请增大模型上下文窗口或 max_context_chars、减小 max_tokens，"
            "或缩短当前任务。原始错误：{}"
        ).format(attempts, str(getattr(turn, "error", "") or "未知")[:600])
