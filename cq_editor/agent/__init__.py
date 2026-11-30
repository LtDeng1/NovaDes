# -*- coding: utf-8 -*-
"""NovaDes CAD agent core (Qt-free domain layer).

The UI layer creates an :class:`AgentRuntime`, supplies a :class:`CadHost`
implementation and consumes events through a callback.  The core never imports
PySide6, so it can be tested with fake providers and fake CAD hosts.
"""
from .contracts import (
    AgentConfig,
    ApprovalMode,
    CadHost,
    ChatMessage,
    ProviderConfig,
    Role,
    ToolCall,
    ToolContext,
    ToolResult,
    ToolRisk,
    ToolSpec,
)
from .events import AgentEvent, EventLog, EventSink, EventType
from .session import AgentSession

__all__ = [
    "AgentConfig",
    "AgentEvent",
    "AgentSession",
    "ApprovalMode",
    "CadHost",
    "ChatMessage",
    "EventLog",
    "EventSink",
    "EventType",
    "ProviderConfig",
    "Role",
    "ToolCall",
    "ToolContext",
    "ToolResult",
    "ToolRisk",
    "ToolSpec",
]
