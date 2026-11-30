# -*- coding: utf-8 -*-
"""Sandbox policy: mode selection, platform plans and fail-closed startup."""
from __future__ import annotations

import shutil
import subprocess
import sys

import pytest

from cq_editor.agent import sandbox, sandbox_windows
from cq_editor.agent.cad_process import run_script_process


@pytest.fixture(autouse=True)
def clear_sandbox_env(monkeypatch):
    monkeypatch.delenv(sandbox.ENV_VAR, raising=False)
    monkeypatch.delenv("NOVADES_WSL_CAD_DISTRO", raising=False)
    monkeypatch.delenv("NOVADES_WSL_CAD_PYTHON", raising=False)


def _plan(mode, tmp_path, platform="linux", which=None, command=None):
    workspace = tmp_path / "workspace"
    run_temp = tmp_path / "run"
    project = tmp_path / "project"
    for path in (workspace, run_temp, project):
        path.mkdir()
    return sandbox.plan(
        command or ["python", "-m", "worker"],
        workspace=str(workspace),
        run_temp=str(run_temp),
        project_root=str(project),
        mode=mode,
        platform=platform,
        which=which,
    )


def test_mode_normalization_accepts_aliases():
    assert sandbox.normalize_mode(" OFF ") == "off"
    assert sandbox.normalize_mode("best_effort") == "best-effort"
    assert sandbox.normalize_mode("auto") == "best-effort"
    assert sandbox.normalize_mode("required") == "required"
    assert sandbox.normalize_mode("nonsense") == "off"


def test_environment_overrides_the_configured_mode(tmp_path, monkeypatch):
    monkeypatch.setenv(sandbox.ENV_VAR, "required")
    monkeypatch.setattr(sandbox, "_builder", lambda platform: None)
    with pytest.raises(sandbox.SandboxUnavailable):
        _plan("off", tmp_path)


def test_off_reports_no_isolation(tmp_path):
    plan = _plan("off", tmp_path)
    assert plan.info == {
        "mode": "off",
        "backend": "none",
        "file_isolation": False,
        "network": "allowed",
        "warnings": [],
    }
    assert plan.command == ["python", "-m", "worker"]


def test_best_effort_without_a_backend_warns_and_runs_plain(tmp_path):
    plan = _plan("best-effort", tmp_path, which=lambda name: None)
    assert plan.backend == "none"
    assert plan.file_isolation is False
    assert plan.command == ["python", "-m", "worker"]
    assert plan.warnings and "无隔离" in plan.warnings[0]


def test_required_without_a_backend_fails_closed(tmp_path):
    with pytest.raises(sandbox.SandboxUnavailable) as caught:
        _plan("required", tmp_path, which=lambda name: None)
    assert caught.value.info["mode"] == "required"
    assert caught.value.info["file_isolation"] is False
    assert "bubblewrap" in str(caught.value)


def test_linux_command_binds_workspace_rw_and_denies_network(tmp_path):
    workspace = tmp_path / "workspace"
    project = tmp_path / "project"
    plan = _plan(
        "best-effort", tmp_path, which=lambda name: "/usr/bin/bwrap"
    )
    command = plan.command
    pairs = [command[i : i + 3] for i in range(len(command) - 2)]
    assert command[0] == "/usr/bin/bwrap"
    assert "--unshare-all" in command
    assert "--share-net" not in command
    assert plan.backend == "bwrap"
    assert plan.file_isolation is True
    assert plan.network == "denied"
    assert ["--bind", str(workspace), str(workspace)] in pairs
    assert ["--ro-bind", str(project), str(project)] in pairs
    assert command[command.index("--chdir") + 1] == str(project)
    assert command[-4:] == ["--", "python", "-m", "worker"]


def test_linux_run_temp_is_also_writable(tmp_path):
    plan = _plan("best-effort", tmp_path, which=lambda name: "/usr/bin/bwrap")
    run_temp = str(tmp_path / "run")
    pairs = [
        plan.command[i : i + 3] for i in range(len(plan.command) - 2)
    ]
    assert ["--bind", run_temp, run_temp] in pairs
    assert ["--tmpfs", "/tmp"] == plan.command[
        plan.command.index("--tmpfs") : plan.command.index("--tmpfs") + 2
    ]


def test_macos_profile_is_default_deny(tmp_path):
    plan = _plan(
        "best-effort",
        tmp_path,
        platform="darwin",
        which=lambda name: "/usr/bin/sandbox-exec",
    )
    assert plan.backend == "sandbox-exec"
    assert plan.file_isolation is True
    profile = tmp_path / "run" / "sandbox-profile.sb"
    text = profile.read_text(encoding="utf-8")
    assert "(deny default)" in text
    assert "(deny network*)" in text
    quoted = lambda path: str(path).replace("\\", "\\\\")
    assert quoted(tmp_path / "workspace") in text
    assert quoted(tmp_path / "run") in text
    assert quoted(tmp_path / "project") in text
    assert plan.command[:3] == [
        "/usr/bin/sandbox-exec", "-f", str(profile)
    ]


class _FakeJob:
    instances: list["_FakeJob"] = []
    fail = False

    def __init__(self):
        if _FakeJob.fail:
            raise OSError("job creation failed")
        self.attached: list[object] = []
        self.closed = False
        _FakeJob.instances.append(self)

    def attach(self, process):
        self.attached.append(process)

    def close(self):
        self.closed = True


@pytest.fixture
def fake_job(monkeypatch):
    _FakeJob.instances = []
    _FakeJob.fail = False
    monkeypatch.setattr(sandbox_windows, "JobContainment", _FakeJob)
    return _FakeJob


