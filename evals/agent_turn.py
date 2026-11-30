# -*- coding: utf-8 -*-
"""One closed-loop turn: real ``AgentLoop`` plus real tool registry.

Split from :mod:`agent_eval` so the sample/repair orchestration stays small.
The loop's tool dispatcher mirrors the Qt dispatcher's ToolContext identity:
session revision, shared file revisions, constraints and vision flag.
"""
from __future__ import annotations

import copy
import threading
import time
from pathlib import Path
from typing import Any

from cq_editor.agent.artifacts import ArtifactStore
from cq_editor.agent.contracts import ApprovalMode, ToolContext, ToolResult
from cq_editor.agent.events import EventLog, EventSink, EventType
from cq_editor.agent.loop import AgentLoop
from cq_editor.agent.policy import ApprovalPolicy
from cq_editor.agent.revisions import revision_from_result
from cq_editor.agent.session import AgentSession
from cq_editor.agent.tools.registry import build_default_registry
from cq_editor.agent.trace import RunTrace

from .agent_host import EvalCadHost


def config_for_model(config: Any, model: str) -> Any:
    """Per-model copy; evaluation always auto-approves in its own workspace."""
    current = copy.deepcopy(config)
    current.provider.model = str(model or current.provider.model)
    current.approval_mode = ApprovalMode.AUTO
    return current


def _tool_context(
    host: EvalCadHost,
    session: AgentSession,
    config: Any,
    call: Any,
    cancel: Any,
    artifacts: ArtifactStore,
) -> ToolContext:
    return ToolContext(
        host,
        host.workspace,
        read_revision=session.last_seen_revision,
        file_revisions=session.file_revisions,
        meta={
            "session_id": session.session_id,
            "design_constraints": session.design_constraints,
            "command_id": call.command_id,
            "run_id": call.run_id,
            "call_id": call.id,
            "target_document": call.target_document or session.target_document,
            "workspace_id": host.workspace,
            "vision": bool(config.provider.supports_vision),
        },
        cancel=cancel,
        artifact_store=artifacts,
    )


def run_turn(
    host: EvalCadHost,
    session: AgentSession,
    config: Any,
    provider: Any,
    user_text: str,
    cancel_on_tool: str = "",
) -> dict[str, Any]:
    """One real AgentLoop run with tool execution and optional cancellation."""
    registry = build_default_registry()
    events: list[Any] = []
    cancel = threading.Event()
    triggered = {"value": False}

    def on_event(event: Any) -> None:
        events.append(event)
        if (
            cancel_on_tool
            and not triggered["value"]
            and event.type == EventType.TOOL_RESULT
            and cancel_on_tool in ("*", event.data.get("name"))
        ):
            triggered["value"] = True
            cancel.set()

    sink = EventSink(EventLog(max_events=2_000), on_event)
    artifacts = ArtifactStore(Path(host.workspace) / ".eval_artifacts")

    def execute(call: Any) -> ToolResult:
        if cancel.is_set():
            return ToolResult(
                call_id=call.id,
                name=call.name,
                content="用户已停止本轮任务，该工具调用未执行。",
                is_error=True,
                cancelled=True,
            )
        context = _tool_context(host, session, config, call, cancel, artifacts)
        result = registry.execute(call, context)
        revision = revision_from_result(result.content, result.is_error)
        if revision:
            session.last_seen_revision = revision
        return result

    loop = AgentLoop(
        provider=provider,
        registry=registry,
        config=config,
        sink=sink,
        policy=ApprovalPolicy(ApprovalMode.AUTO),
        execute_tool=execute,
        request_approval=lambda *args: True,
        context_provider=host.get_state,
        cancel=cancel,
    )
    trace = RunTrace()
    started = time.perf_counter()
    result = loop.run(session, user_text, trace=trace)
    tool_events = [e for e in events if e.type == EventType.TOOL_RESULT]
    return {
        "result": result,
        "events": [event.to_dict() for event in events],
        "trace": trace.to_dict(),
        "tool_steps": len(tool_events),
        "tool_names": [event.data.get("name") or "" for event in tool_events],
        "tokens": int(loop.budget.tokens),
        "usage": copy.deepcopy(loop.last_usage),
        "duration_ms": int((time.perf_counter() - started) * 1000),
        "cancel_triggered": triggered["value"],
    }


__all__ = ["config_for_model", "run_turn"]