# -*- coding: utf-8 -*-
"""Domain contracts shared by the NovaDes agent runtime.

The agent core is deliberately Qt-free.  It can be unit tested with a fake
provider, fake tools and a fake CAD host.  UI integration lives in
``cq_editor/widgets/ai_*.py`` and implements :class:`CadHost`.

Message shapes live in :mod:`messages`, the CAD boundary in :mod:`hosts`,
tool declarations in :mod:`tool_contracts`; all are re-exported here so
existing imports keep working.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from .hosts import CadHost, ToolContext, ToolExecutionMode
from .messages import (
    ChatMessage,
    Role,
    ToolCall,
    ToolCallState,
    ToolResult,
    new_id,
)
from .tool_contracts import (
    DEFAULT_TOOL_OUTPUT_CHARS,
    ToolCancelMode,
    ToolCancellationPolicy,
    ToolProtocol,
    ToolRisk,
    ToolSideEffectScope,
    ToolSpec,
    ToolTimeoutPolicy,
    spec_to_dict,
)

__all__ = [
    "AgentConfig",
    "ApprovalMode",
    "CadHost",
    "ChatMessage",
    "DEFAULT_CONTEXT_WINDOW",
    "DEFAULT_MAX_TOKENS",
    "DEFAULT_TOOL_OUTPUT_CHARS",
    "MAX_CONTEXT_WINDOW",
    "MAX_MAX_TOKENS",
    "MIN_CONTEXT_WINDOW",
    "ProviderConfig",
    "Role",
    "ToolCall",
    "ToolCallState",
    "ToolCancelMode",
    "ToolCancellationPolicy",
    "ToolContext",
    "ToolExecutionMode",
    "ToolProtocol",
    "ToolResult",
    "ToolRisk",
    "ToolSideEffectScope",
    "ToolSpec",
    "ToolTimeoutPolicy",
    "new_id",
    "normalize_context_window",
    "normalize_max_tokens",
    "spec_to_dict",
]

# Output-token caps are a user setting; malformed values fall back to these
# bounds instead of making every request invalid.
DEFAULT_MAX_TOKENS = 256_000
MAX_MAX_TOKENS = 1_000_000
# A context window is measured in tokens; 0 means "use the global setting".
MIN_CONTEXT_WINDOW = 2_000
MAX_CONTEXT_WINDOW = 10_000_000
DEFAULT_CONTEXT_WINDOW = 500_000


def normalize_max_tokens(value: Any, default: int = DEFAULT_MAX_TOKENS) -> int:
    """Returns a usable output-token cap, falling back on malformed values."""
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        number = int(default)
    return max(1, min(MAX_MAX_TOKENS, number))


def normalize_context_window(value: Any) -> int:
    """Normalizes a model context window; 0 keeps the global budget."""
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        return 0
    if number <= 0:
        return 0
    return max(MIN_CONTEXT_WINDOW, min(MAX_CONTEXT_WINDOW, number))


class ApprovalMode(str, Enum):
    ASK = "ask"
    AUTO = "auto"
    PLAN = "plan"


@dataclass
class ProviderConfig:
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    temperature: float = 0.2
    max_tokens: int = DEFAULT_MAX_TOKENS
    timeout: float = 180.0
    stream: bool = True
    extra_headers: dict[str, str] = field(default_factory=dict)
    # Composer's thinking level: "off"/"low"/"medium"/"high"/"max".  The
    # provider adapter turns it into ``reasoning_effort``; an empty value
    # means the endpoint does not take the field at all.
    reasoning: str = ""
    # Declared wire protocol; the OpenAI-compatible adapter only serves
    # "openai" and refuses anything else with an explicit message.
    protocol: str = "openai"
    # True when the endpoint's model accepts image content parts.  Images are
    # attached at request time only; the session stores local paths.
    supports_vision: bool = False
    # Per-model context window projected from the active profile.  It is an
    # upper bound on what the provider accepts; ``AgentConfig.max_context_chars``
    # caps it so the request stays near the working set.  Zero means "no
    # declared window".
    context_window_tokens: int = 0

    def __post_init__(self) -> None:
        self.max_tokens = normalize_max_tokens(self.max_tokens)
        self.context_window_tokens = normalize_context_window(
            self.context_window_tokens
        )

    @property
    def is_configured(self) -> bool:
        return bool(self.base_url.strip() and self.model.strip())

    def masked(self) -> dict[str, Any]:
        """Returns a log-safe view that never contains the API key."""
        return {
            "base_url": self.base_url,
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "stream": self.stream,
            "protocol": self.protocol,
            "reasoning": self.reasoning,
            "supports_vision": self.supports_vision,
            "context_window_tokens": self.context_window_tokens,
            "api_key": "***" if self.api_key else "",
        }


@dataclass
class AgentConfig:
    provider: ProviderConfig = field(default_factory=ProviderConfig)
    approval_mode: ApprovalMode = ApprovalMode.ASK
    max_steps: int = 24
    # Long-task budgets; 0 disables one dimension.  A paused run is resumable.
    # The token budget counts billable usage (prompt-cache hits are weighted by
    # ``run_budget.CACHE_HIT_WEIGHT``), not the raw provider total.
    max_run_seconds: float = 1800.0
    max_run_tokens: int = 2_000_000
    # Working-set budget for one request (characters).  It also caps the
    # model's declared window, so a large fallback window cannot silently turn
    # this into a 2,000,000-character request.
    max_context_chars: int = 120_000
    # How many recent tool-call rounds stay verbatim when older rounds are
    # micro-compacted.  The readagent review asked for "clear old results,
    # keep recent ones", matching ZCode's microcompact policy.
    context_keep_recent_tool_results: int = 2
    # Model-request retries only; tool calls are never retried automatically.
    provider_retries: int = 2
    # Explicit "context window exceeded" answers are recovered by compacting
    # and retrying; this bounds that loop (ZCode's circuit breaker analogue).
    context_overflow_retries: int = 2
    retry_base_delay: float = 0.8
    # Generated scripts run in a child process.  "off" keeps the desktop
    # user's full file permissions, "best-effort" uses the platform backend
    # when present, and "required" refuses to start without file isolation.
    # ``NOVADES_SCRIPT_SANDBOX`` overrides this value.
    script_sandbox: str = "off"
    # The settings page edits a catalogue of endpoints; ``provider`` above is
    # the projection of ``active_profile`` that the loop actually calls.
    # ``profiles`` holds ``ProviderProfile`` objects (kept untyped here so the
    # contracts module stays free of settings concerns).
    profiles: list[Any] = field(default_factory=list)
    active_profile: str = ""