# -*- coding: utf-8 -*-
"""Shared CAD script namespace injection for both Debugger and cad_worker.

Keeping this Qt-free ensures manual F5 runs and isolated AI worker runs
expose identical helpers (``show_object``, ``show``, ``debug``, ``rand_color``,
``log``, ``bd``/``build123d``, optional ``cq``, and ``bd.__all__``).
"""
from __future__ import annotations

from contextlib import suppress
from inspect import currentframe
from random import randrange
from typing import Any, Callable

import build123d as bd

try:
    import cadquery as cq
except ImportError:  # pragma: no cover - optional dependency
    cq = None

RANDOM_SEED = 59798267586177


def rand_color(alpha: float = 0.0, cfloat: bool = False):
    """Generate a muted random color tuple or dict for ``show_object``."""
    lower = 10
    upper = 100
    if cfloat:
        return (
            randrange(lower, upper) / 255,
            randrange(lower, upper) / 255,
            randrange(lower, upper) / 255,
            alpha,
        )
    return {
        "alpha": alpha,
        "color": (
            randrange(lower, upper),
            randrange(lower, upper),
            randrange(lower, upper),
        ),
    }


def _infer_name(obj: Any, frame: Any) -> str:
    if frame is not None:
        frame_locals = frame.f_locals
        try:
            return list(frame_locals.keys())[list(frame_locals.values()).index(obj)]
        except ValueError:
            pass
    return str(id(obj))


def inject_cad_namespace(
    namespace: dict[str, Any],
    *,
    on_show: Callable[[Any, str, dict[str, Any]], None],
    on_log: Callable[[str], None] | None = None,
    bd_mod: Any = None,
    cq_mod: Any = ...,
) -> set[str]:
    """Injects CAD helpers into ``namespace`` and returns removable keys."""
    active_bd = bd_mod if bd_mod is not None else bd
    active_cq = cq if cq_mod is ... else cq_mod

    def _show_object(obj, name=None, options=None, **kwargs):
        opts = dict(options or {})
        opts.update(kwargs)
        resolved = name or _infer_name(obj, getattr(currentframe(), "f_back", None))
        on_show(obj, resolved, opts)

    def _debug(obj, name=None):
        resolved = name or _infer_name(obj, getattr(currentframe(), "f_back", None))
        on_show(obj, resolved, {"color": "red", "alpha": 0.2})

    namespace["show_object"] = _show_object
    namespace["show"] = _show_object
    namespace["debug"] = _debug
    namespace["rand_color"] = rand_color
    namespace["log"] = (lambda value: on_log(str(value))) if on_log else (lambda value: print(str(value)))
    namespace["bd"] = active_bd
    namespace["build123d"] = active_bd
    if active_cq is not None:
        namespace["cq"] = active_cq
    for name in getattr(active_bd, "__all__", []):
        with suppress(AttributeError):
            namespace[name] = getattr(active_bd, name)

    return set(namespace) - {"bd", "build123d", "cq"}
