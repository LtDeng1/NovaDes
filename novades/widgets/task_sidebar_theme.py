# -*- coding: utf-8 -*-
"""Theme refresh helper for the ZCode-style sidebar rows and footer."""

from PySide6.QtCore import QSize
import qtawesome as qta

from ..theme import tokens_for


def apply_sidebar_theme(sidebar, theme_name):
    """Recolours sidebar icons and every per-row pixmap after a theme switch."""
    sidebar._theme = theme_name
    tokens = tokens_for(theme_name)

    for row in (sidebar.btn_new_task, sidebar.btn_automation, sidebar.btn_plugins):
        row.apply_theme(tokens)

    for btn, name in (
        (sidebar.btn_search, "fa5s.search"),
        (sidebar.btn_filter, "fa5s.sliders-h"),
        (sidebar.btn_add_proj, "fa5s.folder-plus"),
    ):
        btn.setIcon(qta.icon(name, color=tokens["text_muted"]))
        btn.setIconSize(QSize(14, 14))

    sidebar.rail_icon.setPixmap(
        qta.icon("fa5s.cube", color=tokens["text_muted"]).pixmap(16, 16)
    )
    sidebar.footer.apply_theme(tokens)

    for list_widget in (sidebar.task_list, sidebar.project_list):
        for i in range(list_widget.count()):
            widget = list_widget.itemWidget(list_widget.item(i))
            if hasattr(widget, "apply_theme"):
                widget.apply_theme(tokens)

    sidebar._update_collapse_tooltips(sidebar.is_collapsed)
