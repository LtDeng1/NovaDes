# -*- coding: utf-8 -*-
"""Local plugin catalog for NovaDes (ZCode's 「插件技能」 page)."""

from .catalog import builtin_plugins
from .model import (
    CATEGORY_LABELS,
    FEA_SOLVER_API_VERSION,
    KIND_FEA_SOLVER,
    SEGMENT_COMMUNITY,
    SEGMENT_PERSONAL,
    SEGMENT_PUBLIC,
    SOURCE_LOCAL,
    SOURCE_OFFICIAL,
    MarketplaceSource,
    PluginRecord,
    read_manifest,
)
from .store import PluginStore, default_plugins_path

__all__ = [
    "CATEGORY_LABELS",
    "FEA_SOLVER_API_VERSION",
    "KIND_FEA_SOLVER",
    "SEGMENT_COMMUNITY",
    "SEGMENT_PERSONAL",
    "SEGMENT_PUBLIC",
    "SOURCE_LOCAL",
    "SOURCE_OFFICIAL",
    "MarketplaceSource",
    "PluginRecord",
    "PluginStore",
    "builtin_plugins",
    "default_plugins_path",
    "read_manifest",
]
