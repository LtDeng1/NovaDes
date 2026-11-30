#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Wed May 23 22:02:30 2018

@author: adam
"""

from functools import reduce
from operator import add
from logbook import Logger

from PySide6.QtCore import Slot as pyqtSlot, QSettings


class MainMixin(object):

    name = "Main"
    org = "Unknown"

    components = {}
    docks = {}
    preferences = None

    def __init__(self):

        self.settings = QSettings(self.org, self.name)

    def registerComponent(self, name, component, dock=None):

        self.components[name] = component

        if dock:
            self.docks[name] = dock(component)

    def saveWindow(self):

        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("windowState", self.saveState())

    def restoreWindow(self):

        if self.settings.value("geometry"):
            self.restoreGeometry(self.settings.value("geometry"))
        if self.settings.value("windowState"):
            self.restoreState(self.settings.value("windowState"))

    def savePreferences(self):

        settings = self.settings

        if self.preferences:
            settings.setValue("General", self.preferences.saveState())

        for comp in (c for c in self.components.values() if c.preferences):
            settings.setValue(comp.name, comp.preferences.saveState())

    @staticmethod
    def _restore_setting(settings, key):
        """Reads a stored preference, dropping values this PySide6 cannot decode.

        Settings written by an older PySide6/Python may fail QDataStream
        deserialization; falling back to defaults is better than refusing to
        start, and removing the key makes the next start clean.
        """
        try:
            return settings.value(key)
        except RuntimeError:
            settings.remove(key)
            return None

    def restorePreferences(self):

        settings = self.settings

        if self.preferences:
            value = self._restore_setting(settings, "General")
            if value:
                self.preferences.restoreState(value, removeChildren=False)

        for comp in (c for c in self.components.values() if c.preferences):
            value = self._restore_setting(settings, comp.name)
            if value:
                comp.preferences.restoreState(value, removeChildren=False)

    def saveComponentState(self):

        settings = self.settings

        for comp in self.components.values():
            comp.saveComponentState(settings)

    def restoreComponentState(self):

        settings = self.settings

        for comp in self.components.values():
            comp.restoreComponentState(settings)


class ComponentMixin(object):

    name = "Component"
    preferences = None

    _actions = {}

    def __init__(self):

        if self.preferences:
            self.preferences.sigTreeStateChanged.connect(self.updatePreferences)

        self._logger = Logger(self.name)

    def menuActions(self):

        return self._actions

    def toolbarActions(self):

        if len(self._actions) > 0:
            return reduce(add, [a for a in self._actions.values()])
        else:
            return []

    @pyqtSlot(object, object)
    def updatePreferences(self, *args):

        pass

    def saveComponentState(self, store):

        pass

    def restoreComponentState(self, store):

        pass
