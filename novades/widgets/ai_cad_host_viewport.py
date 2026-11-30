# -*- coding: utf-8 -*-
"""Viewport capture half of :class:`NovadesCadHost`.

The OCCT view owns the screenshot primitive (``Dump``); the host only checks
the document binding, confines the target to the workspace and reports file
stats.  The tool layer decides whether the image bytes are attached to the
next model request (vision-capable models only).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

DEFAULT_VIEWPORT_FILE = "viewport.png"
CAMERAS = ("iso", "top", "front", "back", "left", "right", "bottom")
DISPLAYS = ("shaded", "wireframe", "transparent")


class ViewportMixin:
    def show_sph_frame(
        self,
        case_dir: str = "",
        frame: int = -1,
        field: str = "velocity",
        fluid_only: bool = True,
        point_size: float = 3.0,
        percentile: float = 95.0,
        clear: bool = False,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Displays one SPH particle frame as a coloured AIS point cloud.

        Runs on the Qt main thread (the tool declares the UI lane): parsing
        and cloud construction are OCP/numpy only, and display_many is the
        viewer's generic AIS slot.  The cloud is a transient review overlay;
        the next model run clears it like any other displayed object.
        """
        from ..agent.sph.common import SphError
        from ..agent.sph.frame_io import read_frame_file, read_frame_index
        from ..agent.sph.viz import frame_cloud

        root = Path(
            str((meta or {}).get("workspace_id") or self.workspace_root())
        ).resolve()
        try:
            case = Path(case_dir).expanduser()
            if not case.is_absolute():
                case = root / case
            case = case.resolve()
            case.relative_to(root)
            output, rows = read_frame_index(case)
            if not rows:
                return {
                    "ok": False,
                    "error": "no_frames",
                    "message": "算例没有输出帧（frames.csv 缺失或为空）。",
                }
            index = int(frame)
            if index < 0:
                index += len(rows)
            if not 0 <= index < len(rows):
                return {
                    "ok": False,
                    "error": "frame_out_of_range",
                    "message": "帧序号超出范围（共 {} 帧）。".format(len(rows)),
                }
            row = rows[index]
            vtk_path = (output / row["file"]).resolve()
            vtk_path.relative_to(root)
            parsed = read_frame_file(vtk_path)
            cloud, info = frame_cloud(
                parsed, field, fluid_only, point_size, percentile
            )
        except (SphError, ValueError, OSError) as exc:
            return {"ok": False, "error": "sph_frame_failed", "message": str(exc)}
        viewer = self._component("viewer")
        if viewer is None:
            return {
                "ok": False,
                "error": "no_viewport",
                "message": "当前没有可用的 3D 视口。",
            }
        if clear:
            viewer.clear()
        viewer.display_many([cloud])
        return {
            "ok": True,
            "frame": {
                "index": index,
                "step": row["step"],
                "physical_time": row["physical_time"],
                "file": row["file"],
            },
            **info,
            "model_version": self.model_version()
            if callable(getattr(self, "model_version", None))
            else None,
        }

    def capture_viewport(
        self,
        path: str = "",
        meta: dict[str, Any] | None = None,
        camera: str = "",
        display: str = "",
        fit: bool = False,
    ) -> dict[str, Any]:
        camera = str(camera or "").strip().lower()
        display = str(display or "").strip().lower()
        if camera and camera not in CAMERAS:
            return {
                "ok": False,
                "error": "invalid_camera",
                "message": "不支持的相机预设「{}」；可用：{}。".format(
                    camera, "、".join(CAMERAS)
                ),
            }
        if display and display not in DISPLAYS:
            return {
                "ok": False,
                "error": "invalid_display",
                "message": "不支持的显示模式「{}」；可用：{}。".format(
                    display, "、".join(DISPLAYS)
                ),
            }
        guard_method = getattr(self, "_document_guard", None)
        if callable(guard_method):
            guard = guard_method(meta)
            if guard is not None:
                return guard
        viewer = self._component("viewer")
        if viewer is None:
            return {
                "ok": False,
                "error": "no_viewport",
                "message": "当前没有可用的 3D 视口。",
            }
        root = Path(
            str((meta or {}).get("workspace_id") or self.workspace_root())
        ).resolve()
        target = Path(path).expanduser() if path else Path(DEFAULT_VIEWPORT_FILE)
        if not target.is_absolute():
            target = root / target
        try:
            target = target.resolve()
            target.relative_to(root)
        except (OSError, ValueError):
            return {
                "ok": False,
                "error": "path_outside_workspace",
                "message": "截图路径必须位于工作区内。",
            }
        if target.suffix.lower() != ".png":
            if target.suffix:
                return {
                    "ok": False,
                    "error": "unsupported_image_format",
                    "message": "视口截图只支持 .png 后缀。",
                }
            target = target.with_suffix(".png")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if camera:
                method = getattr(viewer, camera + "_view", None)
                if not callable(method):
                    return {
                        "ok": False,
                        "error": "camera_unavailable",
                        "message": "当前视口不支持相机预设「{}」。".format(
                            camera
                        ),
                    }
                method()
            if fit:
                fit_method = getattr(viewer, "fit", None)
                if callable(fit_method):
                    fit_method()
            if display:
                current = getattr(viewer, "_global_mode", None)
                current_name = getattr(current, "name", "").lower()
                if current_name != display:
                    method = getattr(viewer, display + "_view", None)
                    if not callable(method):
                        return {
                            "ok": False,
                            "error": "display_unavailable",
                            "message": "当前视口不支持显示模式「{}」。".format(
                                display
                            ),
                        }
                    method()
            redraw = getattr(viewer, "redraw", None)
            if callable(redraw):
                redraw()
            view = viewer._get_view()
            view.Dump(str(target))
        except Exception as exc:  # noqa: BLE001 - report to the model
            return {"ok": False, "error": "capture_failed", "message": str(exc)}
        if not target.is_file():
            return {
                "ok": False,
                "error": "capture_failed",
                "message": "视口没有生成截图文件。",
            }
        return {
            "ok": True,
            "format": "png",
            "path": target.relative_to(root).as_posix(),
            "absolute_path": str(target),
            "bytes": target.stat().st_size,
            "camera": camera or "current",
            "display": display or "current",
            "fit": bool(fit),
            "model_version": self.model_version()
            if callable(getattr(self, "model_version", None))
            else None,
        }


__all__ = ["DEFAULT_VIEWPORT_FILE", "ViewportMixin"]