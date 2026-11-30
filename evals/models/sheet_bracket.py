# -*- coding: utf-8 -*-
"""Bent sheet bracket: 2 mm stock, 50 x 30 base, 20 mm upstand, four M4 holes."""
from build123d import *

LENGTH = 50.0
DEPTH = 30.0
THICKNESS = 2.0
UPSTAND = 20.0
HOLE_D = 4.0


def build_sheet_bracket(
    length=LENGTH,
    depth=DEPTH,
    thickness=THICKNESS,
    upstand=UPSTAND,
    hole_d=HOLE_D,
):
    base = Box(
        length, depth, thickness,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    wall = Pos(0, -depth / 2 + thickness / 2, thickness) * Box(
        length, thickness, upstand,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    body = base + wall
    x = length / 2 - 7
    y = depth / 2 - 6
    for px, py in ((x, y), (-x, y), (x, -y), (-x, -y)):
        body -= Pos(px, py, -1) * Cylinder(
            hole_d / 2,
            thickness + 2,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        )
    return body


show_object(build_sheet_bracket(), name="sheet_bracket")