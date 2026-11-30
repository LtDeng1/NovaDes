# -*- coding: utf-8 -*-
"""Imported-document cache and inspection (P3)."""
from __future__ import annotations

import json
import os
from pathlib import Path

from build123d import Box, export_brep

from cq_editor.agent.contracts import ToolContext
from cq_editor.agent.documents import (
    DocumentCache,
    DocumentError,
    report_document,
)
from cq_editor.agent.tools.documents import InspectDocumentTool


def _brep(path: Path, size: tuple[float, float, float] = (10, 20, 30)) -> Path:
    export_brep(Box(*size), str(path))
    return path


def test_cache_hits_and_reuses_the_imported_shape(tmp_path):
    path = _brep(tmp_path / "part.brep")
    cache = DocumentCache()

    first = cache.load(path)
    second = cache.load(path)

    assert first.cache_hit is False
    assert second.cache_hit is True
    assert second.shape is first.shape
    assert second.key == first.key
    assert cache.stats()["hits"] == 1
    assert cache.stats()["misses"] == 1


def test_cache_invalidates_on_mtime_or_replacement(tmp_path):
    path = _brep(tmp_path / "part.brep", (10, 20, 30))
    cache = DocumentCache()
    first = cache.load(path)

    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
    second = cache.load(path)
    assert second.cache_hit is False
    assert second.key != first.key

    _brep(path, (20, 20, 30))
    # Windows can keep the same mtime when a same-sized BREP is replaced;
    # the cache contract invalidates on a size or mtime change, so make the
    # replacement observable instead of depending on filesystem timing.
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000_000))
    third = cache.load(path)
    assert third.cache_hit is False
    assert third.fingerprint != first.fingerprint


def test_cache_is_lru_bounded_and_invalidatable(tmp_path):
    paths = [
        _brep(tmp_path / "a.brep", (10, 10, 10)),
        _brep(tmp_path / "b.brep", (20, 10, 10)),
        _brep(tmp_path / "c.brep", (30, 10, 10)),
    ]
    cache = DocumentCache(max_entries=2)
    for path in paths:
        cache.load(path)

    stats = cache.stats()
    assert stats["entries"] == 2
    assert stats["evictions"] == 1
    assert str(paths[0].resolve()) not in stats["paths"]
    assert cache.invalidate(paths[2]) == 1
    assert cache.stats()["entries"] == 1
    assert cache.invalidate() == 1
    assert cache.stats()["entries"] == 0


def test_cache_reports_missing_unsupported_and_oversized_files(tmp_path):
    cache = DocumentCache(max_bytes=10)

    with_error = [
        (tmp_path / "missing.brep", "document_missing"),
        (tmp_path / "part.txt", "unsupported_document"),
        (tmp_path / "big.brep", "document_too_large"),
    ]
    (tmp_path / "part.txt").write_text("x", encoding="utf-8")
    (tmp_path / "big.brep").write_bytes(b"x" * 11)
    for path, code in with_error:
        try:
            cache.load(path)
        except DocumentError as exc:
            assert exc.code == code
        else:
            raise AssertionError("expected {}".format(code))


def test_report_document_measures_and_marks_cache_hits(tmp_path):
    path = _brep(tmp_path / "part.brep")
    cache = DocumentCache()

    first = report_document(path, deep=True, cache=cache)
    second = report_document(path, cache=cache)

    assert first["ok"] is True
    assert first["cache_hit"] is False
    assert first["geometry"]["totals"]["bbox_size"] == [10.0, 20.0, 30.0]
    assert first["geometry"]["totals"]["volume"] == 6000.0
    assert first["deep"]["summary"]["unsound"] == []
    assert second["cache_hit"] is True
    assert second["cache"]["hits"] == 1


def test_inspect_document_tool_confines_paths_and_uses_the_service(tmp_path):
    path = _brep(tmp_path / "part.brep")

    class Service:
        def __init__(self):
            self.path = None
            self.deep = None

        def inspect_document(self, host, target, deep, meta, cancel):
            self.path = target
            self.deep = deep
            return {"ok": True, "path": target, "deep": deep}

    service = Service()
    context = ToolContext(
        object(),
        str(tmp_path),
        service=service,
        meta={"workspace_id": str(tmp_path)},
    )
    result = InspectDocumentTool().run({"path": "part.brep", "deep": True}, context)
    assert result.is_error is False
    assert service.path == str(path.resolve())
    assert service.deep is True

    outside = InspectDocumentTool().run({"path": "../outside.brep"}, context)
    assert outside.is_error is True
    assert json.loads(outside.content)["error"] == "path_outside_workspace"

    missing = InspectDocumentTool().run({"path": "missing.brep"}, context)
    assert missing.is_error is True
    assert json.loads(missing.content)["error"] == "document_missing"


def test_inspect_document_tool_runs_without_the_service(tmp_path):
    _brep(tmp_path / "part.brep")
    result = InspectDocumentTool().run(
        {"path": "part.brep"},
        ToolContext(object(), str(tmp_path), meta={"workspace_id": str(tmp_path)}),
    )
    data = json.loads(result.content)
    assert result.is_error is False
    assert data["ok"] is True
    assert data["format"] == "brep"
    assert data["geometry"]["totals"]["solid_count"] == 1
    assert Path(data["cache_key"].split("|")[0]).name == "part.brep"