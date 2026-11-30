# -*- coding: utf-8 -*-
"""Tool declaration contracts: risk, scope, timeout, cancellation and spec.

Split from :mod:`contracts` so the runtime configuration module stays small;
``contracts`` re-exports every name here and existing imports keep working.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol

from .hosts import ToolContext, ToolExecutionMode
from .messages import ToolResult

__all__ = [
    "DEFAULT_TOOL_OUTPUT_CHARS",
    "ToolCancelMode",
    "ToolCancellationPolicy",
    "ToolProtocol",
    "ToolRisk",
    "ToolSideEffectScope",
    "ToolSpec",
    "ToolTimeoutPolicy",
    "spec_to_dict",
]


class ToolRisk(str, Enum):
    READ = "read"
    WRITE = "write"
    EXECUTE = "execute"
    DESTRUCTIVE = "destructive"


# A tool result is bounded per tool; the registry truncates anything larger and
# marks the result as truncated.  Keeping the default here lets every spec
# declare the limit without importing the registry module.
DEFAULT_TOOL_OUTPUT_CHARS = 60_000


class ToolSideEffectScope(str, Enum):
    """What a tool may touch outside the conversation.

    The policy only needs the declaration today; the UI dispatcher and future
    execution ports use it to decide what may run off the Qt main thread.
    """

    NONE = "none"          # pure read of in-memory/CAD state
    WORKSPACE = "workspace"  # files under the workspace root
    EDITOR = "editor"      # the active editor document
    PROCESS = "process"    # starts CAD execution / export work
    SESSION = "session"    # agent session state (plan, checkpoints, ...)


class ToolCancelMode(str, Enum):
    NONE = "none"    # not cancellable; must finish quickly
    POLL = "poll"    # the tool polls ``ToolContext.cancel`` itself
    ABORT = "abort"  # the host aborts an in-flight subprocess


@dataclass(frozen=True)
class ToolTimeoutPolicy:
    """Per-tool wall-clock budget.

    ``seconds=None`` declares a tool that must not be interrupted by a
    deadline.  ``cleanup_grace`` is extra time reserved for cancellation and
    cleanup after the deadline expires.
    """

    seconds: float | None = None
    cleanup_grace: float = 0.0

    @property
    def budget_seconds(self) -> float | None:
        if self.seconds is None:
            return None
        return max(0.0, float(self.seconds)) + max(0.0, float(self.cleanup_grace))


@dataclass(frozen=True)
class ToolCancellationPolicy:
    """How a running tool reacts to the user's stop request."""

    mode: ToolCancelMode = ToolCancelMode.NONE
    message: str = "工具执行已取消。"

    @property
    def supported(self) -> bool:
        return self.mode != ToolCancelMode.NONE


@dataclass
class ToolSpec:
    """A tool exposed to the model.

    ``parameters`` and ``output_schema`` are JSON Schema objects.  ``risk`` is
    declared by the tool itself; the approval policy reads it instead of
    guessing from the name.  Timeout, cancellation, output budget and side
    effect scope are part of the same contract so every execution path sees
    one declaration instead of inferring behaviour from the tool name.
    """

    name: str
    description: str
    parameters: dict[str, Any]
    risk: ToolRisk = ToolRisk.READ
    output_schema: dict[str, Any] | None = None
    side_effect_scope: ToolSideEffectScope = ToolSideEffectScope.NONE
    execution: ToolExecutionMode = ToolExecutionMode.UI
    timeout: ToolTimeoutPolicy = field(default_factory=ToolTimeoutPolicy)
    cancellation: ToolCancellationPolicy = field(
        default_factory=ToolCancellationPolicy
    )
    max_output_chars: int = DEFAULT_TOOL_OUTPUT_CHARS

    def __post_init__(self) -> None:
        # A malformed declaration must not disable result bounding entirely.
        try:
            limit = int(self.max_output_chars)
        except (TypeError, ValueError):
            limit = DEFAULT_TOOL_OUTPUT_CHARS
        self.max_output_chars = max(1_000, limit)

    def to_openai(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


def spec_to_dict(spec: "ToolSpec | None") -> dict[str, Any] | None:
    """Serialises a tool spec for events and approval dialogs."""
    if spec is None:
        return None
    return {
        "name": spec.name,
        "description": spec.description,
        "risk": spec.risk.value,
        "parameters": spec.parameters,
        "output_schema": spec.output_schema,
        "side_effect_scope": spec.side_effect_scope.value,
        "execution": spec.execution.value,
        "timeout_seconds": spec.timeout.seconds,
        "cancel_mode": spec.cancellation.mode.value,
        "cancellable": spec.cancellation.supported,
        "max_output_chars": spec.max_output_chars,
    }


class ToolProtocol(Protocol):
    spec: ToolSpec

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult: ...