# -*- coding: utf-8 -*-
"""Retry boundaries and duplicate-call detection (readagent.md item 7)."""
from __future__ import annotations

import threading

from cq_editor.agent.contracts import ToolCall
from cq_editor.agent.events import EventType
from cq_editor.agent.provider import (
    ProviderDelta,
    ProviderDone,
    ProviderError,
    ProviderToolCallDelta,
    ProviderToolCalls,
)
from cq_editor.agent.retry import (
    AUTH,
    CONTEXT_OVERFLOW,
    NETWORK,
    RATE_LIMIT,
    REQUEST,
    SERVICE,
    classify_error,
    retry_decision,
    wait_with_cancel,
)
from cq_editor.agent.session import AgentSession
from retry_support import _Provider, _calls, _make_loop


# ----------------------------------------------------------------------
# Classification / backoff
# ----------------------------------------------------------------------
def test_error_classification_and_retry_policy():
    assert classify_error(ProviderError("unauthorized", 401)) == AUTH
    assert classify_error(ProviderError("too many requests", 429)) == RATE_LIMIT
    assert classify_error(ProviderError("overloaded", 503)) == SERVICE
    assert classify_error(ProviderError("connection reset by peer")) == NETWORK
    assert classify_error(ProviderError("bad request", 400)) == REQUEST
    assert (
        classify_error(
            ProviderError("maximum context length exceeded", 400)
        )
        == CONTEXT_OVERFLOW
    )
    assert (
        retry_decision(
            ProviderError("prompt is too long", 400), 0, 2
        ).retry
        is False
    )

    assert retry_decision(ProviderError("unauthorized", 401), 0).retry is False
    service = retry_decision(ProviderError("overloaded", 503), 0, 2, 0.5)
    assert service.retry is True and service.delay == 0.5
    assert retry_decision(ProviderError("overloaded", 503), 1, 2, 0.5).delay == 1.0
    assert retry_decision(ProviderError("overloaded", 503), 2, 2, 0.5).retry is False


def test_retry_after_paces_rate_limit_retries():
    error = ProviderError(
        "too many requests", status_code=429, retryable=True, retry_after=12.0
    )
    decision = retry_decision(error, 0, 2, 0.5)
    assert decision.kind == RATE_LIMIT and decision.retry is True
    assert decision.delay == 12.0
    capped = retry_decision(
        ProviderError("too many requests", 429, retry_after=3600), 0, 2, 0.5
    )
    assert capped.delay == 60.0


def test_cancellable_backoff_stops_immediately():
    cancel = threading.Event()
    cancel.set()
    assert wait_with_cancel(10.0, cancel) is False
    assert wait_with_cancel(0.0, threading.Event()) is True


# ----------------------------------------------------------------------
# Model request retries
# ----------------------------------------------------------------------
def test_transient_provider_failure_is_retried_before_output(tmp_path):
    provider = _Provider(
        [
            [ProviderError("overloaded", status_code=503, retryable=True)],
            [ProviderDelta("好了"), ProviderDone("stop")],
        ]
    )
    loop, events = _make_loop(provider, tmp_path)
    result = loop.run(AgentSession(workspace=str(tmp_path)), "hi")

    assert result["status"] == "completed"
    assert provider.calls == 2
    retries = [e for e in events if e.type == EventType.RETRY_SCHEDULED]
    assert len(retries) == 1
    assert retries[0].data["attempt"] == 1
    assert retries[0].data["kind"] == SERVICE


def test_auth_failure_is_not_retried(tmp_path):
    provider = _Provider(
        [[ProviderError("unauthorized", status_code=401, retryable=True)]]
    )
    loop, events = _make_loop(provider, tmp_path)
    result = loop.run(AgentSession(workspace=str(tmp_path)), "hi")

    assert result["status"] == "failed"
    assert provider.calls == 1
    assert "认证失败" in result["error"]
    assert not [e for e in events if e.type == EventType.RETRY_SCHEDULED]


def test_failure_after_partial_output_is_not_retried(tmp_path):
    provider = _Provider(
        [[ProviderDelta("部分回答"), ProviderError("boom", status_code=503)]]
    )
    loop, events = _make_loop(provider, tmp_path)
    result = loop.run(AgentSession(workspace=str(tmp_path)), "hi")

    assert result["status"] == "failed"
    assert provider.calls == 1
    assert "不能自动重试" in result["error"]


def test_stream_disconnect_before_output_is_retried(tmp_path):
    provider = _Provider(
        [
            [ProviderError("模型响应流中断：connection reset", retryable=True)],
            [ProviderDelta("完成了"), ProviderDone("stop")],
        ]
    )
    loop, events = _make_loop(provider, tmp_path)
    result = loop.run(AgentSession(workspace=str(tmp_path)), "hi")

    assert result["status"] == "completed"
    assert provider.calls == 2
    retries = [e for e in events if e.type == EventType.RETRY_SCHEDULED]
    assert len(retries) == 1
    assert retries[0].data["kind"] == NETWORK


def test_stream_disconnect_after_tool_arguments_started_is_not_retried(tmp_path):
    provider = _Provider(
        [
            [
                ProviderToolCallDelta(index=0, call_id="c1", name="bad_write"),
                ProviderError("模型响应流中断：connection reset", retryable=True),
            ]
        ]
    )
    loop, events = _make_loop(provider, tmp_path)
    result = loop.run(AgentSession(workspace=str(tmp_path)), "go")

    assert result["status"] == "failed"
    assert provider.calls == 1
    assert "不能自动重试" in result["error"]
    assert not [e for e in events if e.type == EventType.RETRY_SCHEDULED]


# ----------------------------------------------------------------------
# Duplicate / no-progress detection in the loop (unit guard tests live in
# test_repeat_guard.py)
# ----------------------------------------------------------------------
def test_repeated_call_in_one_batch_stops_and_settles_the_rest(tmp_path):
    provider = _Provider(
        [[ProviderToolCalls(_calls(4)), ProviderDone("tool_calls")]]
    )
    loop, events = _make_loop(provider, tmp_path)
    session = AgentSession(workspace=str(tmp_path))
    result = loop.run(session, "go")

    assert result["status"] == "failed"
    assert "已停止本次运行" in result["error"]
    assert provider.calls == 1
    tool_messages = [m for m in session.messages if m.role == "tool"]
    assert [m.tool_call_id for m in tool_messages] == ["c1", "c2", "c3", "c4"]
    assert "重复" in tool_messages[-1].content
    assert tool_messages[-1].meta["cancelled"] is True
    duplicates = [
        e for e in events if e.type == EventType.DUPLICATE_CALL_DETECTED
    ]
    assert [e.data["stopped"] for e in duplicates] == [False, True]


def test_warning_reaches_the_next_system_prompt(tmp_path):
    first = ToolCall(id="c1", name="bad_write", arguments={"code": "BAD"})
    second = ToolCall(id="c2", name="bad_write", arguments={"code": "BAD"})
    provider = _Provider(
        [
            [ProviderToolCalls([first]), ProviderDone("tool_calls")],
            [ProviderToolCalls([second]), ProviderDone("tool_calls")],
            [ProviderDelta("换个方案。"), ProviderDone("stop")],
        ]
    )
    loop, events = _make_loop(provider, tmp_path)
    session = AgentSession(workspace=str(tmp_path))
    result = loop.run(session, "修一下")

    assert result["status"] == "completed"
    assert provider.calls == 3
    assert "重复无效调用警告" in provider.prompts[2]
    assert "bad_write" in provider.prompts[2]
    assert [e for e in events if e.type == EventType.DUPLICATE_CALL_DETECTED]