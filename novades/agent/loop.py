# -*- coding: utf-8 -*-
"""The agent loop: model -> tool calls -> tool results -> model ..."""
from __future__ import annotations

import logging
from typing import Any, Callable

from .contracts import (
    AgentConfig,
    ToolCall,
    ToolResult,
    ToolSpec,
)
from .events import EventSink, EventType
from .loop_completion import CompletionMixin
from .loop_request import RequestTurnMixin
from .loop_tools import ToolBatchMixin
from .policy import ApprovalPolicy
from .prompt import expand_attachments
from .retry import RepeatGuard
from .instructions import apply_instruction_snapshot, load_instructions
from .run_budget import RunBudget, budget_resume_text, pause_run
from .session import AgentSession
from .skills import SkillCatalog
from .storage import same_document
from .task_identity import TaskIdentity
from .tool_runner import handle_call
from .trace import RunTrace, trace_tool_call

LOG = logging.getLogger(__name__)


class AgentLoop(CompletionMixin, ToolBatchMixin, RequestTurnMixin):
    def __init__(
        self,
        provider: Any,
        registry: Any,
        config: AgentConfig,
        sink: EventSink,
        policy: ApprovalPolicy,
        execute_tool: Callable[[ToolCall], ToolResult],
        request_approval: Callable[[str, ToolCall, ToolSpec], bool],
        context_provider: Callable[[], dict[str, Any]] | None = None,
        cancel: Any = None,
    ):
        self.provider = provider
        self.registry = registry
        self.config = config
        self.sink = sink
        self.policy = policy
        self.execute_tool = execute_tool
        self.request_approval = request_approval
        self.context_provider = context_provider
        self.cancel = cancel
        self.last_usage: dict[str, Any] | None = None
        self.last_request_usage: dict[str, Any] | None = None
        self.last_request_model_key = ""
        self.trace: RunTrace | None = None
        self.budget = RunBudget()
        # Submission identity for the current run; tools inherit it so every
        # write/checkpoint stays bound to the document the user submitted in.
        self.task: TaskIdentity | None = None

    # ------------------------------------------------------------------
    def run(
        self,
        session: AgentSession,
        user_text: str,
        task: TaskIdentity | None = None,
        run_id: str | None = None,
        trace: RunTrace | None = None,
    ) -> dict[str, Any]:
        run_id = run_id or self.sink.new_run_id()
        self.trace = trace or RunTrace(run_id)
        self.budget = RunBudget.from_config(self.config)
        self.last_usage = None
        self.last_request_usage = None
        self.last_request_model_key = ""
        self.task = task
        self._init_completion()
        self.sink.emit(
            EventType.RUN_STARTED, run_id, text=user_text,
            command_id=task.command_id if task else "",
        )
        self.sink.status(run_id, "thinking", "思考中…")

        context = self._context()
        workspace_root = str(
            context.get("workspace_root") or session.workspace or "."
        )
        # Pin the run to the document/workspace captured when the prompt was
        # submitted.  A switch afterwards makes the host refuse mutations
        # instead of applying them to the wrong document.
        current_document = str(
            context.get("document_id") or context.get("document_path") or ""
        )
        if task is not None:
            workspace_root = task.workspace_id or workspace_root
            current_document = task.document_id or current_document
        session.workspace = workspace_root
        session.model = self.config.provider.model
        instructions = load_instructions(workspace_root)
        instructions_changed = apply_instruction_snapshot(session, instructions)
        if instructions_changed:
            self.sink.emit(
                EventType.INSTRUCTIONS_CHANGED,
                run_id,
                path=session.instructions_path,
            )
        previous_document = session.target_document
        document_switched = bool(
            previous_document
            and session.messages
            and not same_document(previous_document, current_document)
        )
        session.set_target_document(current_document)
        extras: dict[str, Any] = {
            "target_document": current_document,
            "task_identity": task.to_dict() if task is not None else None,
            "revision_since_submit": (
                task.revision_mismatch(context.get("revision"))
                if task is not None
                else None
            ),
            "document_switch": (
                {"from": previous_document, "to": current_document}
                if document_switched
                else None
            ),
            "interrupted_run": bool(session.interrupted_run),
            "unknown_effects": list(session.unknown_effects),
        }
        # Only metadata enters the prompt; load_skill fetches the full text.
        extras["skills"] = SkillCatalog(workspace_root).metadata()
        extras["project_instructions"] = instructions
        extras["instructions_changed"] = (
            {"path": session.instructions_path} if instructions_changed else None
        )
        extras["budget_resume"] = budget_resume_text(session.budget_stop)
        context.update(extras)
        vision = bool(getattr(self.config.provider, "supports_vision", False))
        expanded, attachments = expand_attachments(
            user_text, workspace_root, vision=vision
        )
        images = [
            item["path"] for item in attachments if item.get("kind") == "image"
        ]
        session.append_user(
            expanded,
            {"attachments": attachments, "display": user_text, "images": images},
            images=images,
        )
        # Extract units/dimensions/corrections/prohibitions from the prompt the
        # user typed (never from attached file contents) and persist them.
        session.merge_design_constraints(user_text)
        extras["design_constraints"] = session.design_constraints
        context.update(extras)
        tools = self.registry.specs()
        repeat_guard = RepeatGuard()

        for _step in range(max(1, int(self.config.max_steps))):
            if self._cancelled():
                return self._cancel(session, run_id)
            self.budget.observe_plan(session.plan)
            stop_reason = self.budget.start_step()
            if stop_reason:
                return pause_run(self, session, run_id, stop_reason)

            # ZCode re-checks its budget before every request, not once per
            # run: tool results appended by the previous step must be compacted
            # before they are sent again.  Rebuilding the system prompt also
            # refreshes the workspace snapshot and plan after tool execution.
            if _step:
                context = self._context()
                if task is not None:
                    extras["revision_since_submit"] = (
                        task.revision_mismatch(context.get("revision"))
                    )
                context.update(extras)
                if repeat_guard.last_warning:
                    context["repeat_warning"] = repeat_guard.last_warning
            turn, projection, terminal = self._request_turn(
                session, run_id, context, session.plan, tools, vision
            )
            if terminal is not None:
                return terminal
            messages = projection.messages
            if turn.status == "cancelled":
                return self._cancel(session, run_id)
            if turn.status == "error":
                return self._fail(run_id, turn.error, retryable=turn.retryable)
            text = turn.text
            reasoning = turn.reasoning
            calls: list[ToolCall] = list(turn.calls)
            finish_reason = turn.finish_reason
            self.last_usage = turn.cumulative_usage or turn.usage
            self.budget.record_turn(turn.usage)

            if turn.reasoning_started:
                self.sink.emit(
                    EventType.REASONING_DONE, run_id, text=reasoning
                )

            if self._cancelled():
                return self._cancel(session, run_id)
            if not text.strip() and not calls:
                return self._fail(
                    run_id,
                    "模型没有返回内容（可能触发 token 上限或内容过滤，"
                    "finish_reason={}）。".format(finish_reason or "unknown"),
                )

            meta = {"finish_reason": finish_reason}
            if reasoning:
                meta["reasoning"] = reasoning[-8_000:]
            assistant = session.append_assistant(text, calls, meta=meta)
            messages.append(assistant.to_openai())
            self.sink.emit(
                EventType.ASSISTANT_MESSAGE, run_id, message=assistant.to_dict()
            )

            if not calls:
                terminal = self._complete_or_continue(
                    session, run_id, assistant, context
                )
                if terminal is not None:
                    return terminal
                continue

            terminal = self._run_tool_batch(
                calls, session, messages, run_id, repeat_guard
            )
            if terminal is not None:
                return terminal
            self.budget.record_tools(len(calls))

        return self._fail(
            run_id,
            "达到最大工具步数（{}），已停止。请缩小任务范围或检查是否陷入循环。".format(
                self.config.max_steps
            ),
        )

    # ------------------------------------------------------------------
    def _handle_call(
        self,
        session: AgentSession,
        messages: list[dict[str, Any]],
        run_id: str,
        call: ToolCall,
    ) -> ToolResult | None:
        # Execution identity: the UI dispatcher tags the tool request and the
        # checkpoint store with these, so a late result from an old run can be
        # rejected instead of overwriting the current editor.
        call.run_id = run_id
        call.session_id = session.session_id
        call.deadline = self.budget.deadline if self.budget.max_seconds else 0.0
        if self.task is not None:
            call.command_id = self.task.command_id
            call.target_document = self.task.document_id
            call.workspace_id = self.task.workspace_id
        return trace_tool_call(
            self.trace,
            call,
            self.registry,
            lambda: handle_call(
                call,
                session,
                messages,
                run_id,
                self.registry,
                self.policy,
                self.sink,
                self.execute_tool,
                self.request_approval,
            ),
        )

    # ------------------------------------------------------------------
    def _context(self) -> dict[str, Any]:
        if self.context_provider is None:
            return {}
        try:
            return dict(self.context_provider() or {})
        except Exception:  # noqa: BLE001 - context is best-effort
            LOG.exception("Failed to read CAD workspace context")
            return {}

    def _cancelled(self) -> bool:
        checker = getattr(self.cancel, "is_set", None)
        return bool(checker and checker())

    def _cancel(self, session: AgentSession, run_id: str) -> dict[str, Any]:
        self.sink.emit(EventType.RUN_CANCELLED, run_id)
        self.sink.status(run_id, "ready", "已停止")
        return {"status": "cancelled", "run_id": run_id}

    def _fail(
        self, run_id: str, error: str, retryable: bool = False
    ) -> dict[str, Any]:
        self.sink.emit(EventType.RUN_FAILED, run_id, error=error, retryable=retryable)
        self.sink.status(run_id, "error", "出错了")
        return {"status": "failed", "run_id": run_id, "error": error}
