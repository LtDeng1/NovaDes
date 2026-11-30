# -*- coding: utf-8 -*-
"""Compact object-tree presentation: no property grid and no axis row.

The model tree itself is the useful part. The always-visible Parameter/Value
grid only repeats the selected row's name and display mode, and the X/Y/Z
checkbox row is a view setting rather than model data. Both are hidden here;
the axis controls move to a toolbar toggle with per-axis entries in the View
menu.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QCheckBox, QMenu, QToolButton
import qtawesome as qta

from .icons import icon

AXIS_SPECS = (
    ("X 轴", "#e05a5a"),
    ("Y 轴", "#7ad45c"),
    ("Z 轴", "#5a8fe0"),
)


def install(win):
    """Hides the redundant panes and adds axis controls after ``addLines()``."""
    object_tree = win.components.get("object_tree")
    if object_tree is None:
        return None

    hide_redundant_panes(object_tree)
    controls = AxisControls(object_tree)
    win.axis_controls = controls
    if not controls.valid:
        return controls

    _add_to_toolbar(win, controls)
    _add_to_view_menu(win, controls)
    return controls


def hide_redundant_panes(object_tree):
    """Collapses the property grid and the in-tree axis checkbox row."""
    properties = getattr(object_tree, "properties_editor", None)
    if properties is not None:
        properties.hide()

    helpers = getattr(object_tree, "helpers_tree", None)
    if helpers is not None:
        helpers.hide()


class AxisControls(object):
    """A master axis toggle plus one action per world axis."""

    def __init__(self, object_tree):
        self.object_tree = object_tree
        self.checkboxes = self._find_checkboxes()
        self._applying_all = False

        self.action = QAction(
            icon("fa5s.crosshairs"), "坐标轴", object_tree, checkable=True
        )
        self.action.setChecked(any(box.isChecked() for box in self.checkboxes))
        self.action.toggled.connect(self._set_all)

        self.axis_actions = []
        self.popup_menu = QMenu(object_tree)
        self.view_menu = QMenu("坐标轴", object_tree)
        self.view_menu.addAction(self.action)
        self.view_menu.addSeparator()

        for (label, color), checkbox in zip(AXIS_SPECS, self.checkboxes):
            axis_action = QAction(
                qta.icon("fa5s.circle", color=color),
                label,
                object_tree,
                checkable=True,
            )
            axis_action.setChecked(checkbox.isChecked())
            axis_action.setToolTip("显示或隐藏 {}".format(label))
            axis_action.toggled.connect(checkbox.setChecked)
            checkbox.toggled.connect(axis_action.setChecked)
            checkbox.toggled.connect(self._sync_action)
            self.axis_actions.append(axis_action)
            self.popup_menu.addAction(axis_action)
            self.view_menu.addAction(axis_action)

        self._update_tooltip()

    @property
    def valid(self):
        return len(self.checkboxes) == 3

    def _find_checkboxes(self):
        helpers = getattr(self.object_tree, "helpers_tree", None)
        holder = getattr(self.object_tree, "Helpers", None)
        if helpers is None or holder is None:
            return []

        boxes = []
        for col in range(3):
            container = helpers.itemWidget(holder, col)
            checkbox = (
                container.findChild(QCheckBox) if container is not None else None
            )
            if checkbox is not None:
                boxes.append(checkbox)
        return boxes

    def _set_all(self, checked):
        self._applying_all = True
        try:
            for checkbox in self.checkboxes:
                checkbox.setChecked(checked)
        finally:
            self._applying_all = False
        self._sync_action()

    def _sync_action(self, *_args):
        if self._applying_all:
            return

        any_visible = any(box.isChecked() for box in self.checkboxes)
        if self.action.isChecked() != any_visible:
            blocked = self.action.blockSignals(True)
            self.action.setChecked(any_visible)
            self.action.blockSignals(blocked)
        self._update_tooltip()

    def _update_tooltip(self):
        visible = sum(1 for box in self.checkboxes if box.isChecked())
        total = len(self.checkboxes)
        if visible == 0:
            state = "全部隐藏"
        elif visible == total:
            state = "全部显示"
        else:
            state = "显示 {}/{}".format(visible, total)
        self.action.setToolTip("坐标轴：{}（下拉可单独控制）".format(state))


def _add_to_toolbar(win, controls):
    toolbar = getattr(win, "toolbar", None)
    if toolbar is None:
        return

    button = QToolButton(toolbar)
    button.setObjectName("axis_menu_button")
    button.setDefaultAction(controls.action)
    button.setPopupMode(QToolButton.MenuButtonPopup)
    button.setToolButtonStyle(Qt.ToolButtonIconOnly)
    button.setMenu(controls.popup_menu)

    before = getattr(win, "_view_toolbar_separator", None)
    if before is not None:
        toolbar.insertWidget(before, button)
    else:
        toolbar.addWidget(button)


def _add_to_view_menu(win, controls):
    menu = getattr(win, "menu_view", None)
    if menu is None:
        return

    before = getattr(win, "_view_component_separator", None)
    if before is not None and before in menu.actions():
        menu.insertMenu(before, controls.view_menu)
    else:
        menu.addMenu(controls.view_menu)
