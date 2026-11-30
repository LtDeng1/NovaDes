# -*- coding: utf-8 -*-
"""Precise workspace file editing with the same guards as editor edits."""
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


class EditTextFileTool(BaseTool):
    spec = ToolSpec(
        name="edit_text_file",
        description=(
            "在工作区内精确替换文本：old_string 必须与文件原文一致且默认只能出现一次。"
            "编辑前必须先 read_file；写入前会自动保存快照并原子替换。"
            "修改主建模脚本请使用 edit_code。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "maxLength": 1_000},
                "old_string": {"type": "string", "maxLength": 100_000},
                "new_string": {"type": "string", "maxLength": 200_000},
                "replace_all": {"type": "boolean"},
                "expected_revision": {"type": "string", "maxLength": 64},
            },
            "required": ["path", "old_string", "new_string"],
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
        if not target.is_file():
            return fail("文件不存在：{}".format(path_text))
        if target.stat().st_size > MAX_READ:
            return fail("文件超过 2MB，拒绝编辑：{}".format(path_text))
        current = read_text(target)
        if len(current) > MAX_SNAPSHOT_CHARS:
            return fail("file_too_large", message=TOO_LARGE, path=path_text)
        key = relative_key(ctx.workspace_root, target)
        current_revision = file_revision(current)
        blocked = check_version(
            arguments, ctx, path_text, key, True, current, current_revision
        )
        if blocked is not None:
            return blocked
        old_string = str(arguments["old_string"])
        new_string = str(arguments["new_string"])
        if not old_string:
            return fail("old_string 不能为空。", path=path_text)
        occurrences = current.count(old_string)
        if occurrences == 0:
            return fail(
                "old_string_not_found",
                message="文件中找不到 old_string；请重新 read_file 后精确复制原文。",
                path=path_text,
                file_revision=current_revision,
                line_count=line_count(current),
            )
        if occurrences > 1 and not arguments.get("replace_all"):
            return fail(
                "old_string_not_unique",
                message=(
                    "old_string 在文件中出现 {} 次，无法确定要改哪一处。"
                    "请加上下文使其唯一，或设置 replace_all=true。"
                ).format(occurrences),
                path=path_text,
                occurrences=occurrences,
                file_revision=current_revision,
                line_count=line_count(current),
            )
        updated = (
            current.replace(old_string, new_string)
            if arguments.get("replace_all")
            else current.replace(old_string, new_string, 1)
        )
        replacements = occurrences if arguments.get("replace_all") else 1
        if updated == current:
            note_read(ctx.file_revisions, key, current_revision)
            return ok(
                {
                    "ok": True,
                    "changed": False,
                    "path": path_text,
                    "replacements": 0,
                    "file_revision": current_revision,
                }
            )
        new_revision = file_revision(updated)
        checkpoint, checkpoint_error = record_snapshot(
            ctx, target, current, True, new_revision, self.spec.name
        )
        try:
            guarded_write_text(target, updated, current_revision)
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
            "replacements": replacements,
            "line_count": line_count(updated),
            "previous_revision": current_revision,
            "file_revision": new_revision,
            "checkpoint": checkpoint,
        }
        if checkpoint_error:
            payload["checkpoint_error"] = checkpoint_error
        return ok(payload)