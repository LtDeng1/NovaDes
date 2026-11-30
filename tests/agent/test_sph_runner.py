# -*- coding: utf-8 -*-
"""WSL command construction, path conversion and cancel/timeout handling."""
from __future__ import annotations

import subprocess

import pytest

from cq_editor.agent.sph import runner
from cq_editor.agent.sph.common import SphError, win_to_wsl


def test_windows_drive_paths_become_mnt_paths():
    assert win_to_wsl("D:\\Kratos\\src") == "/mnt/d/Kratos/src"
    assert win_to_wsl("E:/tmp/sph") == "/mnt/e/tmp/sph"
    assert win_to_wsl("/usr/local/bin/sph") == "/usr/local/bin/sph"


def test_unc_and_relative_paths_are_refused():
    with pytest.raises(SphError, match="UNC"):
        win_to_wsl("\\\\server\\share\\sph")
    with pytest.raises(SphError, match="盘符"):
        win_to_wsl("relative/sph")


def test_command_wraps_pid_and_env_without_a_windows_shell(tmp_path):
    command = runner.build_command(
        "D:\\sph\\release\\cpu\\single\\sph",
        tmp_path,
        args=("--validate-only",),
        distro="Ubuntu24.04",
        threads=4,
    )
    assert command[0] == "wsl.exe"
    assert command[1:3] == ["-d", "Ubuntu24.04"]
    assert "--cd" in command
    assert command[command.index("--cd") + 1] == win_to_wsl(tmp_path)
    exec_at = command.index("--exec")
    inner = command[exec_at + 1:]
    assert inner[0] == "/bin/bash" and inner[1] == "-c"
    assert runner.PID_FILE in inner[2] and 'exec "$@"' in inner[2]
    assert "OMP_NUM_THREADS=4" in inner
    assert inner[-2] == "/mnt/d/sph/release/cpu/single/sph"
    assert inner[-1] == "--validate-only"


class _FakePopen:
    def __init__(self, command, **kwargs):
        self.command = command
        self.returncode = 0
        self.killed = False

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return self.returncode

    def kill(self):
        self.killed = True
        self.returncode = -9


class _HangPopen(_FakePopen):
    def wait(self, timeout=None):
        raise subprocess.TimeoutExpired("sph", timeout)


class _Cancel:
    def __init__(self):
        self.flag = False

    def is_set(self):
        return self.flag


def test_run_returns_exit_code_and_log(tmp_path, monkeypatch):
    monkeypatch.setattr(runner.subprocess, "Popen", _FakePopen)
    result = runner.run_sph("D:/sph/sph", tmp_path, timeout=5)
    assert result["returncode"] == 0
    assert not result["cancelled"] and not result["timed_out"]
    assert (tmp_path / runner.RUN_LOG).is_file()


def test_cancel_before_start_is_refused(tmp_path):
    cancel = _Cancel()
    cancel.flag = True
    with pytest.raises(SphError, match="取消"):
        runner.run_sph("D:/sph/sph", tmp_path, cancel=cancel)


def test_missing_case_dir_is_refused(tmp_path):
    with pytest.raises(SphError, match="算例目录不存在"):
        runner.run_sph("D:/sph/sph", tmp_path / "nope")


def test_timeout_terminates_and_flags(tmp_path, monkeypatch):
    monkeypatch.setattr(runner.subprocess, "Popen", _HangPopen)
    monkeypatch.setattr(runner.subprocess, "run", lambda *a, **k: None)
    result = runner.run_sph("D:/sph/sph", tmp_path, timeout=1)
    assert result["timed_out"] and not result["cancelled"]
    assert result["returncode"] == -9


def test_cancel_during_run_kills_the_linux_pid(tmp_path, monkeypatch):
    cancel = _Cancel()

    class _CancelAfterStart(_HangPopen):
        def __init__(self, command, **kwargs):
            super().__init__(command, **kwargs)
            cancel.flag = True  # the user presses stop right after launch

    monkeypatch.setattr(runner.subprocess, "Popen", _CancelAfterStart)
    kills = []

    def fake_run(argv, **kwargs):
        kills.append(argv)
        return None

    monkeypatch.setattr(runner.subprocess, "run", fake_run)
    (tmp_path / runner.PID_FILE).write_text("4242", encoding="utf-8")
    result = runner.run_sph("D:/sph/sph", tmp_path, timeout=30, cancel=cancel)
    assert result["cancelled"]
    assert any("4242" in argv for argv in kills)
    assert any("-TERM" in argv for argv in kills)


def _inner(command):
    return command[command.index("--exec") + 1:]


def test_mpi_command_launches_mpirun_distributed(tmp_path):
    inner = _inner(runner.build_command(
        "D:\\sph\\release\\mpi\\single\\sph", tmp_path,
        threads=8, backend="mpi", procs=4,
    ))
    assert "OMP_NUM_THREADS=1" in inner  # MPI ranks, not OpenMP threads
    assert "mpirun" in inner
    assert "--oversubscribe" in inner
    np_at = inner.index("-np")
    assert inner[np_at + 1] == "4"
    assert inner[-2] == "/mnt/d/sph/release/mpi/single/sph"
    assert inner[-1] == "--mpi-distributed"


def test_cpu_gpu_command_runs_binary_directly(tmp_path):
    inner = _inner(runner.build_command(
        "D:\\sph\\release\\cpu-gpu\\single\\sph", tmp_path,
        threads=4, backend="cpu-gpu",
    ))
    assert "mpirun" not in inner
    assert "OMP_NUM_THREADS=4" in inner
    assert inner[-1] == "/mnt/d/sph/release/cpu-gpu/single/sph"


def test_mpi_procs_clamped_to_at_least_one(tmp_path):
    inner = _inner(runner.build_command(
        "D:/sph/sph", tmp_path, backend="mpi", procs=0,
    ))
    assert inner[inner.index("-np") + 1] == "1"