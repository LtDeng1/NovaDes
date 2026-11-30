# -*- coding: utf-8 -*-
"""80 x 50 x 6 mm mounting plate with one central bore and four M6 holes."""
from build123d import *

LENGTH = 80.0
WIDTH = 50.0
THICKNESS = 6.0
CENTER_HOLE_D = 10.0
CORNER_HOLE_D = 6.0
CORNER_INSET = 10.0


def build_plate(
    length=LENGTH,
    width=WIDTH,
    thickness=THICKNESS,
    center_hole_d=CENTER_HOLE_D,
    corner_hole_d=CORNER_HOLE_D,
    inset=CORNER_INSET,
):
    body = Box(length, width, thickness)
    body -= Cylinder(center_hole_d / 2, thickness + 2)
    x = length / 2 - inset
    y = width / 2 - inset
    for px, py in ((x, y), (-x, y), (x, -y), (-x, -y)):
        body -= Pos(px, py, 0) * Cylinder(corner_hole_d / 2, thickness + 2)
    return body


show_object(build_plate(), name="plate")