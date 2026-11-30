# -*- coding: utf-8 -*-
"""Queued prompts above the composer.

ZCode's ``ConversationQueuePanel`` sits directly on top of the composer, its
top corners rounded and its bottom tucked under the input card.  Each row is a
drag handle, the prompt text, and actions that appear on hover: 立即发送,
编辑 and 删除.  When the run is stopped the list stays and a banner offers
「继续」 — stopping pauses the queue instead of discarding the user's typing.

NovaDes keeps that shape with Qt's own drag-and-drop: rows are reordered by
dragging the handle, and the panel only renders a projection it is handed.
"""

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta

from ..theme import tokens_for

_ROW_HEIGHT = 30


class QueueRow(QFrame):
    """One queued prompt: handle, text, and hover actions."""

    sendNow = Signal(str)
    editRequested = Signal(str)
    removeRequested = Signal(str)

    def __init__(self, item, parent=None):
        super(QueueRow, self).__init__(parent)
        self.setObjectName("chat_queue_row")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFixedHeight(_ROW_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.item_id = str(item.get("id") or "")
        self._theme = "Dark"
        self._paused = False
        self._panel = None

        row = QHBoxLayout(self)
        row.setContentsMargins(4, 0, 4, 0)
        row.setSpacing(6)

        self.btn_drag = self._icon_button("fa5s.grip-vertical", "拖动调整顺序", "drag")
        row.addWidget(self.btn_drag)

        self.text_label = QLabel(str(item.get("text") or ""), self)
        self.text_label.setObjectName("chat_queue_text")
        self.text_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.text_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        row.addWidget(self.text_label, stretch=1)

        self.btn_send = self._icon_button("fa5s.arrow-up", "立即发送", "send")
        self.btn_send.clicked.connect(lambda: self.sendNow.emit(self.item_id))
        row.addWidget(self.btn_send)
        self.btn_edit = self._icon_button("fa5s.pen", "编辑后发送", "edit")
        self.btn_edit.clicked.connect(lambda: self.editRequested.emit(self.item_id))
        row.addWidget(self.btn_edit)
        self.btn_remove = self._icon_button("fa5s.times", "移出队列", "remove")
        self.btn_remove.clicked.connect(lambda: self.removeRequested.emit(self.item_id))
        row.addWidget(self.btn_remove)

        self._set_actions_visible(False)
        self.apply_theme(self._theme)

    def _icon_button(self, name, tooltip, attr):
        button = QToolButton(self)
        button.setObjectName("chat_queue_action")
        button.setFixedSize(22, 22)
        button.setIconSize(QSize(12, 12))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip(tooltip)
        setattr(self, "btn_" + attr, button)
        return button

    def bind_panel(self, panel):
        """The row forwards drag moves; the panel owns the reorder state."""
        self._panel = panel
        self.btn_drag.installEventFilter(self)

    def eventFilter(self, obj, event):
        if obj is self.btn_drag and self._panel is not None:
            kind = event.type()
            if kind == QEvent.Type.MouseMove and event.buttons():
                # The pressed button holds the mouse, so the panel would never
                # see these moves; forward them to the drop-target tracker.
                self._panel.drag_over(event.globalPosition().toPoint())
            elif kind == QEvent.Type.MouseButtonRelease:
                self._panel.finish_drag()
        return super(QueueRow, self).eventFilter(obj, event)

    def _set_actions_visible(self, visible):
        for button in (self.btn_send, self.btn_edit, self.btn_remove):
            button.setVisible(bool(visible))

    def set_paused(self, paused):
        """A paused queue cannot reorder or send, only edit and remove."""
        self._paused = bool(paused)
        self.btn_drag.setEnabled(not self._paused)
        self.btn_send.setEnabled(not self._paused)

    def enterEvent(self, event):  # noqa: N802 - Qt override
        self._set_actions_visible(True)
        super(QueueRow, self).enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        self._set_actions_visible(False)
        super(QueueRow, self).leaveEvent(event)

    def apply_theme(self, theme_name):
        self._theme = theme_name
        tokens = tokens_for(theme_name)
        for button, name in (
            (self.btn_drag, "fa5s.grip-vertical"),
            (self.btn_send, "fa5s.arrow-up"),
            (self.btn_edit, "fa5s.pen"),
            (self.btn_remove, "fa5s.times"),
        ):
            button.setIcon(qta.icon(name, color=tokens["text_muted"]))


class QueuePanel(QFrame):
    """Rounded container that lists the queued prompts."""

    sendNow = Signal(str)
    editRequested = Signal(str)
    removeRequested = Signal(str)
    moveRequested = Signal(str, object)  # (item_id, before_id or None)
    resumeRequested = Signal()

    def __init__(self, parent=None):
        super(QueuePanel, self).__init__(parent)
        self.setObjectName("chat_queue_panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self._theme = "Dark"
        self._items = []
        self._auto_drain = True
        self._rows = []
        self._drag_row = None
        self._drag_start = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.setSpacing(2)

        self.banner = QFrame(self)
        self.banner.setObjectName("chat_queue_banner")
        self.banner.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        banner_row = QHBoxLayout(self.banner)
        banner_row.setContentsMargins(8, 0, 4, 0)
        banner_row.setSpacing(6)
        self.banner_label = QLabel("队列已暂停", self.banner)
        self.banner_label.setObjectName("chat_queue_banner_text")
        banner_row.addWidget(self.banner_label, stretch=1)
        self.btn_resume = QToolButton(self.banner)
        self.btn_resume.setObjectName("chat_queue_resume")
        self.btn_resume.setText("继续")
        self.btn_resume.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.btn_resume.setMinimumWidth(48)
        self.btn_resume.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_resume.setToolTip("继续执行队列中的指令")
        self.btn_resume.clicked.connect(self.resumeRequested.emit)
        banner_row.addWidget(self.btn_resume)
        self.banner.hide()
        outer.addWidget(self.banner)

        self.rows_host = QWidget(self)
        self.rows_layout = QVBoxLayout(self.rows_host)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(0)
        outer.addWidget(self.rows_host)

        self.hide()
        self.apply_theme(self._theme)

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def set_items(self, items, auto_drain=True, pause_reason=""):
        self._items = [dict(item) for item in (items or [])]
        self._auto_drain = bool(auto_drain)
        self._rebuild()
        self.banner_label.setText(
            {
                "stopped": "任务已停止，队列已暂停",
                "error": "上次运行失败，队列已暂停",
                "restored": "已恢复上次未执行的排队任务，队列已暂停",
                "identity_mismatch": (
                    "排队任务所属文档已切换，队列已暂停；请切回原文档后继续"
                ),
            }.get(pause_reason, "队列已暂停")
        )
        self.banner.setVisible(not self._auto_drain and bool(self._items))
        return self

    def items(self):
        return [dict(item) for item in self._items]

    def rows(self):
        return list(self._rows)

    def _rebuild(self):
        for row in self._rows:
            self.rows_layout.removeWidget(row)
            # Detach before scheduling the deferred delete: if the panel is
            # destroyed before the event loop gets to the delete event, the
            # orphaned event would later run against freed memory (an
            # access violation, seen in the test suite's nested event loop).
            row.setParent(None)
            row.deleteLater()
        self._rows = []
        for item in self._items:
            row = QueueRow(item, self.rows_host)
            row.set_paused(not self._auto_drain)
            row.sendNow.connect(self.sendNow.emit)
            row.editRequested.connect(self.editRequested.emit)
            row.removeRequested.connect(self.removeRequested.emit)
            row.bind_panel(self)
            row.btn_drag.pressed.connect(lambda r=row: self.begin_drag(r))
            self.rows_layout.addWidget(row)
            self._rows.append(row)
            row.apply_theme(self._theme)
        self.setVisible(bool(self._items))

    # ------------------------------------------------------------------
    # Reordering: press the handle, drag over another row, release
    # ------------------------------------------------------------------
    def begin_drag(self, row):
        if not self._auto_drain:
            return
        self._drag_row = row
        self._hover_target = None

    def drag_over(self, global_pos):
        """Highlights the row under the cursor while a handle is held."""
        if self._drag_row is None:
            return
        target = self._row_at(global_pos)
        if target is not self._hover_target:
            self._hover_target = target
            for row in self._rows:
                row.setProperty(
                    "dropTarget", row is target and row is not self._drag_row
                )
                row.style().unpolish(row)
                row.style().polish(row)

    def finish_drag(self):
        source, target = self._drag_row, getattr(self, "_hover_target", None)
        self._drag_row = None
        self._hover_target = None
        for row in self._rows:
            row.setProperty("dropTarget", False)
            row.style().unpolish(row)
            row.style().polish(row)
        if source is not None and target is not None and target is not source:
            # Dropping on a row moves the dragged item into that row's slot,
            # which is what ZCode's sortable list does.
            self.moveRequested.emit(source.item_id, target.item_id)

    def _row_at(self, global_pos):
        for row in self._rows:
            top = row.mapToGlobal(QPoint(0, 0)).y()
            if top <= global_pos.y() <= top + row.height():
                return row
        return None

    def apply_theme(self, theme_name):
        self._theme = theme_name
        for row in self._rows:
            row.apply_theme(theme_name)


__all__ = ["QueuePanel", "QueueRow"]
