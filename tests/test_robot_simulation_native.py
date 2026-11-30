"""Native robot plugin lifecycle, rigid transforms and viewport ownership."""

import os
from math import pi
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from build123d import Box  # noqa: E402
from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication, QMainWindow, QStackedWidget  # noqa: E402

from cq_editor import main_window_tasks  # noqa: E402
from cq_editor.automations import AutomationStore  # noqa: E402
from cq_editor.pages.host import PAGE_PLUGINS, PageHost  # noqa: E402
from cq_editor.plugins import PluginStore  # noqa: E402
from cq_editor.robot_simulation.urdf import parse_urdf, pose  # noqa: E402
from cq_editor.robot_simulation.viewport import _mesh_path, _mesh_shape  # noqa: E402
from cq_editor.widgets.object_tree import ObjectTree  # noqa: E402


class _Sidebar(QObject):
    taskActivated = Signal(str, str)


class _Debugger(QObject):
    sigRendered = Signal(object)


class _ClearableViewer:
    """The parts of the shared viewer ``blank_workspace`` touches."""

    def __init__(self, context):
        self.context = context

    def _get_context(self):
        return self.context

    def fit(self):
        pass

    def clear(self):
        self.context.displayed.clear()

    def redraw(self):
        pass


class _Context:
    def __init__(self):
        self.displayed = {}

    def IsDisplayed(self, obj):
        return obj in self.displayed

    def Display(self, obj, mode, selection, update):
        assert selection == -1
        self.displayed[obj] = None

    def SetLocation(self, obj, location):
        self.displayed[obj] = location.Transformation()

    def Remove(self, obj, update):
        del self.displayed[obj]

    def UpdateCurrentViewer(self):
        pass


def test_native_dock_binds_tree_cad_and_cleans_view_on_disable(tmp_path):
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
    dock = page_host.workspace_apps.dock
    assert dock is not None and stack.currentWidget() is area
    assert dock.parentWidget() is area
    assert len(context.displayed) == 4
    assert dock.frames["tool"].TranslationPart().Coord() == pytest.approx((670, 0, 150))
    dock._capture()

    tree.addObject(Box(10, 20, 30), "source")
    source = tree.CQ.child(0)
    tree.tree.setCurrentItem(source)
    context.displayed[source.ais] = None
    bounds = tuple(source.shape.bounding_box().size)
    dock._bind()
    binding = dock.scene.bindings["tool"][0]
    assert context.displayed[binding].TranslationPart().Coord() == pytest.approx((0, 0, 0))
    dock.controls.rows["shoulder"][0].setValue(pi / 2)
    assert dock.frames["tool"].TranslationPart().Coord() == pytest.approx((0, 670, 150), abs=1e-5)
    assert context.displayed[binding].Value(2, 1) == pytest.approx(1)
    assert tuple(source.shape.bounding_box().size) == bounds
    dock._capture()
    dock._play()
    assert dock.timer.isActive()

    page_host.open_page(PAGE_PLUGINS)
    detail.set_record(store.get(plugin_id))
    detail.btn_toggle.click()
    assert not dock.timer.isActive()
    assert page_host.workspace_apps.dock is None
    assert set(context.displayed) == {source.ais}
    assert tree.CQ.childCount() == 1
    assert not PluginStore(store.path).get(plugin_id).enabled

    detail.btn_toggle.click()
    detail.btn_open.click()
    replacement = page_host.workspace_apps.dock
    assert replacement is not None and len(context.displayed) == 5
    page_host.open_page(PAGE_PLUGINS)
    detail.set_record(store.get(plugin_id))
    detail.btn_uninstall.click()
    assert page_host.workspace_apps.dock is None
    assert set(context.displayed) == {source.ais}
    assert not PluginStore(store.path).get(plugin_id).installed
    stack.close()


