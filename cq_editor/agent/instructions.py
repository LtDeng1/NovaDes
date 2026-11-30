# -*- coding: utf-8 -*-
"""Project and user instruction files: scope, hash and change notices.

The first project file found wins (``NOVADES.md`` before
``.novades/instructions.md`` before ``AGENTS.md``); when the workspace has
none, the user-level ``~/.novades/instructions.md`` applies.  Every snapshot
carries a content hash and mtime so a run can notice that the rules changed
between two prompts and warn instead of silently reusing stale instructions.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

INSTRUCTIONS_LIMIT = 16_000
INSTRUCTION_FILES = ("NOVADES.md", ".novades/instructions.md", "AGENTS.md")
USER_INSTRUCTIONS_FILE = Path(".novades") / "instructions.md"
USER_INSTRUCTIONS_PATH = "~/.novades/instructions.md"
SCOPE_PROJECT = "project"
SCOPE_USER = "user"


def instruction_hash(text: str) -> str:
    """Short, stable digest of the *full* file, not the clipped prompt text."""
    return hashlib.sha256(
        (text or "").encode("utf-8", errors="replace")
    ).hexdigest()[:16]


def _snapshot(
    path: Path, relative: str, scope: str, limit: int
) -> dict[str, Any] | None:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        mtime = path.stat().st_mtime
    except OSError:
        return None
    truncated = len(text) > limit
    return {
        "path": relative,
        "scope": scope,
        "content": text[:limit] + ("\n...[已截断]" if truncated else ""),
        "truncated": truncated,
        "hash": instruction_hash(text),
        "mtime": mtime,
    }


def _workspace_root(workspace_root: str) -> Path | None:
    if not workspace_root:
        return None
    try:
        root = Path(workspace_root).expanduser().resolve()
    except (OSError, ValueError):
        return None
    return root if root.is_dir() else None


def _user_root(user_root: str | None) -> Path | None:
    """``None`` means the real home; an empty string disables user rules."""
    if user_root is None:
        return Path.home()
    text = str(user_root).strip()
    return Path(text).expanduser() if text else None


def load_project_instructions(
    workspace_root: str, limit: int = INSTRUCTIONS_LIMIT
) -> dict[str, Any] | None:
    """Loads the first existing instruction file inside the workspace."""
    root = _workspace_root(workspace_root)
    if root is None:
        return None
    for relative in INSTRUCTION_FILES:
        try:
            path = (root / relative).resolve()
            path.relative_to(root)
        except (OSError, ValueError):
            continue
        if not path.is_file():
            continue
        info = _snapshot(path, relative, SCOPE_PROJECT, limit)
        if info is not None:
            return info
    return None


def load_user_instructions(
    user_root: str | None = None, limit: int = INSTRUCTIONS_LIMIT
) -> dict[str, Any] | None:
    root = _user_root(user_root)
    if root is None:
        return None
    path = (root / USER_INSTRUCTIONS_FILE).expanduser()
    return _snapshot(path, USER_INSTRUCTIONS_PATH, SCOPE_USER, limit)


def load_instructions(
    workspace_root: str = "",
    user_root: str | None = None,
    limit: int = INSTRUCTIONS_LIMIT,
) -> dict[str, Any] | None:
    """Project file first, then the user file; one source of rules per run."""
    return load_project_instructions(workspace_root, limit) or (
        load_user_instructions(user_root, limit)
    )


def apply_instruction_snapshot(session: Any, info: dict[str, Any] | None) -> bool:
    """Stores the snapshot on the session; True means the rules changed."""
    previous = str(getattr(session, "instructions_hash", "") or "")
    current = str((info or {}).get("hash") or "")
    changed = bool(previous) and previous != current
    session.set_instructions(current, str((info or {}).get("path") or ""))
    return changed


__all__ = [
    "INSTRUCTIONS_LIMIT",
    "INSTRUCTION_FILES",
    "SCOPE_PROJECT",
    "SCOPE_USER",
    "USER_INSTRUCTIONS_PATH",
    "apply_instruction_snapshot",
    "instruction_hash",
    "load_instructions",
    "load_project_instructions",
    "load_user_instructions",
]