# -*- coding: utf-8 -*-
"""Tool base class, schema validation and the unified execution contract.

Every call goes through the same gates: lifecycle state, argument schema,
cancellation, execution, output schema and output budget.  The registry is the
only place that settles a call, so a malformed stream or a duplicate dispatch
cannot reach a tool handler by accident.
"""
from __future__ import annotations

import json
import traceback
from typing import Any, Callable

from ..artifacts import (
    artifact_session_key,
    artifact_store_for,
    build_artifact_envelope,
)
from ..contracts import (
    DEFAULT_TOOL_OUTPUT_CHARS,
    ToolCall,
    ToolCallState,
    ToolContext,
    ToolResult,
    ToolSpec,
    spec_to_dict,
)
from .schema import ToolArgumentError, ensure_valid, validate_json

MAX_TOOL_CONTENT = DEFAULT_TOOL_OUTPUT_CHARS


def cancel_requested(ctx: ToolContext) -> bool:
    """True when the user asked to stop the current run."""
    checker = getattr(getattr(ctx, "cancel", None), "is_set", None)
    return bool(checker and checker())


def cancelled_result(spec: ToolSpec, call: ToolCall | None = None) -> ToolResult:
    return ToolResult(
        call_id=call.id if call is not None else "",
        name=call.name if call is not None else spec.name,
        content=spec.cancellation.message,
        is_error=True,
        cancelled=True,
    )


def validate_arguments(spec: ToolSpec, arguments: dict[str, Any]) -> None:
    if not isinstance(arguments, dict):
        raise ToolArgumentError("工具参数必须是 JSON 对象")
    ensure_valid(arguments, spec.parameters or {}, "工具参数", True)


def _validate_output(spec: ToolSpec, result: ToolResult) -> ToolResult:
    if result.is_error or not spec.output_schema:
        return result
    try:
        payload = json.loads(result.content)
    except (TypeError, ValueError) as exc:
        return ToolResult(
            call_id=result.call_id,
            name=result.name,
            content="工具输出不是有效的 JSON：{}".format(exc),
            is_error=True,
        )
    errors = validate_json(payload, spec.output_schema, "工具输出", False)
    if errors:
        return ToolResult(
            call_id=result.call_id,
            name=result.name,
            content="工具输出不符合声明：{}".format("；".join(errors)),
            is_error=True,
        )
    return result


def _bound_output(
    spec: ToolSpec, result: ToolResult, ctx: ToolContext
) -> ToolResult:
    """Stores an oversized result and returns a valid summary envelope.

    Cutting raw JSON at the limit produced text the model could not parse, no
    signal that anything was lost, and no way to get the rest.  The envelope
    keeps the status, key fields and a preview, and points at the full content
    saved on disk.
    """
    limit = int(spec.max_output_chars or MAX_TOOL_CONTENT)
    content = str(result.content or "")
    if len(content) <= limit:
        return result
    artifact = None
    artifact_error = ""

    def save():
        return artifact_store_for(ctx).save(
            artifact_session_key(ctx), result.name, content
        )

    runner = getattr(ctx, "run_worker", None)
    try:
        artifact = runner(save) if callable(runner) else save()
    except Exception as exc:  # noqa: BLE001 - the result must still be bounded
        artifact_error = "完整结果保存失败：{}".format(exc)
    if artifact is None and not artifact_error:
        artifact_error = "完整结果保存失败。"
    failed = bool(result.is_error or artifact is None)
    result.content = build_artifact_envelope(
        content,
        tool=result.name,
        is_error=failed,
        limit=limit,
        artifact=artifact,
        artifact_error=artifact_error,
    )
    if artifact is None:
        result.is_error = True
    return result


class BaseTool:
    spec: ToolSpec

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        raise NotImplementedError


class FunctionTool(BaseTool):
    def __init__(self, spec: ToolSpec, func: Callable[[dict[str, Any], ToolContext], ToolResult]):
        self.spec = spec
        self._func = func

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        return self._func(arguments, ctx)


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        name = tool.spec.name
        if not name:
            raise ValueError("Tool name must not be empty")
        if name in self._tools:
            raise ValueError("Duplicate tool: {}".format(name))
        self._tools[name] = tool

    def get(self, name: str) -> BaseTool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def specs(self) -> list[ToolSpec]:
        return [self._tools[name].spec for name in self.names()]

    def describe(self) -> list[dict[str, Any]]:
        return [spec_to_dict(spec) for spec in self.specs()]

    def execute(self, call: ToolCall, ctx: ToolContext) -> ToolResult:
        tool = self.get(call.name)
        if tool is None:
            call.state = ToolCallState.SETTLED.value
            return ToolResult(
                call_id=call.id,
                name=call.name or "unknown",
                content="未知工具：{}。可用工具：{}".format(
                    call.name or "(空)", ", ".join(self.names())
                ),
                is_error=True,
            )
        spec = tool.spec
        blocked = self._gate(call)
        if blocked is not None:
            return blocked
        try:
            validate_arguments(spec, call.arguments)
            if cancel_requested(ctx):
                result = cancelled_result(spec, call)
            else:
                result = tool.run(call.arguments, ctx)
                if not isinstance(result, ToolResult):
                    raise TypeError("工具没有返回 ToolResult")
                result = _validate_output(spec, result)
        except ToolArgumentError as exc:
            result = ToolResult(
                call_id=call.id,
                name=call.name,
                content="工具参数错误：{}".format(exc),
                is_error=True,
            )
        except Exception as exc:  # noqa: BLE001 - tool boundary must not crash the loop
            detail = "".join(traceback.format_exc())[-4_000:]
            result = ToolResult(
                call_id=call.id,
                name=call.name,
                content="工具执行失败：{}\n{}".format(exc, detail),
                is_error=True,
            )
        result.call_id = call.id
        result.name = call.name
        result = _bound_output(spec, result, ctx)
        call.state = ToolCallState.SETTLED.value
        return result

    @staticmethod
    def _gate(call: ToolCall) -> ToolResult | None:
        """Rejects calls that must not reach the handler."""
        if call.arguments_error:
            call.state = ToolCallState.SETTLED.value
            return ToolResult(
                call_id=call.id,
                name=call.name,
                content="工具参数无效，未执行：{}".format(call.arguments_error),
                is_error=True,
            )
        if call.state == ToolCallState.RECEIVING.value:
            call.state = ToolCallState.SETTLED.value
            return ToolResult(
                call_id=call.id,
                name=call.name,
                content="工具参数仍在接收中，未执行。",
                is_error=True,
            )
        if call.state == ToolCallState.EXECUTING.value:
            return ToolResult(
                call_id=call.id,
                name=call.name,
                content="工具调用正在执行，拒绝重复调度。",
                is_error=True,
            )
        if call.state == ToolCallState.SETTLED.value:
            return ToolResult(
                call_id=call.id,
                name=call.name,
                content="工具调用已结算，拒绝重复执行。",
                is_error=True,
            )
        call.state = ToolCallState.EXECUTING.value
        return None


def registry_with(*tools: BaseTool) -> ToolRegistry:
    registry = ToolRegistry()
    for tool in tools:
        registry.register(tool)
    return registry