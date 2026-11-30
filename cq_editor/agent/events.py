# -*- coding: utf-8 -*-
"""Event log and event sink for the agent runtime.

Events are the only contract between the background agent loop and the Qt UI.
The loop never touches widgets; the UI never mutates conversation state.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from .contracts import new_id


class EventType:
    RUN_STARTED = "run.started"
    RUN_COMPLETED = "run.completed"
    # A model-changing run stopped without satisfying the completion contract
    # (generation / geometry / user constraints).  Distinct from RUN_FAILED:
    # the run ended normally but the task is not verified.
    RUN_INCOMPLETE = "run.incomplete"
    RUN_FAILED = "run.failed"
    RUN_CANCELLED = "run.cancelled"
    STATUS = "run.status"

    # Completion-contract check while the loop continues repairing.
    COMPLETION_INCOMPLETE = "completion.incomplete"

    ASSISTANT_DELTA = "assistant.delta"
    ASSISTANT_MESSAGE = "assistant.message"

    # 思考流：ZCode 把 reasoning 当作独立一行（可折叠的「思考」块），
    # 不再只藏在 assistant 消息的 meta 里。
    REASONING_STARTED = "reasoning.started"
    REASONING_DELTA = "reasoning.delta"
    REASONING_DONE = "reasoning.done"

    # Lifecycle: receiving -> complete (TOOL_CALL) -> executing (TOOL_STARTED)
    # -> settled (TOOL_RESULT).  TOOL_CALL_RECEIVING carries the stream index
    # because the provider-assigned call id may not have arrived yet.
    TOOL_CALL_RECEIVING = "tool.call_receiving"
    TOOL_CALL = "tool.call"
    TOOL_STARTED = "tool.started"
    TOOL_RESULT = "tool.result"
    TOOL_APPROVAL_REQUESTED = "tool.approval_requested"
    TOOL_APPROVAL_RESOLVED = "tool.approval_resolved"

    # 任务计划：模型通过 update_plan 声明步骤，面板和工具行都读同一份状态。
    PLAN_UPDATED = "plan.updated"

    # 提示队列：运行中继续发送的指令进入队列，面板读取这份投影。
    QUEUE_UPDATED = "queue.updated"
    QUEUE_REMOVED = "queue.removed"

    # 上下文预算：每次请求模型前重新计算；压缩发生时上报统计，原始消息
    # 仍保存在会话文件中，模型只收到压缩后的投影。
    CONTEXT_COMPACTED = "context.compacted"
    # 每次请求都上报的投影统计（系统提示 + 工具声明 + 压缩后历史）。
    # 输入框旁的百分比读这个事件，而不是原始会话，压缩后才会回落。
    CONTEXT_USAGE = "context.usage"
    CONTEXT_MEASURED = "context.measured"

    # Recoverable model-request failure: the loop will back off and retry.
    RETRY_SCHEDULED = "retry.scheduled"
    # Same mutating tool/arguments/error repeated without progress.
    DUPLICATE_CALL_DETECTED = "tool.duplicate_detected"

    # Long-task budget: progress/paused snapshots; the pause itself is also a
    # RUN_FAILED so the UI leaves the busy state and offers「继续」.
    RUN_PROGRESS = "run.progress"
    # Per-run timing summary (provider/tool/subprocess/storage phase totals).
    TRACE_SUMMARY = "trace.summary"
    # The instruction file's content hash changed between two runs.
    INSTRUCTIONS_CHANGED = "instructions.changed"

    SESSION_UPDATED = "session.updated"


@dataclass
class AgentEvent:
    type: str
    run_id: str
    seq: int
    data: dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "run_id": self.run_id,
            "seq": self.seq,
            "data": self.data,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "AgentEvent":
        return cls(
            type=payload["type"],
            run_id=payload.get("run_id") or "",
            seq=int(payload.get("seq") or 0),
            data=payload.get("data") or {},
            created_at=float(payload.get("created_at") or time.time()),
        )


class EventLog:
    """Thread-safe, monotonically sequenced event list."""

    def __init__(self, max_events: int = 1000):
        self._lock = threading.Lock()
        self._events: list[AgentEvent] = []
        self._seq = 0
        self._max_events = max(100, int(max_events))

    @property
    def seq(self) -> int:
        with self._lock:
            return self._seq

    def append(self, event_type: str, run_id: str, **data: Any) -> AgentEvent:
        with self._lock:
            self._seq += 1
            event = AgentEvent(
                type=event_type, run_id=run_id, seq=self._seq, data=dict(data)
            )
            self._events.append(event)
            overflow = len(self._events) - self._max_events
            if overflow > 0:
                del self._events[:overflow]
            return event

    def append_event(self, event: AgentEvent) -> None:
        with self._lock:
            self._seq = max(self._seq, int(event.seq))
            self._events.append(event)
            overflow = len(self._events) - self._max_events
            if overflow > 0:
                del self._events[:overflow]

    def snapshot(self) -> list[AgentEvent]:
        with self._lock:
            return list(self._events)

    def to_list(self) -> list[dict[str, Any]]:
        return [event.to_dict() for event in self.snapshot()]

    @classmethod
    def from_list(cls, payload: list[dict[str, Any]]) -> "EventLog":
        log = cls(max_events=max(1000, len(payload)))
        for item in payload:
            try:
                log.append_event(AgentEvent.from_dict(item))
            except (KeyError, TypeError, ValueError):
                continue
        return log


class EventSink:
    """Creates events, records them and notifies one listener.

    The listener is called outside the log lock.  In the Qt layer it simply
    emits a queued signal; it must never block.
    """

    def __init__(
        self,
        log: EventLog | None = None,
        listener: Callable[[AgentEvent], None] | None = None,
    ):
        self.log = log or EventLog()
        self.listener = listener

    def new_run_id(self) -> str:
        return new_id("run")

    def emit(self, event_type: str, run_id: str, **data: Any) -> AgentEvent:
        event = self.log.append(event_type, run_id, **data)
        if self.listener is not None:
            self.listener(event)
        return event

    def status(self, run_id: str, state: str, text: str = "") -> AgentEvent:
        return self.emit(EventType.STATUS, run_id, state=state, text=text)
