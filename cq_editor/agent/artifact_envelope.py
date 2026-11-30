# -*- coding: utf-8 -*-
"""Builds the model-facing summary for a result saved as an artifact.

The envelope keeps the result status and a bounded set of the result's own
top-level fields (measurements, revision, error, line), plus a preview and the
artifact reference.  It is always valid JSON and never exceeds the tool's
declared output budget, even at the minimum budget of 1,000 characters.
"""
from __future__ import annotations

import json
from typing import Any

MAX_PREVIEW_CHARS = 2_000
_FIELD_CHARS = 400
_FIELDS_TOTAL_CHARS = 1_500

# Envelope keys must never be overwritten by fields copied from the result.
_RESERVED = {
    "artifact",
    "artifact_error",
    "complete",
    "note",
    "ok",
    "preview",
    "result_chars",
    "status",
    "tool",
    "truncated",
}


def _dump(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, default=str)


def _small_value(value: Any, depth: int = 0) -> tuple[bool, Any]:
    """Keeps a result field small enough to summarise in the envelope.

    Two levels are enough for common shapes (an error object with a summary
    and line, a bbox with scalar edges); deeper structures become counts or
    key lists and stay readable in the full artifact.
    """
    if isinstance(value, str):
        if len(value) > _FIELD_CHARS:
            return True, value[:_FIELD_CHARS] + "…"
        return True, value
    if isinstance(value, (int, float, bool)) or value is None:
        return True, value
    if isinstance(value, list):
        scalars = all(
            isinstance(item, (str, int, float, bool)) or item is None
            for item in value
        )
        if scalars and len(value) <= 20 and len(_dump(value)) <= _FIELD_CHARS:
            return True, value
        if depth < 2 and len(value) <= 5:
            items = [_small_value(item, depth + 1) for item in value]
            if all(keep for keep, _ in items):
                candidate = [item for _, item in items]
                if len(_dump(candidate)) <= _FIELD_CHARS:
                    return True, candidate
        return True, {"count": len(value)}
    if isinstance(value, dict):
        if depth >= 2 or len(value) > 20:
            return True, {"keys": list(value)[:10]}
        out = {}
        for key, item in value.items():
            keep, small = _small_value(item, depth + 1)
            if keep:
                out[key] = small
        if len(_dump(out)) <= _FIELD_CHARS:
            return True, out
        scalars = {
            key: item
            for key, item in out.items()
            if isinstance(item, (str, int, float, bool)) or item is None
        }
        return True, (scalars if scalars else {"keys": list(value)[:10]})
    return False, None


def key_fields(content: str) -> dict[str, Any]:
    """Extracts the result's key measurements for the envelope."""
    try:
        data = json.loads(content)
    except (TypeError, ValueError, RecursionError):
        return {}
    if not isinstance(data, dict):
        return {}
    out: dict[str, Any] = {}
    used = 0
    for key, value in data.items():
        if key == "truncated":
            # The envelope's own flag means "this response was archived";
            # keep the tool's original (e.g. read_file max_chars) flag too.
            out["source_truncated"] = bool(value)
            continue
        if key in _RESERVED:
            continue
        keep, small = _small_value(value)
        if not keep:
            continue
        rendered = _dump({key: small})
        if out and used + len(rendered) > _FIELDS_TOTAL_CHARS:
            break
        out[key] = small
        used += len(rendered)
    return out


def _with_preview(
    envelope: dict[str, Any], content: str, limit: int
) -> dict[str, Any]:
    room = limit - len(_dump(envelope)) - 2
    chars = min(MAX_PREVIEW_CHARS, max(0, room))
    while chars > 0:
        envelope["preview"] = content[:chars]
        if len(_dump(envelope)) <= limit:
            return envelope
        chars = chars * 3 // 4
    envelope["preview"] = ""
    return envelope


def _minimal(base: dict[str, Any]) -> dict[str, Any]:
    artifact = base.get("artifact")
    minimal: dict[str, Any] = {
        "ok": bool(base.get("ok", False)),
        "truncated": True,
        "note": (
            "完整结果已落盘，可调用 read_artifact 读取。"
            if isinstance(artifact, dict)
            else "结果过大且完整内容保存失败。"
        ),
    }
    if isinstance(artifact, dict):
        minimal["artifact"] = {
            key: artifact.get(key)
            for key in ("id", "chars", "stored_chars", "complete")
            if artifact.get(key) is not None
        }
    if base.get("artifact_error"):
        minimal["artifact_error"] = base["artifact_error"]
    return minimal


def build_artifact_envelope(
    content: str,
    *,
    tool: str,
    is_error: bool,
    limit: int,
    artifact: dict[str, Any] | None,
    artifact_error: str = "",
) -> str:
    """Builds a JSON result that says what happened and where the rest lives."""
    content = str(content or "")
    limit = max(1_000, int(limit or 1_000))
    artifact_error = str(artifact_error or "")[:500]
    base: dict[str, Any] = {
        "ok": not is_error,
        "status": "error" if is_error else "ok",
        "tool": tool or "",
        "truncated": True,
        "result_chars": len(content),
    }
    if artifact:
        base["artifact"] = artifact
        if artifact.get("complete", True):
            saved = "完整内容已保存到本地"
        else:
            saved = "内容过大，仅保存了前 {} 字符".format(
                artifact.get("stored_chars") or 0
            )
        base["note"] = (
            "结果超过 {} 字符，{}；需要时调用 read_artifact，"
            "传入 artifact_id、offset、limit 分段读取。"
        ).format(limit, saved)
    else:
        base["artifact_error"] = artifact_error or "artifact_not_saved"
        base["note"] = (
            "结果超过 {} 字符且完整内容保存失败；以下仅为预览，"
            "请缩小请求范围或重试。"
        ).format(limit)
    envelope = dict(base)
    envelope.update(key_fields(content))
    envelope["preview"] = ""
    while len(_dump(envelope)) > limit and len(envelope) > len(base):
        key = next(
            (item for item in reversed(list(envelope)) if item not in base),
            None,
        )
        if key is None:
            break
        envelope.pop(key, None)
    envelope = _with_preview(envelope, content, limit)
    if len(_dump(envelope)) <= limit:
        return _dump(envelope)
    return _dump(_minimal(base))