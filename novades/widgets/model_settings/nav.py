# -*- coding: utf-8 -*-
"""Provider navigation rail for the model settings page.

ZCode's ``ModelProviderSectionNavigation`` is a 224px column inside the
settings card: a 28px group header (预置供应商 / 自定义供应商) and 32px rows with
a logo, a truncated name and a 2px status dot.  Preset rows are fixed; custom
rows can be dragged into a different order.
"""
from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ...agent.profiles import PRESETS
from ..elided_label import ElidedLabel
from .controls import ProfileLogo, StatusDot

ROW_HEIGHT = 32
RAIL_WIDTH = 224
_DRAG_START = 6


class NavItem(QFrame):
    """One provider row: 16px logo, name, status dot."""

    activated = Signal(str)
    dragMoved = Signal(str, QPoint)  # (profile id, global position)
    dragFinished = Signal(str)

    def __init__(self, profile, parent=None):
        super(NavItem, self).__init__(parent)
        self.profile_id = profile.id
        self.setObjectName("model_nav_item")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFixedHeight(ROW_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setProperty("selected", False)
        self.setProperty("reorderable", not profile.is_preset)
        self._press_pos = None
        self._dragging = False

        row = QHBoxLayout(self)
        row.setContentsMargins(8, 0, 8, 0)
        row.setSpacing(8)

        self.logo = ProfileLogo(16, self)
        self.logo.set_profile(profile)
        row.addWidget(self.logo, 0, Qt.AlignmentFlag.AlignVCenter)

        self.label = ElidedLabel(profile.name, self)
        self.label.setObjectName("model_nav_label")
        self.label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        row.addWidget(self.label, 1)

        self.dot = StatusDot(self)
        self.dot.set_status(profile.status)
        row.addWidget(self.dot, 0, Qt.AlignmentFlag.AlignVCenter)
        self.setToolTip("{}（{}）".format(profile.name, _status_text(profile.status)))

    # ------------------------------------------------------------------
    def set_selected(self, selected: bool) -> None:
        if self.property("selected") == bool(selected):
            return
        self.setProperty("selected", bool(selected))
        _repolish(self)

    def apply_theme(self, theme_name: str) -> None:
        self.logo.apply_theme(theme_name)
        self.dot.apply_theme(theme_name)

    # ------------------------------------------------------------------
    def mousePressEvent(self, event):  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
            self._dragging = False
            if self.property("reorderable"):
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super(NavItem, self).mousePressEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802 - Qt override
        if self._press_pos is None or not self.property("reorderable"):
            return
        moved = (event.position().toPoint() - self._press_pos).manhattanLength()
        if moved < _DRAG_START:
            return
        self._dragging = True
        self.dragMoved.emit(self.profile_id, event.globalPosition().toPoint())
        super(NavItem, self).mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802 - Qt override
        was_dragging = self._dragging
        self._press_pos = None
        self._dragging = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if was_dragging:
            self.dragFinished.emit(self.profile_id)
            return
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            self.activated.emit(self.profile_id)
        super(NavItem, self).mouseReleaseEvent(event)


def _status_text(status: str) -> str:
    return {
        "disabled": "已停用",
        "ready": "就绪",
        "unavailable": "缺少配置",
    }.get(status, status)


def _repolish(widget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class NavGroupHeader(QLabel):
    """``h-7 text-ui-sm font-semibold text-foreground-subtlest``."""

    def __init__(self, text="", parent=None):
        super(NavGroupHeader, self).__init__(text, parent)
        self.setObjectName("model_nav_group")
        self.setFixedHeight(28)


class ProviderNavRail(QWidget):
    """The provider column; owns no data, only the projection it is handed."""

    profileSelected = Signal(str)
    reorderRequested = Signal(list)  # full custom-profile id order

    def __init__(self, parent=None):
        super(ProviderNavRail, self).__init__(parent)
        self.setObjectName("model_nav_rail")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(RAIL_WIDTH)
        self._theme = "Dark"
        self._profiles = []
        self._items = {}
        self._selected = ""
        self._drag_id = ""
        self._drag_target = ""

        column = QVBoxLayout(self)
        column.setContentsMargins(8, 8, 8, 8)
        column.setSpacing(10)

        self.preset_header = NavGroupHeader("预置供应商", self)
        column.addWidget(self.preset_header)
        self.preset_host = QWidget(self)
        self.preset_layout = QVBoxLayout(self.preset_host)
        self.preset_layout.setContentsMargins(0, 0, 0, 0)
        self.preset_layout.setSpacing(4)
        column.addWidget(self.preset_host)

        self.custom_header = NavGroupHeader("自定义供应商", self)
        column.addWidget(self.custom_header)
        self.custom_host = QWidget(self)
        self.custom_layout = QVBoxLayout(self.custom_host)
        self.custom_layout.setContentsMargins(0, 0, 0, 0)
        self.custom_layout.setSpacing(4)
        column.addWidget(self.custom_host)
        column.addStretch(1)

    # ------------------------------------------------------------------
    def set_profiles(self, profiles, selected: str = "") -> None:
        self._profiles = list(profiles or [])
        self._selected = selected
        self._rebuild()

    def items(self):
        return [self._items[key] for key in self._items]

    def selected_id(self) -> str:
        return self._selected

    def _rebuild(self) -> None:
        for layout in (self.preset_layout, self.custom_layout):
            while layout.count():
                item = layout.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.setParent(None)
                    widget.deleteLater()
        self._items = {}
        preset_count = 0
        custom_count = 0
        for profile in self._profiles:
            item = NavItem(profile, self)
            item.activated.connect(self._on_activated)
            item.dragMoved.connect(self._on_drag_moved)
            item.dragFinished.connect(self._on_drag_finished)
            item.set_selected(profile.id == self._selected)
            item.apply_theme(self._theme)
            self._items[profile.id] = item
            if profile.is_preset:
                self.preset_layout.addWidget(item)
                preset_count += 1
            else:
                self.custom_layout.addWidget(item)
                custom_count += 1
        # ZCode hides the custom group entirely while it has no providers.
        self.custom_header.setVisible(custom_count > 0)
        self.custom_host.setVisible(custom_count > 0)
        self.preset_header.setVisible(preset_count > 0)

    def _on_activated(self, profile_id: str) -> None:
        self._selected = profile_id
        for key, item in self._items.items():
            item.set_selected(key == profile_id)
        self.profileSelected.emit(profile_id)

    # ------------------------------------------------------------------
    # Drag reorder (custom providers only)
    # ------------------------------------------------------------------
    def _on_drag_moved(self, profile_id: str, global_pos) -> None:
        self._drag_id = profile_id
        target = self._item_at(global_pos)
        if target is None or target.profile_id == profile_id:
            return
        if target.profile_id == self._drag_target:
            return
        self._drag_target = target.profile_id
        for key, item in self._items.items():
            item.setProperty("dropTarget", key == self._drag_target)
            _repolish(item)

    def _on_drag_finished(self, profile_id: str) -> None:
        source, target = profile_id, self._drag_target
        self._drag_id = ""
        self._drag_target = ""
        for item in self._items.values():
            item.setProperty("dropTarget", False)
            _repolish(item)
        if not source or not target or source == target:
            return
        order = [p.id for p in self._profiles if not p.is_preset]
        if source not in order or target not in order:
            return
        order.remove(source)
        order.insert(order.index(target), source)
        self.reorderRequested.emit(order)

    def _item_at(self, global_pos):
        for item in self._items.values():
            top = item.mapToGlobal(QPoint(0, 0)).y()
            if top <= global_pos.y() <= top + item.height():
                return item
        return None

    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        for item in self._items.values():
            item.apply_theme(theme_name)


def preset_names():
    """Labels of the presets, in catalogue order (used by tests)."""
    return [preset["label"] for preset in PRESETS]


__all__ = ["NavItem", "ProviderNavRail", "RAIL_WIDTH", "ROW_HEIGHT", "preset_names"]
