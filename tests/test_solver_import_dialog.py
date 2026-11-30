# -*- coding: utf-8 -*-
"""The 「导入本地求解器」 wizard: form, dialog and its entry on the page."""
import pytest

pytest.importorskip("PySide6")

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from cq_editor.pages import PluginMarketPage  # noqa: E402
from cq_editor.pages.solver_import_dialog import SolverImportDialog  # noqa: E402
from cq_editor.pages.solver_import_form import SolverImportForm  # noqa: E402
from cq_editor.plugins import PluginStore  # noqa: E402
from solver_import_fixtures import install_other_family  # noqa: E402

FOUND = {"state": "found", "message": "已找到 CalculiX，可运行于WSL。", "detail": "/usr/bin/ccx"}
MISSING = {"state": "missing", "message": "没有找到 CalculiX 可执行文件。", "detail": "没有 ccx"}
BAD = {"state": "error", "message": "不存在具有所提供名称的分发。", "detail": "请确认发行版名称正确：Debian"}


@pytest.fixture(scope="module")
def _qapp():
    return QApplication.instance() or QApplication([])


class FakeChecker(QObject):
    """The checker with its result delivered by the test."""

    finished = Signal(dict)

    def __init__(self):
        super().__init__()
        self.started = []

    def start(self, kind, fields):
        self.started.append((kind, dict(fields)))


def _dialog(tmp_path, with_other=True):
    store = PluginStore(tmp_path / "plugins.json")
    if with_other:
        install_other_family(store, tmp_path)
    dialog = SolverImportDialog(store)
    dialog.checker = FakeChecker()
    dialog.checker.finished.connect(dialog._on_checked)
    return dialog


# ------------------------------------------------------------------- form
def test_form_collects_the_fields_the_manifest_builder_expects(_qapp):
    form = SolverImportForm()
    form.path.edit.setText(" /usr/bin/ccx ")
    form.distro.setText(" Ubuntu ")
    form.name.setText("实验室的 ccx")
    form.version.setText("2.22")
    assert form.fields() == {
        "runtime": "wsl", "distro": "Ubuntu", "name": "实验室的 ccx",
        "version": "2.22", "disable_others": False, "executable": "/usr/bin/ccx",
    }


def test_src2_runs_through_wsl_only_and_takes_a_file(_qapp):
    form = SolverImportForm()
    assert "executable" in form.fields()

    form.cmb_kind.setCurrentIndex(1)
    assert form.kind == "sph"
    # 「本机」 is not offered for src2, so it cannot be picked either.
    assert form.cmb_runtime.count() == 1
    assert form.runtime == "wsl"
    # The wizard registers the sph binary itself, not the src2 root.
    assert form.path_block.label.text() == "sph 可执行文件"
    assert "executable" in form.fields()
    assert "solver_root" not in form.fields()

    form.cmb_kind.setCurrentIndex(0)
    assert form.cmb_runtime.count() == 2


def test_the_distribution_field_follows_the_runtime(_qapp):
    form = SolverImportForm()
    form.show()
    assert form.distro_block.isVisible() is True
    form.cmb_runtime.setCurrentIndex(1)
    assert form.runtime == "native"
    # A native Windows solver has no WSL distribution to name.
    assert form.distro_block.isVisible() is False
    form.cmb_runtime.setCurrentIndex(0)
    assert form.distro_block.isVisible() is True


def test_the_disable_box_lists_the_other_plugins_of_the_family(_qapp):
    form = SolverImportForm(other_enabled=["CalculiX 求解器（WSL）"])
    assert form.has_conflicts is True
    assert form.chk_disable.text() == "导入后停用：CalculiX 求解器（WSL）"
    assert form.fields()["disable_others"] is True

    form.set_conflicts([])
    assert form.has_conflicts is False
    # No other plugin: there is nothing to disable, checked or not.
    assert form.fields()["disable_others"] is False


