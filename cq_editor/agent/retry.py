# -*- coding: utf-8 -*-
"""Retry classification, cancellable backoff and rate-limit pacing.

Two retry domains are kept separate (readagent.md item 7):

* model requests may be retried only when *nothing* was streamed yet and the
  failure is recoverable (rate limit / service / network);
* tool operations are never retried automatically.  The repeated-call guard
  lives in :mod:`repeat_guard` and is re-exported here for compatibility.

``Retry-After`` is honoured: a rate-limited server that says when it will be
ready is not hammered with the generic short exponential delay.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

# ``RepeatGuard`` used to live in this module; keep the old import path.
from .repeat_guard import RepeatGuard, RepeatVerdict

AUTH = "auth"
RATE_LIMIT = "rate_limit"
SERVICE = "service"
NETWORK = "network"
REQUEST = "request"
CONTEXT_OVERFLOW = "context_overflow"
UNKNOWN = "unknown"
RETRYABLE_KINDS = {RATE_LIMIT, SERVICE, NETWORK}

_AUTH_HINTS = ("unauthorized", "forbidden", "invalid api key", "认证", "权限", "api key")
_RATE_HINTS = ("rate limit", "too many requests", "quota", "请求过于频繁", "额度", "限流")
# The provider rejected the request because prompt + output exceed the model
# window.  A plain retry cannot succeed; the loop must compact first.
_OVERFLOW_HINTS = (
    "context_length_exceeded",
    "context_window_exceeded",
    "context_exceeded",
    "context window",
    "context_window",
    "context length",
    "maximum context",
    "prompt is too long",
    "prompt too long",
    "input is too long",
    "input too long",
    "reduce the length",
    "too many tokens",
    "maximum number of tokens",
    "超出上下文",
    "上下文长度",
    "上下文窗口",
    "提示过长",
    "输入过长",
    "token 数量超过",
    "token数超过",
)
_NETWORK_HINTS = (
    "无法连接",
    "connection",
    "connect",
    "timed out",
    "timeout",
    "network",
    "dns",
    "ssl",
    "temporary failure",
)


def _status_code(error: Any) -> int | None:
    value = getattr(error, "status_code", None)
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def classify_error(error: Any) -> str:
    """Maps a provider error to auth / rate_limit / service / network / request."""
    status = _status_code(error)
    text = str(error or "").lower()
    if status in (401, 403) or any(hint in text for hint in _AUTH_HINTS):
        return AUTH
    if any(hint in text for hint in _OVERFLOW_HINTS):
        return CONTEXT_OVERFLOW
    if status == 429 or any(hint in text for hint in _RATE_HINTS):
        return RATE_LIMIT
    if status is not None and 500 <= status < 600:
        return SERVICE
    if any(hint in text for hint in _NETWORK_HINTS):
        return NETWORK
    if status is not None and 400 <= status < 500:
        return REQUEST
    if getattr(error, "retryable", False):
        return NETWORK
    return UNKNOWN


_KIND_TEXT = {
    AUTH: "认证失败：请检查 API Key、权限或模型访问资格，重试不会成功。",
    RATE_LIMIT: "请求过于频繁或额度不足，可稍后重试。",
    SERVICE: "服务端暂时不可用，可稍后重试。",
    NETWORK: "网络连接失败，可稍后重试。",
    REQUEST: "请求参数或模型不受支持，重试没有意义。",
    CONTEXT_OVERFLOW: "上下文超出模型窗口；压缩历史后再试，普通重试不会成功。",
    UNKNOWN: "未知错误。",
}


@dataclass(frozen=True)
class RetryDecision:
    retry: bool
    kind: str
    delay: float = 0.0
    reason: str = ""


def _retry_after(error: Any) -> float | None:
    """The server-requested wait in seconds, when the error carries one."""
    value = getattr(error, "retry_after", None)
    if value is None:
        return None
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return None
    return seconds if seconds > 0 else None


def retry_decision(
    error: Any,
    attempt: int,
    max_retries: int = 2,
    base_delay: float = 0.8,
    max_delay: float = 8.0,
    max_retry_after: float = 60.0,
) -> RetryDecision:
    """Zero-based ``attempt``; retries only recoverable, non-auth failures."""
    kind = classify_error(error)
    retries = max(0, int(max_retries))
    can_retry = kind in RETRYABLE_KINDS and int(attempt) < retries
    delay = 0.0
    if can_retry:
        delay = min(max(0.0, float(max_delay)), max(0.0, float(base_delay)) * (2 ** attempt))
        requested = _retry_after(error)
        if requested is not None:
            # The server knows when it will be ready; a uniform short backoff
            # would hit the same rate limit again.
            delay = max(delay, min(requested, max(0.0, float(max_retry_after))))
    return RetryDecision(can_retry, kind, delay, _KIND_TEXT.get(kind, _KIND_TEXT[UNKNOWN]))


def _is_set(cancel: Any) -> bool:
    checker = getattr(cancel, "is_set", None)
    return bool(checker and checker())


def wait_with_cancel(seconds: float, cancel: Any) -> bool:
    """Sleeps in small slices; returns False as soon as the user cancels."""
    if _is_set(cancel):
        return False
    deadline = time.monotonic() + max(0.0, float(seconds))
    while True:
        if _is_set(cancel):
            return False
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return True
        pause = min(0.1, remaining)
        waiter = getattr(cancel, "wait", None)
        if callable(waiter):
            waiter(pause)
        else:
            time.sleep(pause)


__all__ = [
    "AUTH",
    "CONTEXT_OVERFLOW",
    "NETWORK",
    "RATE_LIMIT",
    "REQUEST",
    "RETRYABLE_KINDS",
    "SERVICE",
    "UNKNOWN",
    "RepeatGuard",
    "RepeatVerdict",
    "RetryDecision",
    "classify_error",
    "retry_decision",
    "wait_with_cancel",
]