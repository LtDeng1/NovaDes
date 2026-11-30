# -*- coding: utf-8 -*-
"""Workspace-scoped file tools.

Every path is resolved inside the CAD script's workspace root.  Reads are
limited in size; writes live in :mod:`fs_write` and carry a revision check,
an atomic replace and a pre-write snapshot.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..contracts import ToolContext, ToolResult, ToolRisk, ToolSpec
from ..workspace_files import file_revision, note_read, relative_key
from .base import BaseTool, cancel_requested
from .fs_common import (
    MAX_READ,
    TEXT_SUFFIXES,
    cancelled,
    fail,
    ok,
    resolve,
)
from .fs_edit import EditTextFileTool
from .fs_write import WriteTextFileTool
from .policies import FILE_READ, READ_SLOW


class ListFilesTool(BaseTool):
    spec = ToolSpec(
        name="list_files",
        description="列出工作区内匹配 glob 的文件（相对路径、大小），用于了解项目结构。",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "maxLength": 1_000},
                "pattern": {"type": "string", "maxLength": 200},
                "limit": {"type": "integer"},
            },
            "additionalProperties": False,
        },
        risk=ToolRisk.READ,
        **READ_SLOW,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        path = arguments.get("path") or "."
        target = resolve(ctx.workspace_root, path)
        if target is None:
            return fail("路径不在工作区内：{}".format(path))
        if not target.exists():
            return fail("路径不存在：{}".format(path))
        pattern = arguments.get("pattern") or "*"
        limit = max(1, min(int(arguments.get("limit") or 200), 500))
        files = []
        root = Path(ctx.workspace_root).resolve()
        try:
            candidates = [target] if target.is_file() else target.rglob(pattern)
            for item in candidates:
                if cancel_requested(ctx):
                    return cancelled()
                if len(files) >= limit:
                    break
                if not item.is_file():
                    continue
                try:
                    files.append(
                        {
                            "path": str(item.relative_to(root)),
                            "size": item.stat().st_size,
                        }
                    )
                except (OSError, ValueError):
                    continue
        except OSError as exc:
            return fail("列目录失败：{}".format(exc))
        return ok({"ok": True, "files": files, "truncated": len(files) >= limit})


class ReadFileTool(BaseTool):
    spec = ToolSpec(
        name="read_file",
        description=(
            "读取工作区内的文本文件（最大 2MB，可截断）。返回 file_revision，"
            "写文件时作为 expected_revision 或用于判断是否被外部修改。"
            "CAD 二进制模型只返回说明。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "maxLength": 1_000},
                "max_chars": {"type": "integer"},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        risk=ToolRisk.READ,
        **FILE_READ,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        path_text = arguments["path"]
        target = resolve(ctx.workspace_root, path_text)
        if target is None:
            return fail("路径不在工作区内：{}".format(path_text))
        if not target.is_file():
            return fail("文件不存在：{}".format(path_text))
        suffix = target.suffix.lower()
        if suffix not in TEXT_SUFFIXES and suffix != "":
            return ok(
                {
                    "ok": True,
                    "path": path_text,
                    "note": "非文本文件（{}），未读取内容。".format(suffix),
                }
            )
        try:
            if target.stat().st_size > MAX_READ:
                return fail("文件超过 2MB，拒绝读取：{}".format(path_text))
            text = target.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return fail("读取失败：{}".format(exc))
        revision = file_revision(text)
        limit = max(1_000, min(int(arguments.get("max_chars") or 20_000), 100_000))
        truncated = len(text) > limit
        note_read(
            ctx.file_revisions,
            relative_key(ctx.workspace_root, target),
            ("truncated:" + revision) if truncated else revision,
        )
        return ok(
            {
                "ok": True,
                "path": path_text,
                "content": text[:limit],
                "truncated": truncated,
                "line_count": text.count("\n") + 1,
                "total_chars": len(text),
                "file_revision": revision,
            }
        )


class SearchTextTool(BaseTool):
    spec = ToolSpec(
        name="search_text",
        description="在工作区文本文件中搜索字符串，返回文件、行号和该行内容。",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "maxLength": 500},
                "path": {"type": "string", "maxLength": 1_000},
                "max_results": {"type": "integer"},
                "case_sensitive": {"type": "boolean"},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        risk=ToolRisk.READ,
        **READ_SLOW,
    )

    def run(self, arguments: dict[str, Any], ctx: ToolContext) -> ToolResult:
        query = arguments["query"]
        target = resolve(ctx.workspace_root, arguments.get("path") or ".")
        if target is None:
            return fail("路径不在工作区内")
        if not target.exists():
            return fail("路径不存在")
        limit = max(1, min(int(arguments.get("max_results") or 50), 200))
        needle = query if arguments.get("case_sensitive") else query.lower()
        matches: list[dict[str, Any]] = []
        root = Path(ctx.workspace_root).resolve()
        candidates = [target] if target.is_file() else target.rglob("*")
        try:
            for path in candidates:
                if cancel_requested(ctx):
                    return cancelled()
                if len(matches) >= limit:
                    break
                if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
                    continue
                if path.stat().st_size > 1_000_000:
                    continue
                try:
                    lines = path.read_text(
                        encoding="utf-8", errors="replace"
                    ).splitlines()
                except OSError:
                    continue
                for number, line in enumerate(lines, 1):
                    haystack = line if arguments.get("case_sensitive") else line.lower()
                    if needle in haystack:
                        matches.append(
                            {
                                "path": str(path.relative_to(root)),
                                "line": number,
                                "text": line.strip()[:300],
                            }
                        )
                        if len(matches) >= limit:
                            break
        except OSError as exc:
            return fail("搜索失败：{}".format(exc))
        return ok(
            {"ok": True, "query": query, "matches": matches, "truncated": len(matches) >= limit}
        )


def fs_tools() -> list[BaseTool]:
    return [
        ListFilesTool(),
        ReadFileTool(),
        SearchTextTool(),
        WriteTextFileTool(),
        EditTextFileTool(),
    ]