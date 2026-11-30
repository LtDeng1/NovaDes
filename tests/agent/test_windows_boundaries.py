# -*- coding: utf-8 -*-
"""Windows-only Agent boundaries: DPAPI, paths, env stripping and process trees.

These tests are skipped elsewhere.  The Windows CI job runs this file
explicitly so a regression in native credential protection, drive/UNC path
resolution or Job Object termination is visible even though the Linux job can
only exercise the cross-platform fakes.
"""
from __future__ import annotations

import ctypes
import json
import os
import threading
import time
from ctypes import wintypes

import pytest

from cq_editor.agent.cad_process import run_script_process
from cq_editor.agent.config import AgentConfigStore
from cq_editor.agent.contracts import AgentConfig, ProviderConfig
from cq_editor.agent.storage import document_key, same_document, workspace_key
from cq_editor.agent.workspace_files import resolve_relative

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows-only boundaries")

_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_STILL_ACTIVE = 259


def _kernel32():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetExitCodeProcess.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)
    ]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    return kernel32


def _process_alive(pid):
    kernel32 = _kernel32()
    handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return False
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return code.value == _STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


def test_dpapi_keeps_the_provider_key_out_of_config_json(tmp_path):
    from cq_editor.agent.windows_credentials import protect, unprotect

    secret = "sk-windows-dpapi-boundary"
    encrypted = protect(secret)
    assert secret not in encrypted
    assert unprotect(encrypted) == secret

    path = tmp_path / "config.json"
    store = AgentConfigStore(path)
    assert store.save(
        AgentConfig(
            provider=ProviderConfig(
                base_url="https://api.example.test/v1",
                api_key=secret,
                model="test-model",
            )
        )
    )
    saved = path.read_text(encoding="utf-8")
    assert secret not in saved
    payload = json.loads(saved)
    assert "api_key" not in payload["provider"]
    assert payload["provider"]["api_key_dpapi"]
    assert store.load().provider.api_key == secret


def test_windows_document_identity_ignores_drive_case_and_separators():
    assert same_document(r"C:\Work\Model.py", "c:/work/model.py")
    assert document_key(r"C:\Work\Model.py") == document_key("c:/WORK/model.py")
    assert workspace_key(r"C:\Work") == workspace_key("c:/work")
    assert document_key("") == "untitled"
    assert workspace_key("") == ""


def test_workspace_resolution_rejects_absolute_unc_drive_and_traversal(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    outside = tmp_path / "outside.py"
    outside.write_text("secret", encoding="utf-8")

    assert resolve_relative(str(root), str(outside)) is None
    assert resolve_relative(str(root), r"C:\Windows\System32\drivers\etc\hosts") is None
    assert resolve_relative(str(root), r"\\server\share\part.py") is None
    # Drive-relative paths are only accepted when they still resolve inside
    # the workspace; they must never become an escape hatch.
    drive_relative = resolve_relative(str(root), r"C:part.py")
    assert drive_relative is None or root.resolve() in drive_relative.parents
    assert resolve_relative(str(root), r"..\outside.py") is None
    assert resolve_relative(str(root), "") is None

    inside = resolve_relative(str(root), "parts/part.py")
    assert inside == (root / "parts" / "part.py").resolve()


def test_child_process_strips_credentials_but_keeps_the_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-child-secret")
    monkeypatch.setenv("NOVADES_AGENT_API_KEY", "sk-child-secret")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "child-secret")
    outcome = run_script_process(
        "import os\n"
        "assert 'OPENAI_API_KEY' not in os.environ\n"
        "assert 'NOVADES_AGENT_API_KEY' not in os.environ\n"
        "assert 'AWS_SECRET_ACCESS_KEY' not in os.environ\n"
        "assert os.environ.get('USERPROFILE')\n",
        workspace=str(tmp_path),
        timeout=90,
        sandbox_mode="off",
    )
    try:
        assert outcome["ok"] is True, outcome
    finally:
        _cleanup(outcome)


def test_cancel_terminates_the_worker_tree(tmp_path):
    pid_file = tmp_path / "child.pid"
    script = (
        "import subprocess, sys, time\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
        "open({!r}, 'w').write(str(child.pid))\n".format(str(pid_file))
        + "time.sleep(30)\n"
    )
    cancel = threading.Event()

    def stop_when_child_exists():
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and not pid_file.is_file():
            time.sleep(0.05)
        cancel.set()

    threading.Thread(target=stop_when_child_exists, daemon=True).start()
    outcome = run_script_process(
        script,
        workspace=str(tmp_path),
        cancel=cancel,
        timeout=90,
        sandbox_mode="best-effort",
    )
    try:
        assert outcome["ok"] is False
        assert outcome["cancelled"] is True
        pid = int(pid_file.read_text(encoding="utf-8"))
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and _process_alive(pid):
            time.sleep(0.1)
        assert _process_alive(pid) is False
    finally:
        _cleanup(outcome)


def _cleanup(outcome):
    import shutil

    run_dir = str(outcome.get("temp_dir") or "")
    if "novades-run-" in run_dir:
        shutil.rmtree(run_dir, ignore_errors=True)