# -*- coding: utf-8 -*-
"""``@file`` attachments selected by the user in the composer.

The composer records a picked file as an ``@token``.  Expansion runs on the
agent thread before the user message is appended to the session.  Images stay
as local paths here; :mod:`images` turns them into request-only ``image_url``
parts, so base64 never enters history or the compaction budget.

Relative tokens are confined to the workspace.  An absolute token is an
explicit user choice (the file picker can browse anywhere), so it is accepted;
the agent's file tools remain workspace-scoped either way.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote

ATTACHMENT_LIMIT = 20_000

TEXT_SUFFIXES = {
    ".py",
    ".md",
    ".txt",
    ".json",
    ".toml",
    ".yaml",
    ".yml",
    ".csv",
    ".ini",
    ".cfg",
    ".svg",
    ".dxf",
}
CAD_SUFFIXES = {".step", ".stp", ".stl", ".brep", ".gltf", ".glb"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
_SUFFIX_PATTERN = "|".join(
    sorted(
        (suffix.lstrip(".") for suffix in TEXT_SUFFIXES | CAD_SUFFIXES | IMAGE_SUFFIXES),
        key=len,
        reverse=True,
    )
)
_ATTACHMENT_RE = re.compile(
    r"(?<!\w)@(?:"
    + r'"([^"\r\n]+)"'
    + r"|'([^'\r\n]+)'"
    + r"|([^\r\n@]*?\.(?:{})(?=$|[\s,;:，。；：一-鿿]))".format(
        _SUFFIX_PATTERN
    )
    + r"|([^\s@]+))"
)
_FILE_URI_RE = re.compile(
    r"file:///[^\r\n]*?\.(?:{})(?=$|[\s,;:，。；：一-鿿])".format(
        _SUFFIX_PATTERN
    ),
    re.IGNORECASE,
)


def format_attachment_token(path: str | Path, root: str | Path) -> str:
    """Returns an ``@token`` the expander can resolve, quoting spaces."""
    file_path = Path(path).expanduser().resolve()
    try:
        text = file_path.relative_to(Path(root).expanduser().resolve()).as_posix()
    except (OSError, ValueError):
        text = file_path.as_posix()
    return _quote_path(text)


def _quote_path(path_text: str) -> str:
    if re.search(r'[\s"@]', path_text):
        return '@"{}"'.format(path_text.replace('"', "'"))
    return "@{}".format(path_text)


def _local_path(uri: str) -> str:
    """Turns a ``file:///...`` URI into a local path (percent-decoded)."""
    raw = unquote(uri)
    path = raw[len("file://") :]
    if re.match(r"^/[A-Za-z]:/", path):
        path = path[1:]
    return path


def _resolve(path_text: str, root: Path) -> Path | None:
    """Absolute paths are explicit attachments; relative ones stay inside."""
    try:
        candidate = Path(path_text).expanduser()
        if candidate.is_absolute():
            return candidate.resolve()
        candidate = (root / candidate).resolve()
        candidate.relative_to(root)
        return candidate
    except (OSError, ValueError):
        return None


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n...[已截断 {} 字符]".format(len(text) - limit)


def _read_attachment(path: Path, vision: bool = False) -> str | None:
    suffix = path.suffix.lower()
    if suffix in CAD_SUFFIXES:
        return (
            "[CAD 模型附件：{}。需要时在脚本中用 import_step/import_stl 读取；"
            "本工具不会把二进制内容放进上下文。]".format(path.name)
        )
    if suffix in IMAGE_SUFFIXES:
        if vision:
            return (
                "[图片附件：{}。已作为图像输入附加，请直接结合图中的形状、尺寸和标注"
                "回答；看不清时让用户补充文字说明。]".format(path.name)
            )
        return (
            "[图片附件：{}。当前 OpenAI 兼容接口未启用视觉输入，"
            "请让用户用文字描述图纸要点。]".format(path.name)
        )
    if suffix not in TEXT_SUFFIXES and suffix != "":
        return "[附件 {}：不支持预览该类型。]".format(path.name)
    try:
        if path.stat().st_size > 2 * 1024 * 1024:
            return "[附件 {} 超过 2MB，未读取。]".format(path.name)
        text = path.read_text(encoding="utf-8", errors="replace")
        return "### 附件 {}\n```\n{}\n```".format(
            path.name, _clip(text, ATTACHMENT_LIMIT)
        )
    except OSError as exc:
        return "[附件 {} 读取失败：{}]".format(path.name, exc)


def _token(match: re.Match[str]) -> str:
    for group in match.groups():
        if group is not None:
            return group
    return ""


def expand_attachments(
    text: str, workspace_root: str, vision: bool = False
) -> tuple[str, list[dict[str, Any]]]:
    """Replaces ``@file`` tokens with file contents or CAD/image notes.

    Accepts quoted paths, unquoted paths that contain spaces before a known
    suffix, and pasted ``file:///`` URIs.  Missing paths are left untouched so
    the user can see exactly what was not found.  When ``vision`` is true,
    images are recorded with ``kind="image"`` so the loop can attach them as
    content parts instead of inline text.
    """
    root = Path(workspace_root or ".").resolve()
    text = _FILE_URI_RE.sub(
        lambda match: _quote_path(_local_path(match.group(0))), text
    )
    seen: set[str] = set()
    attachments: list[dict[str, Any]] = []
    notes: list[str] = []

    def replace(match: re.Match[str]) -> str:
        token = _token(match)
        quoted = match.group(1) is not None or match.group(2) is not None
        clean = token if quoted else token.rstrip(".,;:，。；：")
        if not clean or clean in seen:
            return match.group(0)
        seen.add(clean)
        path = _resolve(clean, root)
        if path is None or not path.is_file():
            notes.append("[未找到附件 {}]".format(clean))
            return match.group(0)
        rendered = _read_attachment(path, vision)
        if rendered:
            kind = (
                "image"
                if vision and path.suffix.lower() in IMAGE_SUFFIXES
                else "file"
            )
            attachments.append(
                {"path": str(path), "name": path.name, "kind": kind}
            )
            return "{} {}".format(match.group(0), rendered)
        return match.group(0)

    expanded = _ATTACHMENT_RE.sub(replace, text)
    if notes:
        expanded += "\n\n" + "\n".join(notes)
    return expanded, attachments


__all__ = [
    "ATTACHMENT_LIMIT",
    "CAD_SUFFIXES",
    "IMAGE_SUFFIXES",
    "TEXT_SUFFIXES",
    "expand_attachments",
    "format_attachment_token",
]