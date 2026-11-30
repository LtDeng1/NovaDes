# -*- coding: utf-8 -*-
"""Title-bar actions for the plugin tab (segments, search, sources).

Split from ``plugin_market_page`` so both files stay under the 300-line limit.
"""

from __future__ import annotations

from PySide6.QtWidgets import QDialog, QFileDialog, QMenu

from ..plugins import SEGMENT_PERSONAL, SEGMENT_PUBLIC


def show_sources_menu(page):
    menu = QMenu(page)
    if not page.store.sources:
        menu.addAction("暂无插件来源").setEnabled(False)
    for source in page.store.sources:
        submenu = menu.addMenu(source.name)
        act_refresh = submenu.addAction("刷新该来源")
        act_remove = submenu.addAction("移除该来源")
        act_refresh.triggered.connect(page.refresh)
        act_remove.triggered.connect(
            lambda _checked=False, sid=source.source_id: remove_source(page, sid)
        )
    menu.exec(page.btn_sources.mapToGlobal(page.btn_sources.rect().bottomLeft()))


def add_source(page):
    folder = QFileDialog.getExistingDirectory(page, "添加插件来源", "")
    if not folder:
        return
    page.store.add_source(folder)
    page.reload()
    page.statusMessage.emit("已添加插件来源：{}".format(folder))


def import_solver(page):
    """The 「导入本地求解器」 wizard; refreshes the page when it imports."""
    from .solver_import_dialog import SolverImportDialog

    dialog = SolverImportDialog(page.store, page)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return
    page.store.refresh()
    # The imported plugin is a personal one; leave the page where it can be
    # seen, whatever segment the user was looking at.
    page.set_segment(SEGMENT_PERSONAL)
    page.clear_search()
    # Every other catalogue mutation tells the host; this one must too.
    page.catalogChanged.emit()
    message = "已导入并启用 {}。".format(page.store.get(dialog.plugin_id).name)
    if dialog.disabled:
        message += "已停用同族的其它插件：{}。".format("、".join(dialog.disabled))
    page.statusMessage.emit(message)


def remove_source(page, source_id):
    page.store.remove_source(source_id)
    page.reload()
    page.statusMessage.emit("已移除插件来源。")


def show_installed(page):
    """Jumps back to the full list and reports the installed summary."""
    page.set_segment(SEGMENT_PUBLIC)
    page.clear_search()
    installed = [record for record in page.store.marketplace_plugins() if record.installed]
    page.statusMessage.emit(
        "已安装 {} 个插件，其中 {} 个已启用。".format(
            len(installed), sum(record.enabled for record in installed)
        )
    )


def open_detail(page, plugin_id):
    record = page.store.get(plugin_id)
    if record is None or record.builtin:
        return
    page.show_detail(record)
