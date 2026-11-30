# -*- coding: utf-8 -*-
"""ReportLab implementation of the drawing's small canvas interface."""
from __future__ import annotations

from io import BytesIO

from .fonts import register_font


class ReportLabCanvas:
    def __init__(self, width: float, height: float):
        from reportlab.pdfgen import canvas as pdf_canvas

        self.width = float(width)
        self.height = float(height)
        self._font = register_font() or "Helvetica"
        self.has_unicode_font = self._font != "Helvetica"
        self.buffer = BytesIO()
        self.canvas = pdf_canvas.Canvas(
            self.buffer,
            pagesize=(self.width, self.height),
            pdfVersion=(1, 4),
        )

    # ------------------------------------------------------------------
    def _stroke(self, gray: float, width: float) -> None:
        self.canvas.setStrokeGray(max(0.0, min(1.0, gray)))
        self.canvas.setLineWidth(max(0.05, width))

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        width: float = 0.5,
        gray: float = 0.0,
    ) -> None:
        self._stroke(gray, width)
        self.canvas.line(x1, y1, x2, y2)

    def polyline(
        self,
        points,
        width: float = 0.5,
        gray: float = 0.0,
        dash: bool = False,
        closed: bool = False,
    ) -> None:
        if len(points) < 2:
            return
        self._stroke(gray, width)
        self.canvas.setDash([3, 2] if dash else [])
        path = self.canvas.beginPath()
        path.moveTo(points[0][0], points[0][1])
        for x, y in points[1:]:
            path.lineTo(x, y)
        if closed:
            path.close()
        self.canvas.drawPath(path, stroke=1, fill=0)
        if dash:
            self.canvas.setDash([])

    def rect(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        gray: float = 0.0,
        line_width: float = 0.5,
    ) -> None:
        self._stroke(gray, line_width)
        self.canvas.rect(x, y, width, height, stroke=1, fill=0)

    def circle(
        self,
        x: float,
        y: float,
        radius: float,
        width: float = 0.4,
        gray: float = 0.1,
    ) -> None:
        self._stroke(gray, width)
        self.canvas.circle(x, y, radius, stroke=1, fill=0)

    def polygon(
        self,
        points,
        width: float = 0.4,
        gray: float = 0.1,
        fill: bool = False,
    ) -> None:
        if len(points) < 3:
            return
        self._stroke(gray, width)
        self.canvas.setFillGray(max(0.0, min(1.0, gray)))
        path = self.canvas.beginPath()
        path.moveTo(points[0][0], points[0][1])
        for x, y in points[1:]:
            path.lineTo(x, y)
        path.close()
        self.canvas.drawPath(path, stroke=1, fill=1 if fill else 0)

    # ------------------------------------------------------------------
    def text(
        self,
        x: float,
        y: float,
        value: str,
        size: float = 9.0,
        bold: bool = False,
        align: str = "left",
        gray: float = 0.0,
    ) -> None:
        value = str(value)
        if not value:
            return
        self.canvas.setFillGray(max(0.0, min(1.0, gray)))
        self.canvas.setFont(self._font, size)
        if align == "center":
            self.canvas.drawCentredString(x, y, value)
        elif align == "right":
            self.canvas.drawRightString(x, y, value)
        else:
            self.canvas.drawString(x, y, value)

    def string_width(self, value: str, size: float) -> float:
        from reportlab.pdfbase import pdfmetrics

        try:
            return pdfmetrics.stringWidth(str(value), self._font, size)
        except Exception:  # noqa: BLE001 - approximate metrics are enough
            return 0.52 * size * len(str(value))

    def set_title(self, value: str) -> None:
        self.canvas.setTitle(str(value))

    def build_pdf(self) -> bytes:
        self.canvas.showPage()
        self.canvas.save()
        return self.buffer.getvalue()


__all__ = ["ReportLabCanvas"]