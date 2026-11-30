# -*- coding: utf-8 -*-
"""A tiny vector PDF writer (lines, rectangles, Helvetica text).

The drawing path must stay Qt-free and dependency-free, so this writes the
small PDF 1.4 subset NovaDes needs instead of pulling in a PDF library.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field


def ascii_text(value: str) -> str:
    """PDF base fonts are WinAnsi; non-ASCII characters become '?'."""
    text = str(value).replace("\r", " ").replace("\n", " ")
    return "".join(ch if 32 <= ord(ch) < 127 else "?" for ch in text)


def _escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )


@dataclass
class PdfCanvas:
    width: float
    height: float
    ops: list[str] = field(default_factory=list)
    has_unicode_font: bool = False

    def _stroke(self, gray: float, width: float) -> None:
        self.ops.append("{:.3f} G".format(max(0.0, min(1.0, gray))))
        self.ops.append("{:.3f} w".format(max(0.05, width)))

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
        self.ops.append(
            "{:.2f} {:.2f} m {:.2f} {:.2f} l S".format(x1, y1, x2, y2)
        )

    def polyline(
        self,
        points: list[tuple[float, float]] | tuple[tuple[float, float], ...],
        width: float = 0.5,
        gray: float = 0.0,
        dash: bool = False,
        closed: bool = False,
    ) -> None:
        if len(points) < 2:
            return
        self._stroke(gray, width)
        self.ops.append("[3 2] 0 d" if dash else "[] 0 d")
        first = points[0]
        self.ops.append("{:.2f} {:.2f} m".format(first[0], first[1]))
        for x, y in points[1:]:
            self.ops.append("{:.2f} {:.2f} l".format(x, y))
        self.ops.append("h S" if closed else "S")
        if dash:
            self.ops.append("[] 0 d")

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
        self.ops.append(
            "{:.2f} {:.2f} {:.2f} {:.2f} re S".format(x, y, width, height)
        )

    def circle(
        self,
        x: float,
        y: float,
        radius: float,
        width: float = 0.4,
        gray: float = 0.1,
    ) -> None:
        points = [
            (
                x + radius * math.cos(math.tau * index / 48),
                y + radius * math.sin(math.tau * index / 48),
            )
            for index in range(48)
        ]
        self.polyline(points, width=width, gray=gray, closed=True)

    def polygon(
        self,
        points: list[tuple[float, float]],
        width: float = 0.4,
        gray: float = 0.1,
        fill: bool = False,
    ) -> None:
        # The legacy writer has no fill operator; an outline is safe.
        self.polyline(points, width=width, gray=gray, closed=True)

    def string_width(self, value: str, size: float) -> float:
        return 0.52 * size * len(ascii_text(value))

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
        text = _escape(ascii_text(value))
        if align == "center":
            x -= 0.52 * size * len(text) / 2
        elif align == "right":
            x -= 0.52 * size * len(text)
        self.ops.append("{:.3f} g".format(max(0.0, min(1.0, gray))))
        self.ops.append("BT /{} {:.2f} Tf 1 0 0 1 {:.2f} {:.2f} Tm".format(
            "F2" if bold else "F1", size, x, y
        ))
        self.ops.append("({}) Tj ET".format(text))


def build_pdf(canvas: PdfCanvas, title: str = "") -> bytes:
    content = ("\n".join(canvas.ops) + "\n").encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {:.2f} {:.2f}] "
            "/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> "
            "/Contents 6 0 R >>"
        ).format(canvas.width, canvas.height).encode("ascii"),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
        (
            "<< /Length {} >>\nstream\n".format(len(content)).encode("ascii")
            + content
            + b"endstream"
        ),
        (
            "<< /Title ({}) /Producer (NovaDes drawing) >>".format(
                _escape(ascii_text(title))
            )
        ).encode("ascii"),
    ]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += "{} 0 obj\n".format(index).encode("ascii")
        out += body + b"\nendobj\n"
    xref = len(out)
    out += "xref\n0 {}\n".format(len(objects) + 1).encode("ascii")
    out += b"0000000000 65535 f \n"
    for offset in offsets[1:]:
        out += "{:010d} 00000 n \n".format(offset).encode("ascii")
    out += (
        "trailer\n<< /Size {} /Root 1 0 R /Info 7 0 R >>\n"
        "startxref\n{}\n%%EOF\n".format(len(objects) + 1, xref)
    ).encode("ascii")
    return bytes(out)


__all__ = ["PdfCanvas", "ascii_text", "build_pdf"]