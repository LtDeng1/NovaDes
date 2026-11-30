# -*- coding: utf-8 -*-
"""The fields of the 「导入本地求解器」 wizard.

The form only collects what the user typed.  Deciding whether the fields are
valid, whether the solver can be found, and writing the plugin live in
``plugins/solver_import.py`` and ``plugins/solver_check.py``.
"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..plugins.solver_import import KINDS, RUNTIMES
from ..widgets.model_settings.controls import FieldBlock, SectionLabel


def _hint(text):
    note = SectionLabel(text)
    note.setObjectName("model_form_hint")
    note.setWordWrap(True)
    return note


class PathRow(QWidget):
    """A path field with a 「浏览」 button."""

    def __init__(self, parent=None):
        super(PathRow, self).__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.edit = QLineEdit(self)
        self.edit.setObjectName("model_form_input")
        self.edit.setFixedHeight(32)
        row.addWidget(self.edit, 1)
        self.btn_browse = QPushButton("浏览", self)
        self.btn_browse.setObjectName("model_secondary_button")
        self.btn_browse.setFixedHeight(32)
        self.btn_browse.clicked.connect(self.browse)
        row.addWidget(self.btn_browse)

    def browse(self):
        picked, _ = QFileDialog.getOpenFileName(self, "选择可执行文件", "", "所有文件 (*)")
        if picked:
            self.edit.setText(picked)


class SolverImportForm(QWidget):
    """Solver kind, runtime, path, distribution, and the optional name."""

    def __init__(self, other_enabled=(), parent=None):
        super(SolverImportForm, self).__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self.cmb_kind = QComboBox(self)
        self.cmb_kind.setObjectName("page_select")
        for kind, label, _plugin_kind, _description, _default in KINDS:
            self.cmb_kind.addItem(label, kind)
        layout.addWidget(FieldBlock("求解器类型", self.cmb_kind))

        self.cmb_runtime = QComboBox(self)
        self.cmb_runtime.setObjectName("page_select")
        for key, text in RUNTIMES:
            self.cmb_runtime.addItem(text, key)
        layout.addWidget(FieldBlock("运行方式", self.cmb_runtime))

        self.path = PathRow(self)
        self.path_block = FieldBlock("可执行文件", self.path)
        layout.addWidget(self.path_block)

        self.distro = QLineEdit(self)
        self.distro.setObjectName("model_form_input")
        self.distro.setFixedHeight(32)
        self.distro.setPlaceholderText("留空使用 WSL 默认发行版")
        self.distro_block = FieldBlock("WSL 发行版（可选）", self.distro)
        layout.addWidget(self.distro_block)

        self.name = QLineEdit(self)
        self.name.setObjectName("model_form_input")
        self.name.setFixedHeight(32)
        self.name.setPlaceholderText("留空使用默认名称")
        self.version = QLineEdit(self)
        self.version.setObjectName("model_form_input")
        self.version.setFixedHeight(32)
        self.version.setPlaceholderText("可选，例如 2.22")
        naming = QHBoxLayout()
        naming.setSpacing(8)
        naming.addWidget(FieldBlock("插件名称（可选）", self.name), 2)
        naming.addWidget(FieldBlock("版本（可选）", self.version), 1)
        layout.addLayout(naming)

        self.chk_disable = QCheckBox(self)
        self.chk_disable.setChecked(True)
        self.has_conflicts = False
        layout.addWidget(self.chk_disable)
        self.conflict_hint = _hint(
            "同族插件同时启用时，只有排在目录前面的那个生效。"
        )
        layout.addWidget(self.conflict_hint)
        self.set_conflicts(other_enabled)

        self.cmb_kind.currentIndexChanged.connect(self._sync_kind)
        self.cmb_runtime.currentIndexChanged.connect(self._sync_runtime)
        self._sync_kind()
        self._sync_runtime()

    # ------------------------------------------------------------------
    @property
    def kind(self):
        return self.cmb_kind.currentData()

    @property
    def runtime(self):
        return self.cmb_runtime.currentData()

    def set_conflicts(self, names):
        """Names the other enabled plugins of the same family."""
        self.chk_disable.setText("导入后停用：{}".format("、".join(names)))
        self.has_conflicts = bool(names)
        self.chk_disable.setVisible(self.has_conflicts)
        self.conflict_hint.setVisible(self.has_conflicts)

    def fields(self):
        """The form as the manifest builder expects it."""
        return {
            "runtime": self.runtime,
            "distro": self.distro.text().strip(),
            "name": self.name.text().strip(),
            "version": self.version.text().strip(),
            "disable_others": self.has_conflicts and self.chk_disable.isChecked(),
            "executable": self.path.edit.text().strip(),
        }

    def _sync_kind(self):
        src2 = self.kind == "sph"
        # src2 ships Linux binaries only, so 「本机」 is not offered at all:
        # a disabled item can still be reached with the keyboard, and would
        # offer a combination the manifest refuses.
        wanted = RUNTIMES[:1] if src2 else RUNTIMES
        current = self.runtime
        combo = self.cmb_runtime
        blocked = combo.blockSignals(True)
        combo.clear()
        for key, text in wanted:
            combo.addItem(text, key)
        combo.setCurrentIndex(max(0, combo.findData(current)))
        combo.blockSignals(blocked)
        self.path_block.label.setText("sph 可执行文件" if src2 else "可执行文件")
        self.path.edit.setPlaceholderText(
            "选择 sph 文件，例如 D:\\src2\\release\\cpu\\single\\sph"
            if src2
            else "WSL 内的路径，或 Windows 路径，例如 D:\\tools\\ccx.exe"
        )
        self._sync_runtime()

    def _sync_runtime(self):
        # A native Windows solver has no WSL distribution to name.
        self.distro_block.setVisible(self.runtime == "wsl")
