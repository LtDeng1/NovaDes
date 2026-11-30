# -*- coding: utf-8 -*-
"""Checkpoint half of :class:`NovadesCadHost`.

The store is lazy so importing the host never touches the filesystem, and the
session id comes from the tool context (``meta["session_id"]``).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..agent.checkpoints import CheckpointStore, safe_session_id
from ..agent.model_version import version_info
from ..agent.revisions import code_revision
from ..agent.workspace_files import (
    normalized_root,
    pre_restore_snapshots,
    restore_files,
)
from .ai_cad_host_restore import restore_outcome


class CheckpointMixin:
    def _session_id(self, meta: dict[str, Any] | None) -> str:
        data = meta if isinstance(meta, dict) else {}
        return safe_session_id(data.get("session_id"))

    def _checkpoint_root(self) -> str:
        """Workspace root for snapshots; falls back to the open file's folder."""
        getter = getattr(self, "workspace_root", None)
        if callable(getter):
            try:
                return str(getter() or "")
            except Exception:  # noqa: BLE001 - a fake host may not implement it
                pass
        editor = getattr(self, "_editor", None)
        filename = getattr(editor, "filename", "") if editor is not None else ""
        if not filename:
            return ""
        try:
            return str(Path(filename).expanduser().resolve().parent)
        except OSError:
            return ""

    @property
    def checkpoint_store(self) -> CheckpointStore:
        store = getattr(self, "_checkpoint_store", None)
        if store is None:
            store = CheckpointStore()
            self._checkpoint_store = store
        return store

    def _checkpoint_version(self, revision: str) -> dict[str, Any]:
        """Model version after a restore; tolerant of hosts without tracking."""
        getter = getattr(self, "model_version", None)
        if callable(getter):
            try:
                return getter()
            except Exception:  # noqa: BLE001 - version tracking is best-effort
                pass
        return version_info(
            revision,
            str(getattr(self, "last_success_revision", "") or ""),
            int(getattr(self, "successful_runs", 0) or 0),
            float(getattr(self, "last_success_at", 0.0) or 0.0),
        )

    def _record_checkpoint(
        self,
        code: str,
        summary: str,
        meta: dict[str, Any] | None,
        tool: str,
    ) -> dict[str, Any] | None:
        data = meta if isinstance(meta, dict) else {}
        return self.checkpoint_store.record(
            data.get("session_id"),
            code,
            summary=summary,
            call_id=str(data.get("call_id") or ""),
            run_id=str(data.get("run_id") or ""),
            tool=tool,
            command_id=str(data.get("command_id") or ""),
            workspace_root=self._checkpoint_root(),
        )

    def record_file_change(
        self,
        path: str,
        previous_content: str,
        existed: bool,
        next_revision: str,
        tool: str = "",
        meta: dict[str, Any] | None = None,
        workspace_root: str = "",
    ) -> dict[str, Any]:
        """Snapshots a project file before the tool replaces it.

        The snapshot attaches to the run's anchor checkpoint, whose editor
        snapshot is captured here when the file write is the run's first
        mutation.  ``restore_checkpoint`` then rewinds the script and every
        file the run touched together.  ``workspace_root`` is the root pinned
        by the run, which can differ from the currently open project when the
        user switched away; the live editor is only captured when they match.
        """
        data = meta if isinstance(meta, dict) else {}
        root = str(workspace_root or self._checkpoint_root())
        editor = self._editor
        same_workspace = (
            editor is not None
            and bool(root)
            and normalized_root(root) == normalized_root(self._checkpoint_root())
        )
        code = editor.toPlainText() if same_workspace else ""
        summary = self.checkpoint_store.record_file(
            data.get("session_id"),
            workspace_root=root,
            path=path,
            previous_content=previous_content,
            existed=existed,
            previous_revision=(
                code_revision(previous_content) if existed else ""
            ),
            next_revision=next_revision,
            code=code,
            editor_included=same_workspace,
            summary="修改 {} 前自动保存".format(path),
            call_id=str(data.get("call_id") or ""),
            run_id=str(data.get("run_id") or ""),
            tool=tool,
            command_id=str(data.get("command_id") or ""),
        )
        return {
            "ok": summary is not None,
            "checkpoint": summary,
            "error": "" if summary is not None else "checkpoint_failed",
        }

    def list_checkpoints(
        self, meta: dict[str, Any] | None = None, limit: int = 20
    ) -> dict[str, Any]:
        entries = self.checkpoint_store.list(self._session_id(meta), limit)
        return {
            "ok": True,
            "checkpoints": entries,
            "count": len(entries),
            "note": (
                "checkpoint 是本会话中 Agent 写入前的快照"
                "（脚本和相关项目文件，最新在前）。"
            ),
        }

    def restore_checkpoint(
        self,
        checkpoint_id: str,
        meta: dict[str, Any] | None = None,
        rerun: bool = False,
        cancel: Any = None,
    ) -> dict[str, Any]:
        """Restores the script/files and, with ``rerun``, re-renders them.

        A restore that leaves the canvas showing the previous model returns
        ``model_stale`` plus ``hint: run_current_script`` (or
        ``fix_script_then_run`` when the rerun failed), so the agent cannot
        keep judging or exporting the old preview under the new script.
        """
        # Restoring rewrites the editor, so it must obey the same document
        # guard as write_code/edit_code/run: a checkpoint recorded in document
        # A must never be replayed into the currently open document B.
        guard = self._document_guard(meta)
        if guard is not None:
            return guard
        editor = self._editor
        if editor is None:
            return {"ok": False, "error": "当前没有代码编辑器。"}
        session_id = self._session_id(meta)
        entry = self.checkpoint_store.get(session_id, str(checkpoint_id or ""))
        if entry is None:
            return {
                "ok": False,
                "error": "checkpoint_not_found",
                "message": "找不到该检查点；请先用 list_checkpoints 查看可用的 id。",
            }
        root = self._checkpoint_root()
        saved_root = str(entry.get("workspace_root") or "")
        if saved_root and normalized_root(saved_root) != normalized_root(root):
            return {
                "ok": False,
                "error": "workspace_changed",
                "message": (
                    "该检查点记录于另一个工作区，本次恢复未执行。"
                    "请切回原工作区后再恢复。"
                ),
                "checkpoint_workspace": saved_root,
                "current_workspace": root,
            }
        data = meta if isinstance(meta, dict) else {}
        current = editor.toPlainText()
        current_rev = code_revision(current)
        saved = self._record_checkpoint(
            current, "恢复检查点前自动保存", meta, "restore_checkpoint"
        )
        files = [
            item for item in entry.get("files") or [] if isinstance(item, dict)
        ]
        # Snapshot the current file states into the same pre-restore checkpoint
        # so the restore itself can be undone as one change.
        for backup in pre_restore_snapshots(root, files):
            self.checkpoint_store.record_file(
                data.get("session_id"),
                workspace_root=root,
                path=backup["path"],
                previous_content=backup["content"],
                existed=backup["existed"],
                previous_revision=backup["revision"],
                next_revision=backup["next_revision"],
                code=current,
                editor_included=True,
                summary="恢复检查点前自动保存",
                call_id=str(data.get("call_id") or ""),
                run_id=str(data.get("run_id") or ""),
                tool="restore_checkpoint",
                command_id=str(data.get("command_id") or ""),
            )
        if saved:
            refreshed = self.checkpoint_store.get(
                session_id, str(saved.get("checkpoint_id") or "")
            )
            if refreshed is not None:
                saved = self.checkpoint_store.summary_of(refreshed)
        editor_included = bool(entry.get("editor_included", "code" in entry))
        restored = str(entry.get("code") or "")
        if editor_included:
            editor.set_text(restored)
            revision = code_revision(restored)
            self.last_agent_revision = revision
        else:
            revision = current_rev
        file_result = restore_files(root, files)
        self._status(
            "已恢复到检查点 {}".format(checkpoint_id)
            + ("（含 {} 个文件）".format(len(files)) if files else "")
        )
        runner = getattr(self, "run_code", None)
        can_rerun = callable(runner)
        run = runner(meta=data, cancel=cancel) if rerun and can_rerun else None
        version = self._checkpoint_version(revision)
        outcome = restore_outcome(version, run)
        recorder = getattr(self, "record_checkpoint_restore", None)
        if callable(recorder):
            try:
                recorder(revision, outcome["rerun_ok"], checkpoint_id)
            except Exception:  # noqa: BLE001 - status tracking is best-effort
                pass
        if outcome.get("message"):
            self._status(outcome["message"])
        line_source = restored if editor_included else current
        payload = {
            "ok": outcome["ok"],
            "checkpoint_id": checkpoint_id,
            "revision": revision,
            "previous_revision": current_rev,
            "line_count": line_source.count("\n") + 1 if line_source else 0,
            "editor_restored": editor_included,
            "saved_before_restore": saved,
            "files_restored": file_result["restored"],
            "files_deleted": file_result["deleted"],
            "files_unchanged": file_result["unchanged"],
            "file_conflicts": file_result["conflicts"],
            "invalid_files": file_result["invalid"],
            "rerun_requested": bool(rerun),
            "rerun_available": can_rerun,
            "rerun_ok": outcome["rerun_ok"],
            "model_version": version,
            "model_stale": outcome["model_stale"],
            "checkpoint": {
                "checkpoint_id": entry.get("id"),
                "summary": entry.get("summary") or "",
                "created_at": entry.get("created_at"),
                "file_count": len(files),
            },
        }
        if run is not None:
            payload["run"] = run
        for key in ("hint", "message", "restored", "error"):
            if key in outcome:
                payload[key] = outcome[key]
        return payload