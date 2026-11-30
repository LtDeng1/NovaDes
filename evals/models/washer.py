# -*- coding: utf-8 -*-
"""30 mm washer, 12 mm bore, 3 mm thick."""
from build123d import *

OUTER_D = 30.0
INNER_D = 12.0
THICKNESS = 3.0


def build_washer(outer_d=OUTER_D, inner_d=INNER_D, thickness=THICKNESS):
    body = Cylinder(
        outer_d / 2,
        thickness,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    body -= Pos(0, 0, -1) * Cylinder(
        inner_d / 2,
        thickness + 2,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    return body


show_object(build_washer(), name="washer")