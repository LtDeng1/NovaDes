# -*- coding: utf-8 -*-
"""Export and snapshot half of the eval CAD host."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from cq_editor.agent.geometry import cancel_requested
from cq_editor.agent.model_version import export_version_error

from .agent_snapshot import render_snapshot

_FORMATS = {"step", "stl", "brep", "gltf", "svg", "dxf", "pdf"}


class HostIoMixin:
    def _target(self, path: str | None, fmt: str) -> tuple[Path | None, str]:
        root = Path(self.workspace).resolve()
        target = Path(path).expanduser() if path else Path("export." + fmt)
        if not target.is_absolute():
            target = root / target
        try:
            target = target.resolve()
            target.relative_to(root)
        except (OSError, ValueError):
            return None, "导出路径必须位于工作区内。"
        if target.suffix and target.suffix.lower() != "." + fmt:
            return None, "路径后缀与导出格式不一致。"
        if not target.suffix:
            target = target.with_suffix("." + fmt)
        return target, ""

    def export_input(
        self,
        fmt: str,
        path: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Snapshot half; mirrors the Qt host so drawing export also works."""
        stale = export_version_error(self.model_version())
        if stale:
            return stale
        fmt = str(fmt or "").lower()
        if fmt not in _FORMATS:
            return {"ok": False, "error": "不支持的导出格式：{}".format(fmt)}
        if not self.items:
            return {"ok": False, "error": "no_objects", "message": "没有可导出的对象。"}
        target, error = self._target(path, fmt)
        if target is None:
            return {"ok": False, "error": error}
        return {
            "ok": True,
            "fmt": fmt,
            "shapes": [item["shape"] for item in self.items],
            "target": str(target),
            "root": self.workspace,
            "model_version": self.model_version(),
        }

    def finish_export(
        self, prepared: dict[str, Any], cancel: Any = None
    ) -> dict[str, Any]:
        if cancel_requested(cancel):
            return {
                "ok": False,
                "cancelled": True,
                "error": "cancelled",
                "message": "导出已取消。",
            }
        target = Path(str(prepared.get("target") or ""))
        root = Path(str(prepared.get("root") or ""))
        fmt = str(prepared.get("fmt") or "")
        shapes = list(prepared.get("shapes") or [])
        try:
            from cq_editor.cq_export import export

            target.parent.mkdir(parents=True, exist_ok=True)
            export(shapes, fmt, str(target))
        except Exception as exc:  # noqa: BLE001 - report to the model
            return {"ok": False, "error": "导出失败：{}".format(exc)}
        if not target.is_file():
            return {"ok": False, "error": "导出器没有生成文件。"}
        return {
            "ok": True,
            "format": fmt,
            "path": str(target.relative_to(root)),
            "absolute_path": str(target),
            "bytes": target.stat().st_size,
            "object_count": len(shapes),
            "model_version": prepared.get("model_version"),
        }

    def export_model(
        self,
        fmt: str,
        path: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        prepared = self.export_input(fmt, path, meta)
        if prepared.get("ok") is False:
            return prepared
        return self.finish_export(prepared)

    def capture_viewport(
        self,
        path: str = "",
        meta: dict[str, Any] | None = None,
        camera: str = "",
        display: str = "",
        fit: bool = False,
    ) -> dict[str, Any]:
        target, error = self._target(path or "viewport.png", "png")
        if target is None:
            return {"ok": False, "error": error}
        outcome = render_snapshot(
            [item["shape"] for item in self.items], target, camera=camera or "iso"
        )
        if not outcome.get("ok"):
            return outcome
        self.snapshots.append(str(target))
        outcome.update(
            {
                "path": str(target.relative_to(Path(self.workspace))),
                "fit": bool(fit),
                "requested_display": display or "wireframe",
                "model_version": self.model_version(),
            }
        )
        return outcome


__all__ = ["HostIoMixin"]