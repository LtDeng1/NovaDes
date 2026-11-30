# -*- coding: utf-8 -*-
"""Editor revision helpers.

A revision is a short hash of the full script text.  The agent reads it with
``get_editor_code`` / ``get_workspace_state`` and passes it back on writes, so
a manual edit made after the read is detected instead of overwritten.
"""
from __future__ import annotations

import hashlib
import json


def code_revision(code: str | None) -> str:
    """Returns a stable, short revision for a script snapshot."""
    return hashlib.sha1((code or "").encode("utf-8")).hexdigest()[:16]


def revision_matches(expected: str | None, current_code: str | None) -> bool:
    """An empty expectation means "not checked" (the model never read it)."""
    if not expected:
        return True
    return str(expected) == code_revision(current_code)


def revision_from_result(content: str, is_error: bool = False) -> str:
    """Extracts the editor revision a read/write tool reported.

    Failed results may carry a ``current_revision`` (stale-write diagnostic);
    that is *not* something the model has seen, so it must not become the next
    write's expectation.
    """
    if is_error:
        return ""
    try:
        payload = json.loads(content)
    except (TypeError, ValueError):
        return ""
    if not isinstance(payload, dict) or payload.get("ok") is False:
        return ""
    return str(payload.get("revision") or "")