# -*- coding: utf-8 -*-
"""Session-scoped checkpoints for Agent script writes.

ZCode snapshots the workspace before a mutation and lets the user rewind to a
checkpoint.  NovaDes keeps the same ability for the one mutable artifact the
agent owns: the editor script.  Every Agent write stores the previous script
here (newest 50), and ``restore_checkpoint`` can put it back.  Raw checkpoints
live under ``~/.novades/agent/checkpoints`` and never enter the model context.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from pathlib import Path
from typing import Any

from .contracts import new_id
from .revisions import code_revision
from .storage import default_home
from .workspace_files import MAX_SNAPSHOT_CHARS

LOG = logging.getLogger(__name__)
MAX_CHECKPOINTS = 50
MAX_RUN_FILES = 64
_SAFE_ID = re.compile(r"[^A-Za-z0-9_-]+")
MAX_SUMMARY = 300


def safe_session_id(value: str | None) -> str:
    text = _SAFE_ID.sub("_", str(value or ""))[:96].strip("_")
    return text or "default"


class CheckpointStore:
    def __init__(self, base_dir: Path | str | None = None):
        self.base_dir = (
            Path(base_dir).expanduser()
            if base_dir
            else default_home() / "checkpoints"
        )
        self._lock = threading.Lock()

    def _path(self, session_id: str) -> Path:
        return self.base_dir / "{}.json".format(safe_session_id(session_id))

    def _load(self, session_id: str) -> dict[str, Any]:
        path = self._path(session_id)
        if not path.is_file():
            return {"version": 1, "checkpoints": []}
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            LOG.warning("Ignoring invalid checkpoint file: %s", exc)
            return {"version": 1, "checkpoints": []}
        if not isinstance(payload, dict):
            return {"version": 1, "checkpoints": []}
        entries = payload.get("checkpoints")
        if not isinstance(entries, list):
            entries = []
        return {"version": 1, "checkpoints": entries}

    def _save(self, session_id: str, payload: dict[str, Any]) -> bool:
        path = self._path(session_id)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(".json.tmp")
            temp.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            os.replace(temp, path)
            try:
                path.chmod(0o600)
            except OSError:
                pass
            return True
        except OSError as exc:
            LOG.warning("Failed to save checkpoints: %s", exc)
            return False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def record(
        self,
        session_id: str,
        code: str,
        summary: str = "",
        call_id: str = "",
        run_id: str = "",
        tool: str = "",
        command_id: str = "",
        workspace_root: str = "",
    ) -> dict[str, Any] | None:
        """Stores the pre-write script; identical consecutive states collapse.

        When the run has no anchor yet, this checkpoint becomes the run anchor:
        later file snapshots (``record_file``) attach to it, so one restore
        rewinds the main script and every helper file changed by that run.
        """
        code = code or ""
        revision = code_revision(code)
        with self._lock:
            payload = self._load(session_id)
            entries = payload["checkpoints"]
            same_run = (
                not run_id
                or not entries
                or not entries[-1].get("run_id")
                or str(entries[-1].get("run_id")) == str(run_id)
            )
            if entries and entries[-1].get("revision") == revision and same_run:
                entry = entries[-1]
                if run_id and self._find_anchor(entries, run_id) is None:
                    entry["anchor"] = True
                    entry.setdefault("files", [])
                    if not entry.get("workspace_root"):
                        entry["workspace_root"] = str(workspace_root or "")
                    self._save(session_id, payload)
                return self.summary_of(entry)
            entry = {
                "id": new_id("chk"),
                "created_at": time.time(),
                "revision": revision,
                "line_count": code.count("\n") + 1 if code else 0,
                "chars": len(code),
                "summary": " ".join(str(summary or "").split())[:MAX_SUMMARY],
                "call_id": str(call_id or ""),
                "run_id": str(run_id or ""),
                "command_id": str(command_id or ""),
                "tool": str(tool or ""),
                "workspace_root": str(workspace_root or ""),
                "editor_included": True,
                "anchor": False,
                "files": [],
                "code": code,
            }
            if run_id and self._find_anchor(entries, run_id) is None:
                entry["anchor"] = True
            entries.append(entry)
            self._trim(entries)
            if not self._save(session_id, payload):
                return None
            return self.summary_of(entry)

    def record_file(
        self,
        session_id: str,
        workspace_root: str,
        path: str,
        previous_content: str = "",
        existed: bool = False,
        previous_revision: str = "",
        next_revision: str = "",
        code: str = "",
        editor_included: bool = False,
        summary: str = "",
        call_id: str = "",
        run_id: str = "",
        tool: str = "",
        command_id: str = "",
    ) -> dict[str, Any] | None:
        """Attaches a pre-write file snapshot to the current run anchor.

        The first snapshot of a path keeps the pre-run content; later writes to
        the same path only advance ``next_revision`` so a restore can verify
        the file still holds what the agent last wrote.
        """
        path = str(path or "").replace("\\", "/")
        if not path or len(previous_content or "") > MAX_SNAPSHOT_CHARS:
            return None
        with self._lock:
            payload = self._load(session_id)
            entries = payload["checkpoints"]
            anchor = self._find_anchor(entries, run_id) if run_id else None
            if anchor is None:
                anchor = {
                    "id": new_id("chk"),
                    "created_at": time.time(),
                    "revision": code_revision(code),
                    "line_count": code.count("\n") + 1 if code else 0,
                    "chars": len(code),
                    "summary": " ".join(
                        str(summary or "本次修改前的文件快照").split()
                    )[:MAX_SUMMARY],
                    "call_id": str(call_id or ""),
                    "run_id": str(run_id or ""),
                    "command_id": str(command_id or ""),
                    "tool": str(tool or ""),
                    "workspace_root": str(workspace_root or ""),
                    "editor_included": bool(editor_included),
                    "anchor": True,
                    "files": [],
                    "code": code or "",
                }
                entries.append(anchor)
            files = anchor.get("files")
            if not isinstance(files, list):
                files = []
                anchor["files"] = files
            existing = next(
                (
                    item
                    for item in files
                    if isinstance(item, dict) and item.get("path") == path
                ),
                None,
            )
            if existing is None:
                if len(files) >= MAX_RUN_FILES:
                    self._trim(entries)
                    self._save(session_id, payload)
                    return None
                files.append(
                    {
                        "path": path,
                        "existed": bool(existed),
                        "content": str(previous_content or ""),
                        "revision": str(previous_revision or ""),
                        "next_revision": str(next_revision or ""),
                    }
                )
            else:
                existing["next_revision"] = str(next_revision or "")
            self._trim(entries)
            if not self._save(session_id, payload):
                return None
            return self.summary_of(anchor)

    @staticmethod
    def _find_anchor(
        entries: list[dict[str, Any]], run_id: str
    ) -> dict[str, Any] | None:
        if not run_id:
            return None
        for entry in reversed(entries):
            if entry.get("anchor") and str(entry.get("run_id")) == str(run_id):
                return entry
        return None

    @staticmethod
    def _trim(entries: list[dict[str, Any]]) -> None:
        if len(entries) > MAX_CHECKPOINTS:
            del entries[: len(entries) - MAX_CHECKPOINTS]

    @staticmethod
    def summary_of(entry: dict[str, Any]) -> dict[str, Any]:
        files = entry.get("files") or []
        return {
            "checkpoint_id": entry.get("id"),
            "created_at": entry.get("created_at"),
            "revision": entry.get("revision"),
            "line_count": entry.get("line_count"),
            "chars": entry.get("chars"),
            "summary": entry.get("summary") or "",
            "tool": entry.get("tool") or "",
            "call_id": entry.get("call_id") or "",
            "command_id": entry.get("command_id") or "",
            "anchor": bool(entry.get("anchor")),
            "editor_included": bool(
                entry.get("editor_included", "code" in entry)
            ),
            "file_count": len([item for item in files if isinstance(item, dict)]),
            "scope": "workspace" if files else "editor",
        }

    def list(self, session_id: str, limit: int = 20) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit or 20), MAX_CHECKPOINTS))
        with self._lock:
            entries = self._load(session_id)["checkpoints"]
        return [self.summary_of(entry) for entry in entries[-limit:]][::-1]

    def get(self, session_id: str, checkpoint_id: str) -> dict[str, Any] | None:
        with self._lock:
            entries = self._load(session_id)["checkpoints"]
        for entry in entries:
            if entry.get("id") == checkpoint_id:
                return dict(entry)
        return None