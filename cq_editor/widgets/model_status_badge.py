# -*- coding: utf-8 -*-
"""Permanent status-bar badges for model state and delivery acceptance."""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel

from ..agent.delivery_status import delivery_tooltip
from ..agent.model_status import status_tooltip


class ModelStatusBadge(QLabel):
    """Always-visible label: which model revision is on screen right now."""

    def __init__(self, parent=None):
        super().__init__("模型 · 尚未运行", parent)
        self.setObjectName("model_status")
        self.setProperty("tone", "neutral")
        self.status: dict[str, Any] = {}
        self.setToolTip("模型状态：尚未运行")

    def set_status(self, status: dict[str, Any] | None) -> None:
        data = status if isinstance(status, dict) else {}
        self.status = data
        label = str(data.get("label") or "状态未知")
        prefix = "" if label.startswith("模型") else "模型 · "
        self.setText(prefix + label)
        self.setProperty("tone", str(data.get("tone") or "neutral"))
        self.setToolTip(status_tooltip(data))
        style = self.style()
        if style is not None:
            style.unpolish(self)
            style.polish(self)


class DeliveryStatusBadge(QLabel):
    """Separate, clickable "generated / accepted / out of tolerance" state."""

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__("交付 · 尚未生成", parent)
        self.setObjectName("delivery_status")
        self.setProperty("tone", "neutral")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.status: dict[str, Any] = {}
        self.setToolTip("交付状态：尚未生成")

    def set_status(self, status: dict[str, Any] | None) -> None:
        data = status if isinstance(status, dict) else {}
        delivery = data.get("delivery")
        if not isinstance(delivery, dict):
            delivery = {}
        self.status = data
        label = str(delivery.get("label") or "尚未生成")
        prefix = "" if label.startswith("交付") else "交付 · "
        self.setText(prefix + label)
        tone = str(delivery.get("tone") or "neutral")
        self.setProperty("tone", tone)
        self.setToolTip(delivery_tooltip(delivery))
        style = self.style()
        if style is not None:
            style.unpolish(self)
            style.polish(self)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            from .model_delivery_dialog import show_delivery_dialog

            show_delivery_dialog(self, self.status)
        super().mouseReleaseEvent(event)


__all__ = ["DeliveryStatusBadge", "ModelStatusBadge"]