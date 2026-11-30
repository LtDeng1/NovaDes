# -*- coding: utf-8 -*-
"""Editable thinking-level chips for the provider detail pane.

ZCode's ``ProviderModelReasoningLevelEditor`` is a wrapping row of rounded
chips: click a chip to rename it in place, Alt+←/→ to reorder, × to delete,
+ to append.  NovaDes keeps the same interactions; the ordered list is what the
composer's effort slider walks, so the order is meaningful and is preserved
exactly as edited.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta

from ...theme import tokens_for

CHIP_HEIGHT = 30


class LevelChip(QFrame):
    """One level: a button that turns into an editor, plus its delete button."""

    editRequested = Signal(int)
    deleteRequested = Signal(int)

    def __init__(self, value: str, index: int, parent=None):
        super(LevelChip, self).__init__(parent)
        self.value = value
        self.index = index
        self.setObjectName("reason_chip")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(CHIP_HEIGHT)

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 4, 0)
        row.setSpacing(0)
        self.button = QPushButton(value, self)
        self.button.setObjectName("reason_chip_button")
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.setFixedHeight(CHIP_HEIGHT - 2)
        self.button.clicked.connect(lambda: self.editRequested.emit(self.index))
        row.addWidget(self.button)
        self.btn_delete = QToolButton(self)
        self.btn_delete.setObjectName("reason_chip_delete")
        self.btn_delete.setFixedSize(20, 20)
        self.btn_delete.setIconSize(QSize(10, 10))
        self.btn_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_delete.setToolTip("删除档位")
        self.btn_delete.clicked.connect(lambda: self.deleteRequested.emit(self.index))
        row.addWidget(self.btn_delete)

    def set_removable(self, removable: bool) -> None:
        self.btn_delete.setEnabled(removable)
        self.btn_delete.setVisible(removable)

    def apply_theme(self, theme_name: str) -> None:
        tokens = tokens_for(theme_name)
        self.btn_delete.setIcon(qta.icon("fa5s.times", color=tokens["text_muted"]))


class ReasoningLevelEditor(QWidget):
    """The chip row plus its 「添加档位」 button."""

    levelsChanged = Signal(list)

    def __init__(self, parent=None):
        super(ReasoningLevelEditor, self).__init__(parent)
        self.setObjectName("reason_level_editor")
        self._theme = "Dark"
        self._levels: list[str] = []
        self._chips: list[LevelChip] = []
        self._editing = None  # (index, QLineEdit) while renaming / appending

        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)

        self.row_host = QWidget(self)
        self.row_layout = QHBoxLayout(self.row_host)
        self.row_layout.setContentsMargins(0, 0, 0, 0)
        self.row_layout.setSpacing(6)
        column.addWidget(self.row_host)

        self.hint = QPushButton("＋ 添加档位", self)
        self.hint.setObjectName("reason_add_button")
        self.hint.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hint.setFixedHeight(CHIP_HEIGHT)
        self.hint.clicked.connect(lambda: self.begin_edit(len(self._levels)))
        column.addWidget(self.hint, 0, Qt.AlignmentFlag.AlignLeft)
        # The stretch is permanent: ``_rebuild`` inserts chips before it, so
        # repeated rebuilds never stack extra spacers.
        self.row_layout.addStretch(1)

        self.set_levels([])

    # ------------------------------------------------------------------
    def levels(self):
        return list(self._levels)

    def set_levels(self, levels) -> None:
        self._levels = [str(level) for level in (levels or [])]
        self._cancel_edit()
        self._rebuild()

    def commit_pending(self) -> None:
        """Commits an open chip editor, e.g. before the pane switches provider."""
        if self._editing is not None:
            self._commit_edit()

    def begin_edit(self, index: int) -> None:
        """Renaming an existing chip (index < len) or appending a new one."""
        if self._editing is not None:
            self._cancel_edit()
        index = max(0, min(index, len(self._levels)))
        editor = QLineEdit(self.row_host)
        editor.setObjectName("reason_chip_input")
        editor.setFixedHeight(CHIP_HEIGHT)
        editor.setFixedWidth(88)
        editor.setText(self._levels[index] if index < len(self._levels) else "")
        editor.setPlaceholderText("例如 high")
        editor.editingFinished.connect(self._commit_edit)
        self._editing = (index, editor)
        if index < len(self._levels) and index < len(self._chips):
            chip = self._chips[index]
            chip.button.hide()
            chip.layout().insertWidget(0, editor)
            chip.setProperty("editing", True)
        else:
            self.row_layout.insertWidget(self.row_layout.count() - 1, editor)
        editor.setFocus()
        editor.selectAll()

    def _commit_edit(self) -> None:
        if self._editing is None:
            return
        index, editor = self._editing
        text = editor.text().strip()
        self._cancel_edit()
        if not text:
            return
        values = list(self._levels)
        if index < len(values):
            if text == values[index]:
                return
            if text in values:
                return
            values[index] = text
        else:
            if text in values:
                return
            values.append(text)
        self._levels = values
        self._rebuild()
        self.levelsChanged.emit(list(self._levels))

    def _cancel_edit(self) -> None:
        if self._editing is None:
            return
        index, editor = self._editing
        self._editing = None
        editor.setParent(None)
        editor.deleteLater()
        if index < len(self._chips):
            self._chips[index].button.show()
            self._chips[index].setProperty("editing", False)

    def move_level(self, index: int, offset: int) -> None:
        """Alt+←/→: swaps one level with its neighbour, keeping the order."""
        target = index + offset
        if index < 0 or index >= len(self._levels):
            return
        if target < 0 or target >= len(self._levels):
            return
        values = list(self._levels)
        values[index], values[target] = values[target], values[index]
        self._levels = values
        self._rebuild()
        self._chips[target].button.setFocus()
        self.levelsChanged.emit(list(self._levels))

    def eventFilter(self, obj, event):  # noqa: N802 - Qt override
        if event.type() == QEvent.Type.KeyPress:
            alt = event.modifiers() & Qt.KeyboardModifier.AltModifier
            if alt and event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
                for chip in self._chips:
                    if obj is chip.button:
                        step = -1 if event.key() == Qt.Key.Key_Left else 1
                        self.move_level(chip.index, step)
                        return True
        return super(ReasoningLevelEditor, self).eventFilter(obj, event)

    def _delete(self, index: int) -> None:
        if index < 0 or index >= len(self._levels) or len(self._levels) <= 1:
            return
        values = list(self._levels)
        del values[index]
        self._levels = values
        self._rebuild()
        self.levelsChanged.emit(list(self._levels))

    def _rebuild(self) -> None:
        self._cancel_edit()
        for chip in self._chips:
            self.row_layout.removeWidget(chip)
            chip.setParent(None)
            chip.deleteLater()
        self._chips = []
        removable = len(self._levels) > 1
        # ZCode wraps the chips; the detail pane is wide enough for a single row
        # at the default level count, and a horizontal row keeps the order read
        # left-to-right like the slider below it.
        for index, level in enumerate(self._levels):
            chip = LevelChip(level, index, self.row_host)
            chip.editRequested.connect(self.begin_edit)
            chip.deleteRequested.connect(self._delete)
            chip.button.installEventFilter(self)
            chip.set_removable(removable)
            chip.apply_theme(self._theme)
            self.row_layout.insertWidget(self.row_layout.count() - 1, chip)
            self._chips.append(chip)

    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        for chip in self._chips:
            chip.apply_theme(theme_name)


__all__ = ["CHIP_HEIGHT", "LevelChip", "ReasoningLevelEditor"]