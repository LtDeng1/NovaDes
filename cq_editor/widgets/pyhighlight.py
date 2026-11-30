from PySide6.QtCore import QRegularExpression
from PySide6.QtGui import QColor, QTextCharFormat, QFont, QSyntaxHighlighter


class QRegExp:
    """Compatibility adapter providing Qt5 QRegExp interface over Qt6 QRegularExpression."""

    def __init__(self, pattern):
        self._pattern = pattern
        self._re = QRegularExpression(pattern)
        self._last_match = None

    def pattern(self):
        return self._pattern

    def indexIn(self, text, offset=0):
        m = self._re.match(text, offset)
        self._last_match = m
        if m.hasMatch():
            return m.capturedStart(0)
        return -1

    def pos(self, nth=0):
        if self._last_match and self._last_match.hasMatch():
            return self._last_match.capturedStart(nth)
        return -1

    def cap(self, nth=0):
        if self._last_match and self._last_match.hasMatch():
            return self._last_match.captured(nth)
        return ""

    def matchedLength(self):
        if self._last_match and self._last_match.hasMatch():
            return self._last_match.capturedLength(0)
        return -1


def format(color, style=""):
    """
    Return a QTextCharFormat with the given attributes.
    """
    _color = QColor()
    _color.setNamedColor(color)

    _format = QTextCharFormat()
    _format.setForeground(_color)
    if "bold" in style:
        _format.setFontWeight(QFont.Bold)
    if "italic" in style:
        _format.setFontItalic(True)

    return _format


# Syntax styles for Dark and Light themes
STYLES_DARK = {
    "keyword": format("#569cd6", "bold"),
    "operator": format("#d4d4d4"),
    "brace": format("#d4d4d4"),
    "defclass": format("#4ec9b0", "bold"),
    "string": format("#ce9178"),
    "string2": format("#d7ba7d"),
    "comment": format("#6a9955", "italic"),
    "self": format("#9cdcfe", "italic"),
    "numbers": format("#b5cea8"),
}

STYLES_LIGHT = {
    "keyword": format("#0000ff", "bold"),
    "operator": format("#555555"),
    "brace": format("#555555"),
    "defclass": format("#008080", "bold"),
    "string": format("#a31515"),
    "string2": format("#800080"),
    "comment": format("#008000", "italic"),
    "self": format("#0000ff", "italic"),
    "numbers": format("#098658"),
}

STYLES = STYLES_DARK


