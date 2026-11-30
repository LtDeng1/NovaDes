# -*- coding: utf-8 -*-
"""Widget styles: scrollbars, trees, inputs, buttons, status bar and dialogs."""

QSS_WIDGETS = r"""
/* ----------------------------- scrollbars ------------------------------- */
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 0px;
}
QScrollBar::handle:vertical {
    background-color: $scrollbar;
    min-height: 24px;
    border-radius: 5px;
    margin: 2px;
}
QScrollBar::handle:vertical:hover {
    background-color: $scrollbar_hover;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
    width: 0px;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
}
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 0px;
}
QScrollBar::handle:horizontal {
    background-color: $scrollbar;
    min-width: 24px;
    border-radius: 5px;
    margin: 2px;
}
QScrollBar::handle:horizontal:hover {
    background-color: $scrollbar_hover;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    height: 0px;
    width: 0px;
}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: transparent;
}

/* ----------------------------- trees / tables --------------------------- */
QTreeWidget, QTreeView, QListWidget, QListView, QTableView {
    background-color: $editor_bg;
    color: $text;
    border: none;
    alternate-background-color: $bg_panel_alt;
    font-size: 12px;
}
QTreeWidget::item, QTreeView::item, QListWidget::item, QTableView::item {
    padding: 4px 2px;
    border-radius: 3px;
}
QTreeWidget::item:hover, QTreeView::item:hover, QListWidget::item:hover {
    background-color: $bg_hover;
    color: $text;
}
QTreeWidget::item:selected, QTreeView::item:selected,
QListWidget::item:selected, QTableView::item:selected {
    background-color: $selection;
    color: $selection_text;
}
QHeaderView::section {
    background-color: $bg_panel_alt;
    color: $text_muted;
    padding: 4px 8px;
    border: none;
    border-bottom: 1px solid $border;
    border-right: 1px solid $border;
    font-size: 11px;
    font-weight: 600;
}

/* ----------------------------- text surfaces ---------------------------- */
QPlainTextEdit, QTextEdit {
    background-color: $editor_bg;
    color: $editor_text;
    border: none;
    selection-background-color: $editor_selection;
    selection-color: $selection_text;
}
QScrollArea {
    background: transparent;
    border: none;
}
QScrollArea > QWidget > QWidget {
    background: transparent;
}

/* ----------------------------- buttons / inputs ------------------------- */
QPushButton {
    background-color: $bg_card;
    color: $text;
    border: 1px solid $border;
    border-radius: 5px;
    padding: 5px 14px;
    font-size: 12px;
}
QPushButton:hover {
    background-color: $bg_card_alt;
    border-color: $border_strong;
}
QPushButton:pressed {
    background-color: $accent_soft;
    border-color: $accent;
}
QPushButton:focus {
    border-color: $accent;
}
QPushButton:disabled {
    background-color: $bg_panel;
    border-color: $divider;
    color: $text_disabled;
}
QLineEdit {
    background-color: $bg_input;
    border: 1px solid $border;
    border-radius: 5px;
    padding: 5px 8px;
    color: $text;
    selection-background-color: $editor_selection;
    font-size: 12px;
}
QLineEdit:focus {
    border-color: $accent;
}
QComboBox {
    background-color: $bg_card;
    border: 1px solid $border;
    border-radius: 5px;
    padding: 4px 10px;
    color: $text;
    font-size: 12px;
}
QComboBox:hover {
    border-color: $border_strong;
}
QComboBox::drop-down {
    border: none;
    width: 20px;
}
QComboBox QAbstractItemView {
    background-color: $bg_card;
    color: $text;
    selection-background-color: $selection;
    selection-color: $selection_text;
    border: 1px solid $border_strong;
    border-radius: 4px;
    padding: 4px;
}
QSpinBox, QDoubleSpinBox {
    background-color: $bg_input;
    border: 1px solid $border;
    border-radius: 5px;
    padding: 4px 8px;
    color: $text;
}
QSpinBox:focus, QDoubleSpinBox:focus {
    border-color: $accent;
}

/* ----------------------------- status / tooltips ------------------------ */
QStatusBar {
    background-color: $bg_toolbar;
    color: $text_muted;
    border-top: 1px solid $border;
    font-size: 11px;
}
QStatusBar::item {
    border: none;
}
QLabel#status_text {
    color: $text_secondary;
    font-size: 11px;
}
QLabel#model_status {
    color: $text_muted;
    font-size: 11px;
    padding: 0px 10px 0px 2px;
}
QLabel#model_status[tone="ok"] {
    color: $success;
}
QLabel#model_status[tone="warning"] {
    color: $warning;
}
QLabel#model_status[tone="error"] {
    color: $danger;
}
QLabel#delivery_status {
    color: $text_muted;
    font-size: 11px;
    padding: 0px 10px 0px 2px;
}
QLabel#delivery_status[tone="ok"] {
    color: $success;
}
QLabel#delivery_status[tone="warning"] {
    color: $warning;
}
QLabel#delivery_status[tone="error"] {
    color: $danger;
}
QLabel#status_engine {
    color: $text_muted;
    font-size: 11px;
    padding-right: 6px;
}
QToolTip {
    background-color: $bg_card;
    color: $text;
    border: 1px solid $border_strong;
    border-radius: 4px;
    padding: 4px 8px;
    font-size: 12px;
}

/* ----------------------------- dialogs / misc --------------------------- */
QDialog, QMessageBox {
    background-color: $bg_panel;
    color: $text;
}
QGroupBox {
    border: 1px solid $border;
    border-radius: 6px;
    margin-top: 14px;
    padding-top: 10px;
    font-weight: 600;
    color: $text;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 4px;
}
QCheckBox, QRadioButton {
    color: $text;
    spacing: 6px;
    font-size: 12px;
}
QCheckBox::indicator, QRadioButton::indicator {
    width: 14px;
    height: 14px;
    border: 1px solid $border_strong;
    border-radius: 3px;
    background-color: $bg_input;
}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {
    border-color: $accent;
}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {
    background-color: $accent;
    border-color: $accent;
}
QRadioButton::indicator {
    border-radius: 7px;
}
"""
