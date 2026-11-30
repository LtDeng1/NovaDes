# -*- coding: utf-8 -*-
"""JSON-ready report for a rendered drawing.

Split from :mod:`render` so the PDF layout module stays within the line
budget; the report shape is part of the drawing tool contract.
"""
from __future__ import annotations

from typing import Any

from .pdf import ascii_text


def _font_name(canvas) -> str:
    return "NotoSansSC" if getattr(canvas, "has_unicode_font", False) else "Helvetica"


def drawing_report(
    page: Any,
    title: str,
    drawings: list[Any],
    used_scale: float,
    include_hidden: bool,
    include_dimensions: bool,
    canvas: Any,
    notes: list[str],
    holes: list[Any],
    section_specs: list[Any],
    counts: dict[str, int],
    data: bytes,
) -> dict[str, Any]:
    """Builds the report returned to the agent and the drawing UI."""
    return {
        "paper": page.name,
        "title": title,
        "width_pt": page.width,
        "height_pt": page.height,
        "views": [drawing.name for drawing in drawings],
        "scale": round(used_scale, 5),
        "segments": sum(len(drawing.segments) for drawing in drawings),
        "include_hidden": bool(include_hidden),
        "include_dimensions": bool(include_dimensions),
        "title_ascii": ascii_text(title),
        "font": _font_name(canvas),
        "unicode": bool(getattr(canvas, "has_unicode_font", False)),
        "notes": len(notes),
        "notes_count": len(notes),
        "hole_count": len(holes),
        "hole_features": [
            {
                "diameter": round(hole.diameter, 4),
                "radii": list(hole.radii),
                "through": hole.through,
                "through_state": hole.through_state,
                "through_label": hole.through_label,
                "depth": round(hole.depth, 4),
                "axis_point": list(hole.axis_point),
                "axis_dir": list(hole.axis_dir),
            }
            for hole in holes
        ],
        "callout_count": counts["callout"],
        "hole_callout_count": counts["callout"],
        "center_mark_count": counts["center"],
        "centerline_count": counts["center"],
        "dimension_count": (
            counts["overall_dimension"] + counts["explicit_dimension"]
        ),
        "overall_dimension_count": counts["overall_dimension"],
        "explicit_dimension_count": counts["explicit_dimension"],
        "section_views": [item.view for item in section_specs],
        "section_count": len(section_specs),
        "sections": [
            {
                "view": item.view,
                "label": item.label,
                "offset": item.offset,
                "hatch_spacing": item.hatch_spacing,
            }
            for item in section_specs
        ],
        "hatch_segments": counts["hatch"],
        "hatch_line_count": counts["hatch"],
        "gdt_count": counts["gdt"],
        "bytes": len(data),
    }


__all__ = ["drawing_report"]