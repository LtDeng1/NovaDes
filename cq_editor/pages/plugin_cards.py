# -*- coding: utf-8 -*-
"""Plugin rows and the plugin detail view for the marketplace page."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QMenu,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..plugins import PluginStore
from ..theme import current_tokens
from .elided import ElidedLabel
from .primitives import (
    Avatar,
    Card,
    IconButton,
    PageButton,
    ToggleSwitch,
    label,
)


class PluginCard(Card):
    """A row in the store grid: avatar, name, description, install/switch/menu."""

    detailRequested = Signal(str)
    statusMessage = Signal(str)
    changed = Signal()
    stateChanged = Signal()

    def __init__(self, record, store, parent=None):
        super(PluginCard, self).__init__(parent, object_name="plugin_card", height=74)
        self.record = record
        self.store = store
        self.setMinimumWidth(300)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(10)

        self.avatar = Avatar(record.initial(), 38, self)
        layout.addWidget(self.avatar)

        text = QVBoxLayout()
        text.setContentsMargins(0, 0, 0, 0)
        text.setSpacing(2)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(6)
        self.name_label = label(record.name, "plugin_card_name", self)
        top.addWidget(self.name_label)
        if record.builtin:
            self.badge = label("内置", "plugin_card_badge", self)
            top.addWidget(self.badge)
        elif record.installed:
            self.badge = label(record.version, "plugin_card_version", self)
            top.addWidget(self.badge)
        else:
            self.badge = None
        top.addStretch(1)
        text.addLayout(top)
        self.desc_label = ElidedLabel(record.description, self)
        self.desc_label.setObjectName("plugin_card_desc")
        self.desc_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        self.desc_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        text.addWidget(self.desc_label)
        layout.addLayout(text, stretch=1)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(6)
        if record.locked:
            actions.addWidget(label("已启用", "plugin_card_state", self))
        elif record.installed:
            self.switch = ToggleSwitch(self)
            self.switch.setChecked(record.enabled)
            self.switch.toggled.connect(self._on_toggled)
            actions.addWidget(self.switch)
            self.menu_button = IconButton("fa5s.ellipsis-h", "更多操作", self)
            self.menu_button.clicked.connect(self._show_menu)
            actions.addWidget(self.menu_button)
        else:
            self.install_button = PageButton("安装", parent=self)
            self.install_button.clicked.connect(self._install)
            actions.addWidget(self.install_button)
        layout.addLayout(actions)

    # ------------------------------------------------------------------
    def mousePressEvent(self, event):  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self.detailRequested.emit(self.record.plugin_id)
            return
        super(PluginCard, self).mousePressEvent(event)

    def _install(self):
        if self.store.install(self.record.plugin_id):
            self.statusMessage.emit("已安装「{}」。".format(self.record.name))
            self.changed.emit()

    def _on_toggled(self, enabled):
        self.store.set_enabled(self.record.plugin_id, enabled)
        self.statusMessage.emit(
            "已{}「{}」。".format("启用" if enabled else "停用", self.record.name)
        )
        self.stateChanged.emit()

    def _show_menu(self):
        menu = QMenu(self)
        act_detail = menu.addAction("查看详情")
        act_uninstall = menu.addAction("卸载")
        chosen = menu.exec(
            self.menu_button.mapToGlobal(self.menu_button.rect().bottomLeft())
        )
        if chosen == act_detail:
            self.detailRequested.emit(self.record.plugin_id)
        elif chosen == act_uninstall:
            self.store.uninstall(self.record.plugin_id)
            self.statusMessage.emit("已卸载「{}」。".format(self.record.name))
            self.changed.emit()

    def apply_theme(self, theme_name=None):
        self.avatar.update()


class PluginDetail(QWidget):
    """Full detail for one plugin: header, meta rows, enable/uninstall actions."""

    backRequested = Signal()
    changed = Signal()
    appRequested = Signal(str)

    def __init__(self, store: PluginStore, parent=None):
        super(PluginDetail, self).__init__(parent)
        self.setObjectName("plugin_detail")
        self.store = store
        self.record = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        self.btn_back = PageButton("返回", "fa5s.arrow-left", parent=self)
        self.btn_back.clicked.connect(self.backRequested.emit)
        top.addWidget(self.btn_back)
        top.addStretch(1)
        self.btn_open = PageButton("打开插件", parent=self)
        self.btn_open.clicked.connect(self._open_app)
        self.btn_open.hide()
        top.addWidget(self.btn_open)
        self.btn_toggle = PageButton("停用", parent=self)
        self.btn_toggle.clicked.connect(self._toggle)
        top.addWidget(self.btn_toggle)
        self.btn_uninstall = PageButton("卸载", parent=self)
        self.btn_uninstall.clicked.connect(self._uninstall)
        top.addWidget(self.btn_uninstall)
        layout.addLayout(top)

        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(12)
        self.avatar = Avatar("?", 48, self)
        head.addWidget(self.avatar)
        titles = QVBoxLayout()
        titles.setContentsMargins(0, 0, 0, 0)
        titles.setSpacing(2)
        self.name_label = label("", "page_title_small", self)
        titles.addWidget(self.name_label)
        self.meta_label = label("", "page_description", self)
        titles.addWidget(self.meta_label)
        head.addLayout(titles, stretch=1)
        layout.addLayout(head)

        self.desc_label = label("", "plugin_detail_desc", self)
        self.desc_label.setWordWrap(True)
        layout.addWidget(self.desc_label)

        self.card = Card(self, object_name="page_card")
        self.card.setCursor(Qt.CursorShape.ArrowCursor)
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(16, 12, 16, 12)
        card_layout.setSpacing(10)
        self.rows = {}
        for key, title in (
            ("category", "类别"),
            ("version", "版本"),
            ("source", "来源"),
            ("state", "状态"),
            ("solver", "求解器"),
            ("size", "占用"),
        ):
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(12)
            row.addWidget(label(title, "page_field_label", self.card))
            row.addStretch(1)
            value = label("", "plugin_detail_value", self.card)
            row.addWidget(value)
            card_layout.addLayout(row)
            self.rows[key] = value
        layout.addWidget(self.card)
        layout.addStretch(1)

    # ------------------------------------------------------------------
    def set_record(self, record):
        self.record = record
        self.refresh()

    def refresh(self):
        record = self.record
        if record is None:
            return
        self.avatar.set_initial(record.initial())
        self.name_label.setText(record.name)
        self.meta_label.setText("{} · v{}".format(record.category_label(), record.version))
        self.desc_label.setText(record.description or "该技能没有提供描述。")
        self.rows["category"].setText(record.category_label())
        self.rows["version"].setText("v{}".format(record.version))
        self.rows["source"].setText(record.source_name or "官方")
        self.rows["state"].setText(record.state_label())
        self.rows["solver"].setText(self._solver_text(record))
        self.rows["size"].setText(record.install_size or "—")
        locked = record.locked
        self.btn_toggle.setVisible(record.installed and not locked)
        self.btn_uninstall.setVisible(record.installed and not locked)
        self.btn_open.setVisible(record.is_workspace_app and record.installed and record.enabled)
        if record.installed:
            self.btn_toggle.setText("停用" if record.enabled else "启用")

    @staticmethod
    def _solver_text(record):
        if not (record.is_fea_solver or record.is_sph_solver):
            return "—"
        target = record.executable or record.solver_root or "PATH"
        if record.runtime == "wsl":
            target = "WSL · " + target
        if record.env_var:
            target += " · ${}".format(record.env_var)
        if not record.solver_compatible:
            target += "（插件配置不兼容）"
        return target

    # ------------------------------------------------------------------
    def _open_app(self):
        if self.record is not None:
            record = self.store.get(self.record.plugin_id)
            if record and record.is_workspace_app and record.installed and record.enabled:
                self.appRequested.emit(record.plugin_id)

    def _toggle(self):
        if self.record is None:
            return
        self.store.set_enabled(self.record.plugin_id, not self.record.enabled)
        self.refresh()
        self.changed.emit()

    def _uninstall(self):
        if self.record is None:
            return
        self.store.uninstall(self.record.plugin_id)
        self.refresh()
        self.changed.emit()

    def apply_theme(self, theme_name=None):
        self.avatar.update()
        self.card.update()