# ----------------------------------------------------------------- dialog
def test_a_check_result_is_shown_with_its_detail(_qapp, tmp_path):
    dialog = _dialog(tmp_path)
    assert dialog.status.text() == "尚未验证。"
    dialog.check()
    assert dialog.btn_check.isEnabled() is False
    assert dialog.btn_check.text() == "正在验证…"
    assert dialog.checker.started == [("calculix", dialog.form.fields())]

    dialog.checker.finished.emit(FOUND)
    assert dialog.btn_check.isEnabled() is True
    assert dialog.btn_check.text() == "验证"
    assert dialog.status.property("ok") == "true"
    assert dialog.status.text() == "已找到 CalculiX，可运行于WSL。\n/usr/bin/ccx"


@pytest.mark.parametrize("result, ok", [(MISSING, "false"), (BAD, "false")])
def test_a_failed_check_is_shown_as_not_found_or_error(_qapp, tmp_path, result, ok):
    dialog = _dialog(tmp_path)
    dialog.check()
    dialog.checker.finished.emit(result)
    assert dialog.status.property("ok") == ok
    assert result["message"] in dialog.status.text()


def test_editing_the_form_makes_the_last_result_stale(_qapp, tmp_path):
    dialog = _dialog(tmp_path)
    dialog.check()
    dialog.checker.finished.emit(FOUND)
    dialog.form.distro.setText("Ubuntu")
    assert dialog.status.property("ok") == ""
    assert dialog.status.text() == "内容已修改，请重新验证。"

    dialog.check()
    dialog.checker.finished.emit(FOUND)
    dialog.form.path.edit.setText("/opt/ccx")
    assert dialog.status.text() == "内容已修改，请重新验证。"


def test_a_result_about_edited_fields_is_dropped(_qapp, tmp_path):
    """The check read the fields as they were when 「验证」 was clicked."""
    dialog = _dialog(tmp_path)
    dialog.check()
    dialog.form.distro.setText("Ubuntu")
    dialog.checker.finished.emit(FOUND)
    assert dialog.status.text() == "内容已修改，请重新验证。"
    assert dialog.status.property("ok") == ""

    # Checking again reads the new fields, and its result is shown.
    dialog.check()
    assert dialog.checker.started[-1][1]["distro"] == "Ubuntu"
    dialog.checker.finished.emit(MISSING)
    assert dialog.status.property("ok") == "false"


def test_import_enables_the_plugin_and_reports_what_it_disabled(_qapp, tmp_path):
    dialog = _dialog(tmp_path)
    dialog.form.path.edit.setText("/usr/bin/ccx")
    dialog._import()
    assert dialog.result() == SolverImportDialog.DialogCode.Accepted
    # mkt_1 is the other family's source; the import registers mkt_2.
    assert dialog.plugin_id == "mkt_2.calculix"
    assert dialog.disabled == ["其它 CalculiX"]
    assert [r.plugin_id for r in dialog.store.fea_solvers()] == ["mkt_2.calculix"]


def test_an_invalid_form_keeps_the_dialog_open_and_writes_nothing(_qapp, tmp_path):
    dialog = _dialog(tmp_path, with_other=False)
    dialog.form.cmb_kind.setCurrentIndex(1)
    dialog._import()
    assert dialog.result() != SolverImportDialog.DialogCode.Accepted
    assert dialog.status.property("ok") == "false"
    assert dialog.status.text() == "请选择 sph 可执行文件。"
    assert dialog.store.sources == []


def test_reimporting_does_not_offer_to_disable_the_plugin_it_updates(_qapp, tmp_path):
    dialog = _dialog(tmp_path)
    dialog.form.path.edit.setText("/usr/bin/ccx")
    dialog._import()
    # The other CalculiX is off now; the imported one must not be listed.
    again = _dialog(tmp_path)
    assert again.form.has_conflicts is False
    again._import()
    assert again.plugin_id == "mkt_2.calculix"
    assert again.disabled == []


