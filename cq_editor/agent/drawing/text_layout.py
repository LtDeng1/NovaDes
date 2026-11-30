# -*- coding: utf-8 -*-
"""Small dependency-free text wrapping helpers for drawing notes."""
from __future__ import annotations

from typing import Callable


def _tokens(paragraph: str) -> list[str]:
    tokens: list[str] = []
    buffer: list[str] = []
    for char in paragraph:
        if char.isspace():
            if buffer:
                tokens.append("".join(buffer))
                buffer.clear()
            tokens.append(" ")
        elif ord(char) >= 0x2E80:
            if buffer:
                tokens.append("".join(buffer))
                buffer.clear()
            tokens.append(char)
        else:
            buffer.append(char)
    if buffer:
        tokens.append("".join(buffer))
    return tokens


def _split_long(token: str, width: float, measure: Callable[[str], float]) -> list[str]:
    pieces: list[str] = []
    current = ""
    for char in token:
        if current and measure(current + char) > width:
            pieces.append(current)
            current = char
        else:
            current += char
    if current:
        pieces.append(current)
    return pieces


def wrap_lines(
    text: str,
    width: float,
    measure: Callable[[str], float],
) -> list[str]:
    """Wraps a paragraph by words and CJK characters, preserving newlines."""
    lines: list[str] = []
    for paragraph in str(text).replace("\r", "").split("\n"):
        current = ""
        for token in _tokens(paragraph):
            if token == " " and not current:
                continue
            candidate = current + token
            if measure(candidate) <= width:
                current = candidate
                continue
            if current:
                lines.append(current.rstrip())
                current = ""
            if token == " ":
                continue
            if measure(token) <= width:
                current = token
                continue
            pieces = _split_long(token, width, measure)
            lines.extend(pieces[:-1])
            current = pieces[-1] if pieces else ""
        lines.append(current.rstrip())
    return lines


def draw_wrapped(
    canvas,
    text: str,
    x: float,
    y: float,
    width: float,
    size: float,
    leading: float | None = None,
    max_lines: int = 0,
    gray: float = 0.1,
) -> float:
    """Draws wrapped text top-down and returns the next baseline."""
    leading = leading or size * 1.35
    measure = lambda value: canvas.string_width(value, size)
    lines = wrap_lines(text, width, measure)
    if max_lines:
        lines = lines[:max_lines]
    for index, line in enumerate(lines):
        canvas.text(x, y - index * leading, line, size=size, gray=gray)
    return y - len(lines) * leading


__all__ = ["draw_wrapped", "wrap_lines"]