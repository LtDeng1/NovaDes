# -*- coding: utf-8 -*-
"""Navigation rows that hand the workspace over to a full page.

ZCode's sidebar rows for 「自动化」 and 「插件技能」 open a page in place of the
chat/canvas view; they do not pop a menu.  These helpers keep that mapping in
one place so the sidebar does not import the pages package directly.
"""

from __future__ import annotations

PAGE_AUTOMATIONS = "automations"
PAGE_PLUGINS = "plugins"


def page_host(sidebar):
    main_window = getattr(sidebar, "main_window", None)
    return getattr(main_window, "page_host", None) if main_window is not None else None


def open_page(sidebar, key):
    """Opens ``key`` in the workspace column, or reports why it cannot."""
    host = page_host(sidebar)
    if host is None:
        _notify(sidebar, "页面暂不可用，请重启应用后重试。")
        return False
    opened = host.open_page(key)
    _sync_active_rows(sidebar, key if opened else None)
    return opened


def close_page(sidebar):
    host = page_host(sidebar)
    if host is None:
        return False
    closed = host.close_page()
    _sync_active_rows(sidebar, None)
    return closed


def active_page(sidebar):
    host = page_host(sidebar)
    return getattr(host, "current_page", None) if host is not None else None


def bind_page_host(sidebar):
    """Keeps the nav rows highlighted even when the page closes itself."""
    host = page_host(sidebar)
    if host is None or not hasattr(host, "pageChanged"):
        return
    host.pageChanged.connect(lambda key: _sync_active_rows(sidebar, key))


def _sync_active_rows(sidebar, key):
    """Highlights the navigation row that owns the open page."""
    for row_key, button in (
        (PAGE_AUTOMATIONS, getattr(sidebar, "btn_automation", None)),
        (PAGE_PLUGINS, getattr(sidebar, "btn_plugins", None)),
    ):
        if button is None:
            continue
        setter = getattr(button, "set_active", None)
        if callable(setter):
            setter(row_key == key)


def _notify(sidebar, text):
    main_window = getattr(sidebar, "main_window", None)
    status = getattr(main_window, "status_label", None)
    if status is not None:
        status.setText(text)
