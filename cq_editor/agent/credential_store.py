# -*- coding: utf-8 -*-
"""OS credential storage for platforms without DPAPI.

Windows keeps using :mod:`windows_credentials` (DPAPI).  Linux and macOS can
delegate to the optional ``keyring`` package (Secret Service / Keychain).
Every function is best-effort: when the backend is missing or locked the caller
keeps the previous file-based fallback instead of losing the configuration.
"""
from __future__ import annotations

import logging
from typing import Any

LOG = logging.getLogger(__name__)

SERVICE = "NovaDes Agent"

__all__ = [
    "SERVICE",
    "available",
    "delete_secret",
    "load_secret",
    "store_secret",
]


def _keyring() -> Any:
    import keyring

    return keyring


def available() -> bool:
    """True when an installed backend can actually hold secrets."""
    try:
        backend = _keyring().get_keyring()
    except Exception:  # noqa: BLE001 - optional dependency
        return False
    if backend is None:
        return False
    name = type(backend).__name__.lower()
    # ``keyring.backends.fail.Keyring`` and the null backend accept the call
    # but raise when used; treating them as available would drop the key.
    return "fail" not in name and "null" not in name


def store_secret(account: str, secret: str) -> bool:
    """Stores one secret; returns False so the caller can fall back."""
    if not account or not secret:
        return False
    try:
        _keyring().set_password(SERVICE, account, secret)
        return True
    except Exception as exc:  # noqa: BLE001 - fall back to the config file
        LOG.warning(
            "Could not store the API key in the OS credential store: %s", exc
        )
        return False


def load_secret(account: str) -> str:
    """Reads one secret; an unavailable or locked backend yields ``""``."""
    if not account:
        return ""
    try:
        value = _keyring().get_password(SERVICE, account)
    except Exception as exc:  # noqa: BLE001 - fall back to the config file
        LOG.warning(
            "Could not read the API key from the OS credential store: %s", exc
        )
        return ""
    return str(value or "")


def delete_secret(account: str) -> None:
    if not account:
        return
    try:
        _keyring().delete_password(SERVICE, account)
    except Exception:  # noqa: BLE001 - deletion is best-effort
        LOG.debug("No OS credential to delete for %s", account)