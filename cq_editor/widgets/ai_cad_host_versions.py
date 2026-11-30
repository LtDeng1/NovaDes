# -*- coding: utf-8 -*-
"""Model-version tracking for the Qt host.

Tracks which script revision the currently displayed model was rendered from.
Both an agent run and a user F5 run emit ``debugger.sigRendered``; the handler
records the editor revision at that moment, so inspection and export can tell
whether the visible model still matches the live script.  The pure comparison
lives in :mod:`cq_editor.agent.model_version`.
"""
from __future__ import annotations

import time
from typing import Any

from ..agent.model_status import build_model_status
from ..agent.model_version import (
    export_version_error as _export_version_error,
    version_info,
)
from ..agent.revisions import code_revision


class ModelVersionMixin:
    def _init_model_version(self) -> None:
        self.last_success_revision = ""
        self.successful_runs = 0
        self.last_success_at = 0.0
        self.last_run_error: dict[str, Any] | None = None
        self.restored_state: dict[str, Any] | None = None
        self.accepted_state: dict[str, Any] | None = None
        self._rendered_bound = False
        self.bind_model_events()

    def bind_model_events(self) -> None:
        """Connects to the debugger once the window components exist.

        The host is constructed while the layout is still being built, so the
        debugger is usually missing at ``__init__`` time.  The window calls
        this again after panes are registered; a duplicate connection would
        count every render twice, hence the flag.
        """
        if getattr(self, "_rendered_bound", False):
            return
        debugger = self._component("debugger")
        signal = getattr(debugger, "sigRendered", None)
        connect = getattr(signal, "connect", None)
        if not callable(connect):
            return
        try:
            connect(self._on_rendered)
            self._rendered_bound = True
        except Exception:  # noqa: BLE001 - tracking is best-effort
            pass

    def _on_rendered(self, *_objects: Any) -> None:
        revision = self.script_revision()
        if not revision:
            return
        self.last_success_revision = revision
        self.successful_runs += 1
        self.last_success_at = time.time()
        # A successful render supersedes the previous failure and any restore
        # marker; a restore that reruns sets its own marker after this signal.
        self.last_run_error = None
        self.restored_state = None
        self._notify_model_status()

    def record_run_failure(self, revision: str, message: str) -> None:
        """Records a failed run, including failures started from the editor."""
        if not revision:
            return
        self.last_run_error = {
            "revision": str(revision),
            "message": " ".join(str(message or "").split())[:300],
            "at": time.time(),
        }
        self._notify_model_status()

    def record_checkpoint_restore(
        self, revision: str, rerun_ok: bool | None, checkpoint_id: str = ""
    ) -> None:
        self.accepted_state = None
        self.restored_state = {
            "revision": str(revision or ""),
            "rerun_ok": rerun_ok,
            "checkpoint_id": str(checkpoint_id or ""),
            "at": time.time(),
        }
        self._notify_model_status()

    def record_acceptance(self, payload: dict[str, Any]) -> None:
        """Pins an acceptance verdict to the model revision it measured."""
        version = payload.get("model_version")
        if not isinstance(version, dict):
            version = self.model_version()
        summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
        acceptance = (
            payload.get("acceptance")
            if isinstance(payload.get("acceptance"), dict)
            else {}
        )
        accepted = bool(payload.get("ok")) and bool(summary.get("complete", True))
        criteria = []
        for item in acceptance.get("criteria") or []:
            if not isinstance(item, dict):
                continue
            criterion = (
                item.get("criterion")
                if isinstance(item.get("criterion"), dict)
                else {}
            )
            origin = (
                item.get("origin")
                if isinstance(item.get("origin"), dict)
                else {}
            )
            criteria.append(
                {
                    key: item.get(key)
                    for key in (
                        "kind",
                        "label",
                        "status",
                        "target",
                        "actual",
                        "tolerance",
                        "origin",
                        "detail",
                    )
                }
                | {
                    "object": criterion.get("object")
                    or origin.get("object")
                    or "",
                }
            )
        missing = [item for item in summary.get("unchecked_criteria") or [] if isinstance(item, dict)]
        criteria.extend(missing)
        if accepted:
            # A fresh acceptance supersedes the restore provenance marker.
            self.restored_state = None
        self.accepted_state = {
            "revision": str(
                version.get("model_revision")
                or version.get("script_revision")
                or self.script_revision()
            ),
            "accepted": accepted,
            "summary": str(summary.get("text") or ""),
            "criteria": criteria,
            "failed": int(acceptance.get("failed") or 0),
            "unchecked": int(summary.get("unchecked", acceptance.get("unchecked")) or 0),
            "total": int(acceptance.get("total", len(criteria) - len(missing)) or 0) + len(missing),
            "error": str(payload.get("error") or ""),
            "at": time.time(),
        }
        self._notify_model_status()

    def model_status(self) -> dict[str, Any]:
        return build_model_status(
            self.model_version(),
            self.last_run_error,
            self.restored_state,
            self.accepted_state,
        )

    def _notify_model_status(self) -> None:
        update = getattr(getattr(self, "window", None), "update_model_status", None)
        if not callable(update):
            return
        try:
            update(self.model_status())
        except Exception:  # noqa: BLE001 - status display is best-effort
            pass

    def script_revision(self) -> str:
        editor = self._editor
        if editor is None:
            return ""
        try:
            return code_revision(editor.toPlainText())
        except Exception:  # noqa: BLE001 - a closed editor has no revision
            return ""

    def model_version(self) -> dict[str, Any]:
        return version_info(
            self.script_revision(),
            self.last_success_revision,
            self.successful_runs,
            self.last_success_at,
        )

    def export_version_error(self) -> dict[str, Any] | None:
        return _export_version_error(self.model_version())


__all__ = ["ModelVersionMixin"]
