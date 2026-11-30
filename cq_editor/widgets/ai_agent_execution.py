# -*- coding: utf-8 -*-
"""Execution service for heavy CAD tool work.

The Qt main thread only snapshots the model tree (plain shape references) and
validates the export path; metric computation and the file write then run on
the tool service thread with the same ToolContext identity, cancellation event
and logging.  Keeping the split here lets the CAD tools stay small.
"""
from __future__ import annotations

from typing import Any, Callable

from ..agent.dfm import check_dfm as run_dfm
from ..agent.acceptance_measure import measure_for_acceptance
from ..agent.documents import report_document
from ..agent.drawing import export_prepared_drawing
from ..agent.fea import analyze_fea
from ..agent.geometry_check_process import run_geometry_check_process
from ..agent.geometry import cancel_requested, describe_objects
from ..agent.model_version import reference_version_error
from ..agent.references import object_references

# Kept as a module-level name for callers and tests that replace the FEA
# entry point; it now dispatches beam and full-part studies.
analyze_cantilever = analyze_fea


def _error(data: Any, fallback: str) -> dict[str, Any]:
    if isinstance(data, dict):
        return data
    return {"ok": False, "error": fallback, "detail": str(data or "")}


def _solver_plugins(host: Any) -> list[dict[str, Any]]:
    provider = getattr(host, "fea_solver_plugins", None)
    if not callable(provider):
        return []
    try:
        records = provider()
    except Exception:  # noqa: BLE001 - fall back to env/PATH discovery
        return []
    return [item for item in records or [] if isinstance(item, dict)]


class CadToolService:
    def __init__(self, ui_call: Callable[..., Any]):
        self.ui_call = ui_call

    def inspect_geometry(
        self,
        host: Any,
        names: list[str] | None,
        meta: dict[str, Any] | None,
        cancel: Any = None,
    ) -> dict[str, Any]:
        prepared = self.ui_call(lambda: host.geometry_input(names, meta))
        if not isinstance(prepared, dict) or prepared.get("ok") is False:
            return _error(prepared, "geometry_input_failed")
        result = describe_objects(prepared.get("items") or [], cancel=cancel)
        result["ok"] = not bool(result.get("cancelled"))
        result["model_version"] = prepared.get("model_version")
        return result

    def check_geometry(
        self,
        host: Any,
        names: list[str] | None,
        meta: dict[str, Any] | None,
        checks: list[str],
        cancel: Any = None,
    ) -> dict[str, Any]:
        prepared = self.ui_call(lambda: host.geometry_input(names, meta))
        if not isinstance(prepared, dict) or prepared.get("ok") is False:
            return _error(prepared, "geometry_input_failed")
        # BOP checks can hold the GIL for minutes on some valid solids; run
        # them in a killable child process instead of the service thread.
        result = run_geometry_check_process(
            prepared.get("items") or [], checks, cancel=cancel
        )
        result["model_version"] = prepared.get("model_version")
        return result

    def check_dfm(
        self,
        host: Any,
        names: list[str] | None,
        meta: dict[str, Any] | None,
        process: str,
        options: dict[str, Any],
        cancel: Any = None,
    ) -> dict[str, Any]:
        prepared = self.ui_call(lambda: host.geometry_input(names, meta))
        if not isinstance(prepared, dict) or prepared.get("ok") is False:
            return _error(prepared, "geometry_input_failed")
        result = run_dfm(
            prepared.get("items") or [], process, options, cancel=cancel
        )
        result["ok"] = not bool(result.get("cancelled"))
        result["model_version"] = prepared.get("model_version")
        return result

    def measure_acceptance(
        self,
        host: Any,
        names: list[str] | None,
        meta: dict[str, Any] | None,
        wall: bool,
        pairs: list[list[str]],
        cancel: Any = None,
        wall_objects: list[str] | None = None,
    ) -> dict[str, Any]:
        """Wall/clearance measurements for extended acceptance criteria."""
        prepared = self.ui_call(lambda: host.geometry_input(names, meta))
        if not isinstance(prepared, dict) or prepared.get("ok") is False:
            return _error(prepared, "geometry_input_failed")
        return measure_for_acceptance(
            prepared.get("items") or [], wall, pairs, cancel, wall_objects
        )

    def export_model(
        self,
        host: Any,
        fmt: str,
        path: str | None,
        meta: dict[str, Any] | None,
        cancel: Any = None,
    ) -> dict[str, Any]:
        prepared = self.ui_call(lambda: host.export_input(fmt, path, meta))
        if not isinstance(prepared, dict) or prepared.get("ok") is False:
            return _error(prepared, "export_input_failed")
        return host.finish_export(prepared, cancel)

    def export_drawing(
        self,
        host: Any,
        options: dict[str, Any],
        meta: dict[str, Any] | None,
        cancel: Any = None,
    ) -> dict[str, Any]:
        prepared = self.ui_call(
            lambda: host.export_input("pdf", options.get("path"), meta)
        )
        if not isinstance(prepared, dict) or prepared.get("ok") is False:
            return _error(prepared, "export_input_failed")
        return export_prepared_drawing(prepared, options, cancel)

    def inspect_document(
        self,
        host: Any,
        path: str,
        deep: bool,
        meta: dict[str, Any] | None,
        cancel: Any = None,
    ) -> dict[str, Any]:
        if cancel_requested(cancel):
            return {
                "ok": False,
                "cancelled": True,
                "error": "cancelled",
            }
        return report_document(path, deep, cancel)

    def list_references(
        self,
        host: Any,
        names: list[str] | None,
        faces: bool,
        max_faces: int,
        meta: dict[str, Any] | None,
        cancel: Any = None,
    ) -> dict[str, Any]:
        prepared = self.ui_call(lambda: host.geometry_input(names, meta))
        if not isinstance(prepared, dict) or prepared.get("ok") is False:
            return _error(prepared, "geometry_input_failed")
        if cancel_requested(cancel):
            return {"ok": False, "cancelled": True, "error": "cancelled"}
        refs = object_references(
            prepared.get("items") or [],
            max_faces=max_faces if faces else 0,
        )
        return {
            "ok": True,
            "objects": [ref.as_dict(include_faces=faces) for ref in refs],
            "model_version": prepared.get("model_version"),
        }

    def run_fea(
        self,
        host: Any,
        options: dict[str, Any],
        meta: dict[str, Any] | None,
        cancel: Any = None,
    ) -> dict[str, Any]:
        names = [options["part"]] if options.get("part") else None
        prepared = self.ui_call(lambda: host.geometry_input(names, meta))
        if not isinstance(prepared, dict) or prepared.get("ok") is False:
            return _error(prepared, "geometry_input_failed")
        mismatch = reference_version_error(
            prepared.get("model_version"), options.get("expected_model_revision", "")
        )
        if mismatch:
            return mismatch
        workspace_id = str((meta or {}).get("workspace_id") or "")
        if not workspace_id:
            try:
                workspace_id = str(self.ui_call(host.workspace_root) or "")
            except Exception:  # noqa: BLE001 - an empty root is reported below
                workspace_id = ""
        if not workspace_id:
            return {
                "ok": False,
                "error": "workspace_unknown",
                "message": "无法确定工作区，不能写入 FEA 输入文件。",
            }
        plugins = self.ui_call(lambda: _solver_plugins(host))
        options = dict(options)
        if plugins:
            options["plugin_solvers"] = plugins
        result = analyze_cantilever(
            prepared.get("items") or [],
            options,
            workspace_id,
            cancel,
        )
        result["model_version"] = prepared.get("model_version")
        return result


__all__ = ["CadToolService"]