# -*- coding: utf-8 -*-
"""Engineering drawing projection and PDF export (P3)."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from build123d import Box, Cylinder

from cq_editor.agent.contracts import ToolContext
from cq_editor.agent.drawing import (
    DrawingError,
    export_prepared_drawing,
    project_drawing,
    project_view,
    render_drawing_pdf,
)
from cq_editor.agent.tools.drawing import ExportDrawingTool
from cq_editor.agent.tools.registry import build_default_registry

pypdf = pytest.importorskip("pypdf")


def _text(path) -> str:
    reader = pypdf.PdfReader(str(path))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def test_projection_extents_and_determinism():
    box = Box(60, 40, 20)
    first = project_view([box], "front")
    second = project_view([box], "front")

    assert first.label == "FRONT"
    assert first.width == pytest.approx(60.0, abs=0.01)
    assert first.height == pytest.approx(20.0, abs=0.01)
    assert len(first.segments) == len(second.segments)
    assert [s.points for s in first.segments] == [s.points for s in second.segments]


def test_projection_rejects_empty_models_and_unknown_views():
    with pytest.raises(DrawingError):
        project_drawing([])
    with pytest.raises(DrawingError):
        project_drawing([Box(1, 1, 1)], ["front", "side"])
    with pytest.raises(DrawingError):
        project_drawing([Box(1, 1, 1)], [])


def test_pdf_has_one_page_all_views_and_a_title(tmp_path):
    target = tmp_path / "drawing.pdf"
    report = render_drawing_pdf(
        target,
        [Box(60, 40, 20)],
        title="BRACKET 60x40",
    )

    reader = pypdf.PdfReader(str(target))
    assert len(reader.pages) == 1
    assert float(reader.pages[0].mediabox.width) == 842.0
    assert float(reader.pages[0].mediabox.height) == 595.0
    text = _text(target)
    for label in ("FRONT", "TOP", "RIGHT", "ISO"):
        assert label in text
    assert "BRACKET 60x40" in text
    assert report["paper"] == "a4"
    assert report["views"] == ["front", "top", "right", "iso"]
    assert report["scale"] > 0
    assert report["segments"] > 0
    assert report["bytes"] == target.stat().st_size


def test_paper_scale_subset_and_hidden_lines(tmp_path):
    box = Box(60, 40, 20) - Cylinder(5, 40)
    plain = render_drawing_pdf(
        tmp_path / "plain.pdf", [box], views=["front", "top"]
    )
    hidden = render_drawing_pdf(
        tmp_path / "hidden.pdf",
        [box],
        views=["front", "top"],
        include_hidden=True,
        scale=1.5,
    )
    a3 = render_drawing_pdf(
        tmp_path / "a3.pdf", [box], paper="a3", include_dimensions=False
    )

    assert plain["views"] == ["front", "top"]
    assert hidden["segments"] > plain["segments"]
    assert hidden["scale"] == 1.5
    assert "TOP" in _text(tmp_path / "hidden.pdf")
    reader = pypdf.PdfReader(str(tmp_path / "a3.pdf"))
    assert float(reader.pages[0].mediabox.width) == 1191.0
    assert a3["include_dimensions"] is False

    with pytest.raises(DrawingError):
        render_drawing_pdf(tmp_path / "x.pdf", [box], paper="a2")
    with pytest.raises(DrawingError):
        render_drawing_pdf(tmp_path / "x.pdf", [box], scale=-1)


def test_bundled_font_and_license_are_present():
    from cq_editor.agent.drawing.fonts import font_path

    path = font_path()
    assert path is not None and path.is_file()
    assert path.stat().st_size > 1_000_000
    assert (path.parent / "OFL.txt").is_file()


def test_chinese_title_notes_and_embedded_font(tmp_path):
    pytest.importorskip("reportlab")
    target = tmp_path / "cn.pdf"
    report = render_drawing_pdf(
        target,
        [Box(10, 10, 10)],
        title="零件图",
        options={
            "notes": ["去毛刺，未注圆角 R2", "材料 6061-T6"],
            "general_tolerance": "GB/T 1804-m",
            "part_number": "ND-001",
            "material": "6061-T6",
        },
    )

    assert report["unicode"] is True
    assert report["font"] == "NotoSansSC"
    text = _text(target)
    assert "零件图" in text
    assert "去毛刺，未注圆角 R2" in text
    assert "GB/T 1804-m" in text
    assert "ND-001" in text
    assert "???" not in text


def test_export_prepared_drawing_writes_the_snapshotted_path(tmp_path):
    prepared = {
        "ok": True,
        "target": str(tmp_path / "out" / "sheet.pdf"),
        "root": str(tmp_path),
        "shapes": [Box(10, 10, 10)],
        "model_version": {"script_revision": "abc", "model_current": True},
    }
    result = export_prepared_drawing(
        prepared, {"views": ["front", "iso"], "title": "PART"}
    )

    assert result["ok"] is True
    assert result["format"] == "pdf"
    assert result["path"] == "out/sheet.pdf"
    assert result["object_count"] == 1
    assert result["model_version"]["script_revision"] == "abc"
    assert (tmp_path / "out" / "sheet.pdf").is_file()


def test_export_drawing_tool_passes_annotation_options():
    class Service:
        def __init__(self):
            self.options = None

        def export_drawing(self, host, options, meta, cancel):
            self.options = options
            return {"ok": True, "format": "pdf", "path": "d.pdf"}

    service = Service()
    context = ToolContext(
        SimpleNamespace(), "D:/ws", service=service, meta={"workspace_id": "D:/ws"}
    )
    arguments = {
        "path": "d.pdf",
        "views": ["front"],
        "paper": "a3",
        "notes": ["去毛刺"],
        "hole_callouts": True,
        "center_marks": True,
        "sections": [{"view": "front", "offset": 0}],
        "gdt": [
            {
                "view": "front",
                "at": [0, 0, 10],
                "symbol": "position",
                "tolerance": "Ø0.2",
            }
        ],
    }
    result = ExportDrawingTool().run(arguments, context)

    assert result.is_error is False
    assert json.loads(result.content)["path"] == "d.pdf"
    assert service.options["views"] == ["front"]
    assert service.options["paper"] == "a3"
    assert service.options["notes"] == ["去毛刺"]
    assert service.options["hole_callouts"] is True
    assert service.options["sections"][0]["view"] == "front"
    assert service.options["gdt"][0]["symbol"] == "position"
    spec = build_default_registry().get("export_drawing").spec
    assert spec.execution.value == "service"
    assert spec.side_effect_scope.value == "workspace"
    assert "sections" in spec.parameters["properties"]
    assert "gdt" in spec.parameters["properties"]