# -*- coding: utf-8 -*-
"""Isolated, headless CAD host used by the closed-loop agent capability eval.

The real host is Qt/OCCT-backed.  This host keeps the same tool-facing
contract, but executes scripts through ``run_script_process`` and imports the
written BREPs back for in-process inspection.  It is deliberately not used by
the fixed model corpus: that corpus measures the CAD kernel, this host measures
the model + tool loop.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any

from cq_editor.agent.cad_process import run_script_process
from cq_editor.agent.model_version import version_info
from cq_editor.agent.revisions import code_revision, revision_matches

from .agent_host_geometry import HostGeometryMixin
from .agent_host_io import HostIoMixin
from .runner import error_text, import_objects


class EvalCadHost(HostGeometryMixin, HostIoMixin):
    def __init__(
        self,
        workspace: str | Path,
        code: str = "",
        filename: str = "model.py",
        timeout: float = 300.0,
    ):
        self.workspace = str(Path(workspace).resolve())
        self.filename = filename
        self.code = str(code or "")
        self.timeout = float(timeout)
        self.items: list[dict[str, Any]] = []
        self.objects: list[dict[str, Any]] = []
        self.error: dict[str, Any] | None = None
        self.last_success_revision = ""
        self.successful_runs = 0
        self.successful_at = 0.0
        self.last_run: dict[str, Any] | None = None
        self.snapshots: list[str] = []
        self._persist()

    # ------------------------------------------------------------------
    # Script state
    # ------------------------------------------------------------------
    @property
    def revision(self) -> str:
        return code_revision(self.code)

    @property
    def path(self) -> Path:
        return Path(self.workspace) / self.filename

    def model_version(self) -> dict[str, Any]:
        return version_info(
            self.revision,
            self.last_success_revision,
            self.successful_runs,
            self.successful_at,
        )

    def _persist(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(self.code, encoding="utf-8")

    def _stale(self, expected: str, current: str) -> dict[str, Any]:
        return {
            "ok": False,
            "error": "stale_revision",
            "message": "脚本已被修改，请重新读取后再写。",
            "expected_revision": str(expected),
            "current_revision": current,
            "revision": current,
        }

    def get_state(self) -> dict[str, Any]:
        return {
            "filename": self.filename,
            "document_path": str(self.path),
            "document_id": str(self.path),
            "code": self.code,
            "line_count": len(self.code.splitlines()),
            "workspace_root": self.workspace,
            "error": self.error,
            "objects": self.objects,
            "selected": [],
            "revision": self.revision,
            "last_success_revision": self.last_success_revision or None,
            "differs_from_last_success": bool(
                self.last_success_revision
                and self.last_success_revision != self.revision
            ),
        }

    def get_code(self) -> dict[str, Any]:
        return {
            "filename": self.filename,
            "code": self.code,
            "revision": self.revision,
        }

    def write_code(
        self,
        code: str,
        summary: str = "",
        expected_revision: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        current = self.revision
        if expected_revision and not revision_matches(expected_revision, self.code):
            return self._stale(expected_revision, current)
        previous = self.code
        self.code = str(code or "")
        self._persist()
        if self.code != previous:
            self.error = None
        return {
            "ok": True,
            "changed": self.code != previous,
            "filename": self.filename,
            "revision": self.revision,
            "previous_revision": current,
            "line_count": len(self.code.splitlines()),
            "matches_last_success": bool(
                self.last_success_revision
                and self.last_success_revision == self.revision
            ),
        }

    def edit_code(
        self,
        old_string: str,
        new_string: str,
        replace_all: bool = False,
        expected_revision: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        current = self.revision
        if expected_revision and not revision_matches(expected_revision, self.code):
            return self._stale(expected_revision, current)
        if not old_string or old_string not in self.code:
            return {
                "ok": False,
                "error": "old_string_not_found",
                "message": "没有找到要替换的文本。",
                "revision": current,
            }
        previous = self.code
        self.code = self.code.replace(
            old_string, new_string, -1 if replace_all else 1
        )
        self._persist()
        self.error = None
        return {
            "ok": True,
            "changed": self.code != previous,
            "revision": self.revision,
            "previous_revision": current,
        }

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------
    def run_code(
        self,
        code: str | None = None,
        expected_revision: str | None = None,
        cancel: Any = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if code is not None:
            written = self.write_code(code, "eval", expected_revision, meta)
            if not written.get("ok"):
                return written
        if not self.code.strip():
            return {"ok": False, "error": "empty_script", "message": "脚本为空。"}
        outcome = run_script_process(
            self.code,
            filename=str(self.path),
            workspace=self.workspace,
            cancel=cancel,
            timeout=self.timeout,
        )
        temp_dir = outcome.get("temp_dir")
        try:
            if not outcome.get("ok"):
                return self._record_failure(outcome)
            items, notes = import_objects(outcome.get("objects") or [])
            if notes:
                return self._record_failure(
                    {"error": "import_errors", "detail": "；".join(notes)}
                )
            self.items = items
            self.objects = [
                {
                    "name": item["name"],
                    "type": item.get("type") or "Part",
                    "depth": 0,
                }
                for item in items
            ]
            self.error = None
            self.last_success_revision = self.revision
            self.successful_runs += 1
            self.successful_at = time.time()
            result = {
                "ok": True,
                "objects": self.objects,
                "object_count": len(self.objects),
                "duration_ms": outcome.get("duration_ms"),
                "revision": self.revision,
                "last_success_revision": self.last_success_revision,
                "model_version": self.model_version(),
                "sandbox": outcome.get("sandbox"),
            }
            self.last_run = result
            return result
        finally:
            if temp_dir:
                shutil.rmtree(str(temp_dir), ignore_errors=True)

    def _record_failure(self, outcome: dict[str, Any]) -> dict[str, Any]:
        error = outcome.get("error")
        if not isinstance(error, dict):
            error = {"message": error_text(error)}
        self.error = error
        result = {
            "ok": False,
            "error": error_text(error),
            "summary": error.get("message") or "脚本执行失败",
            "detail": error.get("message") or "",
            "line": error.get("line") or 0,
            "traceback": error.get("traceback") or "",
            "revision": self.revision,
            "last_success_revision": self.last_success_revision or None,
            "cancelled": bool(outcome.get("cancelled")),
            "duration_ms": outcome.get("duration_ms"),
            "model_version": self.model_version(),
        }
        self.last_run = result
        return result

    # ------------------------------------------------------------------
    # Read-only access / host metadata
    # ------------------------------------------------------------------
    def get_runtime_error(self) -> dict[str, Any] | None:
        return self.error

    def get_objects(self) -> list[dict[str, Any]]:
        return list(self.objects)

    def workspace_root(self) -> str:
        return self.workspace

    def current_document(self) -> str:
        return str(self.path)

    def focus_line(self, line: int) -> None:
        return None

    # The eval host has no checkpoint store.  Returning an explicit
    # "unavailable" keeps the real tool registry honest if a model tries it.
    def list_checkpoints(
        self, meta: dict[str, Any] | None = None, limit: int = 20
    ) -> dict[str, Any]:
        return {
            "ok": True,
            "checkpoints": [],
            "count": 0,
            "note": "无头评测 host 不保存检查点。",
        }

    def restore_checkpoint(
        self,
        checkpoint_id: str,
        meta: dict[str, Any] | None = None,
        rerun: bool = True,
        cancel: Any = None,
    ) -> dict[str, Any]:
        return {
            "ok": False,
            "error": "checkpoints_unavailable",
            "message": "无头评测 host 不保存检查点；请直接修改脚本。",
        }


__all__ = ["EvalCadHost"]