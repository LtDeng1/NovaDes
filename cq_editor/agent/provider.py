# -*- coding: utf-8 -*-
"""Provider boundary: streaming events and a minimal Protocol."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Iterator, Protocol

from .contracts import ToolCall, ToolSpec


@dataclass
class ProviderDelta:
    text: str


@dataclass
class ProviderReasoningDelta:
    text: str


@dataclass
class ProviderToolCallDelta:
    """A new tool call started streaming; arguments are still arriving."""

    index: int = 0
    call_id: str = ""
    name: str = ""


@dataclass
class ProviderToolCalls:
    calls: list[ToolCall] = field(default_factory=list)


@dataclass
class ProviderDone:
    finish_reason: str | None = None
    usage: dict[str, Any] | None = None


ProviderEvent = (
    ProviderDelta
    | ProviderReasoningDelta
    | ProviderToolCallDelta
    | ProviderToolCalls
    | ProviderDone
)


class ProviderError(Exception):
    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        retryable: bool = False,
        retry_after: float | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable
        # Seconds the server asked us to wait (``Retry-After``), if any.
        self.retry_after = retry_after


def retry_after_seconds(response: Any) -> float | None:
    """The server's ``Retry-After`` in seconds, or ``None`` when absent."""
    headers = getattr(response, "headers", None) or {}
    value = headers.get("Retry-After") or headers.get("retry-after")
    if not value:
        return None
    text = str(value).strip()
    try:
        return max(0.0, float(text))
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())


class Provider(Protocol):
    def stream(
        self,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec],
        config: Any,
        cancel: Any,
    ) -> Iterator[ProviderEvent]: ...
