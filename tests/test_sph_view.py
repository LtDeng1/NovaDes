# -*- coding: utf-8 -*-
"""The SPH point cloud actually rasterises in the OCCT viewport.

Complements the headless agent tests: those prove frame -> AIS cloud, this
proves cloud -> pixels through the same display_many slot the host mixin
uses, and the same Dump primitive capture_viewport uses.
"""
from __future__ import annotations

import os

import numpy as np
import pytest
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QDialog

from cq_editor.agent.sph.viz import frame_cloud
from cq_editor.utils import layout
from cq_editor.widgets.viewer import OCCViewer

# tests/agent/test_delivery_status.py forces QT_QPA_PLATFORM=offscreen at
# import time; the offscreen platform never emits window exposure events,
# so waitExposed (and real rasterisation) cannot work there.  The pixel
# check runs on real window platforms and CI xvfb instead.
pytestmark = pytest.mark.skipif(
    os.environ.get("QT_QPA_PLATFORM", "") == "offscreen",
    reason="像素验证需要真实窗口平台（offscreen 无曝光事件）",
)


@pytest.fixture
def viewer(qtbot):
    win = QDialog()
    win.setFixedSize(600, 400)
    v = OCCViewer()
    layout(win, (v,), win)
    qtbot.addWidget(win)
    with qtbot.waitExposed(win):
        win.show()
    v.canvas.repaint()
    yield qtbot, v


def _dam_like_frame():
    xs = np.arange(25) * 0.00584 + 0.00292
    ys = np.arange(50) * 0.00584 + 0.00292
    grid_x, grid_y = np.meshgrid(xs, ys)
    points = np.column_stack(
        [grid_x.ravel(), grid_y.ravel(), np.zeros(grid_x.size)]
    )
    speed = grid_y.ravel() * 10.0  # vertical gradient -> colour ramp
    velocity = np.column_stack([speed, np.zeros_like(speed), np.zeros_like(speed)])
    boundary = np.zeros(len(points))
    boundary[-777:] = 1  # virtual wall particles, hidden by default
    return {
        "points": points,
        "vectors": {"Velocity": velocity},
        "scalars": {
            "Pressure": np.linspace(0, 1000, len(points)),
            "BoundaryType": boundary,
        },
    }


def test_sph_cloud_displays_and_dumps_coloured_pixels(viewer, tmp_path):
    _, v = viewer
    cloud, info = frame_cloud(_dam_like_frame(), "velocity")
    assert info["particles"] == 1250 - 777

    v.display_many([cloud])
    v.fit()
    v.redraw()

    target = tmp_path / "sph_frame.png"
    v._get_view().Dump(str(target))
    assert target.is_file()
    assert target.stat().st_size > 3_000

    image = QImage(str(target))
    assert not image.isNull()
    sampled = {
        image.pixel(x, y)
        for x in range(0, image.width(), 5)
        for y in range(0, image.height(), 5)
    }
    # A gradient background alone compresses to few colours; the coloured
    # particle ramp must add many distinct pixel values.
    assert len(sampled) > 50