# -*- coding: utf-8 -*-
"""Provider-facing views of a session.

Split out of :mod:`session` so the dataclass module stays under the line
limit; ``AgentSession`` inherits these methods and callers keep using the same
attributes.
"""
from __future__ import annotations

from typing import Any

from .context_budget import ContextProjection, project_request
from .session_view import (
    provider_messages as build_provider_messages,
    trim_messages,
)


class ProviderViewMixin:
    def provider_messages(
        self, system_prompt: str, max_chars: int = 120_000
    ) -> list[dict[str, Any]]:
        return build_provider_messages(self, system_prompt, max_chars)

    def provider_projection(
        self,
        system_prompt: str,
        tools: Any = (),
        max_chars: int = 120_000,
        max_output_tokens: int = 4_096,
        keep_recent_tool_results: int = 2,
        usage: dict[str, Any] | None = None,
        context: dict[str, Any] | None = None,
        vision: bool = False,
        context_window_tokens: int = 0,
        force_compact: int = 0,
        previous_chars: int = 0,
    ) -> ContextProjection:
        """Builds a budgeted request projection; the session stays untouched.

        ZCode checks its context budget before every request and compacts in
        the background of the task.  The loop calls this each time it is about
        to stream, so a large tool result cannot leak past the configured
        window just because the run started small.  ``force_compact`` is used
        after the provider explicitly rejected a request as too large.
        """
        return project_request(
            self.messages,
            system_prompt,
            tools=tools,
            max_chars=max_chars,
            max_output_tokens=max_output_tokens,
            keep_recent_tool_results=keep_recent_tool_results,
            usage=usage,
            plan=self.plan,
            context=context,
            vision=vision,
            context_window_tokens=context_window_tokens,
            force_compact=force_compact,
            previous_chars=previous_chars,
        )

    @staticmethod
    def _trim(
        messages: list[dict[str, Any]], max_chars: int
    ) -> list[dict[str, Any]]:
        return trim_messages(messages, max_chars)