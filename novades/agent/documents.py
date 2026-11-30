# -*- coding: utf-8 -*-
"""Process-local LRU cache for imported CAD documents.

A key includes the resolved path, size and mtime, so editing a STEP file in
another program invalidates the entry automatically.  Shapes are treated as
read-only by callers; the cache only avoids importing the same file twice.
"""
from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from .references import object_fingerprint

MAX_DOCUMENTS = 8
MAX_DOCUMENT_BYTES = 64 * 1024 * 1024
SUFFIXES = {".step", ".stp", ".brep", ".stl"}


class DocumentError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class CachedDocument:
    path: str
    suffix: str
    size: int
    mtime_ns: int
    key: str
    shape: Any
    fingerprint: str
    cache_hit: bool = False

    def metadata(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "format": self.suffix.lstrip("."),
            "bytes": self.size,
            "mtime_ns": self.mtime_ns,
            "cache_key": self.key,
            "fingerprint": self.fingerprint,
            "cache_hit": self.cache_hit,
        }


def import_document_shape(path: Path) -> Any:
    """Imports directly from disk, without consulting the document cache."""
    suffix = path.suffix.lower()
    if suffix not in SUFFIXES:
        raise DocumentError(
            "unsupported_document",
            "只支持 STEP/STP、BREP、STL：{}".format(path.name),
        )
    try:
        import build123d as bd
    except Exception as exc:  # noqa: BLE001 - optional CAD backend
        raise DocumentError(
            "document_backend_missing", "当前环境没有 build123d：{}".format(exc)
        ) from exc
    try:
        if suffix in (".step", ".stp"):
            shape = bd.import_step(str(path))
            if shape.wrapped is None or getattr(shape, "is_empty", False):
                raise ValueError("STEP 文件未读出任何几何。")
            return shape
        if suffix == ".brep":
            return bd.import_brep(str(path))
        return bd.import_stl(str(path))
    except Exception as exc:  # noqa: BLE001 - report the file, not a crash
        raise DocumentError(
            "document_import_failed",
            "无法导入 {}：{}".format(path.name, exc),
        ) from exc


class DocumentCache:
    def __init__(
        self,
        max_entries: int = MAX_DOCUMENTS,
        max_bytes: int = MAX_DOCUMENT_BYTES,
    ):
        self.max_entries = max(1, int(max_entries))
        self.max_bytes = max(1, int(max_bytes))
        self._items: OrderedDict[str, CachedDocument] = OrderedDict()
        self._lock = threading.RLock()
        self._hits = 0
        self._misses = 0
        self._evictions = 0

    def load(self, path: str | Path) -> CachedDocument:
        target = Path(path).expanduser().resolve()
        if not target.is_file():
            raise DocumentError(
                "document_missing", "文件不存在：{}".format(target)
            )
        suffix = target.suffix.lower()
        if suffix not in SUFFIXES:
            raise DocumentError(
                "unsupported_document",
                "只支持 STEP/STP、BREP、STL：{}".format(target.name),
            )
        try:
            stat = target.stat()
        except OSError as exc:
            raise DocumentError(
                "document_unreadable", "无法读取文件：{}".format(exc)
            ) from exc
        if stat.st_size > self.max_bytes:
            raise DocumentError(
                "document_too_large",
                "文件 {} 超过 {} 字节上限。".format(
                    target.name, self.max_bytes
                ),
            )
        key = "{}|{}|{}".format(target, stat.st_size, stat.st_mtime_ns)
        with self._lock:
            cached = self._items.get(key)
            if cached is not None:
                self._items.move_to_end(key)
                self._hits += 1
                return replace(cached, cache_hit=True)
            self._misses += 1
        shape = import_document_shape(target)
        document = CachedDocument(
            path=str(target),
            suffix=suffix,
            size=stat.st_size,
            mtime_ns=stat.st_mtime_ns,
            key=key,
            shape=shape,
            fingerprint=object_fingerprint(shape),
        )
        with self._lock:
            existing = self._items.get(key)
            if existing is not None:
                self._items.move_to_end(key)
                return replace(existing, cache_hit=True)
            self._items[key] = document
            while len(self._items) > self.max_entries:
                self._items.popitem(last=False)
                self._evictions += 1
            return document

    def invalidate(self, path: str | Path | None = None) -> int:
        with self._lock:
            if path is None:
                count = len(self._items)
                self._items.clear()
                return count
            target = str(Path(path).expanduser().resolve())
            stale = [key for key, item in self._items.items() if item.path == target]
            for key in stale:
                del self._items[key]
            return len(stale)

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "entries": len(self._items),
                "max_entries": self.max_entries,
                "hits": self._hits,
                "misses": self._misses,
                "evictions": self._evictions,
                "paths": [item.path for item in self._items.values()],
            }


DOCUMENT_CACHE = DocumentCache()


def report_document(
    path: str | Path,
    deep: bool = False,
    cancel: Any = None,
    cache: DocumentCache | None = None,
) -> dict[str, Any]:
    """Imports (or reuses) one document and returns its geometry report."""
    from .exact_report import check_objects
    from .geometry import describe_objects

    store = cache or DOCUMENT_CACHE
    try:
        document = store.load(path)
    except DocumentError as exc:
        return {"ok": False, "error": exc.code, "message": exc.message}
    item = {
        "name": Path(document.path).stem,
        "type": "Part",
        "shape": document.shape,
    }
    geometry = describe_objects([item], cancel=cancel)
    if geometry.get("cancelled"):
        return geometry
    payload = {
        "ok": True,
        **document.metadata(),
        "geometry": geometry,
        "cache": store.stats(),
    }
    if deep:
        checks = check_objects([item], ["sound", "topology"], cancel=cancel)
        if checks.get("cancelled"):
            return checks
        payload["deep"] = checks
    return payload


__all__ = [
    "CachedDocument",
    "DOCUMENT_CACHE",
    "DocumentCache",
    "DocumentError",
    "MAX_DOCUMENT_BYTES",
    "SUFFIXES",
    "import_document_shape",
    "report_document",
]
