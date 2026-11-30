# -*- coding: utf-8 -*-
"""Theme-aware colours and painting for CodeEditor (gutter, selection, marker)."""

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtGui import QColor, QPalette

from ..theme import tokens_for

# gutter bg, gutter text, gutter border, current-line bg, edge-line colour
GUTTER_COLORS = {
    "Dark": ("#181818", "#6e7681", "#2a2a2a", "#232323", "#2d2d2d"),
    "Light": ("#f3f4f7", "#6e7781", "#d7d9de", "#f0f3f7", "#e1e3e8"),
}


class CodeEditorThemeMixin(object):
    """Colour-scheme switching and custom painting shared by CodeEditor."""

    _gutter_bg = QColor("#181818")
    _gutter_fg = QColor("#6e7681")
    _gutter_border = QColor("#2a2a2a")
    _current_line_bg = QColor("#232323")
    _edge_line_color = QColor("#2d2d2d")

    def set_color_scheme(self, color_scheme):
        """Applies the Light/Dark editor colours and highlighter palette."""
        theme = "Light" if color_scheme == "Light" else "Dark"
        tokens = tokens_for(theme)
        self.setStyleSheet(
            """
            QPlainTextEdit {
                background-color: %s;
                color: %s;
                selection-background-color: %s;
                selection-color: %s;
            }
            """
            % (
                tokens["editor_bg"],
                tokens["editor_text"],
                tokens["editor_selection"],
                tokens["selection_text"],
            )
        )

        palette = QPalette()
        palette.setColor(QPalette.Window, QColor(tokens["editor_bg"]))
        palette.setColor(QPalette.WindowText, QColor(tokens["editor_text"]))
        palette.setColor(QPalette.Base, QColor(tokens["editor_bg"]))
        palette.setColor(QPalette.AlternateBase, QColor(tokens["bg_panel_alt"]))
        palette.setColor(QPalette.Text, QColor(tokens["editor_text"]))
        palette.setColor(QPalette.Highlight, QColor(tokens["editor_selection"]))
        palette.setColor(QPalette.HighlightedText, QColor(tokens["selection_text"]))
        palette.setColor(QPalette.PlaceholderText, QColor(tokens["text_muted"]))
        self.setPalette(palette)

        bg, fg, border, current, edge = GUTTER_COLORS[theme]
        self._gutter_bg = QColor(bg)
        self._gutter_fg = QColor(fg)
        self._gutter_border = QColor(border)
        self._current_line_bg = QColor(current)
        self._edge_line_color = QColor(edge)

        if hasattr(self, "highlighter") and self.highlighter:
            self.highlighter.set_theme(theme)
        if hasattr(self, "line_number_area"):
            self.line_number_area.update()
            self.update()

    def line_number_area_width(self):
        digits = 1
        max_num = max(1, self.blockCount())
        while max_num >= 10:
            max_num *= 0.1
            digits += 1

        space = 30 + self.fontMetrics().width("9") * digits
        return space

    def resizeEvent(self, e):
        super().resizeEvent(e)
        cr = self.contentsRect()
        width = self.line_number_area_width()
        rect = QtCore.QRect(cr.left(), cr.top(), width, cr.height())
        self.line_number_area.setGeometry(rect)

    def lineNumberAreaPaintEvent(self, event):
        painter = QtGui.QPainter(self.line_number_area)
        try:
            painter.fillRect(event.rect(), self._gutter_bg)
            painter.setPen(QtGui.QPen(self._gutter_border, 1))
            painter.drawLine(
                event.rect().right(),
                event.rect().top(),
                event.rect().right(),
                event.rect().bottom(),
            )

            block = self.firstVisibleBlock()
            block_number = block.blockNumber()
            offset = self.contentOffset()
            top = self.blockBoundingGeometry(block).translated(offset).top()
            bottom = top + self.blockBoundingRect(block).height()

            while block.isValid() and top <= event.rect().bottom():
                if block.isVisible() and bottom >= event.rect().top():
                    line_number = block_number + 1

                    # Draw the breakpoint dot, if there is one on this line
                    if self.line_has_breakpoint(line_number):
                        painter.setBrush(QtGui.QBrush(QtGui.QColor(255, 0, 0)))
                        painter.setPen(QtGui.QPen(QtGui.QColor(150, 0, 0)))
                        circle_size = 10
                        circle_x = 5
                        circle_y = (
                            int(top)
                            + (self.fontMetrics().height() - circle_size - 2) // 2
                        )
                        painter.drawEllipse(
                            circle_x, circle_y, circle_size, circle_size
                        )

                    # Draw the debug position arrow
                    if self.debugger.current_debug_line == line_number:
                        painter.setBrush(QtGui.QBrush(QtGui.QColor(255, 200, 0)))
                        painter.setPen(QtGui.QPen(QtGui.QColor(200, 150, 0)))
                        mid_y = int(top) + self.fontMetrics().height() // 2
                        arrow = QtGui.QPolygon(
                            [
                                QtCore.QPoint(7, mid_y - 5),
                                QtCore.QPoint(15, mid_y),
                                QtCore.QPoint(7, mid_y + 5),
                            ]
                        )
                        painter.drawPolygon(arrow)

                    number = str(line_number)
                    painter.setPen(self._gutter_fg)
                    width = self.line_number_area.width() - 10
                    height = self.fontMetrics().height()
                    painter.drawText(
                        0, int(top), width, height, QtCore.Qt.AlignRight, number
                    )

                block = block.next()
                top = bottom
                bottom = top + self.blockBoundingRect(block).height()
                block_number += 1
        finally:
            painter.end()

    def update_line_number_area_width(self, newBlockCount):
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def update_line_number_area(self, rect, dy):
        if dy:
            self.line_number_area.scroll(0, dy)
        else:
            width = self.line_number_area.width()
            self.line_number_area.update(0, rect.y(), width, rect.height())

        if rect.contains(self.viewport().rect()):
            self.update_line_number_area_width(0)

    def highlight_current_line(self):
        extra_selections = list()
        if not self.isReadOnly():
            selection = QtWidgets.QTextEdit.ExtraSelection()
            selection.format.setBackground(self._current_line_bg)
            selection.format.setProperty(QtGui.QTextFormat.FullWidthSelection, True)

            selection.cursor = self.textCursor()
            selection.cursor.clearSelection()
            extra_selections.append(selection)
        self.setExtraSelections(extra_selections)
