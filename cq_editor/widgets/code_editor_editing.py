# -*- coding: utf-8 -*-
"""Text-editing behaviour for CodeEditor (comments, file loading, text access)."""

from PySide6 import QtGui


class CodeEditorEditingMixin(object):
    def toggle_comment(self):
        """
        High level method to comment or uncomment a single line,
        or block of lines.
        """

        # See if there is a selection range
        sel_range = self.get_selection_range()
        if sel_range[0] == 0 and sel_range[1] == 0:
            # Get the text of the line
            cursor = self.textCursor()
            cursor.movePosition(QtGui.QTextCursor.StartOfLine)
            line_text = cursor.block().text()

            # Skip blank lines
            if line_text == "":
                return

            # Find the first non-whitespace character position
            pos = 0
            while pos < len(line_text) and line_text[pos].isspace():
                pos += 1

            # Move right by pos characters to the position before text starts
            cursor.movePosition(
                QtGui.QTextCursor.Right, QtGui.QTextCursor.MoveAnchor, pos
            )
            cursor.movePosition(
                QtGui.QTextCursor.Right, QtGui.QTextCursor.KeepAnchor, 1
            )

            # If we have a single line comment, remove it
            if cursor.selectedText() == "#":
                cursor.removeSelectedText()

                # Remove any whitespace after the comment character
                cursor.movePosition(
                    QtGui.QTextCursor.Right, QtGui.QTextCursor.KeepAnchor, 1
                )
                if cursor.selectedText() == " ":
                    cursor.removeSelectedText()
            else:
                # Insert the comment characters
                cursor.movePosition(
                    QtGui.QTextCursor.Left, QtGui.QTextCursor.MoveAnchor, 1
                )
                cursor.insertText("# ")
        else:
            # Make the selected line numbers 1-based
            sel_start = sel_range[0]
            sel_end = sel_range[1]
            cursor = self.textCursor()

            # Select the text block
            block = self.document().findBlockByNumber(sel_start)
            cursor.setPosition(block.position())
            last_block = self.document().findBlockByNumber(sel_end)
            end_pos = last_block.position() + last_block.length() - 1
            cursor.setPosition(end_pos, QtGui.QTextCursor.KeepAnchor)

            # Find the left-most position to put the comment at
            leftmost_pos = 99999
            comment_line_found = False
            non_comment_line_found = False
            blank_lines = []
            # Step through all of the selected lines and toggle their comments
            for i in range(sel_start, sel_end + 1):
                # Set the cursor to the current line number
                block = self.document().findBlockByNumber(i)
                cursor.setPosition(block.position())
                cursor.movePosition(QtGui.QTextCursor.EndOfBlock, QtGui.QTextCursor.KeepAnchor)
                line_text = cursor.selectedText()

                # Make sure the line is not blank
                if line_text == "":
                    blank_lines.append(i)
                    continue

                if line_text.strip()[0] == "#":
                    comment_line_found = True
                else:
                    non_comment_line_found = True

                # Find the first non-whitespace character position
                pos = 0
                while pos < len(line_text) and line_text[pos].isspace():
                    pos += 1

                # Save the left-most position
                if pos < leftmost_pos:
                    leftmost_pos = pos

            # Step through all of the selected lines and toggle their comments
            cursor.beginEditBlock()
            for i in range(sel_start, sel_end + 1):
                # If this is a blank line, do not process it
                if i in blank_lines:
                    continue

                # Set the cursor to the current line number
                block = self.document().findBlockByNumber(i)
                cursor.setPosition(block.position())

                # See if we need to comment the whole block
                if comment_line_found and non_comment_line_found:
                    # Insert the comment characters
                    cursor.insertText("# ")
                else:
                    # Move right by pos characters to the position before text starts
                    cursor.movePosition(
                        QtGui.QTextCursor.Right,
                        QtGui.QTextCursor.MoveAnchor,
                        leftmost_pos,
                    )
                    cursor.movePosition(
                        QtGui.QTextCursor.Right, QtGui.QTextCursor.KeepAnchor, 1
                    )

                    # If the line starts with a hash, uncomment it. Otherwise comment it
                    if cursor.selectedText() == "#":
                        cursor.removeSelectedText()

                        # Remove any whitespace after the comment character
                        cursor.movePosition(
                            QtGui.QTextCursor.Right, QtGui.QTextCursor.KeepAnchor, 1
                        )
                        if cursor.selectedText() == " ":
                            cursor.removeSelectedText()
                    else:
                        # Insert the comment characters
                        cursor.movePosition(
                            QtGui.QTextCursor.Left, QtGui.QTextCursor.MoveAnchor, 1
                        )
                        cursor.insertText("# ")
            cursor.endEditBlock()

    def set_text(self, new_text):
        """
        Sets the text content of the editor.
        :param str new_text: Text to be set in the editor.
        """
        # Set the text in the document
        self.setPlainText(new_text)

        # Set the cursor at the end of the text
        cursor = self.textCursor()
        cursor.movePosition(QtGui.QTextCursor.End)
        self.setTextCursor(cursor)

        # Set the document to be modified
        self.document().setModified(True)

    def set_text_from_file(self, file_name):
        """
        Allows the editor text to be set from a file.
        :param str file_name: Full path of the file to be loaded into the editor.
        """

        self._filename = file_name

        # Detect the EOL style used in the file so we can preserve it on save
        with open(file_name, "rb") as f:
            raw = f.read()
        if b"\r\n" in raw:
            self._eol = "\r\n"
        elif b"\r" in raw:
            self._eol = "\r"
        else:
            self._eol = "\n"

        # Load the text into the text field
        with open(file_name, "r", encoding="utf-8") as file:
            file_content = file.read()

            self.setPlainText(file_content)

    def get_text_with_eol(self):
        """
        Returns a string representing the full text in the editor.
        """
        return self.toPlainText()
