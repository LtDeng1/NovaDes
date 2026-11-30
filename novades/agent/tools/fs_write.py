# -*- coding: utf-8 -*-
"""Workspace write tool with read-before-write, atomic replace and snapshots."""
from __future__ import annotations

from typing import Any

from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from ..workspace_files import (
    MAX_SNAPSHOT_CHARS,
    StaleFileError,
    file_revision,
    guarded_write_text,
    note_read,
    read_text,
    relative_key,
)
from .base import BaseTool
from .fs_common import MAX_READ, fail, ok, resolve
from .fs_guards import (
    STALE,
    TOO_LARGE,
    check_version,
    line_count,
    record_snapshot,
    stale_result,
)
from .policies import WORKSPACE_WRITE


class WriteTextFileTool(BaseTool):
    spec = ToolSpec(
        name="write_text_file",
        description=(
            "在工作区内写入文本文件（创建或整体覆盖），用于拆分模块或生成辅助脚本。"
            "覆盖已有文件前必须先 read_file（或传入其 file_revision）；"
            "写入前会自动保存修改前快照，并用原子替换写入。"
            "修改主建模脚本请优先使用 write_code / write_and_run。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "maxLength": 1_000},
                "content": {"type": "string", "maxLength": 200_000},
                "expected_revision": {"type": "string", "maxLength": 64},
            },
            "required": ["path", "content"],
            "additionalProperties": False,
        },
        risk=ToolRisk.WRITE,
        **WORKSPACE_WRITE,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        path_text = arguments["path"]
        target = resolve(ctx.workspace_root, path_text)
        if target is None:
            return fail("路径不在工作区内：{}".format(path_text))
        content = str(arguments["content"])
        existed = target.is_file()
        if existed and target.stat().st_size > MAX_READ:
            return fail("文件超过 2MB，拒绝覆盖：{}".format(path_text))
        current = read_text(target) if existed else ""
        key = relative_key(ctx.workspace_root, target)
        current_revision = file_revision(current) if existed else ""
        blocked = check_version(
            arguments,
            ctx,
            path_text,
            key,
            existed,
            current,
            current_revision,
            require_complete=True,
        )
        if blocked is not None:
            return blocked
        if existed and current == content:
            note_read(ctx.file_revisions, key, current_revision)
            return ok(
                {
                    "ok": True,
                    "changed": False,
                    "path": path_text,
                    "bytes": len(content.encode("utf-8")),
                    "line_count": line_count(content),
                    "previous_revision": current_revision,
                    "file_revision": current_revision,
                }
            )
        if existed and len(current) > MAX_SNAPSHOT_CHARS:
            return fail("file_too_large", message=TOO_LARGE, path=path_text)
        new_revision = file_revision(content)
        checkpoint, checkpoint_error = record_snapshot(
            ctx, target, current, existed, new_revision, self.spec.name
        )
        try:
            guarded_write_text(target, content, current_revision)
        except StaleFileError as exc:
            return stale_result(
                "file_changed_since_read",
                STALE,
                path_text,
                exc.expected,
                exc.current,
                exc.line_count,
            )
        except OSError as exc:
            return fail("写入失败：{}".format(exc))
        note_read(ctx.file_revisions, key, new_revision)
        payload: dict[str, Any] = {
            "ok": True,
            "changed": True,
            "path": path_text,
            "bytes": len(content.encode("utf-8")),
            "line_count": line_count(content),
            "previous_revision": current_revision,
            "file_revision": new_revision,
            "checkpoint": checkpoint,
        }
        if checkpoint_error:
            payload["checkpoint_error"] = checkpoint_error
        return ok(payload)