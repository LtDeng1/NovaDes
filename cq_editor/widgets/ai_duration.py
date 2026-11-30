# -*- coding: utf-8 -*-
"""Duration wording shared by the reasoning block and the working composer.

ZCode keeps one wording for the same quantity ("思考 · 12 秒", "工作中 1 分 20 秒"),
so the formatter lives in its own module instead of being copied into both
widgets.  Units stay in Chinese because the whole NovaDes UI does.
"""


def format_duration(seconds) -> str:
    """Formats a positive second count with at most two units."""
    total = max(1, int(seconds or 0))
    if total < 60:
        return "{} 秒".format(total)
    minutes, rest = divmod(total, 60)
    if minutes < 60:
        return "{} 分 {} 秒".format(minutes, rest) if rest else "{} 分".format(minutes)
    hours, minutes = divmod(minutes, 60)
    return "{} 小时 {} 分".format(hours, minutes) if minutes else "{} 小时".format(hours)
