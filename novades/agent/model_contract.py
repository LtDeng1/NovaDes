# -*- coding: utf-8 -*-
"""Model capability declaration, option validation and protocol checks.

NovaDes has one wire adapter (OpenAI-compatible chat completions).  A model's
declared context window, output cap, input modalities and reasoning levels are
validated here before a request is built, so an unusable combination fails
with a precise message instead of a provider-side 400.  Capabilities are also
exported for the settings surface and future adapters.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from .contracts import DEFAULT_MAX_TOKENS, MIN_CONTEXT_WINDOW
from .model_options import (
    INPUT_IMAGE,
    PROTOCOL_LABELS,
    PROTOCOL_OPENAI,
    ModelOptions,
    normalize_protocol,
)
from .reasoning import LABELS as _REASONING_LABELS

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"
_KNOWN_LEVELS = frozenset(_REASONING_LABELS)


@dataclass(frozen=True)
class ModelCapabilities:
    """What the selected model/endpoint can accept."""

    protocol: str = PROTOCOL_OPENAI
    input_types: tuple[str, ...] = ("text",)
    reasoning_levels: tuple[str, ...] = ()
    tool_calls: bool = True
    parallel_tool_calls: bool = True
    streaming: bool = True
    vision: bool = False
    max_context_window: int = 0
    max_output_tokens: int = 0

    @property
    def protocol_label(self) -> str:
        return PROTOCOL_LABELS.get(self.protocol, self.protocol or "unknown")

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol": self.protocol,
            "protocol_label": self.protocol_label,
            "input_types": list(self.input_types),
            "reasoning_levels": list(self.reasoning_levels),
            "tool_calls": self.tool_calls,
            "parallel_tool_calls": self.parallel_tool_calls,
            "streaming": self.streaming,
            "vision": self.vision,
            "max_context_window": self.max_context_window,
            "max_output_tokens": self.max_output_tokens,
        }


@dataclass(frozen=True)
class ModelIssue:
    code: str
    field: str
    message: str
    severity: str = SEVERITY_ERROR

    @property
    def blocks(self) -> bool:
        return self.severity == SEVERITY_ERROR

    def to_dict(self) -> dict[str, str]:
        return {
            "code": self.code,
            "field": self.field,
            "message": self.message,
            "severity": self.severity,
        }


def capabilities_for(
    options: ModelOptions | None = None,
    reasoning_levels: Iterable[str] = (),
    protocol: str = "",
) -> ModelCapabilities:
    """Builds the capability declaration from the model's own options."""
    options = options or ModelOptions()
    declared = normalize_protocol(protocol or options.protocol)
    supported = declared in PROTOCOL_LABELS
    return ModelCapabilities(
        protocol=declared,
        input_types=tuple(options.input_types),
        reasoning_levels=tuple(str(level) for level in reasoning_levels or ()),
        tool_calls=supported,
        parallel_tool_calls=supported and declared == PROTOCOL_OPENAI,
        streaming=supported,
        vision=INPUT_IMAGE in options.input_types,
        max_context_window=options.context_window,
        max_output_tokens=options.max_tokens,
    )


def options_from_provider(provider: Any, protocol: str = "") -> ModelOptions:
    """Reads the effective connection as model options (for validation)."""
    return ModelOptions(
        context_window=int(getattr(provider, "context_window_tokens", 0) or 0),
        max_tokens=int(
            getattr(provider, "max_tokens", DEFAULT_MAX_TOKENS)
            or DEFAULT_MAX_TOKENS
        ),
        input_types=(
            [INPUT_IMAGE]
            if bool(getattr(provider, "supports_vision", False))
            else ["text"]
        ),
        protocol=protocol or str(getattr(provider, "protocol", "") or ""),
    )


def validate_model(
    provider: Any,
    options: ModelOptions | None = None,
    reasoning_levels: Iterable[str] = (),
) -> list[ModelIssue]:
    """Returns blocking errors and non-blocking warnings for one selection."""
    declared = normalize_protocol(
        getattr(provider, "protocol", "")
        or (options.protocol if options is not None else "")
    )
    issues: list[ModelIssue] = []
    if declared not in PROTOCOL_LABELS:
        issues.append(
            ModelIssue(
                "unsupported_protocol",
                "protocol",
                "当前适配器只支持 {}，配置声明的协议是「{}」。"
                "请改用 OpenAI 兼容端点，或等待对应协议适配。".format(
                    "、".join(PROTOCOL_LABELS.values()), declared or "(空)"
                ),
            )
        )
    if not str(getattr(provider, "base_url", "") or "").strip():
        issues.append(
            ModelIssue("missing_base_url", "base_url", "尚未配置模型 Base URL。")
        )
    if not str(getattr(provider, "model", "") or "").strip():
        issues.append(
            ModelIssue("missing_model", "model", "尚未选择模型名称。")
        )

    options = options or options_from_provider(provider, declared)
    # An undeclared window (0) means "use the global character budget"; only
    # a model that declares its window can contradict its output cap.
    room = options.context_window - options.max_tokens
    if options.context_window > 0 and options.max_tokens >= options.context_window:
        issues.append(
            ModelIssue(
                "output_exceeds_window",
                "max_tokens",
                "输出上限（{}）必须小于上下文窗口（{}），否则请求没有可用的"
                "提示空间。".format(options.max_tokens, options.context_window),
            )
        )
    elif options.context_window > 0 and room < MIN_CONTEXT_WINDOW:
        issues.append(
            ModelIssue(
                "tight_context_room",
                "context_window",
                "输出上限占用了几乎整个上下文窗口，剩余空间不足 {} token；"
                "建议增大上下文窗口或减小输出上限。".format(
                    MIN_CONTEXT_WINDOW
                ),
                SEVERITY_WARNING,
            )
        )
    levels = [str(level) for level in reasoning_levels or ()]
    if levels and normalize_protocol(declared) == PROTOCOL_OPENAI:
        # The adapter maps every level to ``reasoning_effort``; a level the
        # catalogue does not list is still sent verbatim, so only surface it.
        unknown = [level for level in levels if level not in _KNOWN_LEVELS]
        if unknown:
            issues.append(
                ModelIssue(
                    "unknown_reasoning_level",
                    "reasoning",
                    "未知的推理强度：{}；将按原值发送给端点。".format(
                        "、".join(unknown)
                    ),
                    SEVERITY_WARNING,
                )
            )
    return issues


def validate_provider(
    provider: Any, reasoning_levels: Iterable[str] = ()
) -> list[ModelIssue]:
    """Convenience wrapper for the effective :class:`ProviderConfig`."""
    return validate_model(provider, reasoning_levels=reasoning_levels)


def blocking_issues(issues: Iterable[ModelIssue]) -> list[ModelIssue]:
    return [issue for issue in issues if issue.blocks]


def issues_to_dict(issues: Iterable[ModelIssue]) -> list[dict[str, str]]:
    return [issue.to_dict() for issue in issues]


__all__ = [
    "ModelCapabilities",
    "ModelIssue",
    "SEVERITY_ERROR",
    "SEVERITY_WARNING",
    "blocking_issues",
    "capabilities_for",
    "issues_to_dict",
    "options_from_provider",
    "validate_model",
    "validate_provider",
]