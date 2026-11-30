# -*- coding: utf-8 -*-
"""Read CalculiX ``.dat`` displacement, reaction and stress blocks."""
from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

_BLOCKS = {"displacements": "U", "forces": "RF", "stresses": "S"}
_BARE_EXPONENT = re.compile(r"(?<=\d)([+-]\d{3})\b")


def read_dat_text(text: str) -> dict[str, Any]:
    """Returns U, RF and S arrays from the printed text.

    U and RF rows are ``(node, x, y, z)``; S rows are
    ``(element, point, xx, yy, zz, xy, xz, yz)``.  Multiple blocks of
    one kind (one per part) are joined.
    """
    import numpy as np

    blocks: dict[str, list[str]] = {}
    current: list[str] | None = None
    titled = False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            current = current if titled else None
            titled = False
            continue
        title = stripped.split(" ", 1)[0].lower()
        titled = title in _BLOCKS and " for set " in stripped.lower()
        if titled:
            current = blocks.setdefault(_BLOCKS[title], [])
        elif current is not None:
            current.append(stripped)
    out: dict[str, Any] = {}
    for name, rows in blocks.items():
        body = "\n".join(rows)
        try:
            out[name] = np.loadtxt(io.StringIO(body), ndmin=2)
        except ValueError:
            out[name] = np.loadtxt(
                io.StringIO(_BARE_EXPONENT.sub(r"E\1", body)), ndmin=2
            )
    return out


def read_dat(path: str | Path) -> dict[str, Any]:
    target = Path(path)
    if not target.is_file():
        raise ValueError("CalculiX 没有写出 .dat：{}".format(target))
    return read_dat_text(target.read_text(encoding="utf-8", errors="replace"))


__all__ = ["read_dat", "read_dat_text"]