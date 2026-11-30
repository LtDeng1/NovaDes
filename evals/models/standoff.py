# -*- coding: utf-8 -*-
"""10 mm standoff, 20 mm tall, with a 5 mm through bore."""
from build123d import *

OUTER_D = 10.0
BORE_D = 5.0
HEIGHT = 20.0


def build_standoff(outer_d=OUTER_D, bore_d=BORE_D, height=HEIGHT):
    body = Cylinder(
        outer_d / 2,
        height,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    body -= Pos(0, 0, -1) * Cylinder(
        bore_d / 2,
        height + 2,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    return body


show_object(build_standoff(), name="standoff")