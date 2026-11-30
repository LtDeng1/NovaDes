# -*- coding: utf-8 -*-
"""Per-model generation options: context window, output cap and input types.

A provider profile owns a list of model ids; every id has its own limits.
Keeping the options in a small value object means the catalogue, the settings
page and the projected connection all agree on what a model accepts.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .contracts import (
    DEFAULT_CONTEXT_WINDOW,
    DEFAULT_MAX_TOKENS,
    normalize_context_window,
    normalize_max_tokens,
)

INPUT_TEXT = "text"
INPUT_IMAGE = "image"
INPUT_TYPES = (INPUT_TEXT, INPUT_IMAGE)

# The adapter implements one wire format.  A profile/model may declare another
# protocol, but the runtime refuses it with an explicit message instead of
# sending a request the endpoint cannot understand.
PROTOCOL_OPENAI = "openai"
PROTOCOL_LABELS = {PROTOCOL_OPENAI: "OpenAI Chat Completions"}
_PROTOCOL_ALIASES = {
    "",
    "openai",
    "openai-compatible",
    "openai_compatible",
    "chat",
    "chat-completions",
    "chat_completions",
    "/chat/completions",
}


def normalize_protocol(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text in _PROTOCOL_ALIASES:
        return PROTOCOL_OPENAI
    return text

_IMAGE_ALIASES = {
    "image",
    "images",
    "image_url",
    "input_image",
    "vision",
    "visual",
}
_TEXT_ALIASES = {"text", "input_text", "string"}


def normalize_input_types(value: Any) -> list[str]:
    """Normalizes modality spellings into ``["text", "image"]`` order."""
    if isinstance(value, str):
        values = [value]
    elif isinstance(value, dict):
        values = [key for key, enabled in value.items() if enabled]
    elif isinstance(value, (list, tuple, set)):
        values = list(value)
    else:
        values = []
    result: list[str] = []
    for item in values:
        key = str(item).strip().lower()
        if key in _IMAGE_ALIASES:
            kind = INPUT_IMAGE
        elif key in _TEXT_ALIASES:
            kind = INPUT_TEXT
        else:
            continue
        if kind not in result:
            result.append(kind)
    if not result:
        return [INPUT_TEXT]
    if INPUT_TEXT in result:
        result.remove(INPUT_TEXT)
        result.insert(0, INPUT_TEXT)
    return result


@dataclass
class ModelOptions:
    """One model's request limits and accepted input modalities."""

    context_window: int = DEFAULT_CONTEXT_WINDOW
    max_tokens: int = DEFAULT_MAX_TOKENS
    input_types: list[str] = field(default_factory=lambda: [INPUT_TEXT])
    protocol: str = PROTOCOL_OPENAI

    def __post_init__(self) -> None:
        self.context_window = normalize_context_window(self.context_window)
        self.max_tokens = normalize_max_tokens(self.max_tokens)
        self.input_types = normalize_input_types(self.input_types)
        self.protocol = normalize_protocol(self.protocol)

    @property
    def supports_vision(self) -> bool:
        return INPUT_IMAGE in self.input_types

    def to_dict(self) -> dict[str, Any]:
        return {
            "context_window": self.context_window,
            "max_tokens": self.max_tokens,
            "input_types": list(self.input_types),
            "protocol": self.protocol,
        }

    @classmethod
    def from_dict(
        cls, data: Any, default_max_tokens: int = DEFAULT_MAX_TOKENS
    ) -> "ModelOptions":
        if isinstance(data, ModelOptions):
            return ModelOptions(
                data.context_window,
                data.max_tokens,
                list(data.input_types),
                data.protocol,
            )
        if not isinstance(data, dict):
            data = {}
        return cls(
            context_window=data.get("context_window", DEFAULT_CONTEXT_WINDOW),
            max_tokens=data.get("max_tokens", default_max_tokens),
            input_types=data.get("input_types") or [INPUT_TEXT],
            protocol=data.get("protocol") or PROTOCOL_OPENAI,
        )


def normalize_model_options_map(
    value: Any, default_max_tokens: int = DEFAULT_MAX_TOKENS
) -> dict[str, ModelOptions]:
    """Parses a persisted ``{model_id: options}`` mapping."""
    if not isinstance(value, dict):
        return {}
    result: dict[str, ModelOptions] = {}
    for model, item in value.items():
        key = str(model).strip()
        if not key or not isinstance(item, (dict, ModelOptions)):
            continue
        result[key] = ModelOptions.from_dict(item, default_max_tokens)
    return result


def model_options_to_dict(
    value: dict[str, ModelOptions],
) -> dict[str, dict[str, Any]]:
    return {model: options.to_dict() for model, options in value.items()}


class ModelOptionsMixin:
    """Per-model accessors shared by :class:`ProviderProfile`."""

    def options_for(self, model: str) -> ModelOptions:
        stored = self.model_options.get(model)
        if stored is not None:
            return ModelOptions(
                context_window=stored.context_window,
                max_tokens=stored.max_tokens,
                input_types=list(stored.input_types),
                protocol=stored.protocol,
            )
        # Models added before per-model options existed use the same defaults
        # as a freshly added model; the profile-wide legacy values are ignored.
        return ModelOptions()

    def set_options(self, model: str, options: ModelOptions) -> None:
        if not model:
            return
        if not isinstance(options, ModelOptions):
            options = ModelOptions.from_dict(options)
        self.model_options[str(model)] = options

    def drop_options(self, model: str) -> None:
        self.model_options.pop(str(model), None)

    def max_tokens_for(self, model: str) -> int:
        return self.options_for(model).max_tokens

    def context_window_for(self, model: str) -> int:
        return self.options_for(model).context_window

    def input_types_for(self, model: str) -> list[str]:
        return list(self.options_for(model).input_types)


__all__ = [
    "INPUT_IMAGE",
    "INPUT_TEXT",
    "INPUT_TYPES",
    "PROTOCOL_LABELS",
    "PROTOCOL_OPENAI",
    "ModelOptions",
    "ModelOptionsMixin",
    "model_options_to_dict",
    "normalize_input_types",
    "normalize_model_options_map",
    "normalize_protocol",
]