# ------------------------------------------------------------------ page
def test_the_page_offers_the_wizard_and_reports_the_import(_qapp, tmp_path, monkeypatch):
    store = PluginStore(tmp_path / "plugins.json")
    install_other_family(store, tmp_path)
    page = PluginMarketPage(store)
    assert page.btn_import_solver.text() == "导入本地求解器"
    messages = []
    page.statusMessage.connect(messages.append)
    changes = []
    page.catalogChanged.connect(lambda: changes.append(True))
    opened = []

    def fake_exec(dialog):
        opened.append((dialog.store is store, dialog.parent() is page))
        # What the user did in the dialog: import with the family disabled.
        dialog.form.path.edit.setText("/usr/bin/ccx")
        dialog._import()
        return dialog.result()

    monkeypatch.setattr(SolverImportDialog, "exec", fake_exec)
    page.btn_import_solver.click()
    assert opened == [(True, True)]
    assert messages[-1] == "已导入并启用 CalculiX。已停用同族的其它插件：其它 CalculiX。"
    # The host syncs its app list on this signal, as for every other change.
    assert changes == [True]
    # The page ends where the new plugin can be seen: it is a personal one
    # (the other family's local source is personal too).
    ids = [card.record.plugin_id for card in page._cards]
    assert "mkt_2.calculix" in ids
    assert page.list.segment == "personal"


def test_cancelling_the_wizard_leaves_the_page_alone(_qapp, tmp_path, monkeypatch):
    store = PluginStore(tmp_path / "plugins.json")
    install_other_family(store, tmp_path)
    page = PluginMarketPage(store)
    page.search_edit.setText("随包")
    sources_before = [source.source_id for source in store.sources]
    messages = []
    page.statusMessage.connect(messages.append)
    monkeypatch.setattr(
        SolverImportDialog, "exec", lambda dialog: SolverImportDialog.DialogCode.Rejected
    )
    page.btn_import_solver.click()
    assert [source.source_id for source in store.sources] == sources_before
    assert messages == []
    assert page.list.segment == "public"
    assert page.search_edit.text() == "随包"


def test_an_import_with_no_home_lands_in_the_test_folder(_qapp, tmp_path):
    """The page hands the dialog no home, so the wizard uses the default.  The
    default must follow ``NOVADES_PLUGINS_PATH`` (see conftest.py), never the
    real ``~/.novades``.  A user may legitimately have that folder, so the
    check is that the default resolves into the test folder, not that the
    real one is absent."""
    from pathlib import Path

    from cq_editor.plugins import default_plugins_path, solver_import

    assert Path(default_plugins_path()).is_relative_to(tmp_path)
    assert solver_import.default_root().is_relative_to(tmp_path)
    store = PluginStore(tmp_path / "plugins.json")
    out = solver_import.import_solver(
        store, "sph",
        {"runtime": "wsl", "executable": "D:/solvers/src2/release/cpu/single/sph"},
    )
    assert out["folder"].is_relative_to(tmp_path)


def test_the_wizard_button_is_hidden_on_the_skills_tab(_qapp, tmp_path):
    page = PluginMarketPage(PluginStore(tmp_path / "plugins.json"))
    page.set_tab("skills")
    assert page.btn_import_solver.isHidden()
    page.set_tab("plugins")
    assert page.btn_import_solver.isHidden() is False


def test_the_real_checker_delivers_its_result_from_a_thread(_qapp, tmp_path):
    from PySide6.QtCore import QEventLoop, QTimer

    from cq_editor.pages.solver_checker import SolverChecker

    checker = SolverChecker()
    loop = QEventLoop()
    results = []
    checker.finished.connect(results.append)
    checker.finished.connect(loop.quit)
    # An empty src2 path is refused before anything touches WSL.
    checker.start("sph", {"runtime": "wsl"})
    QTimer.singleShot(5000, loop.quit)
    loop.exec()
    assert results and results[0]["state"] == "error"
    assert results[0]["message"] == "请选择 sph 可执行文件。"
