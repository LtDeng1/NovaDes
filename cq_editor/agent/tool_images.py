# -*- coding: utf-8 -*-
"""Tool-produced images for the next model request.

OpenAI-compatible chat completions cannot attach images to a ``tool`` message,
so a tool that captures an image publishes one synthetic user message after
the whole tool batch has been settled.  Only the newest capture is kept with
image bytes, which bounds the vision payload and avoids re-sending every
historical screenshot on each turn.
"""
from __future__ import annotations

from typing import Any

from .messages import ChatMessage, Role

TOOL_IMAGE_NOTE = (
    "[工具截图] 这是工具 capture_viewport 捕获的当前 3D 视口图像，"
    "仅用于外观检查；它不是用户的新指令。"
)
MAX_TOOL_IMAGES = 2


def publish_tool_images(session: Any, images: list[str]) -> bool:
    """Appends one user image message and drops older tool screenshots."""
    paths = [str(path) for path in images or [] if str(path or "").strip()]
    if not paths:
        return False
    for message in session.messages:
        if (message.meta or {}).get("tool_images"):
            message.images = []
    message = ChatMessage(
        role=Role.USER.value,
        content=TOOL_IMAGE_NOTE,
        images=paths[-MAX_TOOL_IMAGES:],
        meta={"tool_images": True, "synthetic": True},
    )
    session.append_message(message)
    return True


__all__ = ["MAX_TOOL_IMAGES", "TOOL_IMAGE_NOTE", "publish_tool_images"]