# -*- coding: utf-8 -*-
"""Qt-free engineering drawings: projection, sections, annotations and PDF."""
from .export import export_prepared_drawing
from .features import HoleFeature, extract_holes, group_holes
from .hatch import hatch_segments
from .project import project_drawing, project_point, project_view
from .render import render_drawing_pdf
from .section import SectionSpec, build_section_cut, parse_sections
from .types import DrawingError, PAPERS, VIEWS

__all__ = [
    "DrawingError",
    "HoleFeature",
    "PAPERS",
    "SectionSpec",
    "VIEWS",
    "build_section_cut",
    "export_prepared_drawing",
    "extract_holes",
    "group_holes",
    "hatch_segments",
    "parse_sections",
    "project_drawing",
    "project_point",
    "project_view",
    "render_drawing_pdf",
]