# -*- coding: utf-8 -*-
"""Compatibility shim for the old flat model-settings dialog.

The dialog now lives in :mod:`cq_editor.widgets.model_settings`, rebuilt after
ZCode's provider section (rail + detail).  The old import path keeps working.
"""
from .model_settings import AgentSettingsDialog

__all__ = ["AgentSettingsDialog"]
