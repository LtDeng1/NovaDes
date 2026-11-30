from PySide6.QtWidgets import QTreeWidget
from PySide6.QtGui import QAction
from PySide6.QtCore import Qt, Slot as pyqtSlot, Signal as pyqtSignal

from OCP.AIS import AIS_ColoredShape
from OCP.gp import gp_Ax3, gp_Pnt, gp_Dir

import build123d as bd

try:
    from cadquery import Vector
except ImportError:
    Vector = bd.Vector

from ..mixins import ComponentMixin
from ..icons import icon
from . import topology_info as geom_info
from .cq_inspector_actions import InspectorActionMixin
from .cq_inspector_items import CQChildItem, CQStackItem


class CQObjectInspector(QTreeWidget, InspectorActionMixin, ComponentMixin):

    name = "NovaDes 对象检查器"

    sigRemoveObjects = pyqtSignal(list)
    sigDisplayObjects = pyqtSignal(list, bool)
    sigShowPlane = pyqtSignal((bool,), (bool, float))
    sigChangePlane = pyqtSignal(gp_Ax3)

    def __init__(self, parent):

        super(CQObjectInspector, self).__init__(parent)
        self.setHeaderHidden(False)
        self.setRootIsDecorated(True)
        self.setContextMenuPolicy(Qt.ActionsContextMenu)
        self.setColumnCount(2)
        self.setHeaderLabels(["拓扑结构", "几何测量"])
        self.setColumnWidth(0, 140)
        self.header().setStretchLastSection(True)
        self.headerItem().setToolTip(0, "对象层级与拓扑类型")
        self.headerItem().setToolTip(
            1, "面积、长度、体积和类型；选中行后补充中心、法向或中点；Esc 清除高亮"
        )

        self.root = self.invisibleRootItem()
        self.inspected_items = []

        self._toolbar_actions = [
            QAction(
                icon("inspect"),
                "拓扑检查",
                self,
                toggled=self.inspect,
                checkable=True,
            )
        ]
        self._copy_action = QAction("复制选中行", self, triggered=self.copy_selection)
        self._copy_action.setToolTip("复制拓扑层级和几何测量信息")

        self._clear_action = QAction(
            "清除高亮", self, shortcut="Esc", triggered=self.clear_highlight
        )
        self._clear_action.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        self._clear_action.setShortcutVisibleInContextMenu(True)
        self._clear_action.setToolTip("清除当前拓扑高亮（Esc）")
        self._clear_action.setEnabled(False)

        self.addActions(
            self._toolbar_actions + [self._copy_action, self._clear_action]
        )

    def menuActions(self):

        return {"Tools": self._toolbar_actions + [self._clear_action]}

    def toolbarActions(self):

        return self._toolbar_actions

    @pyqtSlot(bool)
    def inspect(self, value):

        if value:
            self.itemSelectionChanged.connect(self.handleSelection)
            self.itemSelectionChanged.emit()
        else:
            self.itemSelectionChanged.disconnect(self.handleSelection)
            self.clearSelection()
            self.sigRemoveObjects.emit(self.inspected_items)
            self.inspected_items.clear()
            self.sigShowPlane.emit(False)
            self._sync_clear_action()

    @pyqtSlot()
    def handleSelection(self):

        inspected_items = self.inspected_items
        self.sigRemoveObjects.emit(inspected_items)
        inspected_items.clear()

        items = self.selectedItems()
        if len(items) == 0:
            self._sync_clear_action()
            return

        item = items[-1]
        self._enrich_item(item)
        if type(item) is CQStackItem:
            if item.workplane is not None and hasattr(item.workplane, "plane"):
                cq_plane = item.workplane.plane
                dim = (
                    item.workplane.largestDimension()
                    if hasattr(item.workplane, "largestDimension")
                    else 100.0
                )
                plane = gp_Ax3(
                    cq_plane.origin.toPnt(), cq_plane.zDir.toDir(), cq_plane.xDir.toDir()
                )
                self.sigChangePlane.emit(plane)
                self.sigShowPlane[bool, float].emit(True, dim)
            elif item.plane is not None:
                pln = item.plane
                pnt = gp_Pnt(*pln.origin)
                z_dir = gp_Dir(*pln.z_dir)
                x_dir = gp_Dir(*pln.x_dir)
                plane = gp_Ax3(pnt, z_dir, x_dir)
                self.sigChangePlane.emit(plane)
                self.sigShowPlane[bool, float].emit(True, 100.0)

            for child in (item.child(i) for i in range(item.childCount())):
                obj = getattr(child, "cq_item", None)
                if hasattr(obj, "wrapped") and type(obj) != Vector:
                    ais = AIS_ColoredShape(obj.wrapped)
                    inspected_items.append(ais)

        else:
            self.sigShowPlane.emit(False)
            obj = getattr(item, "cq_item", None)
            if hasattr(obj, "wrapped") and type(obj) != Vector:
                ais = AIS_ColoredShape(obj.wrapped)
                inspected_items.append(ais)

        self.sigDisplayObjects.emit(inspected_items, False)
        self._sync_clear_action()

    @pyqtSlot(object)
    def setObject(self, cq_obj):

        self.clear_highlight()
        self.root.takeChildren()

        if cq_obj is None:
            return

        # Handle build123d Builder
        if isinstance(cq_obj, bd.Builder):
            builder_item = CQStackItem(f"{type(cq_obj).__name__}")
            self.root.addChild(builder_item)
            out = (
                cq_obj._output_obj()
                or getattr(cq_obj, "part", None)
                or getattr(cq_obj, "sketch", None)
                or getattr(cq_obj, "line", None)
            )
            if out is not None:
                value, tooltip = geom_info.shape_info(out)
                builder_item.addChild(
                    CQChildItem(
                        out, label="生成对象", val_str=value, tooltip=tooltip
                    )
                )
                cq_obj = out
            else:
                return

        # If CadQuery Workplane (has .parent stack)
        if getattr(cq_obj, "parent", None) and hasattr(cq_obj, "plane"):
            curr = cq_obj
            while getattr(curr, "parent", None):
                current_frame = CQStackItem(
                    str(curr.plane.origin),
                    workplane=curr,
                    val_str=geom_info.plane_info(curr.plane),
                )
                self.root.addChild(current_frame)
                for obj in getattr(curr, "objects", []):
                    value, tooltip = geom_info.shape_info(obj)
                    current_frame.addChild(
                        CQChildItem(obj, val_str=value, tooltip=tooltip)
                    )
                curr = curr.parent
            return

        # Handle build123d Shape
        if isinstance(cq_obj, bd.Shape):
            # If compound has children (assembly structure)
            if getattr(cq_obj, "children", None):
                asm_group = CQStackItem(
                    f"装配体复合结构 ({len(cq_obj.children)} 个部件)",
                    val_str=geom_info.shape_info(cq_obj)[0],
                )
                self.root.addChild(asm_group)
                for child in cq_obj.children:
                    label = getattr(child, "label", "") or type(child).__name__
                    value, tooltip = geom_info.shape_info(child)
                    asm_group.addChild(
                        CQChildItem(
                            child, label=label, val_str=value, tooltip=tooltip
                        )
                    )

            # Sub-shapes breakdown
            try:
                solids = cq_obj.solids()
                if solids:
                    solid_group = CQStackItem(
                        f"实体 Solids ({len(solids)})",
                        val_str=geom_info.group_info("solid", solids),
                    )
                    self.root.addChild(solid_group)
                    for i, s in enumerate(solids):
                        value, tooltip = geom_info.solid_info(s)
                        solid_group.addChild(
                            CQChildItem(
                                s,
                                label=f"实体 {i}",
                                val_str=value,
                                tooltip=tooltip,
                                kind="solid",
                            )
                        )
            except Exception:
                pass

            try:
                faces = cq_obj.faces()
                if faces:
                    face_group = CQStackItem(
                        f"面 Faces ({len(faces)})",
                        val_str=geom_info.group_info("face", faces),
                    )
                    self.root.addChild(face_group)
                    for i, f in enumerate(faces):
                        value, tooltip = geom_info.face_info(f)
                        face_group.addChild(
                            CQChildItem(
                                f,
                                label=f"面 {i}",
                                val_str=value,
                                tooltip=tooltip,
                                kind="face",
                            )
                        )
            except Exception:
                pass

            try:
                edges = cq_obj.edges()
                if edges:
                    edge_group = CQStackItem(
                        f"边 Edges ({len(edges)})",
                        val_str=geom_info.group_info("edge", edges),
                    )
                    self.root.addChild(edge_group)
                    for i, e in enumerate(edges):
                        value, tooltip = geom_info.edge_info(e)
                        edge_group.addChild(
                            CQChildItem(
                                e,
                                label=f"边 {i}",
                                val_str=value,
                                tooltip=tooltip,
                                kind="edge",
                            )
                        )
            except Exception:
                pass

            try:
                vertices = cq_obj.vertices()
                if vertices:
                    vertex_group = CQStackItem(
                        f"顶点 Vertices ({len(vertices)})",
                        val_str=geom_info.group_info("vertex", vertices),
                    )
                    self.root.addChild(vertex_group)
                    for i, v in enumerate(vertices):
                        value, tooltip = geom_info.vertex_info(v)
                        vertex_group.addChild(
                            CQChildItem(
                                v,
                                label=f"顶点 {i}",
                                val_str=value,
                                tooltip=tooltip,
                                kind="vertex",
                            )
                        )
            except Exception:
                pass
