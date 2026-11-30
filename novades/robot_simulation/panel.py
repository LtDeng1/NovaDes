"""Optional robot-motion dock sharing the main CAD scene and selection."""

from PySide6.QtCore import QElapsedTimer, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox, QDockWidget, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from ..widgets.ai_object_snapshot import item_name
from .controls import JointControls
from .playback import PlaybackMixin
from .robots import RobotSessionsMixin
from .sample import SampleMixin
from .urdf import pose


class RobotDock(SampleMixin, RobotSessionsMixin, PlaybackMixin, QDockWidget):
    closed = Signal()

    def __init__(self, window, package):
        super().__init__("机器人仿真", window.area_top_right)
        self.setObjectName("robot_simulation")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.tree = window.components["object_tree"]
        self.debugger = window.components.get("debugger")
        self.viewer = window.components["viewer"]
        self.package = package
        self.sessions = []
        self.current = None
        self._disposed = False
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self._tick)
        self.tree.sigObjectsRemoved.connect(self._sources_removed)
        rendered = getattr(self.debugger, "sigRendered", None)
        if rendered is not None:
            rendered.connect(self.remove_example)
        self._build()

    # -- the current session, exposed as the old single-robot attributes --
    @property
    def scene(self):
        return self.current.scene if self.current is not None else None

    @property
    def robot(self):
        return self.current.robot if self.current is not None else None

    @property
    def path(self):
        return self.current.path if self.current is not None else None

    @property
    def positions(self):
        return self.current.positions if self.current is not None else {}

    @property
    def frames(self):
        return self.current.frames if self.current is not None else {}

    @property
    def poses(self):
        return self.current.poses if self.current is not None else []

    @staticmethod
    def _button(layout, text, slot):
        button = QPushButton(text)
        button.clicked.connect(slot)
        layout.addWidget(button)
        return button

    def _build(self):
        content = QWidget(self)
        main = QVBoxLayout(content)
        actions = QHBoxLayout()
        self._button(actions, "打开 URDF…", self._open)
        self._button(actions, "载入示例", self.load_example)
        self._button(actions, "指定 STL 目录…", self._choose_meshes)
        self._button(actions, "适配视图", self.viewer.fit)
        actions.addStretch()
        main.addLayout(actions)

        robots = QHBoxLayout()
        robots.addWidget(QLabel("机器人"))
        self.robots = QComboBox()
        self.robots.currentIndexChanged.connect(self._select_robot)
        robots.addWidget(self.robots, 1)
        self.remove_robot = self._button(robots, "移除", self._remove_robot)
        main.addLayout(robots)
        self.name = QLabel()
        self.name.setTextFormat(Qt.TextFormat.PlainText)
        main.addWidget(self.name)

        links = QHBoxLayout()
        links.addWidget(QLabel("连杆"))
        self.links = QComboBox()
        self.links.currentTextChanged.connect(self._update_link)
        links.addWidget(self.links)
        self.position = QLabel()
        self.position.setTextFormat(Qt.TextFormat.PlainText)
        links.addWidget(self.position, 1)
        self._button(links, "绑定所选 CAD 对象", self._bind)
        self.unbind = self._button(links, "解除绑定", self._unbind)
        main.addLayout(links)

        self.controls = JointControls()
        self.controls.valueChanged.connect(self._change_joint)
        scroll = QScrollArea(content)
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.controls)
        scroll.setMinimumHeight(100)
        main.addWidget(scroll, 1)

        playback = QHBoxLayout()
        self.capture = self._button(playback, "记录姿态", self._capture)
        self.recorded = QComboBox()
        self.recorded.activated.connect(self._select_pose)
        playback.addWidget(self.recorded)
        self.play = self._button(playback, "播放", self._play)
        self.clear = self._button(playback, "清空", self._clear_poses)
        self.reset = self._button(playback, "初始姿态", self._reset)
        playback.addStretch()
        main.addLayout(playback)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        main.addWidget(self.status)
        self._update_actions()
        self.setWidget(content)

    def _show_pose(self, positions=None, session=None):
        session = session or self.current
        if session is None:
            return
        next_positions = session.positions if positions is None else positions
        try:
            frames, values, violations = pose(session.robot, next_positions)
        except (ValueError, RuntimeError) as exc:
            if session is self.current:
                self._pause()
                self.status.setText(f"无法计算关节姿态 · {exc}")
            return
        session.positions = next_positions
        session.frames = frames
        session.scene.draw(frames)
        if session is not self.current:
            return
        self.controls.update_values(values)
        self._update_link()
        warnings = session.warnings + [
            f"关节 {name} 超出位置限值。" for name in violations
        ]
        self.status.setText(" · ".join(warnings[:3]))
        self.status.setToolTip("\n".join(warnings))

    def _update_link(self, *_):
        session = self.current
        link = self.links.currentText()
        binding = session.scene.bindings.get(link) if session else None
        frame = session.frames.get(link) if session else None
        self.unbind.setEnabled(binding is not None)
        if frame is not None:
            x, y, z = frame.TranslationPart().Coord()
            suffix = f" · {binding[3]}" if binding else ""
            self.position.setText(f"X {x:.3f}  Y {y:.3f}  Z {z:.3f} mm{suffix}")

    def _bind(self):
        session = self.current
        if session is None:
            return
        self._pause()
        link = self.links.currentText()
        if link not in session.frames:
            return
        selected = [
            item for item in self.tree.tree.selectedItems()
            if self.tree._under_cq(item) and item.shape is not None
        ]
        if len(selected) != 1:
            self.status.setText("请在模型树中选中一个具有几何的对象。")
            return
        item = selected[0]
        try:
            session.scene.bind(
                link, item.shape, item.ais, item_name(item),
                session.frames[link],
            )
            self._show_pose()
        except (ValueError, RuntimeError) as exc:
            self.status.setText(f"无法绑定 CAD 对象 · {exc}")

    def _unbind(self):
        if self.scene is not None:
            self.scene.bindings.pop(self.links.currentText(), None)
            self._show_pose()

    def _sources_removed(self, removed):
        changed = [
            session for session in self.sessions
            if session.scene.remove_sources(removed)
        ]
        for session in changed:
            self._show_pose(session=session)
        if changed:
            self.status.setText("绑定来源已移除。已恢复 URDF 显示几何。")

    def _update_actions(self):
        session = self.current
        movable = bool(session and session.positions)
        poses = len(session.poses) if session else 0
        self.capture.setEnabled(movable and not self.timer.isActive())
        self.reset.setEnabled(movable)
        self.play.setEnabled(poses >= 2)
        self.clear.setEnabled(bool(poses))
        self.play.setText("暂停" if self.timer.isActive() else "播放")
        self.remove_robot.setEnabled(bool(self.sessions))

    def _pause(self):
        self.timer.stop()
        self._update_actions()

    def _change_joint(self, name, value):
        session = self.current
        if session is None:
            return
        self._pause()
        self._show_pose({**session.positions, name: value})

    def _reset(self):
        session = self.current
        if session is None:
            return
        self._pause()
        self._show_pose({
            name: session.robot.joints[name].initial
            for name in session.positions
        })

    def shutdown(self):
        if self._disposed:
            return
        self._disposed = True
        self._pause()
        self.tree.sigObjectsRemoved.disconnect(self._sources_removed)
        rendered = getattr(self.debugger, "sigRendered", None)
        if rendered is not None:
            try:
                rendered.disconnect(self.remove_example)
            except (RuntimeError, TypeError):
                pass
        for session in self.sessions:
            session.scene.clear()
        self.sessions = []
        self.current = None
        self.closed.emit()

    def closeEvent(self, event):
        self.shutdown()
        super().closeEvent(event)
