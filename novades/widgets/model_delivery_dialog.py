# -*- coding: utf-8 -*-
"""Detail dialog behind the delivery-status badge.

Shows the model revision the verdict is bound to, plus one row per acceptance
criterion with its target part, parameter origin, target, actual, deviation
and tolerance.  No measurements are made here; the dialog only renders the
snapshot already stored by ``record_acceptance``.
"""
from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ..agent.delivery_status import display_value

_COLUMNS = ("检查项", "目标零件", "状态", "目标", "实测", "偏差", "公差")


class DeliveryStatusDialog(QDialog):
    def __init__(self, status: dict[str, Any] | None, parent=None):
        super().__init__(parent)
        delivery = (status if isinstance(status, dict) else {}).get(
            "delivery"
        ) or {}
        self.setWindowTitle("交付状态 · 模型验收详情")
        self.resize(940, 440)
        layout = QVBoxLayout(self)

        title = QLabel(
            "{} · {}".format(
                delivery.get("label") or "状态未知",
                delivery.get("version_text") or "",
            ),
            self,
        )
        title.setWordWrap(True)
        layout.addWidget(title)

        detail = QLabel(str(delivery.get("detail") or ""), self)
        detail.setWordWrap(True)
        layout.addWidget(detail)

        rows = delivery.get("rows") or []
        table = QTableWidget(len(rows), len(_COLUMNS), self)
        table.setHorizontalHeaderLabels(list(_COLUMNS))
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        for index, row in enumerate(rows):
            values = (
                row.get("label") or "-",
                row.get("object") or "-",
                row.get("status_label") or "-",
                display_value(row.get("target")),
                display_value(row.get("actual")),
                display_value(row.get("deviation")),
                display_value(row.get("tolerance")),
            )
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value if value is not None else "-"))
                if column == 0:
                    cell.setToolTip(str(row.get("detail") or ""))
                table.setItem(index, column, cell)
        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in range(1, len(_COLUMNS)):
            header.setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents
            )
        layout.addWidget(table, 1)

        summary = QLabel(
            "验收摘要：" + (str(delivery.get("summary") or "(无)")), self
        )
        summary.setWordWrap(True)
        layout.addWidget(summary)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Close, parent=self
        )
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


def show_delivery_dialog(parent, status: dict[str, Any] | None) -> None:
    dialog = DeliveryStatusDialog(status, parent)
    dialog.exec()


__all__ = ["DeliveryStatusDialog", "show_delivery_dialog"]