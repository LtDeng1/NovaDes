# -*- coding: utf-8 -*-
"""Drawing page/views types shared by projection and PDF rendering."""
from __future__ import annotations

from dataclasses import dataclass, field


class DrawingError(Exception):
    """A drawing cannot be produced; the message is user-facing."""


@dataclass(frozen=True)
class Paper:
    name: str
    width: float
    height: float


PAPERS = {
    "a4": Paper("a4", 842.0, 595.0),
    "a3": Paper("a3", 1191.0, 842.0),
}

VIEWS = ("front", "top", "right", "iso")

# (viewpoint, up) in model space; all angles are orthographic except iso.
VIEW_CONFIG = {
    "front": ((0.0, -1.0, 0.0), (0.0, 0.0, 1.0)),
    "top": ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0)),
    "right": ((1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
    "iso": ((1.0, -1.0, 1.0), (0.0, 0.0, 1.0)),
}

LABELS = {
    "front": "FRONT",
    "top": "TOP",
    "right": "RIGHT",
    "iso": "ISO",
}


@dataclass
class Segment:
    points: tuple[tuple[float, float], ...]
    visible: bool = True
    closed: bool = False


@dataclass
class ViewDrawing:
    name: str
    label: str
    segments: list[Segment] = field(default_factory=list)
    bbox: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)

    @property
    def width(self) -> float:
        return max(0.0, self.bbox[2] - self.bbox[0])

    @property
    def height(self) -> float:
        return max(0.0, self.bbox[3] - self.bbox[1])

    @property
    def empty(self) -> bool:
        return not self.segments


__all__ = [
    "DrawingError",
    "LABELS",
    "PAPERS",
    "Paper",
    "Segment",
    "VIEWS",
    "VIEW_CONFIG",
    "ViewDrawing",
]