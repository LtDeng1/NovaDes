# -*- coding: utf-8 -*-
from __future__ import annotations

import json

import pytest
import requests

from cq_editor.agent.contracts import ProviderConfig, ToolSpec, ToolRisk
from cq_editor.agent.provider import (
    ProviderDelta,
    ProviderDone,
    ProviderError,
    ProviderReasoningDelta,
    ProviderToolCalls,
)
from cq_editor.agent.providers.openai_compat import OpenAICompatibleProvider


class FakeResponse:
    def __init__(self, lines=None, status_code=200, payload=None, text="", headers=None):
        self.lines = lines or []
        self.status_code = status_code
        self.payload = payload or {}
        self.text = text
        self.headers = headers or {}
        self.closed = False

    def iter_lines(self, decode_unicode=False):
        return iter(self.lines)

    def json(self):
        return self.payload

    def close(self):
        self.closed = True


class BreakingResponse(FakeResponse):
    """Delivers a few SSE lines, then loses the connection mid-stream."""

    def __init__(self, lines, error):
        super().__init__(lines=lines)
        self.error = error

    def iter_lines(self, decode_unicode=False):
        yield from self.lines
        raise self.error


class FakeSession:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.url = ""
        self.kwargs = {}

    def post(self, url, **kwargs):
        self.url = url
        self.kwargs = kwargs
        if self.error is not None:
            raise self.error
        return self.response


TOOLS = [
    ToolSpec(
        name="write_code",
        description="write",
        parameters={"type": "object", "properties": {"code": {"type": "string"}}},
        risk=ToolRisk.WRITE,
    )
]


def make_config(stream=True):
    return ProviderConfig(
        base_url="https://example.test/v1",
        api_key="secret",
        model="test-model",
        stream=stream,
    )


def sse(payload):
    return ("data: " + json.dumps(payload, ensure_ascii=False)).encode("utf-8")


def collect(provider, config, messages=None, cancel=None, tools=TOOLS):
    return list(
        provider.stream(messages or [{"role": "user", "content": "hi"}], tools, config, cancel)
    )


def test_endpoint_normalization():
    assert OpenAICompatibleProvider.endpoint("https://api.test/v1/") == "https://api.test/v1/chat/completions"
    assert OpenAICompatibleProvider.endpoint("https://api.test/v1/chat/completions") == "https://api.test/v1/chat/completions"
    with pytest.raises(ProviderError):
        OpenAICompatibleProvider.endpoint("  ")


