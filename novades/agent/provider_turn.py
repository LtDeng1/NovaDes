# -*- coding: utf-8 -*-
"""One streamed model turn, with bounded retries for recoverable failures.

Split out of :mod:`loop` to keep both files under the line limit.  The turn is
retried only when the provider failed before streaming any visible output;
once text, reasoning or tool calls reached the UI, a retry would duplicate
them, so the failure is reported instead.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable

from .events import EventType
from .provider import (
    ProviderDelta,
    ProviderDone,
    ProviderError,
    ProviderReasoningDelta,
    ProviderToolCallDelta,
    ProviderToolCalls,
)
from .retry import CONTEXT_OVERFLOW, retry_decision, wait_with_cancel

LOG = logging.getLogger(__name__)


@dataclass
class TurnOutcome:
    text: str = ""
    reasoning: str = ""
    reasoning_started: bool = False
    tool_calls_started: bool = False
    calls: list[Any] = field(default_factory=list)
    finish_reason: str | None = None
    usage: dict[str, Any] | None = None
    cumulative_usage: dict[str, Any] | None = None
    status: str = "ok"  # ok | error | cancelled
    error: str = ""
    retryable: bool = False


def read_turn(
    provider: Any,
    messages: list[dict[str, Any]],
    tools: Any,
    config: Any,
    cancel: Any,
    *,
    max_retries: int = 2,
    base_delay: float = 0.8,
    is_cancelled: Callable[[], bool] | None = None,
    emit: Callable[..., None] | None = None,
    status: Callable[[str, str], None] | None = None,
) -> TurnOutcome:
    """Streams one assistant turn; retries only before any visible output."""
    outcome = TurnOutcome()
    attempt = 0
    cancelled = is_cancelled or (lambda: False)

    def send(event_type: str, **data: Any) -> None:
        if emit is not None:
            emit(event_type, **data)

    def say(state: str, text: str) -> None:
        if status is not None:
            status(state, text)

    while True:
        try:
            for event in provider.stream(messages, tools, config, cancel):
                if cancelled():
                    break
                if isinstance(event, ProviderDelta):
                    outcome.text += event.text
                    send(EventType.ASSISTANT_DELTA, text=event.text)
                elif isinstance(event, ProviderReasoningDelta):
                    # ZCode 把思考作为独立可折叠行：UI 需要增量文本和结束边界，
                    # 而不是只在 assistant 消息的 meta 里看到最终结果。
                    if not outcome.reasoning_started:
                        outcome.reasoning_started = True
                        send(EventType.REASONING_STARTED)
                    outcome.reasoning += event.text
                    send(EventType.REASONING_DELTA, text=event.text)
                elif isinstance(event, ProviderToolCallDelta):
                    # "receiving": arguments are still streaming.  The final
                    # ProviderToolCalls event marks the same call complete.
                    outcome.tool_calls_started = True
                    send(
                        EventType.TOOL_CALL_RECEIVING,
                        index=event.index,
                        call_id=event.call_id,
                        name=event.name,
                    )
                elif isinstance(event, ProviderToolCalls):
                    outcome.calls.extend(event.calls)
                elif isinstance(event, ProviderDone):
                    outcome.finish_reason = event.finish_reason
                    outcome.usage = event.usage
            return outcome
        except ProviderError as exc:
            decision = retry_decision(exc, attempt, max_retries, base_delay)
            # Re-check after the failed attempt: deltas may have reached the
            # UI before the error, and retrying would duplicate them.
            partial = bool(
                outcome.text
                or outcome.reasoning
                or outcome.calls
                or outcome.reasoning_started
                or outcome.tool_calls_started
            )
            if decision.kind == CONTEXT_OVERFLOW and not partial:
                # The loop compacts the history and retries; a blind retry
                # with the same messages would fail again.
                outcome.status = "overflow"
                outcome.error = str(exc)
                return outcome
            if decision.retry and not partial:
                attempt += 1
                send(
                    EventType.RETRY_SCHEDULED,
                    attempt=attempt,
                    max_retries=max_retries,
                    kind=decision.kind,
                    delay=decision.delay,
                    error=str(exc),
                    message=decision.reason,
                )
                say(
                    "thinking",
                    "{} 秒后重试模型请求（第 {}/{} 次）：{}".format(
                        round(decision.delay, 1), attempt, max_retries, decision.reason
                    ),
                )
                if not wait_with_cancel(decision.delay, cancel):
                    outcome.status = "cancelled"
                    return outcome
                continue
            if partial:
                outcome.error = "模型输出中断，已收到部分内容，不能自动重试：{}".format(exc)
            else:
                outcome.error = "模型调用失败：{}（{}）".format(exc, decision.reason)
            outcome.status = "error"
            outcome.retryable = bool(getattr(exc, "retryable", False))
            return outcome
        except Exception as exc:  # noqa: BLE001 - provider boundary
            LOG.exception("Unexpected provider failure")
            outcome.status = "error"
            outcome.error = "模型调用失败：{}".format(exc)
            return outcome
