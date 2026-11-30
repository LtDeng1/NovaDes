# -*- coding: utf-8 -*-
"""Height fitting for the reasoning block's inner text editor.

Split out of ``ai_reasoning_row`` so both files stay under the 300-line limit.
The row owns the widgets; this module owns the measuring rule.

The body is a read-only ``QPlainTextEdit``, so the text itself never has to be
resized to the full document height.  It only has to be tall enough for the
visible part, capped at ``CONTENT_MAX_HEIGHT``; the editor scrolls the rest.
Measuring a ``QPlainTextDocumentLayout`` with ``documentSize()`` returns line
counts, not pixels, so the block rectangles are summed instead.
"""

from PySide6.QtCore import Qt

CONTENT_MAX_HEIGHT = 240
CONTENT_MIN_HEIGHT = 40


def body_height(editor):
    """Exact wrapped pixel height of the editor's document."""
    doc = editor.document()
    layout = doc.documentLayout()
    total = 0.0
    block = doc.begin()
    while block.isValid():
        total += layout.blockBoundingRect(block).height()
        block = block.next()
    return total


def fit_body(body):
    """Pins the editor to the wrapped text, capped at ``CONTENT_MAX_HEIGHT``."""
    height = body_height(body)
    target = max(CONTENT_MIN_HEIGHT, min(CONTENT_MAX_HEIGHT, int(height) + 10))
    if body.height() != target:
        body.setFixedHeight(target)
    body.setVerticalScrollBarPolicy(
        Qt.ScrollBarPolicy.ScrollBarAsNeeded
        if height + 10 > CONTENT_MAX_HEIGHT
        else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    )