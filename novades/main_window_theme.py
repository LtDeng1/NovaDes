# -*- coding: utf-8 -*-
"""Theme propagation for the main window (split out of ``MainWindow``).

Applying a theme touches the palette/stylesheet, every registered component,
the shell panels and the full-page views.  Keeping that fan-out in its own
module keeps ``main_window.py`` within the 300-line budget.
"""

from PySide6.QtWidgets import QApplication

from .theme import apply_theme as apply_app_theme


def apply_theme(win, theme_name):
    """Applies the app theme and refreshes per-widget colours/icons."""
    theme_name = "Light" if theme_name == "Light" else "Dark"
    win._theme_name = theme_name
    apply_app_theme(QApplication.instance(), theme_name)
    win.settings.setValue("ui/theme", theme_name)

    for comp in win.components.values():
        if hasattr(comp, "apply_theme"):
            try:
                comp.apply_theme(theme_name)
            except Exception:
                pass

    # The task sidebar is part of the shell, not a registered component.
    if hasattr(win, "area_left"):
        try:
            win.area_left.apply_theme(theme_name)
        except Exception:
            pass

    banner = getattr(win, "diagnostic_banner", None)
    if banner is not None:
        banner.apply_theme(theme_name)

    host = getattr(win, "page_host", None)
    if host is not None:
        for page in host.pages.values():
            if hasattr(page, "apply_theme"):
                try:
                    page.apply_theme(theme_name)
                except Exception:
                    pass
        for shell in host.shells.values():
            shell.apply_theme(theme_name)

    editor = win.components.get("editor")
    if editor is not None:
        try:
            editor.preferences["Color scheme"] = theme_name
            editor.set_color_scheme(theme_name)
        except Exception:
            pass

    console = win.components.get("console")
    if console is not None:
        try:
            console.app_theme_changed(theme_name)
        except Exception:
            pass
