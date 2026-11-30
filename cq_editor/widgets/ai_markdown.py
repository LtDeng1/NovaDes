# -*- coding: utf-8 -*-
"""Small Markdown renderer for assistant replies.

ZCode renders answers as Markdown with a fixed reading hierarchy: body and
headings from ``text-ui-*``, inline code in mono one step below body, and code
blocks in their own surface.  QLabel's rich-text subset is enough for that
without pulling in a Markdown dependency:

* headings h1-h6, bold/italic, inline code, links;
* bullet and numbered lists;
* fenced code blocks (``` or ~~~) rendered as a shaded mono block.

Everything else stays literal text, which is safer than silently dropping it.
"""

from __future__ import annotations

import html
import re

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_BULLET = re.compile(r"^\s*[-*+]\s+(.*)$")
_NUMBERED = re.compile(r"^\s*\d+[.)]\s+(.*)$")
_FENCE = re.compile(r"^\s*(```|~~~)\s*([\w+-]*)\s*$")
_INLINE_CODE = re.compile(r"`([^`]+)`")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<!\*)\*([^*\n]+)\*(?!\*)")
_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")


def _inline(text, tokens):
    """Escapes and applies inline spans; code first so it wins over emphasis."""
    parts = []
    for index, chunk in enumerate(_INLINE_CODE.split(text)):
        if index % 2:
            parts.append(
                '<code style="font-family:\'Cascadia Mono\',Consolas,monospace;'
                "font-size:12px;color:{};background-color:{};\">&nbsp;{}&nbsp;</code>".format(
                    tokens["text"], tokens["bg_card_alt"], html.escape(chunk)
                )
            )
            continue
        escaped = html.escape(chunk)
        escaped = _BOLD.sub(r"<b>\1</b>", escaped)
        escaped = _ITALIC.sub(r"<i>\1</i>", escaped)
        escaped = _LINK.sub(
            r'<a href="\2" style="color:%s;">\1</a>' % tokens["accent"], escaped
        )
        parts.append(escaped)
    return "".join(parts)


def _code_block(lines, tokens):
    body = html.escape("\n".join(lines)) or " "
    return (
        '<table width="100%" cellspacing="0" cellpadding="8" '
        'style="margin:6px 0;background-color:{bg};'
        'border:1px solid {border};">'
        '<tr><td><pre style="margin:0;font-family:\'Cascadia Mono\',Consolas,'
        'monospace;font-size:12px;color:{fg};">{body}</pre></td></tr></table>'
    ).format(
        bg=tokens["bg_input"],
        border=tokens["border"],
        fg=tokens["text_secondary"],
        body=body,
    )


def render_markdown(text, tokens):
    """Converts assistant Markdown to the HTML subset QLabel understands."""
    text = (text or "").replace("\r\n", "\n")
    if not text.strip():
        return ""

    out = []
    paragraph = []
    items = []
    ordered = False
    code = []
    in_code = False

    def flush_paragraph():
        if paragraph:
            out.append(
                '<p style="margin:0 0 6px 0;line-height:150%;">{}</p>'.format(
                    _inline(" ".join(paragraph), tokens)
                )
            )
            paragraph.clear()

    def flush_list():
        nonlocal ordered
        if items:
            tag = "ol" if ordered else "ul"
            style = "margin:0 0 6px 0;padding-left:18px;line-height:150%;"
            entries = "".join(
                "<li style=\"margin:2px 0;\">{}</li>".format(_inline(item, tokens))
                for item in items
            )
            out.append('<{} style="{}">{}</{}>'.format(tag, style, entries, tag))
            items.clear()
        ordered = False

    for raw in text.split("\n"):
        fence = _FENCE.match(raw)
        if fence:
            if in_code:
                out.append(_code_block(code, tokens))
                code.clear()
                in_code = False
            else:
                flush_paragraph()
                flush_list()
                in_code = True
            continue
        if in_code:
            code.append(raw)
            continue

        heading = _HEADING.match(raw)
        if heading:
            flush_paragraph()
            flush_list()
            level = len(heading.group(1))
            sizes = {1: 18, 2: 16}
            size = sizes.get(level, 14)
            out.append(
                '<p style="margin:8px 0 4px 0;font-size:{}px;font-weight:600;">{}</p>'.format(
                    size, _inline(heading.group(2), tokens)
                )
            )
            continue

        bullet = _BULLET.match(raw)
        numbered = _NUMBERED.match(raw)
        if bullet or numbered:
            flush_paragraph()
            if numbered and not ordered and not items:
                ordered = True
            items.append((bullet or numbered).group(1))
            continue

        if not raw.strip():
            flush_paragraph()
            flush_list()
            continue

        flush_list()
        paragraph.append(raw.strip())

    if in_code:
        out.append(_code_block(code, tokens))
    flush_paragraph()
    flush_list()
    return "".join(out)
