# -*- coding: utf-8 -*-
"""Lay projected views on a sheet and write a vector PDF."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Iterable

from .annotations import (
    draw_center_marks,
    draw_dimensions,
    draw_hole_callouts,
    parse_dimensions,
)
from .features import extract_holes
from .gdt import draw_gdt, parse_gdt
from .hatch import hatch_segments
from .layout import (
    BORDER,
    MARGIN,
    NOTES_WIDTH,
    TITLE_HEIGHT,
    content_area,
    draw_notes,
    draw_overall_dimensions,
    draw_title_block,
    make_placements,
    map_point,
    notes_required,
)
from .pdf import PdfCanvas, build_pdf
from .project import project_view
from .render_report import drawing_report
from .section import build_section_cut, parse_sections, section_for_view
from .types import PAPERS, VIEW_CONFIG, VIEWS, DrawingError, ViewDrawing


def _create_canvas(width: float, height: float):
    try:
        from .reportlab_canvas import ReportLabCanvas

        return ReportLabCanvas(width, height)
    except Exception:  # noqa: BLE001 - ReportLab or the font may be absent
        return PdfCanvas(width, height)


def _notes(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if not isinstance(value, (list, tuple)):
        raise DrawingError("notes 必须是字符串或字符串数组")
    return [str(item).strip() for item in value if str(item).strip()]


def _has_non_ascii(values: Iterable[Any]) -> bool:
    return any(
        ord(char) > 127
        for value in values
        for char in str(value or "")
    )


def _annotated_texts(settings: dict[str, Any], dimensions, gdt, hole_callouts: bool) -> list[Any]:
    texts: list[Any] = [
        settings.get("title"), settings.get("general_tolerance"),
        settings.get("part_number"), settings.get("material"),
        settings.get("revision"), settings.get("hole_tolerance"),
        settings.get("overall_tolerance"),
        *settings.get("_notes", []),
    ]
    for spec in dimensions:
        texts.extend([spec["label"], spec["tolerance"]])
    for spec in gdt:
        texts.extend([spec.get("tolerance"), *spec.get("datums", [])])
    for item in settings.get("sections") or []:
        if isinstance(item, dict):
            texts.append(item.get("label"))
    if hole_callouts:
        texts.append("Ø")
    return texts


def _check_views(views: Iterable[str]) -> list[str]:
    if isinstance(views, str):
        views = [views]
    selected = list(dict.fromkeys(str(view).strip().lower() for view in views))
    if not selected:
        raise DrawingError("至少需要一个视图")
    for name in selected:
        if name not in VIEW_CONFIG:
            raise DrawingError("不支持的视图：{}".format(name))
    return selected


def render_drawing_pdf(
    path: str | Path,
    shapes: Iterable[Any],
    views: Iterable[str] = VIEWS,
    paper: str = "a4",
    scale: float = 0.0,
    title: str = "NOVADES DRAWING",
    include_hidden: bool = False,
    include_dimensions: bool = True,
    options: dict[str, Any] | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    """Projects ``shapes`` and writes one PDF sheet; returns a JSON-ready report."""
    paper_key = str(paper or "a4").strip().lower()
    if paper_key not in PAPERS:
        raise DrawingError("不支持的纸张：{}".format(paper))
    if not math.isfinite(scale) or scale < 0:
        raise DrawingError("scale 必须是非负有限数字")
    settings = dict(options or {})
    settings.update(overrides)
    settings.update({"title": title, "paper": paper_key, "scale": scale})
    settings["general_tolerance"] = str(
        settings.get("general_tolerance") or ""
    ).strip()
    settings["overall_tolerance"] = str(
        settings.get("overall_tolerance") or ""
    ).strip()
    notes = _notes(settings.get("notes"))
    settings["notes"] = notes
    settings["_notes"] = notes
    selected = _check_views(views)
    settings["views"] = selected

    page = PAPERS[paper_key]
    shape_list = list(shapes)
    if not shape_list:
        raise DrawingError("没有可投影的模型对象")
    section_specs = parse_sections(settings.get("sections"))
    for spec in section_specs:
        if spec.view not in selected:
            raise DrawingError("剖视视图未包含在 views 中：{}".format(spec.view))

    drawings: list[ViewDrawing] = []
    cuts = {}
    for name in selected:
        spec = section_for_view(section_specs, name)
        if spec is None:
            drawings.append(project_view(shape_list, name, include_hidden=include_hidden))
            continue
        cut = build_section_cut(shape_list, spec)
        if not cut.shapes:
            raise DrawingError("剖视 {} 切掉了全部模型".format(spec.view))
        cuts[name] = cut
        drawings.append(
            project_view(cut.shapes, name, include_hidden=include_hidden)
        )
    if all(drawing.empty for drawing in drawings):
        raise DrawingError("投影结果为空，无法生成工程图")

    dimensions = parse_dimensions(settings.get("dimensions"))
    gdt = parse_gdt(settings.get("gdt"))
    for spec in dimensions:
        if spec["view"] not in selected:
            raise DrawingError("尺寸视图未包含在 views 中：{}".format(spec["view"]))
    for spec in gdt:
        if spec["view"] not in selected:
            raise DrawingError("GD&T 视图未包含在 views 中：{}".format(spec["view"]))
    hole_callouts = bool(settings.get("hole_callouts", False))
    center_marks = bool(settings.get("center_marks", False))
    hole_tolerance = (
        str(settings.get("hole_tolerance") or "").replace("\n", " ").strip()
    )
    has_notes = notes_required(settings)
    needs_dimensions = include_dimensions or bool(dimensions)
    area = content_area(page.width, page.height, has_notes)
    placements, used_scale = make_placements(
        drawings, area, float(scale), needs_dimensions
    )

    canvas = _create_canvas(page.width, page.height)
    if not getattr(canvas, "has_unicode_font", False):
        texts = _annotated_texts(settings, dimensions, gdt, hole_callouts)
        if _has_non_ascii(texts):
            raise DrawingError("当前 PDF 后端不支持中文；请安装 ReportLab 并携带内置字体")

    holes = extract_holes(shape_list)
    counts = {
        "callout": 0,
        "center": 0,
        "overall_dimension": 0,
        "explicit_dimension": 0,
        "hatch": 0,
        "gdt": 0,
    }

    canvas.rect(
        BORDER, BORDER, page.width - 2 * BORDER,
        page.height - 2 * BORDER, gray=0.55, line_width=0.4,
    )
    for placement in placements:
        drawing = placement.drawing
        cut = cuts.get(drawing.name)
        if cut is not None:
            sheet_rings = [
                [map_point(placement, point) for point in ring]
                for ring in cut.rings
            ]
            lines = hatch_segments(
                sheet_rings, spacing=cut.spec.hatch_spacing
            )
            for start, end in lines:
                canvas.line(start[0], start[1], end[0], end[1],
                            width=0.25, gray=0.55)
            counts["hatch"] += len(lines)
            for sheet_ring in sheet_rings:
                if len(sheet_ring) >= 3:
                    canvas.polyline(
                        sheet_ring, width=0.3, gray=0.25, closed=True
                    )
        for segment in drawing.segments:
            points = [map_point(placement, point) for point in segment.points]
            canvas.polyline(
                points,
                width=0.55 if segment.visible else 0.35,
                gray=0.0 if segment.visible else 0.55,
                dash=not segment.visible,
            )
        label = drawing.label
        if cut is not None:
            label += "   SECTION {}".format(cut.spec.label)
        canvas.text(
            placement.x, placement.y - 20, label,
            size=9, bold=True, gray=0.1,
        )
        if include_dimensions:
            counts["overall_dimension"] += draw_overall_dimensions(
                canvas, placement, str(settings.get("overall_tolerance") or "")
            )
            counts["explicit_dimension"] += draw_dimensions(
                canvas, placement, dimensions
            )
        if center_marks:
            counts["center"] += draw_center_marks(canvas, placement, holes)
        if hole_callouts:
            counts["callout"] += draw_hole_callouts(
                canvas, placement, holes, hole_tolerance,
                include_in_plane=cut is not None,
            )
        counts["gdt"] += draw_gdt(canvas, placement, gdt)

    if has_notes:
        draw_notes(
            canvas, page.width - MARGIN - NOTES_WIDTH,
            page.height - MARGIN, NOTES_WIDTH, settings,
            bottom=MARGIN + TITLE_HEIGHT + 8.0,
        )
    draw_title_block(canvas, page.width, settings, len(drawings))

    try:
        set_title = getattr(canvas, "set_title", None)
        if callable(set_title):
            set_title(title)
            data = canvas.build_pdf()
        else:
            data = build_pdf(canvas, title=title)
    except Exception as exc:  # noqa: BLE001 - backend failures are user-facing
        raise DrawingError("生成 PDF 失败：{}".format(exc)) from exc
    if not data.startswith(b"%PDF-"):
        raise DrawingError("PDF 后端没有返回有效文件")
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    except OSError as exc:
        raise DrawingError("写入 PDF 失败：{}".format(exc)) from exc

    return drawing_report(
        page,
        title,
        drawings,
        used_scale,
        include_hidden,
        include_dimensions,
        canvas,
        notes,
        holes,
        section_specs,
        counts,
        data,
    )


__all__ = ["render_drawing_pdf"]