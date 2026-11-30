# -*- coding: utf-8 -*-
"""Base chrome styles: window, menus, toolbar, docks and tabs."""

QSS_BASE = r"""
* {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
                 "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
    outline: none;
}

QWidget {
    color: $text;
}

QMainWindow, QDialog {
    background-color: $bg_window;
}

QMainWindow::separator {
    background-color: $bg_window;
    width: 6px;
    height: 6px;
    margin: 0px;
    padding: 0px;
}

QMainWindow::separator:hover {
    background-color: $accent;
}

/* ----------------------------- menubar ---------------------------------- */
QMenuBar {
    background-color: $bg_menubar;
    color: $text;
    border-bottom: 1px solid $border;
    padding: 2px 6px;
    font-size: 12px;
}
QMenuBar::item {
    background: transparent;
    padding: 5px 10px;
    border-radius: 4px;
}
QMenuBar::item:selected {
    background-color: $bg_hover;
    color: $text;
}
QMenuBar::item:pressed {
    background-color: $accent_soft;
    color: $text;
}

QMenu {
    background-color: $bg_card;
    color: $text;
    border: 1px solid $border_strong;
    border-radius: 6px;
    padding: 4px;
    font-size: 12px;
}
QMenu::item {
    padding: 6px 24px 6px 12px;
    border-radius: 4px;
    margin: 1px 2px;
}
QMenu::item:selected {
    background-color: $selection;
    color: $selection_text;
}
QMenu::item:disabled {
    color: $text_disabled;
}
QMenu::separator {
    height: 1px;
    background-color: $divider;
    margin: 4px 6px;
}
QMenu::icon {
    padding-left: 4px;
}

/* ----------------------------- toolbar ---------------------------------- */
QToolBar {
    background-color: $bg_toolbar;
    border: none;
    border-bottom: 1px solid $border;
    spacing: 3px;
    padding: 4px 6px;
}
QToolBar::separator {
    width: 1px;
    background-color: $divider;
    margin: 4px 5px;
}
QToolButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 4px 5px;
    color: $text;
    font-size: 12px;
}
QToolButton:hover {
    background-color: $bg_hover;
    border-color: $border;
}
QToolButton:pressed {
    background-color: $accent_soft;
    border-color: $accent;
}
QToolButton:checked {
    background-color: $accent_soft;
    border-color: $accent;
}
QToolButton#view_menu_button {
    padding: 4px 8px;
    color: $text_secondary;
}
QToolButton#view_menu_button:hover {
    color: $text;
    border-color: $border_strong;
}

/* ----------------------------- docks ------------------------------------ */
QDockWidget {
    color: $text;
    font-size: 12px;
    border: 1px solid $border;
}
QDockWidget::title {
    background-color: $bg_dock_title;
    text-align: left;
    padding: 6px 10px;
    border-bottom: 1px solid $border;
    color: $text_secondary;
    font-weight: 600;
    font-size: 11px;
}
QDockWidget::close-button, QDockWidget::float-button {
    border: none;
    background: transparent;
    padding: 2px;
    border-radius: 3px;
}
QDockWidget::close-button:hover, QDockWidget::float-button:hover {
    background-color: $bg_hover;
}
QDockWidget::close-button:pressed, QDockWidget::float-button:pressed {
    background-color: $accent_soft;
}

/* ----------------------------- tabs ------------------------------------- */
QTabWidget::pane {
    border: 1px solid $border;
    background-color: $tab_selected_bg;
}
QTabBar {
    background-color: $bg_window;
    qproperty-drawBase: 0;
}
QTabBar::tab {
    background-color: $tab_bg;
    color: $text_muted;
    padding: 6px 11px;
    min-width: 64px;
    border: 1px solid $border;
    border-bottom: none;
    border-top-left-radius: 5px;
    border-top-right-radius: 5px;
    margin-right: 2px;
    font-size: 11px;
}
QTabBar::tab:hover {
    background-color: $bg_hover;
    color: $text;
}
QTabBar::tab:selected {
    background-color: $tab_selected_bg;
    color: $text;
    border-top: 2px solid $accent;
    border-bottom: 1px solid $tab_selected_bg;
    font-weight: 600;
}

/* ----------------------------- splitters -------------------------------- */
QSplitter {
    background-color: $bg_window;
}
QSplitter::handle {
    background-color: $bg_window;
}
QSplitter::handle:hover {
    background-color: $accent;
}
QSplitter::handle:horizontal {
    width: 6px;
}
QSplitter::handle:vertical {
    height: 6px;
}
"""
