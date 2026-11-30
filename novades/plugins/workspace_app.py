"""Lifecycle for optional native workspace panels registered by NovaDes."""

from pathlib import Path

from PySide6.QtCore import Qt

from .model import WORKSPACE_APP_API_VERSION


def workspace_app_package(record) -> Path:
    if record is None or not record.is_workspace_app or not record.installed or not record.enabled:
        raise ValueError("请先安装并启用插件。")
    if record.api_version != WORKSPACE_APP_API_VERSION or record.entry != "robot_simulation":
        raise ValueError("插件入口与当前 NovaDes 不兼容。")
    package = Path(record.source_path).resolve()
    if not (package / "example.urdf").is_file():
        raise ValueError("机器人仿真插件缺少示例资源，请重新安装。")
    return package


class WorkspaceApps:
    def __init__(self, window, store):
        self.window = window
        self.store = store
        self.active_id = None
        self.dock = None

    def open(self, plugin_id):
        package = workspace_app_package(self.store.get(plugin_id))
        if self.active_id == plugin_id:
            self.dock.show()
            self.dock.raise_()
            return
        self.close()
        from ..robot_simulation.panel import RobotDock

        area = self.window.area_top_right
        dock = RobotDock(self.window, package)
        self.active_id, self.dock = plugin_id, dock
        dock.closed.connect(self._closed)
        area.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
        dock.show()
        dock.raise_()
        try:
            dock.load_example()
        except (OSError, ValueError, RuntimeError):
            self.close()
            raise

    def _closed(self):
        if self.dock is not None:
            self.window.area_top_right.removeDockWidget(self.dock)
        self.active_id = self.dock = None

    def close(self, *_):
        if self.dock is not None:
            dock = self.dock
            dock.shutdown()
            dock.close()

    def remove_example(self):
        """Asks an open preview to step aside for a new model."""
        remove = getattr(self.dock, "remove_example", None)
        if callable(remove):
            remove()

    def sync(self):
        if self.active_id is not None:
            try:
                workspace_app_package(self.store.get(self.active_id))
            except ValueError:
                self.close()
