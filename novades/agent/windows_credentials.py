"""Encrypt desktop configuration secrets with Windows user-scoped DPAPI."""
from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes


class _DataBlob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]


def _transform(value: bytes, *, encrypt: bool) -> bytes:
    buffer = ctypes.create_string_buffer(value)
    source = _DataBlob(len(value), ctypes.addressof(buffer))
    output = _DataBlob()
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    operation = crypt.CryptProtectData if encrypt else crypt.CryptUnprotectData
    operation.argtypes = (
        ctypes.POINTER(_DataBlob), ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DataBlob),
    )
    operation.restype = wintypes.BOOL
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(output.data, output.size)
    finally:
        free = ctypes.WinDLL("kernel32").LocalFree
        free.argtypes = [ctypes.c_void_p]
        free.restype = ctypes.c_void_p
        free(output.data)


def protect(value: str) -> str:
    return base64.b64encode(_transform(value.encode("utf-8"), encrypt=True)).decode("ascii")


def unprotect(value: str) -> str:
    return _transform(base64.b64decode(value, validate=True), encrypt=False).decode("utf-8")
