# -*- coding: utf-8 -*-
"""Optional image inputs for vision-capable OpenAI-compatible providers.

The session stores only local paths.  ``attach_images`` runs on the final
request projection, after compaction, so base64 bytes never enter history,
the event log or the context budget.  Count and byte caps bound the payload
even when the user attaches a directory of large screenshots.
"""
from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

MAX_IMAGES = 4
MAX_IMAGE_BYTES = 4 * 1024 * 1024
MAX_TOTAL_BYTES = 12 * 1024 * 1024
# Comparable planning allowance across compatible endpoints. Providers can
# charge different amounts for the same image, regardless of its byte size.
PLANNING_TOKENS_PER_IMAGE = 1024
_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".gif": "image/gif",
}


def image_mime(path: str | Path) -> str:
    return _MIME.get(Path(path).suffix.lower(), "")


def load_image(path: str | Path, budget: int = MAX_IMAGE_BYTES) -> tuple[str, int]:
    """Returns ``(data_url, bytes)`` or raises ``ValueError`` with a reason."""
    file_path = Path(path).expanduser()
    mime = image_mime(file_path)
    if not mime:
        raise ValueError("不支持的图片格式：{}".format(file_path.suffix or "未知"))
    if not file_path.is_file():
        raise ValueError("图片不存在：{}".format(file_path.name))
    try:
        size = file_path.stat().st_size
    except OSError as exc:
        raise ValueError("无法读取图片：{}".format(exc)) from exc
    if size <= 0:
        raise ValueError("图片为空：{}".format(file_path.name))
    if size > max(1, int(budget)):
        raise ValueError(
            "图片 {} 超过单张 {} MB 上限。".format(
                file_path.name, round(max(1, int(budget)) / (1024 * 1024), 1)
            )
        )
    try:
        data = file_path.read_bytes()
    except OSError as exc:
        raise ValueError("无法读取图片：{}".format(exc)) from exc
    encoded = base64.b64encode(data).decode("ascii")
    return "data:{};base64,{}".format(mime, encoded), size


def attach_images(
    messages: list[dict[str, Any]], enabled: bool, image_limit: int = MAX_IMAGES
) -> tuple[list[dict[str, Any]], int, int]:
    """Consumes ``_images`` markers and, when enabled, builds content parts."""
    out: list[dict[str, Any]] = []
    count = 0
    total = 0
    skipped_budget = 0
    # Prefer current attachments when older turns already contain pictures.
    for message in reversed(messages):
        payload = dict(message)
        paths = payload.pop("_images", None) or []
        if not enabled or payload.get("role") != "user" or not paths:
            out.append(payload)
            continue
        parts: list[dict[str, Any]] = []
        text = str(payload.get("content") or "")
        if text.strip():
            parts.append({"type": "text", "text": text})
        notes: list[str] = []
        for path in paths:
            if count >= image_limit and image_limit < MAX_IMAGES:
                skipped_budget += 1
                continue
            if count >= MAX_IMAGES:
                notes.append("[最多附加 {} 张图片，其余已忽略。]".format(MAX_IMAGES))
                break
            try:
                url, size = load_image(path, min(MAX_IMAGE_BYTES, MAX_TOTAL_BYTES - total))
            except ValueError as exc:
                notes.append("[{}]".format(exc))
                continue
            count += 1
            total += size
            parts.append({"type": "image_url", "image_url": {"url": url}})
        if notes:
            parts.append({"type": "text", "text": "\n".join(notes)})
        payload["content"] = parts or text or "图片未随请求发送。"
        out.append(payload)
    out.reverse()
    return out, count, skipped_budget
