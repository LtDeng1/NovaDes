# -*- coding: utf-8 -*-
"""Windows launch builder: WSL isolation or native Job Object containment.

The native Job Object uses ``KILL_ON_JOB_CLOSE`` to terminate the worker's
process tree. Only the configured WSL backend provides file/network isolation.
"""
from __future__ import annotations

import ctypes
from typing import Any, Callable

_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000


class _IoCounters(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_ulonglong),
        ("WriteOperationCount", ctypes.c_ulonglong),
        ("OtherOperationCount", ctypes.c_ulonglong),
        ("ReadTransferCount", ctypes.c_ulonglong),
        ("WriteTransferCount", ctypes.c_ulonglong),
        ("OtherTransferCount", ctypes.c_ulonglong),
    ]


class _BasicLimitInformation(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", ctypes.c_uint32),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", ctypes.c_uint32),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", ctypes.c_uint32),
        ("SchedulingClass", ctypes.c_uint32),
    ]


class _ExtendedLimitInformation(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimitInformation),
        ("IoInfo", _IoCounters),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


def _kernel32():
    win_dll = getattr(ctypes, "WinDLL", None)
    if win_dll is None:  # imported on a non-Windows host (tests)
        raise OSError("Windows API 不可用")
    kernel32 = win_dll("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    kernel32.CreateJobObjectW.restype = ctypes.c_void_p
    kernel32.SetInformationJobObject.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32,
    ]
    kernel32.SetInformationJobObject.restype = ctypes.c_int
    kernel32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel32.AssignProcessToJobObject.restype = ctypes.c_int
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_int
    return kernel32


class JobContainment:
    """One Job Object per run; closing the handle kills the process tree."""

    def __init__(self) -> None:
        self._kernel32 = _kernel32()
        self._handle = self._kernel32.CreateJobObjectW(None, None)
        if not self._handle:
            raise OSError(ctypes.get_last_error(), "CreateJobObjectW failed")
        info = _ExtendedLimitInformation()
        info.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        ok = self._kernel32.SetInformationJobObject(
            self._handle,
            _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not ok:
            error = ctypes.get_last_error()
            self.close()
            raise OSError(error, "SetInformationJobObject failed")

    def attach(self, process: Any) -> None:
        handle = getattr(process, "_handle", None)
        if not handle:
            raise OSError("脚本进程句柄不可用，无法加入 Job Object")
        if not self._kernel32.AssignProcessToJobObject(self._handle, handle):
            raise OSError(
                ctypes.get_last_error(), "AssignProcessToJobObject failed"
            )

    def close(self) -> None:
        handle, self._handle = getattr(self, "_handle", None), None
        if handle:
            self._kernel32.CloseHandle(handle)


def build(
    *,
    command: list[str],
    workspace: str,
    run_temp: str,
    project_root: str,
    which: Callable[[str], str | None],
) -> dict[str, Any] | None:
    """Use the configured WSL sandbox, or provide native process containment."""
    from .sandbox_wsl import build as build_wsl

    isolated = build_wsl(
        command=command, workspace=workspace, run_temp=run_temp,
        project_root=project_root, which=which,
    )
    if isolated is not None:
        return isolated
    try:
        job = JobContainment()
    except OSError:
        return None
    return {
        "backend": "job-object",
        "command": list(command),
        "file_isolation": False,
        "network": "allowed",
        "warnings": [
            "Windows 目前只启用 Job Object 进程树收敛；文件与网络未隔离。"
        ],
        "attach": job.attach,
        "close": job.close,
    }
