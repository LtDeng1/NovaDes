"""Keeps the DES logo in the notification area while NovaDes runs."""

from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from .icons import icon


def install_tray(window, available=None):
    """Shows the app icon next to the clock; returns None when unsupported."""
    check = available or QSystemTrayIcon.isSystemTrayAvailable
    if not check():
        return None
    tray = QSystemTrayIcon(icon("app"), window)
    tray.setToolTip(window.name)
    tray.setContextMenu(_menu(window))
    tray.activated.connect(lambda reason: _activated(window, reason))
    tray.show()
    return tray


def _menu(window):
    menu = QMenu(window)
    show = menu.addAction("显示主窗口")
    show.triggered.connect(lambda: bring_forward(window))
    menu.addSeparator()
    quit_action = menu.addAction("退出 NovaDes")
    quit_action.triggered.connect(window.close)
    return menu


def bring_forward(window):
    """Restores a minimized window, then puts it in front of the others."""
    if window.isMinimized():
        window.showNormal()
    else:
        window.show()
    window.raise_()
    window.activateWindow()


def _activated(window, reason):
    if reason == QSystemTrayIcon.ActivationReason.Trigger:
        bring_forward(window)
