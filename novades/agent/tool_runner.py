# -*- coding: utf-8 -*-
"""Tool-call execution: policy decision, approval, dispatch and events.

Split out of ``loop`` so both modules stay under the 300-line limit.  The loop
drives the conversation; this module owns what happens around one tool call.
"""
from __future__ import annotations

import logging
from typing import Any, Callable

from .contracts import ToolCall, ToolCallState, ToolResult, spec_to_dict
from .events import EventSink, EventType
from .plan import PLAN_TOOL_NAME, parse_plan_steps
from .policy import ApprovalDecision
from .session import AgentSession
from .tools.base import ToolArgumentError, validate_arguments

LOG = logging.getLogger(__name__)
UI_RESULT_PREVIEW = 8_000
CANCELLED_REASON = "用户已停止本轮任务，该工具调用未执行。"
INTERRUPTED_REASON = "工具执行被中断，结果未知；请先重新读取工作区状态，再决定是否重试。"
REPEATED_REASON = "检测到重复的无效调用，该工具未执行。请换一种方案或向用户说明阻塞点。"


def settle_unexecuted(
    calls: list[ToolCall],
    session: AgentSession,
    run_id: str,
    registry: Any,
    sink: EventSink,
    reason: str = CANCELLED_REASON,
) -> list[ToolResult]:
    """Records a cancelled result for every call that will not run.

    ZCode settles the whole declared batch before stopping.  Without this,
    cancelling after ``c1`` left ``c2`` without a result and the next model
    request saw an incomplete tool history.  Each settled call also gets its
    TOOL_CALL/TOOL_RESULT events so the UI shows it as cancelled.
    """
    results: list[ToolResult] = []
    for call in calls:
        tool = registry.get(call.name) if registry is not None else None
        spec = tool.spec if tool is not None else None
        sink.emit(
            EventType.TOOL_CALL,
            run_id,
            call=call.to_dict(),
            spec=spec_to_dict(spec),
            state=call.state,
        )
        result = ToolResult(
            call_id=call.id,
            name=call.name,
            content=reason,
            is_error=True,
            cancelled=True,
        )
        call.state = ToolCallState.SETTLED.value
        sink.emit(
            EventType.TOOL_RESULT,
            run_id,
            call_id=call.id,
            name=call.name,
            is_error=True,
            cancelled=True,
            state=call.state,
            content=result.content,
            content_preview=result.content[:UI_RESULT_PREVIEW],
        )
        session.append_tool_result(result)
        results.append(result)
    return results


def apply_plan(session: AgentSession, sink: EventSink, run_id: str, call: ToolCall) -> None:
    """Applies a model-declared plan before the tool runs.

    The loop owns the write so the plan updates even if the tool row is
    collapsed, and so the panel and the tool row can never disagree.
    """
    if call.name != PLAN_TOOL_NAME:
        return
    steps = parse_plan_steps((call.arguments or {}).get("todos"))
    if steps is None:
        return
    session.set_plan(steps)
    sink.emit(
        EventType.PLAN_UPDATED,
        run_id,
        plan=[step.to_dict() for step in steps],
    )


def handle_call(
    call: ToolCall,
    session: AgentSession,
    messages: list[dict[str, Any]],
    run_id: str,
    registry: Any,
    policy: Any,
    sink: EventSink,
    execute_tool: Callable[[ToolCall], ToolResult],
    request_approval: Callable[[str, ToolCall, Any], bool],
) -> ToolResult | None:
    """Runs one tool call end to end; ``None`` means the run was cancelled."""
    tool = registry.get(call.name)
    spec = tool.spec if tool is not None else None
    sink.emit(
        EventType.TOOL_CALL,
        run_id,
        call=call.to_dict(),
        spec=spec_to_dict(spec),
        state=call.state,
        arguments_error=call.arguments_error,
    )

    # A stream that ended with unparseable arguments never reaches the policy,
    # the approval dialog or the handler.  The call is settled as an explicit
    # error so the model can repair it instead of running an empty payload.
    if call.arguments_error:
        result = ToolResult(
            call_id=call.id,
            name=call.name,
            content="工具参数无效，未执行：{}".format(call.arguments_error),
            is_error=True,
        )
        call.state = ToolCallState.SETTLED.value
        _emit_result(sink, run_id, call, result)
        session.append_tool_result(result)
        messages.append(result.to_openai())
        return result

    # Schema validation runs before the approval decision: an invalid call
    # must not show a dialog or update the plan, only return a repair hint.
    if spec is not None:
        try:
            validate_arguments(spec, call.arguments)
        except ToolArgumentError as exc:
            result = ToolResult(
                call_id=call.id,
                name=call.name,
                content="工具参数错误：{}".format(exc),
                is_error=True,
            )
            call.state = ToolCallState.SETTLED.value
            _emit_result(sink, run_id, call, result)
            session.append_tool_result(result)
            messages.append(result.to_openai())
            return result

    apply_plan(session, sink, run_id, call)

    decision = policy.decide(spec) if spec is not None else ApprovalDecision.ALLOW
    approved = True
    if decision == ApprovalDecision.DENY:
        approved = False
        result = ToolResult(
            call_id=call.id,
            name=call.name,
            content="当前处于计划模式，不允许执行写操作或脚本。",
            is_error=True,
        )
    elif decision == ApprovalDecision.ASK:
        approved = bool(request_approval(run_id, call, spec))
        sink.emit(
            EventType.TOOL_APPROVAL_RESOLVED,
            run_id,
            call_id=call.id,
            approved=approved,
        )
        if not approved:
            result = ToolResult(
                call_id=call.id,
                name=call.name,
                content="用户拒绝执行此操作。请询问用户希望如何调整。",
                is_error=True,
            )
        else:
            result = _execute(call, run_id, sink, execute_tool)
    else:
        result = _execute(call, run_id, sink, execute_tool)

    if result is None:
        return None
    if decision != ApprovalDecision.ALLOW and not approved:
        call.state = ToolCallState.SETTLED.value
        _emit_result(sink, run_id, call, result)
    session.append_tool_result(result)
    messages.append(result.to_openai())
    return result


def _emit_result(
    sink: EventSink, run_id: str, call: ToolCall, result: ToolResult
) -> None:
    sink.emit(
        EventType.TOOL_RESULT,
        run_id,
        call_id=call.id,
        name=call.name,
        is_error=result.is_error,
        cancelled=bool(result.cancelled),
        state=call.state,
        content=result.content[:UI_RESULT_PREVIEW],
        content_preview=result.content[:UI_RESULT_PREVIEW],
    )


def _execute(
    call: ToolCall,
    run_id: str,
    sink: EventSink,
    execute_tool: Callable[[ToolCall], ToolResult],
) -> ToolResult | None:
    # The registry owns the call's state transition; the event is the UI's
    # view of it.  Writing EXECUTING here as well would make the registry's
    # own re-entrancy gate reject the first dispatch.
    sink.emit(
        EventType.TOOL_STARTED,
        run_id,
        call_id=call.id,
        name=call.name,
        state=ToolCallState.EXECUTING.value,
    )
    sink.status(run_id, "tool", "执行工具：{}".format(call.name))
    try:
        result = execute_tool(call)
    except Exception as exc:  # noqa: BLE001 - dispatcher boundary
        LOG.exception("Tool dispatcher failed")
        result = ToolResult(
            call_id=call.id,
            name=call.name,
            content="工具调度失败：{}".format(exc),
            is_error=True,
        )
    if result is None:
        return None
    call.state = ToolCallState.SETTLED.value
    _emit_result(sink, run_id, call, result)
    return result
