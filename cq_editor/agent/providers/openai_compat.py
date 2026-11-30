# -*- coding: utf-8 -*-
"""OpenAI-compatible ``/chat/completions`` provider with tool calling.

The adapter intentionally supports only the common subset shared by GLM,
DeepSeek, Qwen, Ollama and OpenRouter.  Provider-specific extensions are
ignored rather than guessed.
"""
from __future__ import annotations

import json
import logging
from threading import BoundedSemaphore
from typing import Any, Iterator

import requests

from ..contracts import ProviderConfig, ToolCall, ToolSpec
from ..model_options import PROTOCOL_LABELS, normalize_protocol
from ..reasoning import effort_for
from ..provider import (
    ProviderDelta,
    ProviderDone,
    ProviderError,
    ProviderReasoningDelta,
    ProviderToolCallDelta,
    ProviderToolCalls,
    retry_after_seconds,
)
from .tool_arguments import accumulate_tool_calls, finish_tool_calls
from .interruptible_stream import interruptible_stream

LOG = logging.getLogger(__name__)
_MAX_ERROR_BODY = 2_000


def _is_cancelled(cancel: Any) -> bool:
    checker = getattr(cancel, "is_set", None)
    return bool(checker and checker())


def _text_from_parts(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts: list[str] = []
        for item in value:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get("text") or item.get("content")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts)
    return ""


