# -*- coding: utf-8 -*-
"""An empty length-limited response can recover or pause with progress."""
from __future__ import annotations

import threading

from cq_editor.agent.contracts import AgentConfig, ApprovalMode, ProviderConfig, ToolCall
from cq_editor.agent.events import EventLog, EventSink, EventType
from cq_editor.agent.loop import AgentLoop
from cq_editor.agent.policy import ApprovalPolicy
from cq_editor.agent.plan import PlanStep
from cq_editor.agent.provider import (
    ProviderDelta,
    ProviderDone,
    ProviderReasoningDelta,
    ProviderToolCalls,
)
from cq_editor.agent.session import AgentSession
from cq_editor.agent.run_budget import REASON_OUTPUT_LENGTH, REASON_TOKENS

from loop_support import CODE, make_loop


class _NoTools:
    def specs(self):
        return []


class _Provider:
    def __init__(self, scripts):
        self.scripts = scripts
        self.calls = 0
        self.configs = []
        self.messages = []

    def stream(self, messages, tools, config, cancel):
        self.configs.append((config.max_tokens, config.reasoning))
        self.messages.append(messages)
        script = self.scripts[min(self.calls, len(self.scripts) - 1)]
        self.calls += 1
        yield from script


def _stall(usage=None):
    return [
        ProviderReasoningDelta("thinking " * 2_000),
        ProviderDone(
            "length",
            usage=usage
            or {"prompt_tokens": 10, "completion_tokens": 30, "total_tokens": 40},
        ),
    ]


def _answer(usage=None):
    return [
        ProviderDelta("完成"),
        ProviderDone(
            "stop",
            usage=usage
            or {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        ),
    ]


def _run(tmp_path, scripts, reasoning="max", window=500_000, max_run_tokens=2_000_000):
    provider = _Provider(scripts)
    events = []
    sink = EventSink(EventLog())
    sink.listener = events.append
    config = AgentConfig(
        provider=ProviderConfig(
            base_url="http://fake",
            model="fake",
            max_tokens=256_000,
            reasoning=reasoning,
            context_window_tokens=window,
        ),
        approval_mode=ApprovalMode.AUTO,
        max_steps=2,
        max_context_chars=120_000,
        max_run_tokens=max_run_tokens,
    )
    loop = AgentLoop(
        provider=provider,
        registry=_NoTools(),
        config=config,
        sink=sink,
        policy=ApprovalPolicy(ApprovalMode.AUTO),
        execute_tool=lambda call: None,
        request_approval=lambda run_id, call, spec: True,
        context_provider=None,
        cancel=threading.Event(),
    )
    session = AgentSession(workspace=str(tmp_path))
    result = loop.run(session, "画一个盒子")
    return result, provider, events, loop, session


def test_reasoning_length_retries_once_at_a_lower_effort(tmp_path):
    result, provider, events, loop, session = _run(
        tmp_path, [_stall(), _answer()]
    )
    assert result["status"] == "completed"
    assert provider.calls == 2
    # The first request keeps the configured 256k cap (the primary fix) and
    # the retry drops max -> medium.
    assert provider.configs == [(256_000, "max"), (256_000, "medium")]
    retries = [
        event
        for event in events
        if event.type == EventType.RETRY_SCHEDULED
        and event.data.get("kind") == "reasoning_length"
    ]
    assert len(retries) == 1
    # Both attempts are billed; the first one was not thrown away.
    assert loop.budget.tokens == 55
    measured = [event.data["input_tokens"] for event in events if event.type == EventType.CONTEXT_MEASURED]
    assert len(measured) == 2
    assert loop.last_request_usage["prompt_tokens"] == measured[-1]
    assert loop.last_usage["prompt_tokens"] == sum(measured)
    assert session.messages[-1].content == "完成"


def test_persistent_stalls_pause_and_resume_from_the_saved_session(tmp_path):
    result, provider, events, loop, session = _run(tmp_path, [_stall()])
    assert result["status"] == "paused"
    assert result["reason"] == REASON_OUTPUT_LENGTH
    assert [item[1] for item in provider.configs] == ["max", "medium", "low", ""]
    assert loop.budget.tokens == 160
    assert "只推进当前任务的一个未完成步骤" in provider.messages[-1][0]["content"]
    assert len(session.messages) == 1
    paused = [event for event in events if event.type == EventType.RUN_FAILED][-1]
    assert paused.data["paused"] is True

    restored = AgentSession.from_dict(session.to_dict())
    assert restored.budget_stop["reason"] == REASON_OUTPUT_LENGTH
    provider.scripts = [_answer()]
    continued = loop.run(restored, "继续")
    assert continued["status"] == "completed"
    assert "上次运行因模型输出长度限制暂停" in provider.messages[-1][0]["content"]
    assert restored.budget_stop == {}


def test_bare_length_without_reasoning_text_can_recover_in_focused_mode(tmp_path):
    result, provider, _, _, _ = _run(
        tmp_path, [[ProviderDone("length")], _answer()], reasoning="off",
    )
    assert result["status"] == "completed"
    assert provider.calls == 2
    assert "输出长度恢复" in provider.messages[-1][0]["content"]


def test_an_empty_stop_during_recovery_keeps_the_session_resumable(tmp_path):
    result, provider, _, _, session = _run(
        tmp_path, [[ProviderDone("length")], [ProviderDone("stop")]],
    )
    assert result["status"] == "paused"
    assert provider.calls == 2
    assert session.budget_stop["reason"] == REASON_OUTPUT_LENGTH


def test_length_recovery_respects_remaining_run_budget(tmp_path):
    second = [ProviderDone("length", usage={"prompt_tokens": 10, "completion_tokens": 10})]
    result, provider, _, loop, _ = _run(
        tmp_path, [_stall(), second], max_run_tokens=60,
    )
    assert result["status"] == "paused"
    assert result["reason"] == REASON_TOKENS
    assert provider.calls == 2
    assert provider.configs[-1][0] == 20
    assert loop.budget.tokens == 60


def test_pause_preserves_the_script_and_completed_plan_step(tmp_path):
    write = ToolCall(id="write", name="write_code", arguments={"code": CODE})
    loop, host, session, events, provider = make_loop(tmp_path, [
        [ProviderToolCalls([write]), ProviderDone("tool_calls")],
        [ProviderDone("length")],
    ])
    session.set_plan([
        PlanStep("build", "Write the model", "completed"),
        PlanStep("verify", "Check the model"),
    ])
    result = loop.run(session, "创建模型")
    assert result["status"] == "paused"
    assert host.code == CODE and len(host.writes) == 1
    assert result["budget"]["plan"] == {"total": 2, "completed": 1}
    restored = AgentSession.from_dict(session.to_dict())
    assert [step.status for step in restored.plan] == ["completed", "pending"]


def test_visible_text_is_not_treated_as_a_stall(tmp_path):
    script = [ProviderDelta("部分答案"), ProviderDone("length")]
    result, provider, _, _, _ = _run(tmp_path, [script])
    assert result["status"] == "completed"
    assert provider.calls == 1


def test_explicit_content_filter_is_not_a_length_retry(tmp_path):
    result, provider, _, _, _ = _run(tmp_path, [[ProviderDone("content_filter")]])
    assert result["status"] == "failed"
    assert provider.calls == 1
