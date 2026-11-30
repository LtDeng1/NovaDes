# -*- coding: utf-8 -*-
"""The 「导入本地求解器」 dialog: fill in, verify, then import and enable.

A solver plugin is only a manifest that says where a CalculiX or src2 solver
is and how it is launched.  The wizard writes that manifest under
``~/.novades/solvers``, registers the folder as a plugin source, and enables
the plugin.
"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)
import qtawesome as qta

from ..plugins import solver_import
from ..plugins.solver_import import KIND_BY_ID, SolverImportError
from ..theme import current_theme, tokens_for
from ..widgets.model_settings.controls import SectionLabel
from .solver_checker import SolverChecker
from .solver_import_form import SolverImportForm


class SolverImportDialog(QDialog):
    """On accept, ``plugin_id`` is the imported plugin and ``disabled`` the
    same-family plugins that were switched off."""

    def __init__(self, store, parent=None):
        super(SolverImportDialog, self).__init__(parent)
        self.setObjectName("model_form_dialog")
        self.setWindowTitle("导入本地求解器")
        self.setModal(True)
        self.setMinimumWidth(480)
        self.store = store
        self.plugin_id = ""
        self.disabled = []
        self._edits = 0        # bumped by every edit
        self._shown = -1       # the edit counter the status on screen belongs to
        self._theme = current_theme()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 16)
        outer.setSpacing(10)
        title = SectionLabel("导入本地求解器", self)
        title.setObjectName("model_form_title")
        outer.addWidget(title)
        outer.addWidget(_hint(
            "只有 CalculiX 和 NovaSim（src2）可以导入：NovaDes 写入的输入和读取的结果文件是"
            "针对它们写死的。NovaSim 选择 sph 可执行文件，CalculiX 选择 ccx 或启动器；"
            "插件只记录求解器在哪里、如何启动，不包含求解器代码。"
        ))
        self.form = SolverImportForm(parent=self)
        outer.addWidget(self.form)
        outer.addLayout(self._check_row())
        outer.addLayout(self._footer())

        self.checker = SolverChecker(self)
        self.checker.finished.connect(self._on_checked)
        self._watch_edits()
        self._on_family_changed()

    # ---------------------------------------------------------------- build
    def _check_row(self):
        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_check = QPushButton("验证", self)
        self.btn_check.setObjectName("model_secondary_button")
        self.btn_check.setFixedHeight(30)
        self.btn_check.clicked.connect(self.check)
        row.addWidget(self.btn_check)
        self.status = QLabel("尚未验证。", self)
        self.status.setObjectName("model_test_status")
        self.status.setWordWrap(True)
        row.addWidget(self.status, 1)
        return row

    def _footer(self):
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        self.btn_cancel = QPushButton("取消", self)
        self.btn_cancel.setObjectName("model_secondary_button")
        self.btn_cancel.setFixedHeight(30)
        self.btn_cancel.clicked.connect(self.reject)
        row.addWidget(self.btn_cancel)
        self.btn_import = QPushButton("导入并启用", self)
        self.btn_import.setObjectName("model_primary_button")
        self.btn_import.setFixedHeight(30)
        self.btn_import.setDefault(True)
        self.btn_import.clicked.connect(self._import)
        row.addWidget(self.btn_import)
        return row

    def _watch_edits(self):
        form = self.form
        form.cmb_kind.currentIndexChanged.connect(self._on_family_changed)
        form.cmb_runtime.currentIndexChanged.connect(self._invalidate)
        for edit in (form.path.edit, form.distro, form.name, form.version):
            edit.textChanged.connect(self._invalidate)

    # ------------------------------------------------------------- checking
    def check(self):
        self.btn_check.setEnabled(False)
        self.btn_check.setText("正在验证…")
        self._set_status("", "正在查找求解器，可能需要几秒…")
        # The result will belong to the fields as they are right now.
        self._shown = self._edits
        self.checker.start(self.form.kind, self.form.fields())

    def _on_checked(self, result: dict):
        self.btn_check.setEnabled(True)
        self.btn_check.setText("验证")
        if self._shown != self._edits:
            # The user edited the form while the check ran: the result is
            # about fields that are no longer on screen.
            return
        self._set_status(
            "true" if result["state"] == "found" else "false", _text_of(result)
        )

    def _invalidate(self, *_args):
        self._edits += 1
        if self._shown == self._edits - 1:
            # What is on screen describes the fields before this edit.
            self._set_status("", "内容已修改，请重新验证。")
        self._shown = -1

    def _set_status(self, ok, text):
        self.status.setProperty("ok", ok)
        self.status.setText(text)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    # -------------------------------------------------------------- import
    def _import(self):
        try:
            out = solver_import.import_solver(
                self.store, self.form.kind, self.form.fields()
            )
        except SolverImportError as exc:
            self._set_status("false", str(exc))
            return
        self.plugin_id = out["record"].plugin_id
        self.disabled = list(out["disabled"])
        self.accept()

    def _on_family_changed(self, *_args):
        self._invalidate()
        kind = self.form.kind
        plugin_kind = KIND_BY_ID[kind][2]
        others = [
            record.name
            for record in self.store.plugins
            if record.kind == plugin_kind
            and record.plugin_id != self._imported_id(kind)
            and record.installed and record.enabled
        ]
        self.form.set_conflicts(others)

    def _imported_id(self, kind):
        """The plugin an import of ``kind`` updates, if it was imported before."""
        for source in self.store.sources:
            if source.name == "本地求解器":
                return "{}.{}".format(source.source_id, kind)
        return ""

    def apply_theme(self, theme_name=None):
        self._theme = theme_name or current_theme()
        tokens = tokens_for(self._theme)
        self.btn_import.setIcon(qta.icon("fa5s.check", color=tokens["on_accent"]))
        self.btn_cancel.setIcon(qta.icon("fa5s.times", color=tokens["text_secondary"]))


def _text_of(result: dict) -> str:
    """The message, and the detail when there is one: it names the path that
    was found, the available builds, or WSL's own error."""
    text = result["message"]
    if result.get("detail"):
        text += "\n{}".format(result["detail"])
    return text


def _hint(text):
    note = SectionLabel(text)
    note.setObjectName("model_form_hint")
    note.setWordWrap(True)
    return note


__all__ = ["SolverImportDialog"]
