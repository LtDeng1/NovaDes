# -*- coding: utf-8 -*-
"""Composer context-usage chip.

The composer no longer exposes a thinking-level chip: the level lives in the
model picker, and this slot reports how much of the model's context window the
next request will occupy.  The number is the agent's provider projection
(system prompt + tool declarations + compacted history), not the raw session:
raw history grows forever and would keep climbing even after a summary.
"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QPushButton
import qtawesome as qta

from ..agent.events import EventType
from ..agent.context_identity import context_model_key
from ..theme import tokens_for
from .ai_context_projection import (
    build_readout,
    latest_projection_stats,
    projection_usage,
    session_usage,
)

_REFRESH_EVENTS = {
    EventType.RUN_STARTED,
    EventType.ASSISTANT_MESSAGE,
    EventType.TOOL_RESULT,
    EventType.RUN_COMPLETED,
    EventType.RUN_INCOMPLETE,
    EventType.RUN_FAILED,
    EventType.RUN_CANCELLED,
    EventType.QUEUE_UPDATED,
    EventType.CONTEXT_USAGE,
    EventType.CONTEXT_MEASURED,
    EventType.CONTEXT_COMPACTED,
}


class ContextStatsChip(QPushButton):
    """Compact readout: projected request tokens / model window."""

    def __init__(self, parent=None):
        super(ContextStatsChip, self).__init__(parent)
        self.setObjectName("ai_context_stats")
        self.setIconSize(QSize(12, 12))
        self.setFixedHeight(26)
        self.setMinimumWidth(26)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._controller = None
        self._theme = "Dark"
        self._used = 0
        self._window = 0
        self._count = 0
        self._stats: dict | None = None
        self._compact = False
        self._full_text = "--"
        self._compact_text = "--"
        self._apply_text()
        self.apply_theme("Dark")

    def sizeHint(self):
        # QPushButton's platform style insists on an 80px minimum, which is
        # far wider than the compact percentage needs.  Size from the label.
        metrics = self.fontMetrics()
        # Summing per glyph avoids a Qt shaping bug where a mixed-script
        # string with missing fallback glyphs measures almost as zero.
        text = sum(metrics.horizontalAdvance(ch) for ch in self.text())
        if self._compact:
            width = text + 12
        else:
            icon = 0 if self.icon().isNull() else self.iconSize().width() + 4
            width = text + icon + 20
        return QSize(max(26, width), 26)

    def minimumSizeHint(self):
        return self.sizeHint()

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def bind(self, controller) -> None:
        """Follows one AgentController; safe to call more than once."""
        if controller is self._controller:
            self.refresh()
            return
        self._stats = None
        self._controller = controller
        if controller is None:
            self.refresh()
            return
        controller.eventReceived.connect(self._on_event)
        controller.sessionChanged.connect(self._on_session)
        controller.busyChanged.connect(self._on_busy)
        self.refresh()

    def refresh(self) -> None:
        """Shows the latest request projection, else the raw session."""
        session = self._session()
        stats = self._stats or latest_projection_stats(session)
        provider = self._provider()
        if stats and stats.get("session_id") not in (None, getattr(session, "session_id", None)):
            stats = None
        if stats and provider is not None and (stats.get("model_key") or getattr(provider, "model", "")):
            if stats.get("model_key") != context_model_key(provider):
                stats = None
        if isinstance(stats, dict):
            usage = projection_usage(stats)
            window = int(stats.get("context_window_tokens", self._window_tokens()) or 0)
            self.set_stats(
                usage["used"],
                window,
                self._message_count(),
                actual_tokens=usage["actual"],
                projected=True,
                detail=usage,
            )
            return
        used, count = session_usage(session)
        self.set_stats(used, 0, count)

    def set_stats(
        self,
        used_tokens,
        window_tokens,
        message_count=0,
        actual_tokens=0,
        projected=False,
        detail=None,
    ) -> None:
        self._used = max(0, int(used_tokens or 0))
        self._window = max(0, int(window_tokens or 0))
        self._count = max(0, int(message_count or 0))
        readout = build_readout(
            self._used,
            self._window,
            self._count,
            projection=detail if projected else None,
            actual=max(0, int(actual_tokens or 0)),
        )
        self._full_text = readout.full_text
        self._compact_text = readout.compact_text
        self.setToolTip(readout.tooltip)
        self._apply_text()

    def set_compact(self, compact: bool) -> None:
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        self.setProperty("compact", compact)
        self.style().unpolish(self)
        self.style().polish(self)
        self._apply_text()
        self._sync_icon()

    def _apply_text(self) -> None:
        self.setText(self._compact_text if self._compact else self._full_text)

    def _session(self):
        return getattr(self._controller, "session", None)

    def _window_tokens(self) -> int:
        try:
            return max(0, int(getattr(self._provider(), "context_window_tokens", 0) or 0))
        except Exception:  # noqa: BLE001 - a readout must never break the composer
            return 0

    def _provider(self):
        config = getattr(self._controller, "active_config", None)
        if config is None:
            config = getattr(self._controller, "config", None)
        return getattr(config, "provider", None)

    def _message_count(self) -> int:
        try:
            return len(getattr(self._session(), "messages", []) or [])
        except Exception:  # noqa: BLE001 - a readout must never break the composer
            return 0

    # ------------------------------------------------------------------
    # Signals
    # ------------------------------------------------------------------
    def _on_event(self, event) -> None:
        kind = getattr(event, "type", "")
        if kind in (EventType.CONTEXT_USAGE, EventType.CONTEXT_COMPACTED):
            data = getattr(event, "data", None) or {}
            stats = data.get("stats")
            if isinstance(stats, dict):
                self._stats = stats
        elif kind == EventType.CONTEXT_MEASURED:
            data = getattr(event, "data", None) or {}
            stats = self._stats or latest_projection_stats(self._session())
            if stats and data.get("request_id") and data["request_id"] == stats.get("request_id"):
                self._stats = {**stats, "measured_input_tokens": data.get("input_tokens")}
        if kind in _REFRESH_EVENTS:
            self.refresh()

    def _on_session(self, _session=None) -> None:
        self._stats = None
        self.refresh()

    def _on_busy(self, _busy=False) -> None:
        self.refresh()

    # ------------------------------------------------------------------
    # Theme
    # ------------------------------------------------------------------
    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        self._sync_icon()

    def _sync_icon(self) -> None:
        # The percentage is the whole message in compact mode; dropping the
        # icon buys the digits the space they need.
        if self._compact:
            self.setIcon(QIcon())
            return
        self.setIcon(
            qta.icon(
                "fa5s.chart-pie", color=tokens_for(self._theme)["text_muted"]
            )
        )


__all__ = ["ContextStatsChip"]
