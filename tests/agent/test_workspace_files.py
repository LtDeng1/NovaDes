# -*- coding: utf-8 -*-
"""Workspace file protection: read state, revisions and atomic writes."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from cq_editor.agent import workspace_files
from cq_editor.agent.contracts import ToolCall, ToolContext
from cq_editor.agent.tools.registry import build_default_registry
from cq_editor.agent.workspace_files import (
    StaleFileError,
    file_revision,
    guarded_write_text,
)


class _Host:
    """Records snapshot calls; the tools only need this host method."""

    def __init__(self):
        self.snapshots = []

    def record_file_change(
        self,
        path,
        previous_content,
        existed,
        next_revision,
        tool="",
        meta=None,
        workspace_root="",
    ):
        self.snapshots.append(
            {
                "path": path,
                "previous": previous_content,
                "existed": existed,
                "next_revision": next_revision,
                "tool": tool,
                "workspace_root": workspace_root,
            }
        )
        return {"ok": True, "checkpoint": {"checkpoint_id": "chk_1"}}


def _registry():
    return build_default_registry()


def _call(name, **arguments):
    return ToolCall(id="c1", name=name, arguments=arguments)


def _context(root, host=None, states=None):
    return ToolContext(
        host or _Host(),
        str(root),
        file_revisions={} if states is None else states,
    )


def _payload(result):
    return json.loads(result.content)


def test_existing_file_requires_a_read_before_overwrite(tmp_path):
    (tmp_path / "part.py").write_text("SIZE = 1\n", encoding="utf-8")
    registry = _registry()
    context = _context(tmp_path)

    refused = registry.execute(
        _call("write_text_file", path="part.py", content="SIZE = 2\n"),
        context,
    )
    assert refused.is_error
    assert _payload(refused)["error"] == "file_not_read"
    assert (tmp_path / "part.py").read_text(encoding="utf-8") == "SIZE = 1\n"

    read = registry.execute(_call("read_file", path="part.py"), context)
    revision = _payload(read)["file_revision"]
    assert revision == file_revision("SIZE = 1\n")

    written = registry.execute(
        _call("write_text_file", path="part.py", content="SIZE = 2\n"),
        context,
    )
    payload = _payload(written)
    assert written.is_error is False
    assert payload["previous_revision"] == revision
    assert payload["file_revision"] == file_revision("SIZE = 2\n")
    assert (tmp_path / "part.py").read_text(encoding="utf-8") == "SIZE = 2\n"


def test_a_change_after_the_read_is_refused(tmp_path):
    target = tmp_path / "part.py"
    target.write_text("SIZE = 1\n", encoding="utf-8")
    registry = _registry()
    context = _context(tmp_path)
    registry.execute(_call("read_file", path="part.py"), context)

    target.write_text("SIZE = 99\n", encoding="utf-8")  # user or formatter
    refused = registry.execute(
        _call("write_text_file", path="part.py", content="SIZE = 2\n"),
        context,
    )
    assert _payload(refused)["error"] == "file_changed_since_read"
    assert target.read_text(encoding="utf-8") == "SIZE = 99\n"

    explicit = registry.execute(
        _call(
            "write_text_file",
            path="part.py",
            content="SIZE = 2\n",
            expected_revision=file_revision("SIZE = 1\n"),
        ),
        context,
    )
    assert _payload(explicit)["error"] == "stale_file_revision"
    assert target.read_text(encoding="utf-8") == "SIZE = 99\n"


def test_explicit_revision_allows_a_fresh_context(tmp_path):
    target = tmp_path / "part.py"
    target.write_text("SIZE = 1\n", encoding="utf-8")
    registry = _registry()
    revision = file_revision("SIZE = 1\n")

    result = registry.execute(
        _call(
            "write_text_file",
            path="part.py",
            content="SIZE = 2\n",
            expected_revision=revision,
        ),
        _context(tmp_path),
    )
    assert result.is_error is False
    assert target.read_text(encoding="utf-8") == "SIZE = 2\n"


def test_edit_requires_read_unique_match_and_supports_replace_all(tmp_path):
    target = tmp_path / "plate.py"
    target.write_text("Box(1)\nBox(1)\n", encoding="utf-8")
    registry = _registry()
    context = _context(tmp_path)

    refused = registry.execute(
        _call(
            "edit_text_file",
            path="plate.py",
            old_string="Box(1)",
            new_string="Box(2)",
        ),
        context,
    )
    assert _payload(refused)["error"] == "file_not_read"

    registry.execute(_call("read_file", path="plate.py"), context)
    ambiguous = registry.execute(
        _call(
            "edit_text_file",
            path="plate.py",
            old_string="Box(1)",
            new_string="Box(2)",
        ),
        context,
    )
    assert _payload(ambiguous)["error"] == "old_string_not_unique"
    assert _payload(ambiguous)["occurrences"] == 2

    missing = registry.execute(
        _call(
            "edit_text_file",
            path="plate.py",
            old_string="Cylinder(1)",
            new_string="Cylinder(2)",
        ),
        context,
    )
    assert _payload(missing)["error"] == "old_string_not_found"

    edited = registry.execute(
        _call(
            "edit_text_file",
            path="plate.py",
            old_string="Box(1)",
            new_string="Box(2)",
            replace_all=True,
        ),
        context,
    )
    payload = _payload(edited)
    assert edited.is_error is False
    assert payload["replacements"] == 2
    assert target.read_text(encoding="utf-8") == "Box(2)\nBox(2)\n"
    assert payload["file_revision"] == file_revision("Box(2)\nBox(2)\n")


def test_snapshot_is_recorded_before_every_write(tmp_path):
    target = tmp_path / "params.py"
    target.write_text("K = 1\n", encoding="utf-8")
    host = _Host()
    registry = _registry()
    context = _context(tmp_path, host)

    registry.execute(_call("read_file", path="params.py"), context)
    result = registry.execute(
        _call("write_text_file", path="params.py", content="K = 2\n"),
        context,
    )
    assert result.is_error is False
    assert len(host.snapshots) == 1
    snapshot = host.snapshots[0]
    assert snapshot["path"] == "params.py"
    assert snapshot["previous"] == "K = 1\n"
    assert snapshot["existed"] is True
    assert snapshot["next_revision"] == file_revision("K = 2\n")
    assert snapshot["tool"] == "write_text_file"


def test_atomic_replace_failure_keeps_the_old_file(tmp_path, monkeypatch):
    target = tmp_path / "part.py"
    target.write_text("SIZE = 1\n", encoding="utf-8")
    registry = _registry()
    context = _context(tmp_path)
    registry.execute(_call("read_file", path="part.py"), context)

    def refuse_replace(source, destination):
        raise OSError("disk full")

    monkeypatch.setattr(workspace_files.os, "replace", refuse_replace)
    result = registry.execute(
        _call("write_text_file", path="part.py", content="SIZE = 2\n"),
        context,
    )
    assert result.is_error
    assert "disk full" in result.content
    assert target.read_text(encoding="utf-8") == "SIZE = 1\n"
    assert list(tmp_path.glob(".novades-*.tmp")) == []


def test_guarded_write_rechecks_the_revision(tmp_path):
    target = tmp_path / "part.py"
    target.write_text("SIZE = 9\n", encoding="utf-8")
    with pytest.raises(StaleFileError):
        guarded_write_text(target, "SIZE = 2\n", file_revision("SIZE = 1\n"))
    assert target.read_text(encoding="utf-8") == "SIZE = 9\n"


def test_truncated_read_cannot_back_a_full_overwrite(tmp_path):
    target = tmp_path / "big.py"
    original = "A = 1\n" * 1_000
    target.write_text(original, encoding="utf-8")
    registry = _registry()
    context = _context(tmp_path)

    read = registry.execute(
        _call("read_file", path="big.py", max_chars=1_000), context
    )
    assert _payload(read)["truncated"] is True

    refused = registry.execute(
        _call("write_text_file", path="big.py", content="A = 2\n"), context
    )
    assert _payload(refused)["error"] == "file_read_truncated"
    assert target.read_text(encoding="utf-8") == original


def test_new_file_can_be_written_and_rewritten(tmp_path):
    registry = _registry()
    context = _context(tmp_path)

    created = registry.execute(
        _call("write_text_file", path="parts/new.py", content="X = 1\n"),
        context,
    )
    assert created.is_error is False
    rewritten = registry.execute(
        _call("write_text_file", path="parts/new.py", content="X = 2\n"),
        context,
    )
    assert rewritten.is_error is False
    assert (tmp_path / "parts" / "new.py").read_text(encoding="utf-8") == "X = 2\n"
    assert Path(tmp_path / "parts").is_dir()