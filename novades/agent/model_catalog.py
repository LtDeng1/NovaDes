# -*- coding: utf-8 -*-
"""Fetch the model catalogue from an OpenAI-compatible ``/models`` endpoint.

The response shape is loosely specified: OpenAI returns ``{"data": [{"id":
...}]}`` while OpenRouter and local servers add context/output metadata.  The
parser keeps only fields it recognises and leaves unknown metadata alone.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import requests

from .contracts import ProviderConfig, normalize_max_tokens
from .model_options import (
    INPUT_IMAGE,
    INPUT_TEXT,
    ModelOptions,
    normalize_input_types,
)
from .provider import ProviderError
from .providers.openai_compat import OpenAICompatibleProvider

_CONTEXT_KEYS = (
    "context_length",
    "context_window",
    "max_context_length",
    "max_model_len",
    "max_input_tokens",
    "input_token_limit",
)
_OUTPUT_KEYS = (
    "max_tokens",
    "max_output_tokens",
    "max_completion_tokens",
    "max_output_length",
)


@dataclass
class RemoteModel:
    """One entry from the provider catalogue, with optional metadata."""

    id: str
    context_window: int = 0
    max_tokens: int = 0
    input_types: list[str] = field(default_factory=list)

    def to_options(
        self,
        default_max_tokens: int,
        default_input_types: list[str],
    ) -> ModelOptions:
        return ModelOptions(
            context_window=self.context_window,
            max_tokens=self.max_tokens or default_max_tokens,
            input_types=self.input_types or default_input_types,
        )


def models_endpoint(base_url: str) -> str:
    """Derives ``.../models`` from either a base URL or a chat endpoint."""
    base = (base_url or "").strip().rstrip("/")
    suffix = "/chat/completions"
    if base.endswith(suffix):
        base = base[: -len(suffix)]
    if not base:
        raise ProviderError("尚未配置模型 Base URL")
    return base + "/models"


def _headers(config: ProviderConfig) -> dict[str, str]:
    headers = {
        "Accept": "application/json",
        "User-Agent": "NovaDes-Agent/0.1",
    }
    if config.api_key.strip():
        headers["Authorization"] = "Bearer {}".format(config.api_key.strip())
    headers.update(config.extra_headers or {})
    return headers


def _as_int(value: Any) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError, OverflowError):
        return 0


def _first_int(item: dict[str, Any], keys: tuple[str, ...]) -> int:
    for key in keys:
        number = _as_int(item.get(key))
        if number:
            return number
    return 0


def _nested_int(item: dict[str, Any], parent: str, keys: tuple[str, ...]) -> int:
    nested = item.get(parent)
    if not isinstance(nested, dict):
        return 0
    return _first_int(nested, keys)


def _input_types(item: dict[str, Any]) -> list[str]:
    raw: Any = None
    for key in ("input_modalities", "modalities"):
        if item.get(key):
            raw = item[key]
            break
    architecture = item.get("architecture")
    if raw is None and isinstance(architecture, dict):
        raw = architecture.get("input_modalities") or architecture.get("modalities")
    if raw is None and item.get("supports_vision"):
        raw = [INPUT_TEXT, INPUT_IMAGE]
    capabilities = item.get("capabilities")
    if raw is None and isinstance(capabilities, list):
        raw = capabilities
    if raw is None:
        return []
    return normalize_input_types(raw)


def parse_models(payload: Any) -> list[RemoteModel]:
    """Converts a ``/models`` payload into de-duplicated sorted entries."""
    if isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        items = payload.get("data") or payload.get("models") or []
        if isinstance(items, dict):
            items = list(items.values())
    else:
        items = []
    result: list[RemoteModel] = []
    seen: set[str] = set()
    for item in items:
        if isinstance(item, str):
            model_id = item.strip()
            metadata: dict[str, Any] = {}
        elif isinstance(item, dict):
            model_id = str(
                item.get("id") or item.get("name") or item.get("model") or ""
            ).strip()
            metadata = item
        else:
            continue
        if not model_id or model_id in seen:
            continue
        seen.add(model_id)
        context_window = _first_int(metadata, _CONTEXT_KEYS)
        if not context_window:
            context_window = _nested_int(
                metadata, "top_provider", _CONTEXT_KEYS
            )
        max_tokens = _first_int(metadata, _OUTPUT_KEYS)
        if not max_tokens:
            max_tokens = _nested_int(metadata, "top_provider", _OUTPUT_KEYS)
        result.append(
            RemoteModel(
                id=model_id,
                context_window=context_window,
                max_tokens=normalize_max_tokens(max_tokens) if max_tokens else 0,
                input_types=_input_types(metadata),
            )
        )
    return sorted(result, key=lambda model: model.id.casefold())


def fetch_models(
    config: ProviderConfig,
    timeout: float = 15.0,
    session: Any = None,
) -> list[RemoteModel]:
    """Requests the provider's model list.  Blocking; call from a worker."""
    url = models_endpoint(config.base_url)
    own_session = session is None
    session = session or requests.Session()
    try:
        response = session.get(
            url,
            headers=_headers(config),
            timeout=(10.0, max(10.0, float(timeout))),
        )
    except requests.RequestException as exc:
        raise ProviderError(
            "无法连接模型服务：{}".format(str(exc)[:400]), retryable=True
        ) from exc
    try:
        status = getattr(response, "status_code", 0)
        if status >= 400:
            raise ProviderError(OpenAICompatibleProvider._error_message(response))
        try:
            payload = response.json()
        except Exception as exc:  # noqa: BLE001 - response boundary
            raise ProviderError(
                "模型列表不是有效的 JSON：{}".format(exc)
            ) from exc
        return parse_models(payload)
    finally:
        close = getattr(response, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                pass
        if own_session:
            close_session = getattr(session, "close", None)
            if callable(close_session):
                close_session()


__all__ = [
    "RemoteModel",
    "fetch_models",
    "models_endpoint",
    "parse_models",
]