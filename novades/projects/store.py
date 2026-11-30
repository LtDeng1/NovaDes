# -*- coding: utf-8 -*-
"""JSON persistence for workspace projects (``~/.novades/projects.json``).

A project is a local folder or file the user works with.  A fresh install
gets exactly one default project: the current workspace folder.  Added
workspaces/files are deduplicated by absolute path and survive restarts.
"""

from __future__ import annotations

import json
import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

LOG = logging.getLogger(__name__)

KIND_WORKSPACE = "workspace"
KIND_FOLDER = "folder"
KIND_FILE = "file"


def _is_system_path(path) -> bool:
    """True for C:\\Windows\\... (and POSIX system roots) launch folders."""
    try:
        target = os.path.normcase(os.path.realpath(str(Path(path).expanduser())))
    except (OSError, ValueError):
        return False
    roots = []
    if os.name == "nt":
        roots.append(os.environ.get("SystemRoot", r"C:\Windows"))
        roots.extend(
            value
            for value in (
                os.environ.get("ProgramFiles"),
                os.environ.get("ProgramFiles(x86)"),
            )
            if value
        )
    else:
        roots.extend(["/usr", "/bin", "/sbin", "/etc", "/System"])
    for root in roots:
        try:
            root_path = os.path.normcase(os.path.realpath(root))
            if os.path.commonpath([target, root_path]) == root_path:
                return True
        except (OSError, ValueError):
            continue
    return False


def default_workspace_path(cwd=None, home=None) -> Path:
    """Returns a user-writable workspace, never a system launch folder.

    A shortcut can start the app with ``C:\\WINDOWS\\system32`` as its working
    directory; that must not become the first workspace or the agent root.
    """
    override = os.environ.get("NOVADES_WORKSPACE")
    if override:
        return Path(override).expanduser()
    current = Path(cwd) if cwd is not None else Path.cwd()
    if current.is_dir() and not _is_system_path(current):
        return current
    base = Path(home) if home is not None else Path.home()
    documents = base / "Documents"
    return documents if documents.is_dir() else base


def default_projects_path():
    override = os.environ.get("NOVADES_PROJECTS_PATH")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".novades" / "projects.json"


def _normalize(path):
    text = str(path or "").strip()
    if not text:
        return ""
    return os.path.normcase(os.path.abspath(os.path.expanduser(text)))


@dataclass
class ProjectRecord:
    project_id: str = field(
        default_factory=lambda: "proj_{}".format(uuid.uuid4().hex[:12])
    )
    name: str = ""
    path: str = ""
    kind: str = KIND_FOLDER
    created_at: float = field(default_factory=time.time)

    def to_dict(self):
        return {
            "project_id": self.project_id,
            "name": self.name,
            "path": self.path,
            "kind": self.kind,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, payload):
        if not isinstance(payload, dict) or not payload.get("project_id"):
            return None
        return cls(
            project_id=str(payload["project_id"]),
            name=str(payload.get("name") or ""),
            path=str(payload.get("path") or ""),
            kind=str(payload.get("kind") or KIND_FOLDER),
            created_at=float(payload.get("created_at") or time.time()),
        )


class ProjectStore:
    def __init__(self, path=None):
        self.path = Path(path).expanduser() if path else default_projects_path()
        self.projects = []
        self.active_id = ""
        self.is_new = not self.path.is_file()
        self.load()

    # ------------------------------------------------------------------
    # Disk
    # ------------------------------------------------------------------
    def load(self):
        if not self.path.is_file():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            LOG.warning("Failed to load projects: %s", exc)
            self.is_new = True
            return
        if not isinstance(payload, dict):
            LOG.warning("Failed to load projects: unexpected payload")
            self.is_new = True
            return
        records = []
        for item in payload.get("projects") or []:
            record = ProjectRecord.from_dict(item)
            if record is not None:
                records.append(record)
        self.projects = records
        self.active_id = str(payload.get("active_project_id") or "")
        if self.active_id and self.get(self.active_id) is None:
            self.active_id = ""

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "version": 1,
                "projects": [record.to_dict() for record in self.projects],
                "active_project_id": self.active_id,
            }
            temp = self.path.with_suffix(self.path.suffix + ".tmp")
            temp.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            os.replace(temp, self.path)
            try:
                self.path.chmod(0o600)
            except OSError:
                pass
            self.is_new = False
            return True
        except OSError as exc:
            LOG.warning("Failed to save projects: %s", exc)
            return False

    # ------------------------------------------------------------------
    # Records
    # ------------------------------------------------------------------
    def get(self, project_id):
        if not project_id:
            return None
        return next((p for p in self.projects if p.project_id == project_id), None)

    def find_by_path(self, path):
        key = _normalize(path)
        if not key:
            return None
        return next(
            (p for p in self.projects if _normalize(p.path) == key), None
        )

    def create(self, name, path="", kind=KIND_FOLDER):
        existing = self.find_by_path(path)
        if existing is not None:
            return existing
        record = ProjectRecord(name=name or Path(path).name, path=str(path), kind=kind)
        self.projects.append(record)
        self.save()
        return record

    def ensure_default(self, path):
        """Seeds the workspace project on a fresh install."""
        if self.projects:
            return self.projects[0]
        folder = Path(path)
        record = self.create(folder.name or "NovaDes", str(folder), KIND_WORKSPACE)
        self.active_id = record.project_id
        self.save()
        return record

    def set_active(self, project_id, save=True):
        """Remembers the workspace the user selected."""
        record = self.get(project_id)
        if record is None:
            return None
        self.active_id = record.project_id
        if save:
            self.save()
        return record

    def active(self):
        """The selected workspace, falling back to a usable recent one.

        Configs written before ``active_project_id`` existed have no active
        choice.  Prefer the newest non-system workspace so a stale
        ``C:\\WINDOWS\\system32`` entry added from a shortcut is not reopened.
        """
        selected = self.get(self.active_id)
        if selected is not None:
            return selected
        workspaces = [p for p in self.projects if p.kind == KIND_WORKSPACE]
        usable = [p for p in workspaces if not _is_system_path(p.path)]
        if usable:
            return max(usable, key=lambda p: p.created_at)
        return self.default()

    def ensure_active(self):
        """Persists the active fallback once, migrating older project files."""
        record = self.active()
        if record is not None and self.active_id != record.project_id:
            self.active_id = record.project_id
            self.save()
        return record

    def remove(self, project_id):
        record = self.get(project_id)
        if record is None:
            return False
        self.projects.remove(record)
        if self.active_id == record.project_id:
            self.active_id = ""
        self.save()
        return True

    def default(self):
        workspace = next(
            (p for p in self.projects if p.kind == KIND_WORKSPACE), None
        )
        return workspace or (self.projects[0] if self.projects else None)