def test_a_new_model_keeps_the_panel_but_removes_the_example(tmp_path):
    """The sample is a preview: a new model closes it, not the dock."""
    app = QApplication.instance() or QApplication([])
    stack = QStackedWidget()
    area = QMainWindow()
    stack.addWidget(area)
    tree = ObjectTree(area)
    context = _Context()
    viewer = _ClearableViewer(context)
    sidebar = _Sidebar()
    debugger = _Debugger()
    store = PluginStore(tmp_path / "plugins.json")
    window = SimpleNamespace(
        components={"viewer": viewer, "object_tree": tree, "debugger": debugger},
        area_top_right=area, workspace_stack=stack, plugin_store=store,
        automation_store=AutomationStore(tmp_path / "automations.json"),
        area_left=sidebar,
    )
    page_host = PageHost(window, stack)
    stack.addWidget(page_host)
    window.page_host = page_host
    plugin_id = "bundled.robot-simulation"
    assert store.install(plugin_id)
    page_host.open_page(PAGE_PLUGINS)
    detail = page_host.plugin_page.detail_view
    detail.set_record(store.get(plugin_id))
    detail.btn_open.click()
    app.processEvents()
    dock = page_host.workspace_apps.dock
    assert dock is not None and len(context.displayed) == 4

    # A new model renders (as after a task switch): the dock stays, the
    # sample leaves the shared viewport, and 「载入示例」 brings it back.
    debugger.sigRendered.emit({})
    app.processEvents()
    assert page_host.workspace_apps.dock is dock
    assert dock.robot is None and context.displayed == {}
    assert dock.name.text() == "未载入 URDF"
    dock.load_example()
    app.processEvents()
    assert len(context.displayed) == 4

    # ``blank_workspace`` erases every AIS object and drops the sample too.
    main_window_tasks.blank_workspace(window)
    app.processEvents()
    assert page_host.workspace_apps.dock is dock
    assert dock.robot is None and context.displayed == {}

    # A URDF the user opened is not the initial sample and is kept.
    custom = tmp_path / "custom.urdf"
    custom.write_text('<robot name="custom"><link name="base"/></robot>', encoding="utf-8")
    dock._load(custom)
    app.processEvents()
    assert len(context.displayed) == 1
    debugger.sigRendered.emit({})
    app.processEvents()
    assert dock.robot is not None and len(context.displayed) == 1
    stack.close()


def test_prismatic_joint_with_rotated_axis_and_mimic_uses_cad_mm():
    source = """<robot name="slide">
      <link name="base"/><link name="carriage"/><link name="tool"/>
      <joint name="slide" type="prismatic">
        <parent link="base"/><child link="carriage"/>
        <origin rpy="0 0 1.5707963267948966"/><axis xyz="2 0 0"/>
        <limit lower="0" upper=".2"/>
      </joint>
      <joint name="follow" type="prismatic">
        <parent link="carriage"/><child link="tool"/>
        <limit lower="0" upper=".4"/><mimic joint="slide" multiplier="2"/>
      </joint>
    </robot>"""
    robot = parse_urdf(source)
    frames, values, violations = pose(robot, {"slide": 0.1})
    assert values["follow"] == pytest.approx(0.2)
    assert not violations
    assert frames["tool"].TranslationPart().Coord() == pytest.approx((0, 300, 0))
    with pytest.raises(ValueError, match="mimic"):
        parse_urdf(source.replace('mimic joint="slide"', 'mimic joint="follow"'))


def test_stl_visual_uses_urdf_scale_in_cad_units(tmp_path):
    folder = tmp_path / "meshes"
    folder.mkdir()
    path = folder / "link.stl"
    path.write_text(
        "solid m\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\n"
        "vertex 10 0 0\nvertex 0 10 0\nendloop\nendfacet\nendsolid m\n",
        encoding="ascii",
    )
    assert _mesh_path("package://my_robot/meshes/link.stl", (tmp_path,)) == path
    assert _mesh_path("../meshes/link.stl", (folder,)) is None
    from OCP.BRep import BRep_Tool
    from OCP.TopLoc import TopLoc_Location

    face = _mesh_shape(path, (0.002, 0.003, 0.001))
    mesh = BRep_Tool.Triangulation_s(face, TopLoc_Location())
    nodes = [mesh.Node(i).Coord() for i in range(1, mesh.NbNodes() + 1)]
    assert max(node[0] for node in nodes) == pytest.approx(20)
    assert max(node[1] for node in nodes) == pytest.approx(30)
