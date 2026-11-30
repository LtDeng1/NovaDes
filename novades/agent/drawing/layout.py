# -*- coding: utf-8 -*-
"""Sheet layout, dimension primitives, notes column and title block."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .text_layout import draw_wrapped, wrap_lines
from .types import ViewDrawing

MARGIN = 26.0
BORDER = 15.0
TITLE_HEIGHT = 64.0
GAP = 14.0
LABEL_HEIGHT = 16.0
VIEW_PADDING = 16.0
DIM_PADDING = 22.0
TITLE_WIDTH = 310.0
NOTES_WIDTH = 178.0
NOTES_GAP = 12.0


@dataclass
class Placement:
    drawing: ViewDrawing
    x: float
    y: float
    scale: float

    @property
    def width(self) -> float:
        return self.drawing.width * self.scale

    @property
    def height(self) -> float:
        return self.drawing.height * self.scale


def map_point(placement: Placement, point) -> tuple[float, float]:
    x_min, y_min, _, _ = placement.drawing.bbox
    return (
        placement.x + (point[0] - x_min) * placement.scale,
        placement.y + (point[1] - y_min) * placement.scale,
    )


def _slots(names: list[str]) -> dict[str, tuple[int, int]]:
    preferred = {
        "front": (0, 0),
        "top": (1, 0),
        "right": (0, 1),
        "iso": (1, 1),
    }
    used = [preferred[name] for name in names if name in preferred]
    rows = sorted({row for row, _ in used})
    cols = sorted({col for _, col in used})
    row_index = {row: index for index, row in enumerate(rows)}
    col_index = {col: index for index, col in enumerate(cols)}
    return {
        name: (row_index[preferred[name][0]], col_index[preferred[name][1]])
        for name in names
        if name in preferred
    }


def notes_required(options: dict[str, Any]) -> bool:
    return bool(options.get("notes") or options.get("general_tolerance"))


def content_area(
    width: float,
    height: float,
    has_notes: bool = False,
) -> tuple[float, float, float, float]:
    right = width - MARGIN
    if has_notes:
        right -= NOTES_WIDTH + NOTES_GAP
    return (
        MARGIN,
        MARGIN + TITLE_HEIGHT,
        right - MARGIN,
        height - 2 * MARGIN - TITLE_HEIGHT,
    )


def make_placements(
    drawings: list[ViewDrawing],
    area: tuple[float, float, float, float],
    scale: float,
    dimensions: bool,
) -> tuple[list[Placement], float]:
    names = [drawing.name for drawing in drawings]
    slots = _slots(names)
    rows = max((slot[0] for slot in slots.values()), default=0) + 1
    cols = max((slot[1] for slot in slots.values()), default=0) + 1
    cell_w = (area[2] - GAP * (cols - 1)) / cols
    cell_h = (area[3] - GAP * (rows - 1)) / rows
    padding = VIEW_PADDING + (DIM_PADDING if dimensions else 0)
    if scale <= 0:
        fits = [
            min(
                max(20.0, cell_w - 2 * padding) / drawing.width,
                max(20.0, cell_h - LABEL_HEIGHT - 2 * padding)
                / drawing.height,
            )
            for drawing in drawings
            if not drawing.empty and drawing.width > 0 and drawing.height > 0
        ]
        scale = min(fits) if fits else 1.0
    placements: list[Placement] = []
    for drawing in drawings:
        row, col = slots.get(drawing.name, (0, 0))
        cell_x = area[0] + col * (cell_w + GAP)
        cell_y = area[1] + row * (cell_h + GAP)
        x = cell_x + (cell_w - drawing.width * scale) / 2
        y = cell_y + LABEL_HEIGHT + (
            cell_h - LABEL_HEIGHT - drawing.height * scale
        ) / 2
        placements.append(Placement(drawing, x, y, scale))
    return placements, scale


def _arrow(canvas, x: float, y: float, flip: float) -> None:
    canvas.line(x, y, x + 4 * flip, y + 2.5, width=0.4, gray=0.2)
    canvas.line(x, y, x + 4 * flip, y - 2.5, width=0.4, gray=0.2)


def draw_overall_dimensions(
    canvas,
    placement: Placement,
    tolerance: str = "",
) -> int:
    drawing = placement.drawing
    if drawing.empty or drawing.name == "iso":
        return 0
    suffix = " {}".format(tolerance) if tolerance else ""
    x0, y0 = map_point(placement, (drawing.bbox[0], drawing.bbox[1]))
    x1, y1 = map_point(placement, (drawing.bbox[2], drawing.bbox[3]))
    count = 0
    if x1 - x0 > 1.0:
        y = y0 - 9
        canvas.line(x0, y0 - 3, x0, y - 3, width=0.3, gray=0.35)
        canvas.line(x1, y0 - 3, x1, y - 3, width=0.3, gray=0.35)
        canvas.line(x0, y, x1, y, width=0.4, gray=0.2)
        _arrow(canvas, x0, y, 1.0)
        _arrow(canvas, x1, y, -1.0)
        canvas.text(
            (x0 + x1) / 2, y + 3,
            "{:.1f}{}".format(drawing.width, suffix),
            size=7.5, align="center", gray=0.15,
        )
        count += 1
    if y1 - y0 > 1.0:
        x = x0 - 9
        canvas.line(x0 - 3, y0, x - 3, y0, width=0.3, gray=0.35)
        canvas.line(x0 - 3, y1, x - 3, y1, width=0.3, gray=0.35)
        canvas.line(x, y0, x, y1, width=0.4, gray=0.2)
        _arrow(canvas, x, y0, 1.0)
        _arrow(canvas, x, y1, -1.0)
        canvas.text(
            x - 4, (y0 + y1) / 2,
            "{:.1f}{}".format(drawing.height, suffix),
            size=7.5, align="right", gray=0.15,
        )
        count += 1
    return count


def _one_line(value: Any) -> str:
    return str(value).replace("\r", " ").replace("\n", " ")


def draw_title_block(
    canvas,
    paper_width: float,
    options: dict[str, Any],
    view_count: int,
) -> None:
    x = paper_width - MARGIN - TITLE_WIDTH
    y = MARGIN
    canvas.rect(x, y, TITLE_WIDTH, TITLE_HEIGHT, gray=0.15, line_width=0.7)
    canvas.line(x, y + 30, x + TITLE_WIDTH, y + 30, width=0.4, gray=0.35)
    for offset in (96, 204, 262):
        canvas.line(x + offset, y, x + offset, y + 30,
                    width=0.35, gray=0.35)
    title = _one_line(options.get("title") or "NOVADES DRAWING")
    if canvas.string_width(title, 11) <= TITLE_WIDTH - 16:
        canvas.text(x + 8, y + 44, title, size=11, bold=True)
    else:
        lines = wrap_lines(
            title, TITLE_WIDTH - 16, lambda value: canvas.string_width(value, 9)
        )[:2]
        for index, line in enumerate(lines):
            canvas.text(x + 8, y + 52 - index * 10, line, size=9)
    canvas.text(
        x + 8, y + 33,
        "NOVADES  |  UNIT: mm  |  VIEWS: {}".format(view_count),
        size=7.0, gray=0.35,
    )
    fields = [
        ("PART", options.get("part_number", "")),
        ("MATERIAL", options.get("material", "")),
        ("REV", options.get("revision", "")),
        ("SHEET", "1/1"),
    ]
    offsets = (8, 104, 212, 270)
    for (label, value), offset in zip(fields, offsets):
        canvas.text(x + offset, y + 20, label, size=6.2, gray=0.4)
        if value:
            canvas.text(x + offset, y + 8, _one_line(value), size=7.2, gray=0.1)


def draw_notes(
    canvas,
    x: float,
    top: float,
    width: float,
    options: dict[str, Any],
    bottom: float | None = None,
) -> float:
    y = top - 9
    canvas.text(x, y, "NOTES", size=8.5, bold=True, gray=0.1)
    canvas.line(x, y - 3, x + width, y - 3, width=0.35, gray=0.35)
    y -= 13
    available = 0
    if bottom is not None:
        available = max(1, int((y - bottom) / 9.5))
    general = str(options.get("general_tolerance") or "").strip()
    if general:
        text = "GENERAL TOL: {}".format(general)
        y = draw_wrapped(
            canvas, text, x, y, width, 7.5, leading=9.5,
            max_lines=min(3, available) if available else 0,
        ) - 3
    notes = options.get("notes") or []
    if isinstance(notes, str):
        notes = [notes]
    for index, note in enumerate(notes, start=1):
        if bottom is not None and y < bottom:
            break
        remaining = max(1, int((y - bottom) / 9.5)) if bottom is not None else 0
        text = "{}. {}".format(index, str(note).strip())
        y = draw_wrapped(
            canvas, text, x, y, width, 7.5, leading=9.5,
            max_lines=min(5, remaining) if remaining else 0,
        ) - 2
    return y


def fit_title_lines(canvas, text: str, width: float, size: float) -> list[str]:
    """Used by tests and callers that need the actual title wrap."""
    return wrap_lines(text, width, lambda value: canvas.string_width(value, size))


__all__ = [
    "BORDER",
    "DIM_PADDING",
    "GAP",
    "LABEL_HEIGHT",
    "MARGIN",
    "NOTES_GAP",
    "NOTES_WIDTH",
    "Placement",
    "TITLE_HEIGHT",
    "TITLE_WIDTH",
    "VIEW_PADDING",
    "content_area",
    "draw_notes",
    "draw_overall_dimensions",
    "draw_title_block",
    "fit_title_lines",
    "make_placements",
    "map_point",
    "notes_required",
]