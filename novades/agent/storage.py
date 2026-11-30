# -*- coding: utf-8 -*-
"""JSON session storage for the NovaDes agent.

Files live under ``~/.novades/agent/sessions`` (overridable through the
``NOVADES_AGENT_HOME`` environment variable).  Writes are atomic and session
files are kept private on POSIX systems.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
from pathlib import Path
from typing import Any

from .session import AgentSession

LOG = logging.getLogger(__name__)
# Saves and loads across separate SessionStore instances share one lock: on
# Windows a read that lands while os.replace() swaps the file can fail with a
# sharing violation even though the path stays valid.
_STORE_LOCK = threading.RLock()
_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")
_UNTITLED = {"", "untitled", "__untitled__", "__new__"}


def default_home() -> Path:
    override = os.environ.get("NOVADES_AGENT_HOME")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".novades" / "agent"


def document_key(value: str | None) -> str:
    """Normalized identity for a document (path case/separators ignored)."""
    raw = str(value or "").strip()
    if raw.lower() in _UNTITLED:
        return "untitled"
    try:
        return os.path.normcase(os.path.abspath(os.path.expanduser(raw)))
    except (OSError, ValueError):
        return raw


def workspace_key(value: str | None) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        return os.path.normcase(os.path.abspath(os.path.expanduser(raw)))
    except (OSError, ValueError):
        return raw


def same_document(left: str | None, right: str | None) -> bool:
    return document_key(left) == document_key(right)


class SessionStore:
    def __init__(self, base_dir: Path | str | None = None):
        self.base_dir = Path(base_dir).expanduser() if base_dir else default_home()
        self.sessions_dir = self.base_dir / "sessions"
        # The worker saves run results while the UI thread persists queue
        # changes; serialise writes so two temp files never interleave.
        self._lock = _STORE_LOCK

    def _path(self, session_id: str) -> Path | None:
        if not _SAFE_ID.match(session_id or ""):
            return None
        return self.sessions_dir / "{}.json".format(session_id)

    def save(self, session: AgentSession, include_events: bool = True) -> Path | None:
        path = self._path(session.session_id)
        if path is None:
            LOG.warning("Refusing to save session with unsafe id")
            return None
        with self._lock:
            try:
                self.sessions_dir.mkdir(parents=True, exist_ok=True)
                payload = session.to_dict()
                if not include_events:
                    # Incremental saves include messages/plan/run state only;
                    # the event log can be megabytes and is not used to
                    # restore the conversation.  The final save of the run
                    # includes it.
                    payload["events"] = []
                temp = path.with_suffix(".json.tmp")
                temp.write_text(
                    json.dumps(payload, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                os.replace(temp, path)
                try:
                    path.chmod(0o600)
                except OSError:
                    pass
                return path
            except OSError as exc:
                LOG.warning("Failed to save agent session: %s", exc)
                return None

    def load(self, session_id: str) -> AgentSession | None:
        with _STORE_LOCK:
            path = self._path(session_id)
            if path is None or not path.is_file():
                return None
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                return AgentSession.from_dict(payload)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                LOG.warning("Failed to load agent session %s: %s", session_id, exc)
                return None

    def latest_for(
        self, workspace: str, document: str = ""
    ) -> AgentSession | None:
        """Newest session bound to the same workspace and target document.

        This is the isolation boundary from readagent.md item 6: restoring the
        global newest session would attach another document's history (and its
        tool results) to the file the user has open.
        """
        want_workspace = workspace_key(workspace)
        want_document = document_key(document)
        for path in self._recent_paths():
            session = self.load(path.stem)
            if session is None:
                continue
            if workspace_key(session.workspace) != want_workspace:
                continue
            if document_key(session.target_document) != want_document:
                continue
            return session
        return None

    def latest(self) -> AgentSession | None:
        for path in self._recent_paths():
            session = self.load(path.stem)
            if session is not None:
                return session
        return None

    def _recent_paths(self) -> list[Path]:
        if not self.sessions_dir.is_dir():
            return []
        try:
            files = list(self.sessions_dir.glob("*.json"))
            return sorted(files, key=lambda item: item.stat().st_mtime, reverse=True)
        except OSError:
            return []

    def list_sessions(
        self, limit: int = 20, workspace: str | None = None, document: str | None = None
    ) -> list[dict[str, Any]]:
        """Lists summaries, optionally filtered to one workspace/document."""
        summaries: list[dict[str, Any]] = []
        for path in self._recent_paths():
            if len(summaries) >= max(1, limit):
                break
            session = self.load(path.stem)
            if session is None:
                continue
            if workspace is not None and (
                workspace_key(session.workspace) != workspace_key(workspace)
            ):
                continue
            if document is not None and (
                document_key(session.target_document) != document_key(document)
            ):
                continue
            summaries.append(session.summary())
        return summaries

    def delete(self, session_id: str) -> bool:
        path = self._path(session_id)
        if path is None or not path.is_file():
            return False
        try:
            path.unlink()
            return True
        except OSError as exc:
            LOG.warning("Failed to delete agent session: %s", exc)
            return False
