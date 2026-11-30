# -*- coding: utf-8 -*-
"""The plugin grid: source segments, search and grouped cards.

Split from ``plugin_market_page`` so both files stay under the 300-line
limit.  Only the 公开 and 个人 segments exist: every record resolves to one
of them, so there is no empty third segment to show.
"""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from ..plugins import CATEGORY_LABELS, SEGMENT_PERSONAL, SEGMENT_PUBLIC
from .plugin_cards import PluginCard
from .primitives import EmptyState, PillButton, SectionHeader, label

SEGMENTS = ((SEGMENT_PUBLIC, "公开"), (SEGMENT_PERSONAL, "个人"))
CATEGORY_ORDER = ("kernel", "parts", "io", "analysis", "render")


class PluginList(QWidget):
    """Segments, search and the grouped plugin cards."""

    statusMessage = Signal(str)
    detailRequested = Signal(str)
    changed = Signal()

    def __init__(self, store, parent=None):
        super(PluginList, self).__init__(parent)
        self.store = store
        self.segment = SEGMENT_PUBLIC
        self.query = ""
        self._cards = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addLayout(self._build_filters())

        self.desc_label = label(
            "插件为程序增加能力，例如求解器和工作区面板。", "page_description", self
        )
        self.desc_label.setWordWrap(True)
        layout.addWidget(self.desc_label)

        self.groups_host = QWidget(self)
        self.groups_layout = QVBoxLayout(self.groups_host)
        self.groups_layout.setContentsMargins(0, 0, 0, 0)
        self.groups_layout.setSpacing(18)
        layout.addWidget(self.groups_host)

        self.empty_state = EmptyState("没有找到插件", self, height=150)
        layout.addWidget(self.empty_state)
        layout.addStretch(1)
        self.reload()

    def _build_filters(self):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.segment_buttons = []
        for key, text in SEGMENTS:
            button = PillButton(text, self, small=True)
            button.clicked.connect(
                lambda _checked=False, k=key: self.set_segment(k)
            )
            row.addWidget(button)
            self.segment_buttons.append((key, button))
        row.addStretch(1)
        self.search_edit = QLineEdit(self)
        self.search_edit.setObjectName("page_search")
        self.search_edit.setPlaceholderText("搜索插件…")
        self.search_edit.setFixedHeight(28)
        self.search_edit.setFixedWidth(240)
        self.search_edit.textChanged.connect(self._on_search)
        row.addWidget(self.search_edit)
        return row

    # ------------------------------------------------------------------
    def set_segment(self, key):
        self.segment = key
        self.reload()

    def _on_search(self, text):
        self.query = (text or "").strip().lower()
        self.reload()

    def reload(self):
        while self.groups_layout.count():
            item = self.groups_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # Hide before the deferred delete so the old groups cannot
                # paint over the rebuilt list for a frame.
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self._cards = []
        for key, button in self.segment_buttons:
            button.setChecked(key == self.segment)

        records = self._visible_records()
        if not records:
            self.groups_host.hide()
            self.empty_state.show()
            self.empty_state.message.setText(self._empty_text())
            return
        self.empty_state.hide()
        self.groups_host.show()
        for category, items in self._grouped(records):
            self.groups_layout.addWidget(self._build_group(category, items))

    def _empty_text(self):
        if self.query:
            return "没有匹配「{}」的插件".format(self.query)
        return "个人插件源还没有插件。用「添加插件源」指向含 plugin.json 的文件夹。"

    def _visible_records(self):
        records = []
        for record in self.store.marketplace_plugins():
            if record.segment() != self.segment:
                continue
            haystack = " ".join(
                (record.name, record.description, " ".join(record.tags))
            ).lower()
            if self.query and self.query not in haystack:
                continue
            records.append(record)
        return records

    def _grouped(self, records):
        groups = {}
        for record in records:
            groups.setdefault(record.category, []).append(record)
        ordered = []
        for category in CATEGORY_ORDER:
            if category in groups:
                ordered.append((category, groups.pop(category)))
        for category in sorted(groups):
            ordered.append((category, groups[category]))
        return ordered

    def _build_group(self, category, items):
        host = QWidget(self.groups_host)
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(SectionHeader(CATEGORY_LABELS.get(category, category), host))
        divider = QFrame(host)
        divider.setObjectName("page_divider")
        divider.setFixedHeight(1)
        layout.addWidget(divider)

        grid_host = QWidget(host)
        grid = QGridLayout(grid_host)
        grid.setContentsMargins(0, 6, 0, 0)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(2)
        for index, record in enumerate(items):
            card = PluginCard(record, self.store, grid_host)
            card.detailRequested.connect(self.detailRequested.emit)
            card.statusMessage.connect(self.statusMessage.emit)
            card.changed.connect(self.reload)
            card.changed.connect(self.changed.emit)
            grid.addWidget(card, index // 2, index % 2)
            self._cards.append(card)
        layout.addWidget(grid_host)
        return host


__all__ = ["CATEGORY_ORDER", "SEGMENTS", "PluginList"]