def test_stream_content_reasoning_and_tool_calls():
    lines = [
        sse({"choices": [{"delta": {"content": "正在"}}]}),
        sse({"choices": [{"delta": {"reasoning_content": "先思考"}}]}),
        sse({"choices": [{"delta": {"content": "处理"}}]}),
        sse(
            {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "id": "call_1",
                                    "function": {
                                        "name": "write_code",
                                        "arguments": '{"code":',
                                    },
                                }
                            ]
                        }
                    }
                ]
            }
        ),
        sse(
            {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {"index": 0, "function": {"arguments": '"Box(1,1,1)"}'}}
                            ]
                        }
                    }
                ]
            }
        ),
        sse(
            {
                "choices": [{"delta": {}, "finish_reason": "tool_calls"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            }
        ),
        "data: [DONE]",
    ]
    response = FakeResponse(lines=lines)
    session = FakeSession(response)
    provider = OpenAICompatibleProvider(session)

    events = collect(provider, make_config())

    text = "".join(e.text for e in events if isinstance(e, ProviderDelta))
    reasoning = "".join(e.text for e in events if isinstance(e, ProviderReasoningDelta))
    tool_events = [e for e in events if isinstance(e, ProviderToolCalls)]
    done = [e for e in events if isinstance(e, ProviderDone)][-1]
    assert text == "正在处理"
    assert reasoning == "先思考"
    assert len(tool_events) == 1
    call = tool_events[0].calls[0]
    assert call.id == "call_1"
    assert call.name == "write_code"
    assert call.arguments == {"code": "Box(1,1,1)"}
    assert done.finish_reason == "tool_calls"
    assert done.usage["completion_tokens"] == 5
    assert response.closed

    assert session.url == "https://example.test/v1/chat/completions"
    assert session.kwargs["json"]["tools"][0]["function"]["name"] == "write_code"
    assert session.kwargs["json"]["stream"] is True
    assert session.kwargs["headers"]["Authorization"] == "Bearer secret"


def test_non_stream_fallback():
    payload = {
        "choices": [
            {
                "message": {
                    "content": "完成",
                    "tool_calls": [
                        {
                            "id": "call_2",
                            "function": {
                                "name": "write_code",
                                "arguments": '{"code": "x"}',
                            },
                        }
                    ],
                },
                "finish_reason": "tool_calls",
            }
        ],
        "usage": {"total_tokens": 7},
    }
    response = FakeResponse(payload=payload)
    provider = OpenAICompatibleProvider(FakeSession(response))
    events = collect(provider, make_config(stream=False))
    assert [e.text for e in events if isinstance(e, ProviderDelta)] == ["完成"]
    calls = [e for e in events if isinstance(e, ProviderToolCalls)][0].calls
    assert calls[0].arguments == {"code": "x"}
    assert isinstance(events[-1], ProviderDone)


def test_http_error_is_mapped():
    response = FakeResponse(status_code=401, text="bad key")
    provider = OpenAICompatibleProvider(FakeSession(response))
    with pytest.raises(ProviderError) as info:
        collect(provider, make_config())
    assert "API Key" in str(info.value)
    assert info.value.status_code == 401
    assert not info.value.retryable


def test_connection_error_is_retryable():
    provider = OpenAICompatibleProvider(
        FakeSession(error=requests.ConnectionError("refused"))
    )
    with pytest.raises(ProviderError) as info:
        collect(provider, make_config())
    assert info.value.retryable
    assert "无法连接" in str(info.value)


def test_stream_disconnect_is_a_retryable_provider_error():
    response = BreakingResponse(
        [sse({"choices": [{"delta": {}}]})],
        requests.ConnectionError("connection reset"),
    )
    provider = OpenAICompatibleProvider(FakeSession(response))
    with pytest.raises(ProviderError) as info:
        collect(provider, make_config())
    assert info.value.retryable is True
    assert "响应流中断" in str(info.value)
    assert response.closed


def test_rate_limit_retry_after_is_forwarded():
    response = FakeResponse(
        status_code=429, text="slow down", headers={"Retry-After": "7"}
    )
    provider = OpenAICompatibleProvider(FakeSession(response))
    with pytest.raises(ProviderError) as info:
        collect(provider, make_config())
    assert info.value.status_code == 429
    assert info.value.retryable is True
    assert info.value.retry_after == 7.0


def test_missing_configuration():
    provider = OpenAICompatibleProvider(FakeSession(FakeResponse()))
    with pytest.raises(ProviderError):
        collect(provider, ProviderConfig())


def test_cancel_stops_reading():
    import threading

    lines = [
        sse({"choices": [{"delta": {"content": "a"}}]}),
        sse({"choices": [{"delta": {"content": "b"}}]}),
        sse({"choices": [{"delta": {"content": "c"}}]}),
    ]
    cancel = threading.Event()
    cancel.set()
    events = collect(
        OpenAICompatibleProvider(FakeSession(FakeResponse(lines=lines))),
        make_config(),
        cancel=cancel,
    )
    assert not [e for e in events if isinstance(e, ProviderDelta)]
    assert isinstance(events[-1], ProviderDone)


@pytest.mark.parametrize("wait_at", ["headers", "stream"])
def test_cancel_releases_the_command_while_the_http_reader_is_blocked(wait_at):
    from threading import Event, Thread

    entered, release, cancelled, stopped, closed = (Event() for _ in range(5))

    def block():
        entered.set()
        release.wait(5)

    class SlowResponse(FakeResponse):
        def iter_lines(self, **kwargs):
            if wait_at == "stream":
                block()
            yield sse({"choices": [{"delta": {"content": "late"}}]})

        def close(self):
            closed.set()

    class SlowSession(FakeSession):
        def post(self, url, **kwargs):
            if wait_at == "headers":
                block()
            return super().post(url, **kwargs)

    provider = OpenAICompatibleProvider(SlowSession(SlowResponse()))
    events = []

    def run():
        events.extend(collect(provider, make_config(), cancel=cancelled))
        stopped.set()

    reader = Thread(target=run, daemon=True)
    reader.start()
    try:
        assert entered.wait(2)
        cancelled.set()
        assert stopped.wait(1)
        assert not any(isinstance(event, ProviderDelta) for event in events)
    finally:
        release.set()
    assert closed.wait(2)


def test_usage_is_requested_and_explicitly_unsupported_endpoints_still_work():
    responses = [
        FakeResponse(status_code=400, text="unsupported field: stream_options"),
        FakeResponse(lines=[b"data: [DONE]"]),
        FakeResponse(lines=[b"data: [DONE]"]),
    ]
    payloads = []

    class Session(FakeSession):
        def post(self, url, **kwargs):
            payloads.append(kwargs["json"])
            return responses[len(payloads) - 1]

    provider = OpenAICompatibleProvider(Session())
    assert isinstance(collect(provider, make_config())[-1], ProviderDone)
    assert isinstance(collect(provider, make_config())[-1], ProviderDone)
    assert payloads[0]["stream_options"] == {"include_usage": True}
    assert all("stream_options" not in payload for payload in payloads[1:])
    assert all(response.closed for response in responses)


def test_reasoning_effort_is_sent_only_when_thinking_is_on():
    provider = OpenAICompatibleProvider()
    config = make_config()

    config.reasoning = "off"
    assert "reasoning_effort" not in provider._payload([], TOOLS, config)

    config.reasoning = "medium"
    assert provider._payload([], TOOLS, config)["reasoning_effort"] == "medium"

    # The highest NovaDes level folds into the cap most endpoints accept.
    config.reasoning = "max"
    assert provider._payload([], TOOLS, config)["reasoning_effort"] == "high"


def test_reasoning_effort_reaches_the_request_body():
    session = FakeSession(FakeResponse(lines=[sse({"choices": [{"delta": {}}]})]))
    provider = OpenAICompatibleProvider(session)
    config = make_config()
    config.reasoning = "low"
    collect(provider, config)
    assert session.kwargs["json"]["reasoning_effort"] == "low"
