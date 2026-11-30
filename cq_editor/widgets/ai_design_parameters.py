"""Session design dimensions editor."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHeaderView, QHBoxLayout, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)

_FIELDS = ("scope", "label", "value", "unit", "tolerance", "axis")


class DesignParametersDialog(QDialog):
    def __init__(self, dimensions, parent=None):
        super().__init__(parent)
        self.setWindowTitle("设计参数")
        self.resize(700, 310)
        self.rebuild = False
        layout = QVBoxLayout(self)
        self.table = QTableWidget(len(dimensions), len(_FIELDS) + 1, self)
        self.table.setHorizontalHeaderLabels(
            ["零件 / 特征", "参数", "值", "单位", "± 公差", "轴 (X/Y/Z)", "来源"]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for row, dimension in enumerate(dimensions):
            for column, key in enumerate(_FIELDS):
                self.table.setItem(row, column, QTableWidgetItem(dimension.get(key, "")))
            self._set_source(row, dimension.get("source", ""))
        layout.addWidget(self.table)
        actions = QHBoxLayout()
        add = QPushButton("添加参数", self)
        add.clicked.connect(self._add_row)
        actions.addWidget(add)
        remove = QPushButton("删除当前参数", self)
        remove.clicked.connect(self._remove_current_row)
        actions.addWidget(remove)
        actions.addStretch()
        layout.addLayout(actions)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        rebuild = buttons.addButton("保存并重建", QDialogButtonBox.ButtonRole.ActionRole)
        rebuild.clicked.connect(self._accept_and_rebuild)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _set_source(self, row, source):
        labels = {"prompt": "建模需求", "manual": "手工编辑"}
        item = QTableWidgetItem(labels.get(source, ""))
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        self.table.setItem(row, len(_FIELDS), item)

    def _add_row(self):
        row = self.table.rowCount()
        self.table.insertRow(row)
        self._set_source(row, "manual")

    def _remove_current_row(self):
        row = self.table.currentRow()
        if row >= 0:
            self.table.removeRow(row)

    def _accept_and_rebuild(self):
        self.rebuild = True
        self.accept()

    def dimensions(self):
        rows = []
        for row in range(self.table.rowCount()):
            dimension = {}
            for column, key in enumerate(_FIELDS):
                item = self.table.item(row, column)
                if item is not None:
                    dimension[key] = item.text().strip()
            if dimension.get("label") and dimension.get("value"):
                rows.append(dimension)
        return rows
