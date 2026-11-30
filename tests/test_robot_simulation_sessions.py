"""Several URDFs in one robot dock: selection and per-robot removal."""

import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QMainWindow, QStackedWidget  # noqa: E402

from cq_editor.automations import AutomationStore  # noqa: E402
from cq_editor.pages.host import PAGE_PLUGINS, PageHost  # noqa: E402
from cq_editor.plugins import PluginStore  # noqa: E402
from cq_editor.widgets.object_tree import ObjectTree  # noqa: E402


class _Context:
    def __init__(self):
        self.displayed = {}

    def IsDisplayed(self, obj):
        return obj in self.displayed

    def Display(self, obj, mode, selection, update):
        self.displayed[obj] = None

    def SetLocation(self, obj, location):
        self.displayed[obj] = location.Transformation()

    def Remove(self, obj, update):
        del self.displayed[obj]

    def UpdateCurrentViewer(self):
        pass


def _urdf(folder, name):
    path = folder / f"{name}.urdf"
    path.write_text(
        f'<robot name="{name}"><link name="base">'
        '<visual><geometry><box size="0.1 0.1 0.1"/></geometry></visual>'
        "</link></robot>",
        encoding="utf-8",
    )
    return path


def _open_dock(tmp_path):
    app = QApplication.instance() or QApplication([])
    stack = QStackedWidget()
    area = QMainWindow()
    stack.addWidget(area)
    tree = ObjectTree(area)
    context = _Context()
    viewer = SimpleNamespace(_get_context=lambda: context, fit=lambda: None)
    store = PluginStore(tmp_path / "plugins.json")
    window = SimpleNamespace(
        components={"viewer": viewer, "object_tree": tree},
        area_top_right=area, workspace_stack=stack, plugin_store=store,
        automation_store=AutomationStore(tmp_path / "automations.json"),
    )
    page_host = PageHost(window, stack)
    stack.addWidget(page_host)
    plugin_id = "bundled.robot-simulation"
    assert store.install(plugin_id)
    page_host.open_page(PAGE_PLUGINS)
    detail = page_host.plugin_page.detail_view
    detail.set_record(store.get(plugin_id))
    detail.btn_open.click()
    app.processEvents()
    assert page_host.workspace_apps.dock is not None
    return app, stack, context, page_host.workspace_apps.dock


def test_several_urdfs_share_the_dock_and_one_can_be_removed(tmp_path):
    app, stack, context, dock = _open_dock(tmp_path)
    assert len(dock.sessions) == 1 and len(context.displayed) == 4

    dock._load(_urdf(tmp_path, "first"))
    dock._load(_urdf(tmp_path, "second"))
    app.processEvents()
    assert [s.robot.name for s in dock.sessions] == ["示例机械臂", "first", "second"]
    assert dock.robots.count() == 3
    assert dock.robots.currentText() == "second"
    assert len(context.displayed) == 6

    # Selecting another robot only changes the panel, not the shared scene.
    dock.robots.setCurrentIndex(1)
    assert dock.current.robot.name == "first"
    assert len(context.displayed) == 6

    # 「移除」 drops only the selected URDF; the next one takes over.
    dock.remove_robot.click()
    app.processEvents()
    assert [s.robot.name for s in dock.sessions] == ["示例机械臂", "second"]
    assert dock.robots.count() == 2
    assert dock.current.robot.name == "second"
    assert len(context.displayed) == 5

    # The bundled sample can be removed the same way.
    dock.robots.setCurrentIndex(0)
    dock.remove_robot.click()
    app.processEvents()
    assert [s.robot.name for s in dock.sessions] == ["second"]
    assert dock.robots.currentText() == "second"
    assert len(context.displayed) == 1

    # Removing the last robot empties the panel but keeps the dock open.
    dock.remove_robot.click()
    app.processEvents()
    assert dock.sessions == [] and dock.current is None
    assert dock.name.text() == "未载入 URDF"
    assert context.displayed == {}
    stack.close()
