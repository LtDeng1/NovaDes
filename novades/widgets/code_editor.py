# -*- coding: utf-8 -*-
"""Python code editor widget.

The implementation is split across sibling modules to keep each file small:
find bar (code_editor_search), editor primitives (code_editor_base),
file/comment editing (code_editor_editing), and themed painting
(code_editor_theme). This module keeps the historical import path working.
"""

from PySide6 import QtCore, QtGui, QtWidgets

from .code_editor_base import CodeTextEdit, EdgeLine, LineNumberArea
from .code_editor_editing import CodeEditorEditingMixin
from .code_editor_search import SearchWidget
from .code_editor_theme import GUTTER_COLORS, CodeEditorThemeMixin

if not hasattr(QtCore, "pyqtSignal"):
    QtCore.pyqtSignal = QtCore.Signal
if not hasattr(QtCore, "pyqtSlot"):
    QtCore.pyqtSlot = QtCore.Slot

DARK_BLUE = QtGui.QColor(110, 118, 129)  # legacy re-export

__all__ = [
    "CodeEditor",
    "CodeTextEdit",
    "EdgeLine",
    "LineNumberArea",
    "SearchWidget",
    "GUTTER_COLORS",
    "DARK_BLUE",
]


class CodeEditor(CodeEditorEditingMixin, CodeEditorThemeMixin, CodeTextEdit):
    def __init__(self, parent=None):
        super(CodeEditor, self).__init__()
        self.line_number_area = LineNumberArea(self)

        self.font = QtGui.QFont()
        self.font.setFamily("Courier New")
        self.font.setStyleHint(QtGui.QFont.Monospace)
        self.font.setPointSize(10)
        self.setFont(self.font)

        self.tab_size = 4
        self.setTabStopWidth(self.tab_size * self.fontMetrics().width(" "))

        self.blockCountChanged.connect(self.update_line_number_area_width)
        self.updateRequest.connect(self.update_line_number_area)
        # self.cursorPositionChanged.connect(self.highlight_current_line)

        self.update_line_number_area_width(0)
        # self.highlight_current_line()

        self.menu = QtWidgets.QMenu()

        self.edge_line = EdgeLine()

        self.search_widget = SearchWidget(self)

        self._filename = ""

    def keyPressEvent(self, event):
        # Handle Ctrl+F for search
        if (
            event.modifiers() == QtCore.Qt.ControlModifier
            and event.key() == QtCore.Qt.Key_F
        ):
            self.search_widget.show_search()
            return

        # Handle F3 for find next (when search widget is visible)
        if event.key() == QtCore.Qt.Key_F3 and self.search_widget.isVisible():
            if event.modifiers() == QtCore.Qt.AltModifier:
                self.search_widget.find_previous()  # Alt+F3 for previous
            else:
                self.search_widget.find_next()  # F3 for next
            return

        # Handle Escape to close search
        if event.key() == QtCore.Qt.Key_Escape and self.search_widget.isVisible():
            self.search_widget.hide_search()
            return

        # Call parent for other keys
        super(CodeEditor, self).keyPressEvent(event)

    def setup_editor(
        self,
        line_numbers=True,
        markers=True,
        edge_line=100,
        tab_mode=False,
        show_blanks=True,
        font=QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont),
        language="Python",
        filename="",
    ):
        print("setup_editor called")

    def set_font(self, new_font):
        self.font = new_font
        self.setFont(new_font)

    def toggle_wrap_mode(self, wrap_mode):
        if isinstance(wrap_mode, bool):
            wrap_mode = (
                QtWidgets.QPlainTextEdit.LineWrapMode.WidgetWidth
                if wrap_mode
                else QtWidgets.QPlainTextEdit.LineWrapMode.NoWrap
            )
        self.setLineWrapMode(wrap_mode)

    def set_cursor_position(self, position):
        """
        Allows the caller to set the position of the cursor within
        the editor text.
        """

        cursor = self.textCursor()
        cursor.setPosition(position)
        self.setTextCursor(cursor)

    def go_to_line(self, line_number):
        """
        Set the text cursor at a specific line number.
        """

        cursor = self.textCursor()

        # Line numbers start at 0
        block = self.document().findBlockByNumber(line_number - 1)

        cursor.setPosition(block.position())
        self.setTextCursor(cursor)

    def set_debug_line(self, line_number):
        """
        Sets which line is currently being debugged.
        """
        self.debugger.current_debug_line = line_number
        self.line_number_area.update()
        self.go_to_line(line_number)

    def clear_debug_line(self):
        """
        Clears the line being debugged.
        """
        self.debugger.current_debug_line = None
        self.line_number_area.update()

    def toggle_breakpoint(self, line_number):
        """
        Toggle breakpoint on/off for a given line number.
        """
        if line_number in self.debugger.breakpoints:
            self.debugger.breakpoints.remove(line_number)
        else:
            self.debugger.breakpoints.append(line_number)

        # Repaint the line number area
        self.line_number_area.update()

    def line_has_breakpoint(self, line_number):
        """
        Checks if a line has a breakpoint.
        """
        return line_number in self.debugger.breakpoints

    def paintEvent(self, event):
        """
        Overrides the default paint event so that we can draw the line length indicator.
        """

        # Call the parent's paintEvent first to render the text
        super(CodeEditor, self).paintEvent(event)

        painter = QtGui.QPainter(self.viewport())
        try:
            # Calculate the x position for the line
            font_metrics = self.fontMetrics()
            char_width = font_metrics.width("M")  # Use 'M' for average character width
            x_position = self.edge_line.columns * char_width + self.contentOffset().x()

            # Only draw if the line is within the visible area
            if 0 <= x_position <= self.viewport().width():
                # Use the theme-specific edge marker colour
                painter.setPen(
                    QtGui.QPen(getattr(self, "_edge_line_color", QtGui.QColor(45, 45, 45)), 1, QtCore.Qt.SolidLine)
                )

                # Draw the vertical line from top to bottom of the viewport
                painter.drawLine(
                    int(x_position), 0, int(x_position), self.viewport().height()
                )
        finally:
            painter.end()
