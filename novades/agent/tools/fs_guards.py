# -*- coding: utf-8 -*-
"""Shared read-before-write guards for the workspace file tools."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..contracts import ToolContext, ToolResult
from ..workspace_files import MAX_SNAPSHOT_CHARS, relative_key
from .fs_common import fail

READ_FIRST = (
    "覆盖已存在的文件前必须先 read_file 读取它（或传入 expected_revision）。"
    "本次未写入；请先读取 file_revision，再基于最新内容修改。"
)
STALE = (
    "文件在上次读取/写入后被修改（可能是用户或其他程序）。本次未写入；"
    "请先 read_file 重新读取 file_revision，再基于最新内容修改。"
)
TOO_LARGE = (
    "文件超过 {} 字符，无法保存可靠的修改前快照；本次未写入。"
    "请改用精确编辑或让用户处理该文件。"
).format(MAX_SNAPSHOT_CHARS)
TRUNCATED_READ = (
    "上次 read_file 的结果被截断，不能据此整体覆盖文件。本次未写入；"
    "请用更大的 max_chars 读取完整文件，或改用 edit_text_file 精确修改。"
)
TRUNCATED_PREFIX = "truncated:"


def line_count(text: str) -> int:
    return text.count("\n") + 1 if text else 0


def stale_result(
    code: str, message: str, path: str, expected: str, current: str, lines: int
) -> ToolResult:
    return fail(
        code,
        message=message,
        path=path,
        expected_revision=expected,
        current_revision=current,
        line_count=lines,
    )


def check_version(
    arguments: dict[str, Any],
    ctx: ToolContext,
    path_text: str,
    key: str,
    existed: bool,
    current: str,
    current_revision: str,
    require_complete: bool = False,
) -> ToolResult | None:
    expected = str(arguments.get("expected_revision") or "")
    known_raw = str(ctx.file_revisions.get(key) or "")
    truncated = known_raw.startswith(TRUNCATED_PREFIX)
    known = (
        known_raw[len(TRUNCATED_PREFIX):] if truncated else known_raw
    )
    if expected and expected != current_revision:
        return stale_result(
            "stale_file_revision",
            STALE,
            path_text,
            expected,
            current_revision,
            line_count(current),
        )
    if not expected and known and known != current_revision:
        return stale_result(
            "file_changed_since_read",
            STALE,
            path_text,
            known,
            current_revision,
            line_count(current),
        )
    if existed and truncated and require_complete:
        return stale_result(
            "file_read_truncated",
            TRUNCATED_READ,
            path_text,
            str(arguments.get("expected_revision") or known),
            current_revision,
            line_count(current),
        )
    if existed and not expected and not known:
        return stale_result(
            "file_not_read",
            READ_FIRST,
            path_text,
            "",
            current_revision,
            line_count(current),
        )
    return None


def record_snapshot(
    ctx: ToolContext,
    target: Path,
    previous: str,
    existed: bool,
    next_revision: str,
    tool: str,
) -> tuple[dict[str, Any] | None, str]:
    """Saves the pre-write state; a broken checkpoint must not be silent."""
    recorder = getattr(ctx.cad, "record_file_change", None)
    if not callable(recorder):
        return None, ""

    def save_checkpoint():
        return recorder(
            relative_key(ctx.workspace_root, target),
            previous,
            existed,
            next_revision,
            tool,
            ctx.meta,
            workspace_root=ctx.workspace_root,
        )

    bridge = getattr(ctx, "ui_call", None)
    data = bridge(save_checkpoint) if callable(bridge) else save_checkpoint()
    if not isinstance(data, dict):
        return None, "checkpoint_failed"
    if data.get("ok") is False:
        return None, str(data.get("error") or "checkpoint_failed")
    checkpoint = data.get("checkpoint")
    return checkpoint if isinstance(checkpoint, dict) else None, ""