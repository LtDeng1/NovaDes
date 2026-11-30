"""Loading several URDFs into one dock and removing them one by one."""

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFileDialog

from .session import RobotSession
from .urdf import load_urdf, pose
from .viewport import RobotViewport


class RobotSessionsMixin:
    def _open(self):
        base = str(self.current.path.parent) if self.current else ""
        filename, _ = QFileDialog.getOpenFileName(
            self, "打开 URDF", base, "URDF (*.urdf *.xml)"
        )
        if filename:
            self._load(Path(filename))

    def _load(self, path):
        try:
            robot = load_urdf(path)
            positions = {
                joint.name: joint.initial
                for joint in robot.ordered
                if joint.kind != "fixed" and not joint.mimic
            }
            frames = pose(robot, positions)
        except (OSError, ValueError, RuntimeError) as exc:
            self.status.setText(f"无法打开 URDF · {exc}")
            return
        resolved = path.resolve()
        index = next(
            (
                number
                for number, session in enumerate(self.sessions)
                if session.path.resolve() == resolved
            ),
            None,
        )
        if index is not None:
            # Reopening a file reloads it in place instead of adding a copy.
            self.sessions.pop(index).scene.clear()
        session = RobotSession(
            path, robot, RobotViewport(self.viewer), positions, frames, []
        )
        session.warnings = session.scene.load_visuals(robot, session.roots())
        blocked = self.robots.blockSignals(True)
        if index is None:
            index = len(self.sessions)
            self.sessions.append(session)
            self.robots.addItem(robot.name)
        else:
            self.sessions.insert(index, session)
        self.robots.setItemText(index, robot.name)
        self.robots.setItemData(index, str(path), Qt.ItemDataRole.ToolTipRole)
        self.robots.blockSignals(blocked)
        self._select_robot(index)
        QTimer.singleShot(0, self._fit_preview)

    def _select_robot(self, index):
        self._pause()
        if not 0 <= index < len(self.sessions):
            self.current = None
            self._show_empty()
            return
        session = self.current = self.sessions[index]
        blocked = self.robots.blockSignals(True)
        self.robots.setCurrentIndex(index)
        self.robots.blockSignals(blocked)
        blocked = self.links.blockSignals(True)
        self.links.clear()
        self.links.addItems(list(session.robot.links))
        self.links.setCurrentText(
            session.robot.ordered[-1].child
            if session.robot.ordered
            else session.robot.root
        )
        self.links.blockSignals(blocked)
        self.controls.reset(session.robot)
        self._rebuild_poses(session)
        self.name.setText(
            f"{session.robot.name} · {len(session.robot.links)} 个连杆"
        )
        self._show_pose(session=session)

    def _remove_robot(self):
        index = self.robots.currentIndex()
        if 0 <= index < len(self.sessions):
            name = self.sessions[index].robot.name
            self._drop_session(self.sessions[index])
            self.status.setText(f"已移除 {name}。")

    def _drop_session(self, session):
        was_current = session is self.current
        if was_current:
            self._pause()
            self.current = None
        session.scene.clear()
        index = self.sessions.index(session)
        self.sessions.pop(index)
        blocked = self.robots.blockSignals(True)
        self.robots.removeItem(index)
        self.robots.blockSignals(blocked)
        if not self.sessions:
            self.current = None
            self._show_empty()
        elif was_current:
            self._select_robot(min(index, len(self.sessions) - 1))
        else:
            blocked = self.robots.blockSignals(True)
            self.robots.setCurrentIndex(self.sessions.index(self.current))
            self.robots.blockSignals(blocked)

    def _show_empty(self):
        blocked = self.links.blockSignals(True)
        self.links.clear()
        self.links.blockSignals(blocked)
        self.controls.reset(None)
        self.recorded.clear()
        self.position.setText("")
        self.name.setText("未载入 URDF")
        self._update_actions()

    def _choose_meshes(self):
        session = self.current
        if session is None:
            return
        selected = QFileDialog.getExistingDirectory(
            self, "选择 STL 根目录", str(session.path.parent)
        )
        if selected:
            session.mesh_root = Path(selected)
            self._reload_visuals(session)

    def _reload_visuals(self, session):
        session.warnings = session.scene.load_visuals(
            session.robot, session.roots()
        )
        self._show_pose(session=session)
        QTimer.singleShot(0, self._fit_preview)

    def _fit_preview(self):
        if not self._disposed:
            self.viewer.fit()
