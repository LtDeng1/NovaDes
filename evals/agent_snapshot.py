# -*- coding: utf-8 -*-
"""Headless viewport snapshots for the agent eval host.

The real application screenshots the OCCT Qt view.  The eval host is headless,
so it projects the imported BREP shapes to SVG and rasterises that SVG with
Qt.  It is a wireframe projection, not a shaded viewport; the result records
that distinction instead of pretending to be the interactive canvas.
"""
from __future__ import annotations

import tempfile
import warnings
from pathlib import Path
from typing import Any

import build123d as bd


def _camera_shapes(shapes: list[Any], camera: str) -> list[Any]:
    camera = str(camera or "iso").lower()
    if camera == "top":
        return list(shapes)
    if camera == "bottom":
        return [shape.rotate(bd.Axis.X, 180) for shape in shapes]
    if camera == "front":
        return [shape.rotate(bd.Axis.X, -90) for shape in shapes]
    if camera == "back":
        return [shape.rotate(bd.Axis.X, 90) for shape in shapes]
    if camera == "left":
        return [shape.rotate(bd.Axis.Y, -90) for shape in shapes]
    if camera == "right":
        return [shape.rotate(bd.Axis.Y, 90) for shape in shapes]
    # Isometric-ish: tilt, then turn so three faces are visible.
    return [shape.rotate(bd.Axis.X, -60).rotate(bd.Axis.Z, 45) for shape in shapes]


def render_snapshot(
    shapes: list[Any],
    target: str | Path,
    camera: str = "iso",
    size: tuple[int, int] = (900, 650),
) -> dict[str, Any]:
    """Writes one PNG; returns a JSON-ready outcome (never raises)."""
    if not shapes:
        return {"ok": False, "error": "no_objects", "message": "没有可截图的模型。"}
    target = Path(target)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="novades-snapshot-") as folder:
            svg = Path(folder) / "view.svg"
            exporter = bd.ExportSVG(unit=bd.Unit.MM)
            with warnings.catch_warnings():
                # SVG is a 2D projection; build123d warns for each 3D edge by
                # design.  The rendered wireframe is still what we want.
                warnings.filterwarnings(
                    "ignore", message=".*non-planar.*", category=UserWarning
                )
                for shape in _camera_shapes(shapes, camera):
                    exporter.add_shape(shape)
                exporter.write(str(svg))
            _rasterise(svg, target, size)
    except Exception as exc:  # noqa: BLE001 - reported to the caller
        return {"ok": False, "error": "snapshot_failed", "message": str(exc)}
    if not target.is_file() or target.stat().st_size == 0:
        return {"ok": False, "error": "snapshot_failed", "message": "没有生成图片。"}
    return {
        "ok": True,
        "format": "png",
        "absolute_path": str(target),
        "bytes": target.stat().st_size,
        "camera": str(camera or "iso").lower(),
        "display": "wireframe",
        "renderer": "headless_svg",
    }


def _rasterise(svg: Path, target: Path, size: tuple[int, int]) -> None:
    # Qt is imported lazily so corpus commands that never take snapshots stay
    # free of Qt imports.
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    renderer = QSvgRenderer(str(svg))
    if not renderer.isValid():
        raise RuntimeError("SVG 投影无法渲染")
    image = QImage(int(size[0]), int(size[1]), QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.white)
    painter = QPainter(image)
    try:
        renderer.render(painter)
    finally:
        painter.end()
    if not image.save(str(target)):
        raise RuntimeError("PNG 写入失败")


__all__ = ["render_snapshot"]