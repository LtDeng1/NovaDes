# -*- coding: utf-8 -*-
"""Builds the complete application stylesheet from design tokens."""

from string import Template

from .qss_base import QSS_BASE
from .qss_agent import QSS_AGENT
from .qss_diagnostics import QSS_DIAGNOSTICS
from .qss_model_menu import QSS_MODEL_MENU
from .qss_model_settings import QSS_MODEL_SETTINGS
from .qss_pages import QSS_PAGES
from .qss_panels import QSS_PANELS
from .qss_plan_queue import QSS_PLAN_QUEUE
from .qss_settings import QSS_SETTINGS
from .qss_sidebar import QSS_SIDEBAR
from .qss_widgets import QSS_WIDGETS


def build_qss(tokens):
    """Renders the QSS templates with the given token dict."""
    return "\n".join(
        Template(part).substitute(tokens)
        for part in (
            QSS_BASE,
            QSS_WIDGETS,
            QSS_PANELS,
            QSS_SIDEBAR,
            QSS_SETTINGS,
            QSS_PAGES,
            QSS_DIAGNOSTICS,
            QSS_AGENT,
            QSS_PLAN_QUEUE,
            QSS_MODEL_SETTINGS,
            QSS_MODEL_MENU,
        )
    )
