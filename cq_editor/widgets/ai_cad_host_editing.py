# -*- coding: utf-8 -*-
"""Editor read/write/edit half of :class:`NovadesCadHost`.

Kept in a mixin so ``ai_cad_host`` stays under the per-file line limit.  All
methods run on the Qt main thread.  Writes carry a revision check and snapshot
the previous script before mutating it.
"""
from __future__ import annotations

from typing import Any

from ..agent.revisions import code_revision
from ..agent.storage import same_document

_STATE_CODE_LIMIT = 40_000


class EditingMixin:
    # ------------------------------------------------------------------
    # Document identity
    # ------------------------------------------------------------------
    def current_document(self) -> str:
        """Identity of the document currently open in the editor."""
        editor = self._editor
        filename = getattr(editor, "filename", "") if editor is not None else ""
        return str(filename or "__untitled__")

    def submission_snapshot(self) -> dict[str, Any]:
        """Context captured once, when a prompt is submitted.

        The queue item keeps this snapshot so execution never rebinds to a
        document the user switched to while the task was waiting.
        """
        code = self.get_code()
        return {
            "workspace_id": self.workspace_root(),
            "document_id": self.current_document(),
            "revision": str(code.get("revision") or ""),
        }

    def _document_guard(
        self, meta: dict[str, Any] | None
    ) -> dict[str, Any] | None:
        """Refuses a mutating call when the run's target document changed.

        ``target_document`` is pinned when the agent run starts.  If the user
        switches files while it is running, the pinned target no longer
        matches and writes/exports must stop until they explicitly start a new
        run in the new document.
        """
        target = str((meta or {}).get("target_document") or "")
        if not target:
            return None
        current = self.current_document()
        if same_document(target, current):
            return None
        return {
            "ok": False,
            "error": "document_changed",
            "message": (
                "编辑器已切换到其他文档，本次操作未执行。"
                "请切回目标文档，或在新文档中新建会话后再操作。"
            ),
            "target_document": target,
            "current_document": current,
        }

    # ------------------------------------------------------------------
    # State / code
    # ------------------------------------------------------------------
    def get_state(self) -> dict[str, Any]:
        editor = self._editor
        code = editor.toPlainText() if editor is not None else ""
        filename = getattr(editor, "filename", "") if editor is not None else ""
        revision = code_revision(code)
        success = getattr(self, "last_success_revision", "") or ""
        return {
            "filename": filename or "（未保存脚本）",
            "document_path": filename or "",
            "document_id": filename or "__untitled__",
            "file_path": filename or None,
            "workspace_root": self.workspace_root(),
            "code": code[:_STATE_CODE_LIMIT],
            "code_truncated": len(code) > _STATE_CODE_LIMIT,
            "line_count": code.count("\n") + 1 if code else 0,
            "revision": revision,
            "last_success_revision": success or None,
            "differs_from_last_success": bool(success and success != revision),
            "error": self.get_runtime_error(),
            "objects": self.get_objects(),
            "selected": self._selected_names(),
        }

    def get_code(self) -> dict[str, Any]:
        editor = self._editor
        if editor is None:
            return {"ok": False, "error": "当前没有代码编辑器。"}
        code = editor.toPlainText()
        return {
            "ok": True,
            "filename": getattr(editor, "filename", "") or None,
            "code": code,
            "line_count": code.count("\n") + 1 if code else 0,
            "revision": code_revision(code),
        }

    def _stale(
        self, expected: str, current: str, line_count: int
    ) -> dict[str, Any]:
        return {
            "ok": False,
            "error": "stale_revision",
            "message": (
                "编辑器脚本在上次读取后被修改（可能是用户手动编辑）。"
                "本次修改未写入；请先重新读取代码和 revision，再基于最新内容修改。"
            ),
            "expected_revision": expected,
            "current_revision": current,
            "line_count": line_count,
        }

    # ------------------------------------------------------------------
    # Writes
    # ------------------------------------------------------------------
    def write_code(
        self,
        code: str,
        summary: str = "",
        expected_revision: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        guard = self._document_guard(meta)
        if guard is not None:
            return guard
        editor = self._editor
        if editor is None:
            return {"ok": False, "error": "当前没有代码编辑器。"}
        previous = editor.toPlainText()
        current_rev = code_revision(previous)
        line_count = previous.count("\n") + 1 if previous else 0
        if expected_revision and str(expected_revision) != current_rev:
            return self._stale(str(expected_revision), current_rev, line_count)

        changed = previous != code
        checkpoint = None
        if changed:
            checkpoint = self._record_checkpoint(
                previous, summary or "Agent 写入前自动保存", meta, "write_code"
            )
            editor.set_text(code)
        new_rev = code_revision(code)
        lines = code.count("\n") + 1 if code else 0
        self.last_agent_revision = new_rev
        self._status(
            "已写入脚本（{} 行，{}）".format(lines, "未运行" if changed else "内容未变")
        )
        return {
            "ok": True,
            "changed": changed,
            "filename": getattr(editor, "filename", "") or None,
            "line_count": lines,
            "revision": new_rev,
            "previous_revision": current_rev,
            "summary": summary,
            "checkpoint": checkpoint,
            "identical_to_last_success": bool(
                new_rev == (getattr(self, "last_success_revision", "") or "")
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
        guard = self._document_guard(meta)
        if guard is not None:
            return guard
        editor = self._editor
        if editor is None:
            return {"ok": False, "error": "当前没有代码编辑器。"}
        current = editor.toPlainText()
        current_rev = code_revision(current)
        line_count = current.count("\n") + 1 if current else 0
        if expected_revision and str(expected_revision) != current_rev:
            return self._stale(str(expected_revision), current_rev, line_count)
        if not old_string:
            return {"ok": False, "error": "old_string 不能为空。"}

        occurrences = current.count(old_string)
        if occurrences == 0:
            return {
                "ok": False,
                "error": "old_string_not_found",
                "message": "当前脚本中找不到 old_string；请重新读取代码后精确复制原文。",
                "revision": current_rev,
                "line_count": line_count,
            }
        if occurrences > 1 and not replace_all:
            return {
                "ok": False,
                "error": "old_string_not_unique",
                "message": (
                    "old_string 在脚本中出现 {} 次，无法确定要改哪一处。"
                    "请加上下文使其唯一，或设置 replace_all=true。"
                ).format(occurrences),
                "occurrences": occurrences,
                "revision": current_rev,
                "line_count": line_count,
            }

        updated = (
            current.replace(old_string, new_string)
            if replace_all
            else current.replace(old_string, new_string, 1)
        )
        replacements = occurrences if replace_all else 1
        checkpoint = self._record_checkpoint(
            current, "Agent 编辑前自动保存", meta, "edit_code"
        )
        editor.set_text(updated)
        new_rev = code_revision(updated)
        self.last_agent_revision = new_rev
        self._status("已精确替换脚本中的 {} 处文本（未运行）".format(replacements))
        return {
            "ok": True,
            "changed": True,
            "replacements": replacements,
            "line_count": updated.count("\n") + 1 if updated else 0,
            "revision": new_rev,
            "previous_revision": current_rev,
            "checkpoint": checkpoint,
        }

    