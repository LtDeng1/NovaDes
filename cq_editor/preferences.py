# -*- coding: utf-8 -*-
"""Compatibility shim for the old pyqtgraph preferences dialog.

The UI now lives in :mod:`cq_editor.settings` and follows ZCode's left-nav
settings page; the old import path and class names keep working.
"""

from PySide6.QtWidgets import QTreeWidgetItem

from .settings import SettingsDialog


class PreferencesTreeItem(QTreeWidgetItem):
    """Kept for callers that imported the old tree item class."""

    def __init__(self, name, widget=None):
        # QTreeWidgetItem treats a plain string as a column list, so normalise
        # to a one-column tuple (the old dialog also passed a tuple).
        texts = name if isinstance(name, (list, tuple)) else (str(name),)
        super(PreferencesTreeItem, self).__init__(list(texts))
        self.widget = widget


PreferencesWidget = SettingsDialog

__all__ = ["PreferencesWidget", "PreferencesTreeItem"]
