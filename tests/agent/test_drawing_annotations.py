# -*- coding: utf-8 -*-
"""Hole callouts, tolerances, sections, GD&T and Chinese text in drawings."""
from __future__ import annotations

import pytest
from build123d import Box, Cylinder, Pos

from cq_editor.agent.drawing import (
    extract_holes,
    group_holes,
    hatch_segments,
    render_drawing_pdf,
)

pypdf = pytest.importorskip("pypdf")


def _text(path) -> str:
    reader = pypdf.PdfReader(str(path))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _plate():
    shape = Box(80, 60, 20)
    for x, y in ((-28, -18), (28, -18), (-28, 18), (28, 18)):
        shape = shape - (Pos(x, y, 0) * Cylinder(4, 40))
    return shape


def test_hole_features_are_grouped_by_size_and_direction():
    holes = extract_holes([_plate()])

    assert len(holes) == 4
    assert all(hole.through for hole in holes)
    assert all(hole.radius == pytest.approx(4.0) for hole in holes)
    assert all(hole.depth == pytest.approx(20.0) for hole in holes)
    groups = group_holes(holes)
    assert len(groups) == 1
    assert groups[0][1] == 4


def test_external_cylinders_are_not_hole_features():
    boss = Box(20, 20, 10) + Cylinder(5, 20)
    assert extract_holes([boss]) == []


def test_hole_callouts_center_marks_and_tolerances(tmp_path):
    target = tmp_path / "holes.pdf"
    report = render_drawing_pdf(
        target,
        [_plate()],
        views=["front", "top"],
        title="带孔板",
        options={
            "hole_callouts": True,
            "center_marks": True,
            "hole_tolerance": "±0.05",
            "overall_tolerance": "±0.1",
            "dimensions": [
                {
                    "view": "top",
                    "from": [-28, -18, 0],
                    "to": [28, -18, 0],
                    "offset": 12,
                    "tolerance": "±0.1",
                }
            ],
        },
    )

    text = _text(target)
    assert report["hole_count"] == 4
    assert report["callout_count"] == 1
    assert report["center_mark_count"] == 8
    assert "4× Ø8 ±0.05 THRU" in text
    assert "80.0 ±0.1" in text
    assert "56 ±0.1" in text


def test_section_view_hatching_and_label(tmp_path):
    target = tmp_path / "section.pdf"
    report = render_drawing_pdf(
        target,
        [_plate()],
        views=["front"],
        title="剖视",
        options={
            "sections": [{"view": "front", "offset": -18, "label": "A-A"}],
            "hole_callouts": True,
        },
    )

    text = _text(target)
    assert report["section_views"] == ["front"]
    assert report["sections"][0]["label"] == "A-A"
    assert report["hatch_segments"] > 0
    assert "SECTION A-A" in text
    assert "THRU" in text


def test_section_cut_supports_top_and_right(tmp_path):
    from cq_editor.agent.drawing import build_section_cut, parse_sections

    top = build_section_cut(
        [_plate()], parse_sections([{"view": "top", "offset": 0}])[0]
    )
    assert len(top.rings) >= 5
    report = render_drawing_pdf(
        tmp_path / "two-sections.pdf",
        [_plate()],
        views=["top", "right"],
        options={
            "sections": [
                {"view": "top", "offset": 0, "label": "T-T"},
                {"view": "right", "offset": -28, "label": "R-R"},
            ]
        },
    )
    assert report["section_views"] == ["top", "right"]
    assert report["hatch_segments"] > 0
    text = _text(tmp_path / "two-sections.pdf")
    assert "SECTION T-T" in text
    assert "SECTION R-R" in text


def test_hatch_even_odd_excludes_inner_hole():
    outer = [(0, 0), (20, 0), (20, 20), (0, 20)]
    inner = [(8, 8), (8, 12), (12, 12), (12, 8)]
    lines = hatch_segments([outer, inner], spacing=2.0, angle=45.0)

    assert lines
    assert all(
        not (
            min(a[0], b[0]) >= 8 and max(a[0], b[0]) <= 12
            and min(a[1], b[1]) >= 8 and max(a[1], b[1]) <= 12
        )
        for a, b in lines
    )


def test_gdt_frame_datum_and_chinese_text(tmp_path):
    target = tmp_path / "gdt.pdf"
    report = render_drawing_pdf(
        target,
        [_plate()],
        views=["front"],
        title="形位公差示例",
        options={
            "notes": ["基准 A 为安装面", "未注公差按 GB/T 1804-m"],
            "part_number": "ND-042",
            "material": "6061-T6",
            "revision": "B",
            "gdt": [
                {
                    "type": "feature_control",
                    "view": "front",
                    "at": [-45, 0, 26],
                    "leader_to": [-28, 0, 0],
                    "symbol": "position",
                    "tolerance": "Ø0.2",
                    "datums": ["A", "B"],
                },
                {
                    "type": "datum",
                    "view": "front",
                    "at": [42, 0, 26],
                    "leader_to": [28, 0, 0],
                    "datum": "A",
                },
            ],
        },
    )

    text = _text(target)
    assert report["gdt_count"] == 2
    assert "Ø0.2" in text
    assert "A" in text and "B" in text
    assert "基准 A 为安装面" in text
    assert "形位公差示例" in text
    assert "ND-042" in text
    assert "6061-T6" in text


def test_invalid_section_and_gdt_are_rejected(tmp_path):
    from cq_editor.agent.drawing import DrawingError

    with pytest.raises(DrawingError):
        render_drawing_pdf(
            tmp_path / "bad.pdf",
            [Box(10, 10, 10)],
            options={"sections": [{"view": "front", "offset": 99}]},
        )
    with pytest.raises(DrawingError):
        render_drawing_pdf(
            tmp_path / "bad.pdf",
            [Box(10, 10, 10)],
            options={
                "gdt": [
                    {
                        "view": "front",
                        "at": [0, 0, 0],
                        "symbol": "not_a_symbol",
                        "tolerance": "0.1",
                    }
                ]
            },
        )
    with pytest.raises(DrawingError):
        render_drawing_pdf(
            tmp_path / "bad.pdf",
            [Box(10, 10, 10)],
            views=["front"],
            options={"sections": [{"view": "top", "offset": 0}]},
        )