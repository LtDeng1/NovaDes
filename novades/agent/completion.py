# -*- coding: utf-8 -*-
"""Lightweight completion contract for model-changing agent runs.

The model stopping tool calls is not proof that the CAD task is done.  This
module counts evidence produced by real tools: a successful render whose
revision still matches the editor, an independent geometry check on that same
revision, and user-constraint acceptance on that same revision.  Chat-only and
read-only runs are exempt.

The three statuses stay separate on purpose: ``generation``, ``geometry`` and
``constraints`` are reported and persisted independently instead of being
collapsed into one green "success".  Evaluation lives in
:mod:`completion_eval` and is re-exported here.
"""
from __future__ import annotations

import json
from typing import Any

MAX_NUDGES = 1

_MODIFYING = frozenset(
    {"write_code", "edit_code", "write_and_run", "restore_checkpoint"}
)
_RUN_TOOLS = frozenset({"run_current_script", "write_and_run"})
_GEOMETRY_TOOLS = frozenset({"check_geometry", "inspect_geometry"})
_ACCEPTANCE = "check_acceptance"
_DENIED_MARKERS = ("用户拒绝", "当前处于计划模式")


class CompletionTracker:
    """Collects tool evidence during one run; never trusts model prose."""

    def __init__(self) -> None:
        self.modified = False
        self.run_evidence: dict[str, Any] | None = None
        self.geometry_evidence: dict[str, Any] | None = None
        self.acceptance_evidence: dict[str, Any] | None = None
        self.nudges = 0

    def observe(self, name: Any, result: Any) -> None:
        name = str(name or "")
        content = str(getattr(result, "content", "") or "")
        data = _payload(content)
        if data is None:
            return
        if name in _MODIFYING and not any(m in content for m in _DENIED_MARKERS):
            self._note_modification(name, data)
        if name in _RUN_TOOLS and not data.get("cancelled"):
            self._note_run(name, data)
        elif name == "restore_checkpoint":
            run = data.get("run")
            if isinstance(run, dict) and not run.get("cancelled"):
                self._note_run(name, run)
        if name in _GEOMETRY_TOOLS and not data.get("cancelled"):
            self._note_geometry(name, data)
        if name == _ACCEPTANCE and not data.get("cancelled"):
            self._note_acceptance(data)

    # ------------------------------------------------------------------
    def _note_modification(self, name: str, data: dict[str, Any]) -> None:
        if name in ("write_code", "edit_code"):
            if data.get("ok") and data.get("changed", True):
                self.modified = True
        elif name == "write_and_run":
            if data.get("revision") is not None:
                self.modified = True
        elif name == "restore_checkpoint":
            if data.get("editor_restored") or data.get("files_restored"):
                self.modified = True

    def _note_run(self, source: str, data: dict[str, Any]) -> None:
        revision = str(data.get("revision") or "")
        if not revision and not data.get("ok") and not data.get("script_executed"):
            return  # a guard refusal is not a run attempt
        self.run_evidence = {
            "ok": bool(data.get("ok")) and data.get("model_loaded") is not False,
            "revision": revision,
            "source": source,
        }

    def _note_geometry(self, source: str, data: dict[str, Any]) -> None:
        if source == "check_geometry":
            passed = (
                data.get("ok") is True
                and bool(data.get("objects"))
                and not data.get("has_findings")
                and not data.get("errors")
                and not data.get("truncated")
            )
        else:
            totals = (
                data.get("totals") if isinstance(data.get("totals"), dict) else {}
            )
            passed = bool(totals.get("valid")) and not data.get("truncated")
        version = data.get("model_version")
        self.geometry_evidence = {
            "ok": bool(passed),
            "model_version": version if isinstance(version, dict) else None,
            "source": source,
        }

    def _note_acceptance(self, data: dict[str, Any]) -> None:
        acceptance = (
            data.get("acceptance")
            if isinstance(data.get("acceptance"), dict)
            else {}
        )
        version = data.get("model_version")
        passed = (
            data.get("ok") is True
            and acceptance.get("ok") is True
            and not data.get("stale_model")
            and isinstance(version, dict)
        )
        self.acceptance_evidence = {
            "ok": bool(passed),
            "model_version": version if isinstance(version, dict) else None,
            "source": _ACCEPTANCE,
            "checks": int(acceptance.get("total") or 0),
        }
        # check_acceptance measures the same live model tree, so its validity
        # totals are independent geometry evidence too.  A dedicated geometry
        # check wins: failing a user dimension must not overwrite a passing
        # geometry report.  The totals are only a fallback when no such check
        # was run.
        if isinstance(data.get("totals"), dict) and self.geometry_evidence is None:
            self._note_geometry(_ACCEPTANCE, data)


def _payload(content: str) -> dict[str, Any] | None:
    try:
        data = json.loads(content)
    except (TypeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


from .completion_eval import (  # noqa: E402 - re-export after the tracker
    completed_line,
    completion_nudge,
    evaluate_completion,
    incomplete_line,
)

__all__ = [
    "CompletionTracker",
    "MAX_NUDGES",
    "completed_line",
    "completion_nudge",
    "evaluate_completion",
    "incomplete_line",
]