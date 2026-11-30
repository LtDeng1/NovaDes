# -*- coding: utf-8 -*-
"""Low-level editor widgets: line-number gutter, edge marker, base text edit."""

import os

from PySide6 import QtCore, QtGui, QtWidgets

if not hasattr(QtCore, "pyqtSignal"):
    QtCore.pyqtSignal = QtCore.Signal
if not hasattr(QtCore, "pyqtSlot"):
    QtCore.pyqtSlot = QtCore.Slot


class LineNumberArea(QtWidgets.QWidget):
    def __init__(self, editor):
        super(LineNumberArea, self).__init__(editor)
        self._code_editor = editor

    def sizeHint(self):
        return QtCore.QSize(self._code_editor.line_number_area_width(), 0)

    def mousePressEvent(self, event):
        """
        Handles mouse clicks to add/remove breakpoints.
        """
        if event.button() == QtCore.Qt.LeftButton:
            # Calculate which line was clicked
            line_number = self.get_line_number_from_position(event.pos())
            if line_number is not None:
                self._code_editor.toggle_breakpoint(line_number)

    def get_line_number_from_position(self, pos):
        """
        Convert mouse position to line number.
        """

        # Get the first visible block
        block = self._code_editor.firstVisibleBlock()
        block_number = block.blockNumber()
        offset = self._code_editor.contentOffset()
        top = self._code_editor.blockBoundingGeometry(block).translated(offset).top()

        # Find which block the click position corresponds to
        while block.isValid():
            bottom = top + self._code_editor.blockBoundingRect(block).height()

            if top <= pos.y() <= bottom:
                return (
                    block_number + 1
                )  # Line numbers start at 0 internally and 1 for the user

            block = block.next()
            top = bottom
            block_number += 1

        return None

    def paintEvent(self, event):
        self._code_editor.lineNumberAreaPaintEvent(event)


class EdgeLine(QtWidgets.QWidget):
    edge_line = None
    columns = 80

    def __init__(self):
        super(EdgeLine, self).__init__()

    def set_enabled(self, enabled_state):
        self.setEnabled = enabled_state

    def set_columns(self, number_of_columns):
        self.columns = number_of_columns


class CodeTextEdit(QtWidgets.QPlainTextEdit):
    is_first = False
    pressed_keys = list()

    indented = QtCore.Signal(object)
    unindented = QtCore.Signal(object)

    def __init__(self):
        super(CodeTextEdit, self).__init__()

        self._eol = os.linesep

        self.indented.connect(self.do_indent)
        self.unindented.connect(self.undo_indent)

    def clear_selection(self):
        """
        Clear text selection on cursor
        """
        cursor = self.textCursor()
        pos = cursor.selectionEnd()
        cursor.setPosition(pos)
        self.setTextCursor(cursor)

    def get_selection_range(self):
        """
        Get text selection line range from cursor
        Note: currently only support continuous selection

        :return: (int, int). start line number and end line number
        """
        cursor = self.textCursor()
        if not cursor.hasSelection():
            return 0, 0

        start_pos = cursor.selectionStart()
        end_pos = cursor.selectionEnd()

        cursor.setPosition(start_pos)
        start_line = cursor.blockNumber()
        cursor.setPosition(end_pos)
        end_line = cursor.blockNumber()

        return start_line, end_line

    def remove_line_start(self, string, line_number):
        """
        Remove certain string occurrence on line start

        :param string: str. string pattern to remove
        :param line_number: int. line number
        """
        cursor = QtGui.QTextCursor(self.document().findBlockByLineNumber(line_number))
        cursor.select(QtGui.QTextCursor.LineUnderCursor)
        text = cursor.selectedText()
        if text.startswith(string):
            cursor.removeSelectedText()
            cursor.insertText(text.split(string, 1)[-1])

    def insert_line_start(self, string, line_number):
        """
        Insert certain string pattern on line start

        :param string: str. string pattern to insert
        :param line_number: int. line number
        """
        cursor = QtGui.QTextCursor(self.document().findBlockByLineNumber(line_number))
        self.setTextCursor(cursor)
        self.textCursor().insertText(string)

    def keyPressEvent(self, event):
        """
        Extend the key press event to create key shortcuts
        """
        self.is_first = True
        self.pressed_keys.append(event.key())
        start_line, end_line = self.get_selection_range()

        # indent event
        if event.key() == QtCore.Qt.Key_Tab:
            lines = range(start_line, end_line + 1)
            self.indented.emit(lines)
            return
        elif event.key() == QtCore.Qt.Key_Tab and (end_line - start_line):
            lines = range(start_line, end_line + 1)
            self.indented.emit(lines)
            return
        # un-indent event
        elif event.key() == QtCore.Qt.Key_Backtab:
            lines = range(start_line, end_line + 1)
            self.unindented.emit(lines)
            return

        super(CodeTextEdit, self).keyPressEvent(event)

    def do_indent(self, lines):
        """
        Indent lines

        :param lines: [int]. line numbers
        """

        # Get the selection range of lines
        start_line, end_line = self.get_selection_range()

        # If a single line is selected, make sure it is the only line in the range
        if start_line == 0 and end_line == 0:
            # Insert a tab at the current cursor location
            cursor = self.textCursor()
            cursor.insertText("    ")

            # Make sure that no lines are changed
            lines = []
        # Multiple lines have been selected
        else:
            lines = range(start_line, end_line + 1)

        # Walk through the selected lines and tab them (with 4 spaces)
        for line in lines:
            self.insert_line_start("    ", line)

    def undo_indent(self, lines):
        """
        Un-indent lines

        :param lines: [int]. line numbers
        """
        for line in lines:
            self.remove_line_start("    ", line)

        # Set the cursor to the beginning of the last line
        cursor = self.textCursor()
        cursor.setPosition(cursor.selectionEnd())  # Move to end of selection
        cursor.movePosition(QtGui.QTextCursor.StartOfLine)  # Jump to start of line
        self.setTextCursor(cursor)
