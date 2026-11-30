# -*- coding: utf-8 -*-
"""The expanded tool row may round floats, but only for display."""
from __future__ import annotations

import json

from cq_editor.widgets.ai_chat_tool_row import _pretty


def test_display_rounds_float_noise_without_touching_integers():
    raw = json.dumps(
        {"bbox_size": [10.000400000000001, 20.0, 30.0], "count": 3}
    )
    shown = _pretty(raw)
    payload = json.loads(shown)
    assert payload["bbox_size"] == [10.0004, 20.0, 30.0]
    assert payload["count"] == 3


def test_display_rounding_does_not_mutate_the_tool_result():
    raw = json.dumps({"x": 10.000400000000001})
    _pretty(raw)
    assert json.loads(raw)["x"] == 10.000400000000001