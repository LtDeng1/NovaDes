# -*- coding: utf-8 -*-
"""Tests for shared CAD script namespace injection (Debugger & cad_worker)."""
from types import ModuleType

from cq_editor.agent.script_env import RANDOM_SEED, inject_cad_namespace, rand_color


def test_rand_color_formats():
    rgb_dict = rand_color(alpha=0.5, cfloat=False)
    assert rgb_dict["alpha"] == 0.5
    assert len(rgb_dict["color"]) == 3

    rgba_tuple = rand_color(alpha=0.25, cfloat=True)
    assert len(rgba_tuple) == 4
    assert rgba_tuple[3] == 0.25
    assert all(0.0 <= c <= 1.0 for c in rgba_tuple[:3])


def test_inject_cad_namespace_and_name_inference():
    mod = ModuleType("__test_cad__")
    shown = []
    logged = []

    injected = inject_cad_namespace(
        mod.__dict__,
        on_show=lambda obj, name, opts: shown.append((obj, name, opts)),
        on_log=logged.append,
        cq_mod=None,
    )

    assert "show_object" in injected
    assert "show" in injected
    assert "debug" in injected
    assert "bd" not in injected
    assert "build123d" not in injected
    assert "cq" not in mod.__dict__
    assert isinstance(RANDOM_SEED, int)

    exec(
        "my_box = Box(1, 1, 1)\n"
        "show_object(my_box)\n"
        "debug(my_box)\n"
        "log('ok')\n",
        mod.__dict__,
    )

    assert len(shown) == 2
    assert shown[0][1] == "my_box"
    assert shown[1][1] == "my_box"
    assert shown[1][2] == {"color": "red", "alpha": 0.2}
    assert logged == ["ok"]
