# -*- coding: utf-8 -*-
"""Shared SPH helpers: errors, cancellation and Windows->WSL paths."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ..wsl import wsl_command, wsl_path


class SphError(Exception):
    """SPH setup or execution failed; the message is user-facing."""


def is_cancelled(cancel: Any) -> bool:
    return bool(getattr(cancel, "is_set", lambda: False)())


def cancel_result() -> dict[str, Any]:
    return {
        "ok": False,
        "cancelled": True,
        "error": "cancelled",
        "message": "SPH 仿真已取消。",
    }


def win_to_wsl(path: str | Path) -> str:
    """Converts a Windows drive path to its /mnt/<drive> WSL form.

    Already-POSIX paths pass through unchanged so a caller may hand over a
    WSL-native path (e.g. a binary inside the distribution's own filesystem).
    UNC paths have no automatic /mnt mapping and are refused explicitly.
    """
    try:
        return wsl_path(path)
    except ValueError as exc:
        raise SphError(str(exc)) from exc


def wsl_distro() -> str:
    """The distribution named by NOVADES_SPH_WSL_DISTRO; empty = WSL default."""
    return os.environ.get("NOVADES_SPH_WSL_DISTRO", "").strip()


def wsl_argv(
    inner: list[str],
    cwd: str | Path | None = None,
    distro: str = "",
) -> list[str]:
    """Builds a wsl.exe argv that runs ``inner`` without a Windows shell.

    argv is passed straight to CreateProcess; no shell means no quoting or
    glob surprises.  ``--cd`` sets the Linux working directory, which the
    solver requires because it reads ./config.ini from there.
    """
    name = (distro or wsl_distro()).strip()
    try:
        return wsl_command(inner, cwd, name)
    except ValueError as exc:
        raise SphError(str(exc)) from exc


__all__ = [
    "SphError",
    "cancel_result",
    "is_cancelled",
    "win_to_wsl",
    "wsl_argv",
    "wsl_distro",
]
