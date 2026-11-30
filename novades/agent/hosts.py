# -*- coding: utf-8 -*-
"""CAD/UI boundary contracts used by tools.

Split from :mod:`contracts`; ``contracts`` re-exports these names so existing
``from .contracts import ToolContext`` imports keep working.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol


class ToolExecutionMode(str, Enum):
    """Where a tool runs.

    UI tools touch widgets/editor/models and must stay on the Qt main thread.
    WORKER tools do plain file I/O on the agent worker thread.  SERVICE tools
    snapshot Qt state on the UI thread, then compute/export on the dedicated
    CAD service thread.  The dispatcher reads this declaration; it never
    guesses a lane from the tool name.
    """

    UI = "ui"
    WORKER = "worker"
    SERVICE = "service"


@dataclass
class ToolContext:
    cad: "CadHost"
    workspace_root: str
    # Revision hash the model saw when it last read the editor.  Writes use it
    # as the default ``expected_revision`` so a manual edit in between is not
    # silently overwritten.
    read_revision: str = ""
    # Request identity for logs/checkpoints: session_id, run_id, call_id.
    meta: dict[str, Any] = field(default_factory=dict)
    # threading.Event-like object; long-running tools poll it to stop early.
    cancel: Any = None
    # Workspace-relative path -> file revision the model last read or wrote.
    # Shared by every tool call in a session, so a project file changed by the
    # user or another program is refused instead of blindly overwritten.
    file_revisions: dict[str, str] = field(default_factory=dict)
    # ArtifactStore-like object that saves oversized results and serves
    # ``read_artifact``.  None means the default store under the agent home.
    artifact_store: Any = None
    # Bridge that runs a host callback on the Qt main thread.  Worker/service
    # tools use it for the few UI touches they still need (checkpoints).
    ui_call: Any = None
    # CadToolService-like object that splits heavy CAD work into a UI snapshot
    # and a service-thread compute phase.
    service: Any = None
    # Runs blocking file I/O off the Qt main thread.  Worker/service lanes run
    # inline; a UI-lane tool uses it to save oversized results without stalling
    # the window.
    run_worker: Any = None


class CadHost(Protocol):
    """The CAD/UI boundary used by tools.

    UI methods run on the Qt main thread.  Implementations must return
    JSON-serialisable dictionaries; tool results are sent back to the model.
    ``expected_revision`` is a revision read earlier; a host must refuse the
    write with ``error == "stale_revision"`` when the script changed.
    ``meta`` carries ``session_id``/``run_id``/``call_id`` for checkpoints.
    Heavy CAD work is split into ``*_input`` snapshots (UI thread) and
    ``finish_export`` (service thread), so the UI is not blocked.
    """

    def get_state(self) -> dict[str, Any]: ...

    def get_code(self) -> dict[str, Any]: ...

    def write_code(
        self,
        code: str,
        summary: str = "",
        expected_revision: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]: ...

    def edit_code(
        self,
        old_string: str,
        new_string: str,
        replace_all: bool = False,
        expected_revision: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]: ...

    def run_code(
        self,
        code: str | None = None,
        expected_revision: str | None = None,
        cancel: Any = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]: ...

    def get_runtime_error(self) -> dict[str, Any] | None: ...

    def get_objects(self) -> list[dict[str, Any]]: ...

    def export_model(
        self,
        fmt: str,
        path: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]: ...

    def export_input(
        self,
        fmt: str,
        path: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]: ...

    def finish_export(
        self, prepared: dict[str, Any], cancel: Any = None
    ) -> dict[str, Any]: ...

    def workspace_root(self) -> str: ...

    def current_document(self) -> str: ...

    def inspect_geometry(
        self, names: list[str] | None = None, meta: dict[str, Any] | None = None
    ) -> dict[str, Any]: ...

    def geometry_input(
        self, names: list[str] | None = None, meta: dict[str, Any] | None = None
    ) -> dict[str, Any]: ...

    def focus_line(self, line: int) -> None: ...

    def list_checkpoints(
        self, meta: dict[str, Any] | None = None, limit: int = 20
    ) -> dict[str, Any]: ...

    def restore_checkpoint(
        self,
        checkpoint_id: str,
        meta: dict[str, Any] | None = None,
        rerun: bool = False,
        cancel: Any = None,
    ) -> dict[str, Any]: ...

    def record_file_change(
        self,
        path: str,
        previous_content: str,
        existed: bool,
        next_revision: str,
        tool: str = "",
        meta: dict[str, Any] | None = None,
        workspace_root: str = "",
    ) -> dict[str, Any]: ...