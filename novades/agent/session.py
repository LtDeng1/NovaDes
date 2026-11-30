# -*- coding: utf-8 -*-
"""Conversation session: messages, event log, persistence shape and trimming."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from .contracts import ChatMessage, Role, ToolCall, ToolResult, new_id
from .design_constraints import normalize as normalize_constraints
from .events import EventLog
from .plan import PlanStep, steps_from_dicts
from .session_constraints import DesignConstraintsMixin
from .session_provider import ProviderViewMixin
from .session_repair import (
    collect_unknown_effects,
    repair_tool_results as repair_session,
)


@dataclass
class AgentSession(ProviderViewMixin, DesignConstraintsMixin):
    session_id: str = field(default_factory=lambda: new_id("sess"))
    title: str = "新会话"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    workspace: str = ""
    model: str = ""
    messages: list[ChatMessage] = field(default_factory=list)
    event_log: EventLog = field(default_factory=EventLog)
    # The model's declared plan for the current task.  It is session state, not
    # a widget's: a reload must show the same steps, and the queue panel and the
    # tool row read this one list.
    plan: list[PlanStep] = field(default_factory=list)
    # Structured constraints extracted from user prompts (units, key
    # dimensions, corrections, prohibitions).  Persisted so compaction and a
    # long conversation cannot make them drift.
    design_constraints: dict[str, Any] = field(default_factory=dict)
    # Revision of the editor script the model last saw.  Persisted so a resumed
    # session still notices edits made while it was away.
    last_seen_revision: str = ""
    # Workspace-relative file path -> revision the model read or wrote in this
    # session.  In memory only: after a restart the first write asks for a
    # fresh read instead of trusting a stale on-disk revision.
    file_revisions: dict[str, str] = field(default_factory=dict, repr=False)
    # Sessions are isolated by (workspace, target document).  The target is
    # pinned when a run starts; the host refuses writes if the editor has
    # switched documents in the meantime.
    target_document: str = ""
    # Last run lifecycle state, persisted so a crash can be recognized as an
    # interrupted run (unknown tool effects) on the next load.
    run_state: str = ""
    interrupted_run: bool = False
    unknown_effects: list[dict[str, Any]] = field(default_factory=list)
    # Waiting prompts (text + submission identity).  Persisted so a restart can
    # recover them still queued instead of silently dropping the user's tasks.
    pending_tasks: list[dict[str, Any]] = field(default_factory=list)
    # Instruction snapshot seen by the last run; a changed hash warns instead
    # of silently reusing stale rules.  Budget pause state makes reruns resume.
    instructions_hash: str = ""
    instructions_path: str = ""
    budget_stop: dict[str, Any] = field(default_factory=dict)
    # Incremental-persistence hook, set by the runtime.  Not serialized.
    on_change: Callable[[], None] | None = field(
        default=None, repr=False, compare=False
    )

    def _changed(self) -> None:
        callback = self.on_change
        if callback is None:
            return
        try:
            callback()
        except Exception:  # noqa: BLE001 - persistence must not break a run
            pass

    def set_plan(self, steps: list[PlanStep]) -> None:
        self.plan = list(steps)
        self.updated_at = time.time()
        self._changed()

    def clear_plan(self) -> None:
        if self.plan:
            self.plan = []
            self.updated_at = time.time()
            self._changed()

    def set_run_state(self, state: str) -> None:
        state = str(state or "")
        if state == self.run_state:
            return
        self.run_state = state
        self.updated_at = time.time()
        self._changed()

    def set_pending_tasks(self, tasks: list[dict[str, Any]]) -> None:
        """Replaces the persisted waiting list; no-op when unchanged."""
        cleaned = [
            dict(item) for item in tasks or [] if isinstance(item, dict)
        ]
        if cleaned == self.pending_tasks:
            return
        self.pending_tasks = cleaned
        self.updated_at = time.time()
        self._changed()

    def set_target_document(self, document: str) -> bool:
        """Binds this session to a document; returns True when it changed."""
        document = str(document or "")
        if document == self.target_document:
            return False
        self.target_document = document
        self.updated_at = time.time()
        self._changed()
        return True

    def clear_interrupted(self) -> None:
        """The interrupted history was surfaced and the new run completed."""
        if not self.interrupted_run and not self.unknown_effects:
            return
        self.interrupted_run = False
        self.unknown_effects = []
        self.updated_at = time.time()
        self._changed()

    def set_instructions(self, digest: str, path: str) -> bool:
        digest, path = str(digest or ""), str(path or "")
        if digest == self.instructions_hash and path == self.instructions_path:
            return False
        self.instructions_hash, self.instructions_path = digest, path
        self.updated_at = time.time()
        self._changed()
        return True

    def set_budget_stop(self, run_id: str, reason: str, snapshot: dict) -> dict:
        state = {
            "run_id": str(run_id or ""),
            "reason": str(reason or ""),
            "budget": dict(snapshot or {}),
            "paused_at": time.time(),
        }
        self.budget_stop = state
        self.updated_at = time.time()
        self._changed()
        return state

    def clear_budget_stop(self) -> None:
        if not self.budget_stop:
            return
        self.budget_stop = {}
        self.updated_at = time.time()
        self._changed()

    # ------------------------------------------------------------------
    # Message mutation
    # ------------------------------------------------------------------
    def append_user(
        self,
        text: str,
        meta: dict[str, Any] | None = None,
        images: list[str] | None = None,
    ) -> ChatMessage:
        message = ChatMessage(
            role=Role.USER.value,
            content=text,
            images=list(images or []),
            meta=meta or {},
        )
        self._append(message)
        title_text = str(message.meta.get("display") or text).strip()
        if self.title == "新会话" and title_text:
            self.title = title_text.splitlines()[0][:24]
        return message

    def append_assistant(
        self,
        content: str,
        tool_calls: list[ToolCall] | None = None,
        meta: dict[str, Any] | None = None,
    ) -> ChatMessage:
        message = ChatMessage(
            role=Role.ASSISTANT.value,
            content=content or "",
            tool_calls=tool_calls or [],
            meta=meta or {},
        )
        self._append(message)
        return message

    def append_tool_result(self, result: ToolResult) -> ChatMessage:
        message = result.to_message()
        message.meta = {
            "is_error": bool(result.is_error),
            "cancelled": bool(result.cancelled),
        }
        self._append(message)
        return message

    def append_message(self, message: ChatMessage) -> None:
        self._append(message)

    def _append(self, message: ChatMessage) -> None:
        self.messages.append(message)
        self.updated_at = time.time()
        self._changed()

    # ------------------------------------------------------------------
    # Tool-call settlement
    # ------------------------------------------------------------------
    def repair_tool_results(self) -> int:
        """Repairs history so every declared call has exactly one result.

        The implementation lives in :mod:`session_repair`; this method remains
        for compatibility with callers and tests.
        """
        repaired = repair_session(self)
        if repaired:
            self.unknown_effects = collect_unknown_effects(self.messages)
        return repaired

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "version": 2,
            "session_id": self.session_id,
            "title": self.title,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "workspace": self.workspace,
            "model": self.model,
            "messages": [message.to_dict() for message in self.messages],
            "events": self.event_log.to_list(),
            "plan": [step.to_dict() for step in self.plan],
            "design_constraints": self.design_constraints,
            "last_seen_revision": self.last_seen_revision,
            "target_document": self.target_document,
            "run_state": self.run_state,
            "pending_tasks": [dict(item) for item in self.pending_tasks],
            "instructions_hash": self.instructions_hash,
            "instructions_path": self.instructions_path,
            "budget_stop": self.budget_stop,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "AgentSession":
        session = cls(
            session_id=payload.get("session_id") or new_id("sess"),
            title=payload.get("title") or "新会话",
            created_at=float(payload.get("created_at") or time.time()),
            updated_at=float(payload.get("updated_at") or time.time()),
            workspace=payload.get("workspace") or "",
            model=payload.get("model") or "",
            messages=[
                ChatMessage.from_dict(item) for item in payload.get("messages") or []
            ],
            event_log=EventLog.from_list(payload.get("events") or []),
            plan=steps_from_dicts(payload.get("plan") or []),
            design_constraints=normalize_constraints(
                payload.get("design_constraints")
            ),
            last_seen_revision=str(payload.get("last_seen_revision") or ""),
            target_document=str(payload.get("target_document") or ""),
            run_state=str(payload.get("run_state") or ""),
            pending_tasks=[
                dict(item)
                for item in payload.get("pending_tasks") or []
                if isinstance(item, dict)
            ],
            instructions_hash=str(payload.get("instructions_hash") or ""),
            instructions_path=str(payload.get("instructions_path") or ""),
            budget_stop=(
                dict(payload.get("budget_stop") or {})
                if isinstance(payload.get("budget_stop"), dict)
                else {}
            ),
        )
        # A cancelled run from an older build may have persisted a partial
        # tool batch; repair on load so the next provider request is valid.
        # A persisted "running" state means the process died mid-run: mark the
        # session interrupted and keep the unknown-effect list for the prompt.
        was_running = session.run_state == "running"
        session.repair_tool_results()
        session.unknown_effects = collect_unknown_effects(session.messages)
        if was_running:
            session.run_state = "interrupted"
            session.interrupted_run = True
        return session

    def summary(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "title": self.title,
            "updated_at": self.updated_at,
            "messages": len(self.messages),
            "workspace": self.workspace,
            "target_document": self.target_document,
            "run_state": self.run_state,
        }
