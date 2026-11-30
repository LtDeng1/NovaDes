# -*- coding: utf-8 -*-
"""Full-page workspace views (automations and the plugin market)."""

from .automations_page import AutomationsPage
from .host import PAGE_AUTOMATIONS, PAGE_PLUGINS, PageHost
from .plugin_market_page import PluginMarketPage
from .shell import PageShell

__all__ = [
    "PAGE_AUTOMATIONS",
    "PAGE_PLUGINS",
    "AutomationsPage",
    "PageHost",
    "PageShell",
    "PluginMarketPage",
]
