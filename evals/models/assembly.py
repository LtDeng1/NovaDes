# -*- coding: utf-8 -*-
"""Two-object assembly: drilled base plate and a seated pin."""
from build123d import *

BASE_LENGTH = 60.0
BASE_DEPTH = 40.0
BASE_THICKNESS = 6.0
HOLE_D = 6.0
PIN_D = 12.0
PIN_HEIGHT = 20.0


def build_base(length=BASE_LENGTH, depth=BASE_DEPTH, thickness=BASE_THICKNESS):
    body = Box(
        length, depth, thickness,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    for x in (-length / 2 + 8, length / 2 - 8):
        for y in (-depth / 2 + 8, depth / 2 - 8):
            body -= Pos(x, y, -1) * Cylinder(
                HOLE_D / 2,
                thickness + 2,
                align=(Align.CENTER, Align.CENTER, Align.MIN),
            )
    return body


def build_pin(diameter=PIN_D, height=PIN_HEIGHT):
    return Cylinder(
        diameter / 2,
        height,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )


show_object(build_base(), name="assembly_base")
show_object(
    Pos(0, 0, BASE_THICKNESS) * build_pin(),
    name="assembly_pin",
)