def test_windows_best_effort_uses_job_containment(tmp_path, fake_job):
    plan = _plan("best-effort", tmp_path, platform="win32")
    assert plan.backend == "job-object"
    assert plan.file_isolation is False
    assert plan.network == "allowed"
    assert "文件与网络未隔离" in plan.warnings[0]
    plan.attach("worker")
    assert fake_job.instances[-1].attached == ["worker"]
    plan.close()
    assert fake_job.instances[-1].closed


def test_windows_required_rejects_job_containment(tmp_path, fake_job):
    with pytest.raises(sandbox.SandboxUnavailable) as caught:
        _plan("required", tmp_path, platform="win32")
    assert "NOVADES_WSL_CAD_DISTRO" in str(caught.value)
    assert fake_job.instances[-1].closed  # no leaked job handle


def test_windows_job_failure_falls_back_with_a_warning(tmp_path, fake_job):
    fake_job.fail = True
    plan = _plan("best-effort", tmp_path, platform="win32")
    assert plan.backend == "none"
    assert plan.warnings and "无隔离" in plan.warnings[0]


@pytest.mark.skipif(sys.platform != "win32", reason="uses Windows paths")
def test_windows_wsl_sandbox_exposes_only_the_selected_windows_folders(tmp_path, monkeypatch):
    from cq_editor.agent.sph.common import win_to_wsl

    monkeypatch.setenv("NOVADES_WSL_CAD_DISTRO", "NovaDes-CAD")
    monkeypatch.setenv("NOVADES_WSL_CAD_PYTHON", "/opt/novades/bin/python")
    worker = tmp_path / "project" / "cq_editor" / "agent" / "cad_worker.py"
    worker.parent.mkdir(parents=True)
    worker.touch()
    run = tmp_path / "run"
    plan = sandbox.plan(
        ["python", "-m", "worker", str(run / "request.json"), str(run / "response.json")],
        str(tmp_path / "workspace"), str(run), str(tmp_path / "project"),
        mode="required", platform="win32", which=lambda name: name,
    )
    assert plan.backend == "wsl-bwrap"
    assert plan.file_isolation
    assert plan.network == "denied"
    assert "--unshare-user" in plan.command and "--disable-userns" in plan.command
    assert "--clearenv" in plan.command and "/mnt" not in plan.command
    assert plan.command[-2:] == [win_to_wsl(run / name) for name in ("request.json", "response.json")]


def test_configured_windows_sandbox_refuses_invalid_python_without_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("NOVADES_WSL_CAD_DISTRO", "NovaDes-CAD")
    monkeypatch.setenv("NOVADES_WSL_CAD_PYTHON", "/mnt/c/Python/python")
    with pytest.raises(sandbox.SandboxUnavailable):
        _plan("best-effort", tmp_path, platform="win32", which=lambda name: name)


def test_sandbox_unavailable_never_spawns(tmp_path, monkeypatch):
    monkeypatch.setattr(sandbox, "_builder", lambda platform: None)

    def explode(*args, **kwargs):
        raise AssertionError("Popen must not be reached")

    monkeypatch.setattr(subprocess, "Popen", explode)
    outcome = run_script_process(
        "value = 1\n",
        workspace=str(tmp_path),
        timeout=5,
        sandbox_mode="required",
    )
    assert outcome["ok"] is False
    assert outcome["error"]["type"] == "SandboxUnavailable"
    assert outcome["sandbox"]["mode"] == "required"
    assert outcome["sandbox"]["file_isolation"] is False


def test_attach_failure_stops_the_worker(tmp_path, monkeypatch):
    original = sandbox.plan

    def denied(process):
        raise OSError("denied")

    def failing_plan(**kwargs):
        plan = original(**kwargs)
        plan._attach = denied
        return plan

    monkeypatch.setattr(sandbox, "plan", failing_plan)
    outcome = run_script_process(
        "value = 1\n",
        workspace=str(tmp_path),
        timeout=30,
        sandbox_mode="off",
    )
    assert outcome["ok"] is False
    assert outcome["error"]["type"] == "SandboxFailed"
    assert outcome["sandbox_failed"] is True
    assert "denied" in outcome["error"]["message"]


def test_outcome_reports_the_actual_sandbox(tmp_path):
    outcome = run_script_process(
        "value = 1\n",
        workspace=str(tmp_path),
        timeout=60,
        sandbox_mode="off",
    )
    try:
        assert outcome["ok"] is True
        assert outcome["sandbox"] == {
            "mode": "off",
            "backend": "none",
            "file_isolation": False,
            "network": "allowed",
            "warnings": [],
        }
    finally:
        run_dir = str(outcome.get("temp_dir") or "")
        if "novades-run-" in run_dir:
            shutil.rmtree(run_dir, ignore_errors=True)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Job Object")
def test_windows_job_object_contains_a_real_worker(tmp_path):
    outcome = run_script_process(
        "value = 1\n",
        workspace=str(tmp_path),
        timeout=90,
        sandbox_mode="best-effort",
    )
    try:
        assert outcome["ok"] is True
        assert outcome["sandbox"]["backend"] == "job-object"
        assert outcome["sandbox"]["file_isolation"] is False
    finally:
        run_dir = str(outcome.get("temp_dir") or "")
        if "novades-run-" in run_dir:
            shutil.rmtree(run_dir, ignore_errors=True)


def test_sandbox_plan_info_is_json_ready(tmp_path):
    plan = _plan("off", tmp_path)
    import json

    assert json.loads(json.dumps(plan.info)) == plan.info