class OpenAICompatibleProvider:
    def __init__(self, session: requests.Session | None = None):
        self._session = session
        self._slots = BoundedSemaphore(1 if session is not None else 2)
        self._no_stream_usage: set[str] = set()

    # ------------------------------------------------------------------
    # Request helpers
    # ------------------------------------------------------------------
    @staticmethod
    def endpoint(base_url: str) -> str:
        base = (base_url or "").strip().rstrip("/")
        if not base:
            raise ProviderError("尚未配置模型 Base URL")
        if base.endswith("/chat/completions"):
            return base
        return base + "/chat/completions"

    @staticmethod
    def _headers(config: ProviderConfig) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
            "User-Agent": "NovaDes-Agent/0.1",
        }
        if config.api_key.strip():
            headers["Authorization"] = "Bearer {}".format(config.api_key.strip())
        headers.update(config.extra_headers or {})
        return headers

    def _payload(
        self,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec],
        config: ProviderConfig,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": config.model,
            "messages": messages,
            "temperature": config.temperature,
            "max_tokens": config.max_tokens,
            "stream": config.stream,
        }
        # Only send the field when the composer picked a thinking level: many
        # endpoints reject an empty or unknown value instead of ignoring it.
        effort = effort_for(config.reasoning)
        if effort:
            payload["reasoning_effort"] = effort
        if tools:
            payload["tools"] = [tool.to_openai() for tool in tools]
            payload["tool_choice"] = "auto"
        return payload

    @staticmethod
    def _error_message(response: Any) -> str:
        status = getattr(response, "status_code", 0)
        body = ""
        try:
            body = response.text or ""
        except Exception:
            try:
                body = json.dumps(response.json(), ensure_ascii=False)
            except Exception:
                body = ""
        detail = " ".join(body.split())[:_MAX_ERROR_BODY]
        if status == 401:
            return "认证失败（401）。请检查 API Key。"
        if status == 403:
            return "请求被拒绝（403）。请检查账号权限或模型权限。"
        if status == 404:
            return "端点或模型不存在（404）。请检查 Base URL 和模型名。"
        if status == 429:
            return "请求过于频繁或额度不足（429）。请稍后重试。"
        if status >= 500:
            return "模型服务暂时不可用（{}）。{}".format(status, detail)
        return "模型请求失败（{}）。{}".format(status, detail)

    # ------------------------------------------------------------------
    # Streaming
    # ------------------------------------------------------------------
    def stream(
        self,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec],
        config: ProviderConfig,
        cancel: Any,
    ) -> Iterator[Any]:
        yield from interruptible_stream(
            lambda stop: self._request(messages, tools, config, stop), cancel, self._slots
        )
        if _is_cancelled(cancel):
            yield ProviderDone(finish_reason="cancelled")

    def _request(self, messages, tools, config, cancel) -> Iterator[Any]:
        if self._session is not None:
            yield from self._request_with_session(self._session, messages, tools, config, cancel)
        else:
            with requests.Session() as session:
                yield from self._request_with_session(session, messages, tools, config, cancel)

    def _request_with_session(self, session, messages, tools, config, cancel) -> Iterator[Any]:
        if not config.is_configured:
            raise ProviderError("尚未配置模型 Base URL 或模型名称")
        protocol = normalize_protocol(config.protocol)
        if protocol not in PROTOCOL_LABELS:
            raise ProviderError(
                "不支持的模型协议「{}」；当前适配器只支持 {}。".format(
                    protocol or "(空)", "、".join(PROTOCOL_LABELS.values())
                )
            )
        url = self.endpoint(config.base_url)
        payload = self._payload(messages, tools, config)
        if config.stream and url not in self._no_stream_usage:
            payload["stream_options"] = {"include_usage": True}
        try:
            timeout = max(0.05, float(config.timeout))
            while not cancel.is_set():
                response = session.post(
                    url, headers=self._headers(config), json=payload, stream=True,
                    timeout=(min(15.0, timeout), timeout),
                )
                cancel.response = response
                if (
                    "stream_options" in payload
                    and getattr(response, "status_code", 0) in (400, 422)
                    and "stream_options" in str(getattr(response, "text", "")).lower()
                    and not cancel.is_set()
                ):
                    response.close()
                    cancel.response = None
                    self._no_stream_usage.add(url)
                    payload = {key: value for key, value in payload.items() if key != "stream_options"}
                    continue
                break
            else:
                return
        except requests.RequestException as exc:
            response = cancel.response
            cancel.response = None
            if response is not None:
                response.close()
            raise ProviderError(
                "无法连接模型服务：{}".format(str(exc)[:400]), retryable=True
            ) from exc

        try:
            if cancel.is_set():
                return
            status = getattr(response, "status_code", 0)
            if status >= 400:
                raise ProviderError(
                    self._error_message(response),
                    status_code=status,
                    retryable=status >= 500 or status == 429,
                    retry_after=retry_after_seconds(response),
                )
            if config.stream:
                yield from self._stream_response(response, cancel)
            else:
                yield from self._non_stream_response(response)
        finally:
            cancel.response = None
            close = getattr(response, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass

    @staticmethod
    def _stream_lines(response: Any) -> Iterator[Any]:
        """Translates a mid-stream network failure into a retryable error."""
        try:
            yield from response.iter_lines(decode_unicode=False)
        except requests.RequestException as exc:
            raise ProviderError(
                "模型响应流中断：{}".format(str(exc)[:400]), retryable=True
            ) from exc

    def _stream_response(self, response: Any, cancel: Any) -> Iterator[Any]:
        tool_buffers: dict[int, dict[str, str]] = {}
        finish_reason: str | None = None
        usage: dict[str, Any] | None = None

        for raw in self._stream_lines(response):
            if _is_cancelled(cancel):
                break
            if raw is None:
                continue
            line = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
            line = line.strip()
            if not line or line.startswith(":") or not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                chunk = json.loads(data)
            except ValueError:
                LOG.debug("Ignoring malformed SSE payload")
                continue
            if isinstance(chunk, dict) and chunk.get("error"):
                raise ProviderError(self._chunk_error(chunk["error"]))

            choices = chunk.get("choices") or []
            choice = choices[0] if choices else {}
            delta = choice.get("delta") or {}

            text = _text_from_parts(delta.get("content"))
            if text:
                yield ProviderDelta(text)
            reasoning = _text_from_parts(
                delta.get("reasoning_content") or delta.get("reasoning")
            )
            if reasoning:
                yield ProviderReasoningDelta(reasoning)

            for index in accumulate_tool_calls(
                tool_buffers, delta.get("tool_calls") or []
            ):
                buffer = tool_buffers[index]
                yield ProviderToolCallDelta(
                    index=index,
                    call_id=buffer.get("id") or "",
                    name=buffer.get("name") or "",
                )
            if choice.get("finish_reason"):
                finish_reason = choice["finish_reason"]
            if chunk.get("usage"):
                usage = chunk["usage"]

        calls = finish_tool_calls(tool_buffers)
        if calls:
            yield ProviderToolCalls(calls)
        yield ProviderDone(finish_reason=finish_reason, usage=usage)

    # ------------------------------------------------------------------
    # Non-streaming fallback
    # ------------------------------------------------------------------
    def _non_stream_response(self, response: Any) -> Iterator[Any]:
        try:
            data = response.json()
        except requests.RequestException as exc:
            raise ProviderError(
                "读取模型响应失败：{}".format(str(exc)[:400]), retryable=True
            ) from exc
        except Exception as exc:
            raise ProviderError("模型返回了无法解析的 JSON：{}".format(exc)) from exc
        if isinstance(data, dict) and data.get("error"):
            raise ProviderError(self._chunk_error(data["error"]))
        choices = data.get("choices") or []
        if not choices:
            raise ProviderError("模型响应中没有 choices")
        choice = choices[0]
        message = choice.get("message") or {}
        text = _text_from_parts(message.get("content"))
        if text:
            yield ProviderDelta(text)
        reasoning = _text_from_parts(
            message.get("reasoning_content") or message.get("reasoning")
        )
        if reasoning:
            yield ProviderReasoningDelta(reasoning)
        calls = [
            ToolCall.from_openai(item) for item in message.get("tool_calls") or []
        ]
        if calls:
            yield ProviderToolCalls(calls)
        yield ProviderDone(
            finish_reason=choice.get("finish_reason"), usage=data.get("usage")
        )

    @staticmethod
    def _chunk_error(error: Any) -> str:
        if isinstance(error, dict):
            message = error.get("message") or error.get("msg") or str(error)
        else:
            message = str(error)
        return "模型服务返回错误：{}".format(" ".join(message.split())[:_MAX_ERROR_BODY])