class PythonHighlighter(QSyntaxHighlighter):
    """
    Syntax highlighter for the Python language.
    """

    # Python keywords
    keywords = [
        "and",
        "assert",
        "break",
        "class",
        "continue",
        "def",
        "del",
        "elif",
        "else",
        "except",
        "exec",
        "finally",
        "for",
        "from",
        "global",
        "if",
        "import",
        "in",
        "is",
        "lambda",
        "not",
        "or",
        "pass",
        "print",
        "raise",
        "return",
        "try",
        "while",
        "yield",
        "None",
        "True",
        "False",
    ]

    # Python operators
    operators = [
        "=",
        # Comparison
        "==",
        "!=",
        "<",
        "<=",
        ">",
        ">=",
        # Arithmetic
        r"\+",
        "-",
        r"\*",
        "/",
        "//",
        r"\%",
        r"\*\*",
        # In-place
        r"\+=",
        "-=",
        r"\*=",
        "/=",
        r"\%=",
        # Bitwise
        r"\^",
        r"\|",
        r"\&",
        r"\~",
        ">>",
        "<<",
    ]

    # Python braces
    braces = [
        r"\{",
        r"\}",
        r"\(",
        r"\)",
        r"\[",
        r"\]",
    ]

    def __init__(self, parent=None):
        super(PythonHighlighter, self).__init__(parent)
        self.set_theme("Dark")

    def set_theme(self, theme="Dark"):
        styles = STYLES_LIGHT if theme == "Light" else STYLES_DARK
        self.tri_single = (QRegExp("'''"), 1, styles["string2"])
        self.tri_double = (QRegExp('"""'), 2, styles["string2"])

        rules = []

        # Keyword, operator, and brace rules
        rules += [
            (r"\b%s\b" % w, 0, styles["keyword"]) for w in PythonHighlighter.keywords
        ]
        rules += [
            (r"%s" % o, 0, styles["operator"]) for o in PythonHighlighter.operators
        ]
        rules += [(r"%s" % b, 0, styles["brace"]) for b in PythonHighlighter.braces]

        # All other rules
        rules += [
            # 'self'
            (r"\bself\b", 0, styles["self"]),
            # 'def' followed by an identifier
            (r"\bdef\b\s*(\w+)", 1, styles["defclass"]),
            # 'class' followed by an identifier
            (r"\bclass\b\s*(\w+)", 1, styles["defclass"]),
            # Numeric literals
            (r"\b[+-]?[0-9]+[lL]?\b", 0, styles["numbers"]),
            (r"\b[+-]?0[xX][0-9A-Fa-f]+[lL]?\b", 0, styles["numbers"]),
            (r"\b[+-]?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?\b", 0, styles["numbers"]),
            # Double-quoted string, possibly containing escape sequences
            (r'"[^"\\]*(\\.[^"\\]*)*"', 0, styles["string"]),
            # Single-quoted string, possibly containing escape sequences
            (r"'[^'\\]*(\\.[^'\\]*)*'", 0, styles["string"]),
            # From '#' until a newline
            (r"#[^\n]*", 0, styles["comment"]),
        ]

        # Build a QRegExp for each pattern
        self.rules = [(QRegExp(pat), index, fmt) for (pat, index, fmt) in rules]
        self.rehighlight()

    def highlightBlock(self, text):
        """
        Apply syntax highlighting to the given block of text.
        """
        self.tripleQuoutesWithinStrings = []
        # Do other syntax formatting
        for expression, nth, format in self.rules:
            index = expression.indexIn(text, 0)
            if index >= 0:
                # if there is a string we check
                # if there are some triple quotes within the string
                # they will be ignored if they are matched again
                if expression.pattern() in [
                    r'"[^"\\]*(\\.[^"\\]*)*"',
                    r"'[^'\\]*(\\.[^'\\]*)*'",
                ]:
                    innerIndex = self.tri_single[0].indexIn(text, index + 1)
                    if innerIndex == -1:
                        innerIndex = self.tri_double[0].indexIn(text, index + 1)

                    if innerIndex != -1:
                        tripleQuoteIndexes = range(innerIndex, innerIndex + 3)
                        self.tripleQuoutesWithinStrings.extend(tripleQuoteIndexes)

            while index >= 0:
                # skipping triple quotes within strings
                if index in self.tripleQuoutesWithinStrings:
                    index += 1
                    expression.indexIn(text, index)
                    continue

                # We actually want the index of the nth match
                index = expression.pos(nth)
                length = len(expression.cap(nth))
                self.setFormat(index, length, format)
                index = expression.indexIn(text, index + length)

        self.setCurrentBlockState(0)

        # Do multi-line strings
        in_multiline = self.match_multiline(text, *self.tri_single)
        if not in_multiline:
            in_multiline = self.match_multiline(text, *self.tri_double)

    def match_multiline(self, text, delimiter, in_state, style):
        """
        Do highlighting of multi-line strings. ``delimiter`` should be a
        ``QRegExp`` for triple-single-quotes or triple-double-quotes, and
        ``in_state`` should be a unique integer to represent the corresponding
        state changes when inside those strings. Returns True if we're still
        inside a multi-line string when this function is finished.
        """
        # If inside triple-single quotes, start at 0
        if self.previousBlockState() == in_state:
            start = 0
            add = 0
        # Otherwise, look for the delimiter on this line
        else:
            start = delimiter.indexIn(text)
            # skipping triple quotes within strings
            if start in self.tripleQuoutesWithinStrings:
                return False
            # Move past this match
            add = delimiter.matchedLength()

        # As long as there's a delimiter match on this line...
        while start >= 0:
            # Look for the ending delimiter
            end = delimiter.indexIn(text, start + add)
            # Ending delimiter on this line?
            if end >= add:
                length = end - start + add + delimiter.matchedLength()
                self.setCurrentBlockState(0)
            # No; multi-line string
            else:
                self.setCurrentBlockState(in_state)
                length = len(text) - start + add
            # Apply formatting
            self.setFormat(start, length, style)
            # Look for the next match
            start = delimiter.indexIn(text, start + length)

        # Return True if still inside a multi-line string, False otherwise
        if self.currentBlockState() == in_state:
            return True
        else:
            return False
