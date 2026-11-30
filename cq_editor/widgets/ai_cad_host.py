# -*- coding: utf-8 -*-
"""Qt-side implementation of the agent's :class:`CadHost` boundary.

The controller marshals widget access to the Qt main thread and runs export
and measurement work on the CAD service lane.
Editor mutation lives in :mod:`ai_cad_host_editing`; checkpoint storage in
:mod:`ai_cad_host_checkpoints`.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ..cq_utils import export, to_compound
from ..agent.export_readback import export_cancelled, publish_verified_step
from ..agent.geometry import cancel_requested, describe_objects
from ..projects import default_workspace_path
from .ai_cad_host_checkpoints import CheckpointMixin
from .ai_cad_host_editing import EditingMixin
from .ai_cad_host_plugins import SolverPluginMixin
from .ai_cad_host_run import RunMixin
from .ai_cad_host_versions import ModelVersionMixin
from .ai_cad_host_viewport import ViewportMixin
from .ai_object_snapshot import (
    collect_shapes as collect_tree_shapes,
    get_objects as snapshot_objects,
    named_shapes as tree_named_shapes,
    selected_names as selected_tree_names,
)

_LINE_RE = re.compile(r"第\s*(\d+)\s*行")
_EXPORT_FORMATS = {"step", "stl", "brep", "gltf", "svg", "dxf", "pdf"}


class NovadesCadHost(ModelVersionMixin, ViewportMixin, CheckpointMixin, RunMixin, EditingMixin, SolverPluginMixin):
    def __init__(self, main_window):
        self.window = main_window
        # What the Agent last put into the editor, as opposed to what the last
        # successful render displayed (tracked by ``ModelVersionMixin``).
        self.last_agent_revision = ""
        self._init_model_version()
        self._checkpoint_store = None

    # ------------------------------------------------------------------
    # Widget access
    # ------------------------------------------------------------------
    def _component(self, name):
        components = getattr(self.window, "components", {}) or {}
        return components.get(name)

    @property
    def _editor(self):
        return self._component("editor")

    @property
    def _tree(self):
        return self._component("object_tree")

    @property
    def _banner(self):
        return getattr(self.window, "diagnostic_banner", None)

    # ------------------------------------------------------------------
    # Workspace
    # ------------------------------------------------------------------
    def workspace_root(self) -> str:
        # The selected workspace is the user's explicit choice; it must win
        # over the process working directory (often system32 for shortcuts).
        selected = self._selected_workspace()
        if selected:
            return selected
        editor = self._editor
        filename = getattr(editor, "filename", "") if editor is not None else ""
        if filename:
            folder = Path(filename).expanduser().resolve().parent
            if folder.is_dir():
                return str(folder)
        return str(default_workspace_path())

    def _selected_workspace(self) -> str:
        sidebar = getattr(self.window, "area_left", None)
        getter = getattr(sidebar, "selected_project_record", None)
        if not callable(getter):
            return ""
        try:
            record = getter()
            raw = str(getattr(record, "path", "") or "")
        except (AttributeError, OSError, TypeError, ValueError):
            return ""
        if not raw:
            return ""
        path = Path(raw).expanduser()
        if path.is_file():
            path = path.parent
        if path.is_dir():
            return str(path.resolve())
        return ""

    # ------------------------------------------------------------------
    # Diagnostics / objects
    # ------------------------------------------------------------------
    def get_runtime_error(self) -> dict[str, Any] | None:
        banner = self._banner
        if banner is None or not getattr(banner, "has_error", lambda: False)():
            return None
        summary, detail, _code, traceback_text = banner.error_context()
        line = 0
        match = _LINE_RE.search(detail or "")
        if match:
            line = int(match.group(1))
        return {
            "summary": summary,
            "detail": detail,
            "line": line,
            "traceback": traceback_text or "",
        }

    def get_objects(self) -> list[dict[str, Any]]:
        return snapshot_objects(self._tree)

    def geometry_input(
        self,
        names: list[str] | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """UI-thread half: validates the document and snapshots tree shapes.

        ``names`` filters by substring (case-insensitive); an unmatched filter
        is an error with the available names, not a silent empty result.
        """
        guard = self._document_guard(meta)
        if guard is not None:
            return guard
        items = tree_named_shapes(self._tree)
        if not items:
            return {
                "ok": False,
                "error": "no_objects",
                "message": "模型树中没有可检查的对象；请先成功运行脚本。",
            }
        if names:
            wanted = [str(name).strip().lower() for name in names if str(name).strip()]
            if wanted:
                selected = [
                    item
                    for item in items
                    if any(token in item["name"].lower() for token in wanted)
                ]
                if not selected:
                    return {
                        "ok": False,
                        "error": "object_not_found",
                        "message": "没有匹配的对象。",
                        "available": [item["name"] for item in items],
                    }
                items = selected
        return {
            "ok": True,
            "items": items,
            "model_version": self.model_version(),
        }

    def inspect_geometry(
        self,
        names: list[str] | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Synchronous convenience path; the dispatcher splits the phases."""
        prepared = self.geometry_input(names, meta)
        if prepared.get("ok") is False:
            return prepared
        result = describe_objects(prepared.get("items") or [])
        result["ok"] = True
        result["model_version"] = prepared.get("model_version")
        return result

    def _selected_names(self) -> list[dict[str, Any]]:
        return selected_tree_names(self._tree)

    # ------------------------------------------------------------------
    # Export / focus
    # ------------------------------------------------------------------
    def export_input(
        self,
        fmt: str,
        path: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """UI-thread half: validates the document/path and snapshots shapes."""
        guard = self._document_guard(meta)
        if guard is not None:
            return guard
        stale = self.export_version_error()
        if stale is not None:
            return stale
        fmt = str(fmt or "").lower()
        if fmt not in _EXPORT_FORMATS:
            return {"ok": False, "error": "不支持的导出格式：{}".format(fmt)}
        shapes = self._collect_shapes()
        if not shapes:
            return {"ok": False, "error": "模型树中没有可导出的对象。"}

        root = Path(
            str((meta or {}).get("workspace_id") or self.workspace_root())
        ).resolve()
        target = Path(path).expanduser() if path else Path("export.{}".format(fmt))
        if not target.is_absolute():
            target = root / target
        try:
            target = target.resolve()
            target.relative_to(root)
        except (OSError, ValueError):
            return {"ok": False, "error": "导出路径必须位于工作区内。"}
        if target.suffix and target.suffix.lower() != "." + fmt:
            return {
                "ok": False,
                "error": "路径后缀 {} 与导出格式 {} 不一致。".format(
                    target.suffix, fmt
                ),
            }
        if not target.suffix:
            target = target.with_suffix("." + fmt)
        return {
            "ok": True,
            "fmt": fmt,
            "shapes": shapes,
            "target": str(target),
            "root": str(root),
            "model_version": self.model_version(),
        }

    def finish_export(
        self, prepared: dict[str, Any], cancel: Any = None
    ) -> dict[str, Any]:
        """Service-thread half: writes the file and verifies STEP deliverables."""
        if cancel_requested(cancel):
            return export_cancelled()
        target = Path(str(prepared.get("target") or ""))
        root = Path(str(prepared.get("root") or ""))
        fmt = str(prepared.get("fmt") or "")
        shapes = list(prepared.get("shapes") or [])
        details = {
            "format": fmt,
            "path": str(target.relative_to(root)),
            "absolute_path": str(target),
            "object_count": len(shapes),
            "model_version": prepared.get("model_version"),
        }
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if fmt == "step":
                source = to_compound(shapes)
                step = publish_verified_step(
                    target, source,
                    lambda staged: export(source, fmt, str(staged), precision=0.1),
                    cancel,
                )
                return {**details, **step}
            export(shapes, fmt, str(target), precision=0.1)
            if not target.is_file():
                return {"ok": False, "error": "导出器没有生成文件。"}
            return {"ok": True, "bytes": target.stat().st_size, **details}
        except Exception as exc:  # noqa: BLE001 - report to the model
            return {"ok": False, "error": "导出失败：{}".format(exc)}

    def export_model(
        self,
        fmt: str,
        path: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Synchronous convenience path; the dispatcher splits the phases."""
        prepared = self.export_input(fmt, path, meta)
        if prepared.get("ok") is False:
            return prepared
        return self.finish_export(prepared)

    def _collect_shapes(self) -> list[Any]:
        return collect_tree_shapes(self._tree)

    def focus_line(self, line: int) -> None:
        editor = self._editor
        if editor is None:
            return
        try:
            dock = getattr(self.window, "docks", {}).get("editor")
            if dock is not None:
                dock.show()
                dock.raise_()
            editor.go_to_line(int(line))
            editor.setFocus()
        except Exception:
            pass

    def _status(self, text: str) -> None:
        try:
            update = getattr(self.window, "update_statusbar", None)
            if callable(update):
                update(text)
        except Exception:
            pass
