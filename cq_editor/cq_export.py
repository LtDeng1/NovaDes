# -*- coding: utf-8 -*-
"""Model file export helpers, split from :mod:`cq_utils` for the size limit."""
from __future__ import annotations

from typing import List, Union

import build123d as bd


def export(
    obj: Union[bd.Shape, bd.Builder, List[bd.Shape]],
    type: str,
    file,
    precision=1e-1,
):
    """Exports one build123d/OCCT shape; ``to_compound`` is imported lazily."""
    from .cq_utils import to_compound

    if isinstance(obj, bd.Builder):
        obj = obj._output_obj()
    comp = to_compound(obj)

    if isinstance(comp, bd.Shape):
        if type == "stl":
            bd.export_stl(comp, file, tolerance=precision)
        elif type == "step":
            bd.export_step(comp, file)
        elif type == "brep":
            bd.export_brep(comp, file)
        elif type == "gltf":
            bd.export_gltf(comp, file)
        elif type == "svg":
            exporter = bd.ExportSVG(unit=bd.Unit.MM)
            exporter.add_shape(comp)
            exporter.write(file)
        elif type == "dxf":
            exporter = bd.ExportDXF(unit=bd.Unit.MM)
            exporter.add_shape(comp)
            exporter.write(file, ascii_format=True)
        elif type == "pdf":
            from .agent.drawing import render_drawing_pdf

            render_drawing_pdf(file, [comp])
    else:
        if type == "stl":
            comp.exportStl(file, tolerance=precision)
        elif type == "step":
            comp.exportStep(file)
        elif type == "brep":
            comp.exportBrep(file)


__all__ = ["export"]