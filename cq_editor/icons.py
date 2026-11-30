#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Fri May 25 14:47:10 2018

@author: adam
"""

import sys
from pathlib import Path

from PySide6.QtGui import QIcon

from . import icons_res


def _bundled(*parts):
    """Finds a file in the source tree or inside a PyInstaller bundle."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base.joinpath(*parts)


def _app_icon():
    """Prefers the multi-size ICO so taskbar and tray icons stay sharp.

    Built on first use: decoding the ICO needs a live QGuiApplication.
    """
    app_icon = QIcon()
    ico = _bundled("icons", "cadquery_logo_dark.ico")
    if ico.is_file():
        app_icon.addFile(str(ico))
    app_icon.addFile(":/images/icons/cadquery_logo_dark.svg")
    return app_icon


# Icons that must not be built at import time, before QApplication exists.
_lazy_icons = {"app": _app_icon}
_icons = {}

import qtawesome as qta

# Menu/toolbar actions are built once per session, so their icons must stay
# readable on both the light and the dark background.
_STATIC_ICON_COLOR = "#7a7f88"

try:
    qta.set_defaults(color="#cccccc", color_active="#ffffff")
except Exception:
    pass

_icons_specs = {
    "new": (("fa5.file",), {}),
    "open": (("fa5.folder-open",), {}),
    # borrowed from spider-ide
    "autoreload": [
        ("fa5s.redo-alt", "fa5.clock"),
        {
            "options": [
                {"scale_factor": 0.75, "offset": (-0.1, -0.1)},
                {"scale_factor": 0.5, "offset": (0.25, 0.25)},
            ]
        },
    ],
    "save": (("fa5.save",), {}),
    "save_as": (
        ("fa5.save", "fa5s.pencil-alt"),
        {
            "options": [
                {
                    "scale_factor": 1,
                },
                {"scale_factor": 0.8, "offset": (0.2, 0.2)},
            ]
        },
    ),
    "run": (("fa5s.play",), {}),
    "debug": (("fa5s.bug",), {}),
    "delete": (("fa5s.trash",), {}),
    "delete-many": (
        (
            "fa5s.trash",
            "fa5s.trash",
        ),
        {
            "options": [
                {"scale_factor": 0.8, "offset": (0.2, 0.2), "color": "gray"},
                {"scale_factor": 0.8},
            ]
        },
    ),
    "help": (("fa5s.life-ring",), {}),
    "about": (("fa5s.info",), {}),
    "preferences": (("fa5s.cogs",), {}),
    "inspect": (
        ("fa5s.cubes", "fa5s.search"),
        {"options": [{"scale_factor": 0.8, "offset": (0, 0), "color": "gray"}, {}]},
    ),
    "screenshot": (("fa5s.camera",), {}),
    "screenshot-save": (
        ("fa5.save", "fa5s.camera"),
        {
            "options": [
                {"scale_factor": 0.8},
                {"scale_factor": 0.8, "offset": (0.2, 0.2)},
            ]
        },
    ),
    "toggle-comment": (("fa5s.hashtag",), {}),
    "search": (("fa5s.search",), {}),
    "arrow-step-over": (("fa5s.step-forward",), {}),
    "arrow-step-in": (("fa5s.angle-down",), {}),
    "arrow-continue": (("fa5s.arrow-right",), {}),
    "clear": (("fa5s.eraser",), {}),
    "clear-2": (("fa5s.broom",), {}),
    "edit": (("fa5s.code",), {}),
    "tree": (("fa5s.sitemap",), {}),
    "console": (("fa5s.terminal",), {}),
    "variable": (("fa5s.list-ul",), {}),
    "log": (("fa5s.file-alt",), {}),
}


def icon(name):

    if name in _lazy_icons:
        _icons[name] = _lazy_icons.pop(name)()

    if name in _icons:
        return _icons[name]

    if name in _icons_specs:
        args, kwargs = _icons_specs[name]
        kwargs = dict(kwargs)
        kwargs.setdefault("color", _STATIC_ICON_COLOR)
        return qta.icon(*args, **kwargs)

    try:
        return qta.icon(name, color=_STATIC_ICON_COLOR)
    except Exception:
        return QIcon()
