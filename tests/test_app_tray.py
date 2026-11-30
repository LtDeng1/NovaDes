"""The DES badge in the notification area and its menu."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from cq_editor.app_tray import bring_forward, install_tray  # noqa: E402


class _Window(QWidget):
    name = "NovaDes"

    def __init__(self):
        super().__init__()
        self.calls = []
        self.minimized = False

    def isMinimized(self):
        return self.minimized

    def showNormal(self):
        self.calls.append("showNormal")

    def show(self):
        self.calls.append("show")

    def raise_(self):
        self.calls.append("raise")

    def activateWindow(self):
        self.calls.append("activate")

    def close(self):
        self.calls.append("close")
        return True


def _app():
    return QApplication.instance() or QApplication([])


def test_no_tray_icon_when_no_notification_area_exists():
    app = _app()
    assert app is not None
    assert install_tray(_Window(), available=lambda: False) is None


def test_the_tray_icon_carries_the_app_icon_and_a_menu():
    app = _app()
    window = _Window()
    tray = install_tray(window, available=lambda: True)
    try:
        assert tray is not None
        assert not tray.icon().isNull()
        assert tray.toolTip() == "NovaDes"
        menu = tray.contextMenu()
        assert [action.text() for action in menu.actions()] == [
            "显示主窗口",
            "",
            "退出 NovaDes",
        ]

        menu.actions()[0].trigger()
        assert window.calls == ["show", "raise", "activate"]
        menu.actions()[-1].trigger()
        assert window.calls[-1] == "close"
    finally:
        tray.hide()


def test_bring_forward_restores_a_minimized_window():
    app = _app()
    window = _Window()
    window.minimized = True
    bring_forward(window)
    assert window.calls == ["showNormal", "raise", "activate"]
