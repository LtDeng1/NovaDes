# -*- coding: utf-8 -*-
"""On-disk storage for oversized tool results ("artifacts").

A tool result larger than its declared budget is not cut into invalid text.
The complete content is written under ``~/.novades/agent/artifacts/<session>/``
and the model receives a valid JSON envelope (built in
:mod:`artifact_envelope`) with the result status, key fields, a preview and an
artifact reference.  ``read_artifact`` reads the stored content back in chunks,
so a large traceback or object list need not enter the context in full.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from pathlib import Path
from typing import Any

from .artifact_envelope import build_artifact_envelope
from .messages import new_id
from .storage import default_home
from .workspace_files import atomic_write_text

LOG = logging.getLogger(__name__)

MAX_ARTIFACT_CHARS = 20_000_000
MAX_READ_CHARS = 20_000
DEFAULT_READ_CHARS = 8_000
_SAFE_ARTIFACT = re.compile(r"^art_[A-Za-z0-9]{6,64}$")
_SAFE_SESSION = re.compile(r"[^A-Za-z0-9_-]+")

__all__ = [
    "ArtifactStore",
    "DEFAULT_READ_CHARS",
    "MAX_ARTIFACT_CHARS",
    "MAX_READ_CHARS",
    "artifact_session_key",
    "artifact_store_for",
    "build_artifact_envelope",
]


def _session_key(session_id: str) -> str:
    text = _SAFE_SESSION.sub("_", str(session_id or ""))[:96].strip("_")
    return text or "default"


def artifact_session_key(ctx: Any) -> str:
    """The store is scoped to the session that produced the result."""
    meta = getattr(ctx, "meta", None) or {}
    return _session_key(str(meta.get("session_id") or "default"))


def artifact_store_for(ctx: Any) -> "ArtifactStore":
    """Uses an injected store (tests/UI) or the default session store."""
    store = getattr(ctx, "artifact_store", None)
    return store if store is not None else ArtifactStore()


class ArtifactStore:
    def __init__(self, base_dir: Path | str | None = None):
        self.base_dir = (
            Path(base_dir).expanduser()
            if base_dir
            else default_home() / "artifacts"
        )
        self._lock = threading.Lock()

    def _folder(self, session_id: str) -> Path:
        return self.base_dir / _session_key(session_id)

    def save(self, session_id: str, tool: str, content: str) -> dict[str, Any]:
        """Writes the content and a metadata sidecar; returns the reference."""
        text = str(content or "")
        complete = len(text) <= MAX_ARTIFACT_CHARS
        stored = text if complete else text[:MAX_ARTIFACT_CHARS]
        identifier = new_id("art")
        folder = self._folder(session_id)
        path = folder / (identifier + ".txt")
        meta = {
            "version": 1,
            "id": identifier,
            "tool": str(tool or ""),
            "created_at": time.time(),
            "chars": len(text),
            "stored_chars": len(stored),
            "lines": text.count("\n") + 1 if text else 0,
            "complete": complete,
        }
        with self._lock:
            folder.mkdir(parents=True, exist_ok=True)
            atomic_write_text(path, stored)
            try:
                atomic_write_text(
                    folder / (identifier + ".json"),
                    json.dumps(meta, ensure_ascii=False),
                )
            except OSError as exc:
                # The content is readable without the sidecar; losing only the
                # tool/time metadata must not discard an otherwise saved result.
                LOG.warning("Failed to save artifact metadata: %s", exc)
        return {
            "id": identifier,
            "path": str(path),
            "chars": len(text),
            "stored_chars": len(stored),
            "lines": meta["lines"],
            "complete": complete,
        }

    def load(
        self,
        session_id: str,
        artifact_id: str,
        offset: int = 0,
        limit: int = DEFAULT_READ_CHARS,
    ) -> dict[str, Any] | None:
        """Reads one chunk; only ids from this session's folder are accepted."""
        identifier = str(artifact_id or "")
        if not _SAFE_ARTIFACT.match(identifier):
            return None
        folder = self._folder(session_id)
        path = folder / (identifier + ".txt")
        if not path.is_file():
            return None
        offset = max(0, int(offset or 0))
        limit = max(1, min(int(limit or DEFAULT_READ_CHARS), MAX_READ_CHARS))
        meta = _read_meta(folder / (identifier + ".json"))
        try:
            total = max(0, int(meta.get("stored_chars") or 0))
        except (TypeError, ValueError):
            total = 0
        try:
            if total > 0:
                chunk = _read_slice(path, offset, limit)
            else:
                # A missing/empty sidecar (older artifact or interrupted save)
                # must not make the content unreadable; the file is bounded.
                text = _read_all(path)
                total = len(text)
                chunk = text[offset : offset + limit]
        except OSError as exc:
            LOG.warning("Failed to read artifact %s: %s", identifier, exc)
            return None
        next_offset = min(total, offset + len(chunk))
        return {
            "artifact_id": identifier,
            "tool": str(meta.get("tool") or ""),
            "complete": bool(meta.get("complete", True)),
            "offset": offset,
            "next_offset": next_offset,
            "total_chars": total,
            "eof": next_offset >= total,
            "content": chunk,
        }


def _read_meta(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_all(path: Path) -> str:
    with path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def _read_slice(path: Path, offset: int, limit: int) -> str:
    with path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
        remaining = offset
        while remaining > 0:
            skipped = handle.read(min(65_536, remaining))
            if not skipped:
                return ""
            remaining -= len(skipped)
        return handle.read(limit)