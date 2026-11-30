# -*- coding: utf-8 -*-
"""Workspace file protection: revisions, atomic writes and file snapshots.

The editor has carried a read revision and a pre-write checkpoint for a long
time; project files were still overwritten directly.  These helpers give a
workspace file the same treatment: a content revision, a read-before-write
state map, an atomic replace and a snapshot that a run checkpoint can restore.
Newline handling matches ``Path.read_text`` (universal newlines); writes use
``\\n`` so a revision computed from the read text stays stable.
"""
from __future__ import annotations

import os
import stat
import tempfile
from pathlib import Path
from typing import Any, Iterable

from .revisions import code_revision

MAX_SNAPSHOT_CHARS = 1_000_000
MAX_RESTORE_READ = 2 * 1024 * 1024
MAX_TRACKED_FILES = 500


class StaleFileError(RuntimeError):
    """The file no longer matches the revision the caller read."""

    def __init__(self, expected: str, current: str, line_count: int):
        super().__init__("file changed since it was read")
        self.expected = expected
        self.current = current
        self.line_count = line_count


def file_revision(text: str | None) -> str:
    """Same short revision shape as the editor script."""
    return code_revision(text)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def relative_key(root: str, target: Path) -> str:
    """Stable workspace-relative key used by the read-state map."""
    return target.relative_to(Path(root).resolve()).as_posix()


def resolve_relative(root: str, relative: str) -> Path | None:
    """Resolves a stored relative path and keeps it inside the workspace."""
    text = str(relative or "")
    if not text:
        return None
    try:
        candidate = Path(text)
        if candidate.is_absolute():
            return None
        root_path = Path(root or ".").resolve()
        target = (root_path / candidate).resolve()
        target.relative_to(root_path)
        return target
    except (OSError, ValueError):
        return None


def note_read(states: dict[str, str], key: str, revision: str) -> None:
    """Records a read/write and bounds the per-session map."""
    states.pop(key, None)
    states[key] = revision
    while len(states) > MAX_TRACKED_FILES:
        states.pop(next(iter(states)), None)


def _preserve_mode(path: Path, temp_name: str) -> None:
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
    except OSError:
        return
    try:
        os.chmod(temp_name, mode)
    except OSError:
        pass


def atomic_write_text(path: Path, content: str) -> None:
    """Replaces ``path`` atomically with a temp file in the same directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=".novades-", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if path.exists():
            _preserve_mode(path, temp_name)
        os.replace(temp_name, path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def guarded_write_text(path: Path, content: str, expected: str) -> str:
    """Atomically writes only while the file still matches ``expected``.

    The revision is read again immediately before the replace so a manual or
    external edit in the narrow window after the tool's own check is detected
    instead of being overwritten.
    """
    existed = path.is_file()
    current = read_text(path) if existed else ""
    current_revision = file_revision(current) if existed else ""
    if str(expected or "") != current_revision:
        raise StaleFileError(
            str(expected or ""),
            current_revision,
            current.count("\n") + 1 if current else 0,
        )
    atomic_write_text(path, content)
    return current_revision


def pre_restore_snapshots(
    root: str, files: Iterable[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Captures the current state of every file a restore is about to touch.

    ``next_revision`` is what the restore itself will produce: the saved
    content's revision when it rewrites a file, or an empty string when it
    deletes a file that did not exist before the run.
    """
    snapshots: list[dict[str, Any]] = []
    for item in files:
        if not isinstance(item, dict):
            continue
        target = resolve_relative(root, str(item.get("path") or ""))
        if target is None:
            continue
        existed = target.is_file()
        if existed:
            try:
                if target.stat().st_size > MAX_RESTORE_READ:
                    continue
            except OSError:
                continue
        content = read_text(target) if existed else ""
        snapshots.append(
            {
                "path": relative_key(root, target),
                "existed": existed,
                "content": content,
                "revision": file_revision(content) if existed else "",
                "next_revision": (
                    str(item.get("revision") or "")
                    if item.get("existed")
                    else ""
                ),
            }
        )
    return snapshots


def _restore_one(
    root: str, item: dict[str, Any]
) -> tuple[str, dict[str, Any]]:
    path_text = str(item.get("path") or "")
    target = resolve_relative(root, path_text)
    if target is None:
        return "invalid", {"path": path_text}
    previous = str(item.get("content") or "")
    previous_revision = str(item.get("revision") or "")
    next_revision = str(item.get("next_revision") or "")
    existed = target.is_file()
    if existed:
        try:
            if target.stat().st_size > MAX_RESTORE_READ:
                return "conflict", {
                    "path": path_text,
                    "reason": "file_too_large",
                    "previous_revision": previous_revision,
                    "expected_revision": next_revision,
                }
        except OSError:
            return "conflict", {
                "path": path_text,
                "reason": "read_failed",
                "previous_revision": previous_revision,
                "expected_revision": next_revision,
            }
    current = read_text(target) if existed else ""
    current_revision = file_revision(current) if existed else ""
    if existed and current_revision not in (previous_revision, next_revision):
        # The file changed after the run, or after the restore it is undoing.
        # Keep the user's version and report the conflict instead of forcing it.
        return "conflict", {
            "path": path_text,
            "current_revision": current_revision,
            "previous_revision": previous_revision,
            "expected_revision": next_revision,
        }
    if item.get("existed"):
        if existed and current == previous:
            return "unchanged", {"path": path_text}
        atomic_write_text(target, previous)
        return "restored", {"path": path_text}
    if existed:
        try:
            target.unlink()
        except OSError:
            return "conflict", {
                "path": path_text,
                "current_revision": current_revision,
                "previous_revision": previous_revision,
                "expected_revision": next_revision,
            }
        return "deleted", {"path": path_text}
    return "unchanged", {"path": path_text}


def restore_files(root: str, files: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Restores snapshots; returns restored/deleted/unchanged/conflicts."""
    result: dict[str, list[dict[str, Any]]] = {
        "restored": [],
        "deleted": [],
        "unchanged": [],
        "conflicts": [],
        "invalid": [],
    }
    keys = {
        "restored": "restored",
        "deleted": "deleted",
        "unchanged": "unchanged",
        "conflict": "conflicts",
        "invalid": "invalid",
    }
    for item in files:
        if not isinstance(item, dict):
            result["invalid"].append({"path": ""})
            continue
        kind, payload = _restore_one(root, item)
        result[keys[kind]].append(payload)
    return result


def normalized_root(root: str) -> str:
    try:
        return os.path.normcase(os.path.realpath(str(root or ".")))
    except OSError:
        return os.path.normcase(str(root or ""))