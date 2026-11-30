# -*- coding: utf-8 -*-
"""SPH binary discovery and the --capabilities probe.

Discovery chain (same shape as the CalculiX adapter): explicit argument ->
declarative solver plugins -> NOVADES_SPH (a binary) -> NOVADES_SPH_ROOT
(the src2 tree, canonical release layout).  No plugin code is imported.
The capability contract is queried with ``sph --capabilities`` and cached by
(path, mtime) so a rebuilt binary is re-probed automatically.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any, Iterable

from .common import SphError, win_to_wsl, wsl_argv, wsl_distro

BACKENDS = ("cpu", "cpu-gpu", "mpi")
PRECISIONS = ("single", "double")
PROBE_TIMEOUT_S = 60.0
_CACHE: dict[tuple[str, int, str], dict[str, str]] = {}


def plugin_binary_candidates(
    plugins: Iterable[dict[str, Any]] = (),
) -> list[str]:
    """Declarative plugins: the environment value wins over the executable."""
    candidates: list[str] = []
    for plugin in plugins or ():
        if not isinstance(plugin, dict):
            continue
        env_name = str(plugin.get("env_var") or "").strip()
        if env_name:
            value = os.environ.get(env_name, "").strip()
            if value:
                candidates.append(value)
        executable = str(plugin.get("executable") or "").strip()
        if executable:
            candidates.append(executable)
    return candidates


def release_binary(root: str | Path, backend: str, precision: str) -> Path:
    """The canonical release layout mandated by the solver's AGENTS.md."""
    return Path(root) / "release" / backend / precision / "sph"


def find_sph(
    explicit: str = "",
    plugins: Iterable[dict[str, Any]] = (),
    backend: str = "cpu",
    precision: str = "single",
) -> str:
    """Returns a usable solver binary path, or an empty string."""
    if backend not in BACKENDS:
        raise SphError("backend 必须是 {} 之一".format("/".join(BACKENDS)))
    if precision not in PRECISIONS:
        raise SphError("precision 必须是 single 或 double")
    candidates: list[str] = []
    if explicit:
        candidates.append(explicit)
    valid = tuple(item for item in (plugins or ()) if isinstance(item, dict))
    candidates.extend(
        candidate for candidate, _ in _offered(valid, backend, precision)
    )
    for candidate in dict.fromkeys(candidates):
        path = Path(candidate).expanduser()
        if path.is_file():
            return str(path.resolve())
    return ""


def _offered(
    plugins: tuple[dict[str, Any], ...], backend: str, precision: str
) -> list[tuple[str, str]]:
    """The candidates the chain offers, each with the distribution its
    binary must run in: the one its plugin names, else the environment's.

    ``find_sph`` and ``resolve_distro`` read this one list, so the
    distribution always belongs to the binary that was chosen.
    """
    env_root = os.environ.get("NOVADES_SPH_ROOT", "").strip()
    env_binary = os.environ.get("NOVADES_SPH", "").strip()
    env_distro = wsl_distro()

    def named(plugin):
        return str(plugin.get("wsl_distro") or "").strip() or env_distro

    offered = [
        (candidate, named(plugin))
        for plugin in plugins
        for candidate in plugin_binary_candidates((plugin,))
    ]
    for plugin in plugins:
        if not plugin.get("solver_root"):
            continue
        # Same order as before the distribution was tracked: the
        # environment's root is preferred over the plugin's own.
        if env_root:
            offered.append((str(release_binary(env_root, backend, precision)), env_distro))
        offered.append(
            (str(release_binary(plugin["solver_root"], backend, precision)), named(plugin))
        )
    if env_binary:
        offered.append((env_binary, env_distro))
    if env_root:
        offered.append((str(release_binary(env_root, backend, precision)), env_distro))
    return offered


def resolve_distro(
    plugins: Iterable[dict[str, Any]] = (), backend: str = "cpu", precision: str = "single"
) -> str:
    """The distribution of the binary ``find_sph`` selects; empty = default.

    ``find_sph`` returns a path only, but the solver has to run in the
    distribution where that path was found.
    """
    valid = tuple(item for item in (plugins or ()) if isinstance(item, dict))
    for candidate, distro in _offered(valid, backend, precision):
        if Path(candidate).expanduser().is_file():
            return distro
    return wsl_distro()


def parse_capabilities(text: str) -> dict[str, str]:
    """Parses the key=value capability contract printed by --capabilities."""
    found: dict[str, str] = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or "=" not in line or line.startswith("#"):
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key:
            found[key] = value.strip()
    return found


def probe_capabilities(
    binary: str | Path,
    distro: str = "",
    timeout: float = PROBE_TIMEOUT_S,
) -> dict[str, str]:
    """Queries the binary's capability contract; cached by (path, mtime)."""
    path = Path(binary).resolve()
    if not path.is_file():
        raise SphError("SPH 二进制不存在：{}".format(binary))
    distro = distro or wsl_distro()
    key = (str(path), path.stat().st_mtime_ns, distro)
    cached = _CACHE.get(key)
    if cached is not None:
        return dict(cached)
    argv = wsl_argv([win_to_wsl(path), "--capabilities"], distro=distro)
    try:
        process = subprocess.run(
            argv,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=max(1.0, float(timeout)),
        )
    except subprocess.TimeoutExpired as exc:
        raise SphError("能力探测超过 {:.0f} 秒".format(timeout)) from exc
    except OSError as exc:
        raise SphError("无法启动 WSL 能力探测：{}".format(exc)) from exc
    caps = parse_capabilities(process.stdout)
    if process.returncode != 0 or "solver" not in caps:
        raise SphError(
            "能力探测失败（退出码 {}）：{}".format(
                process.returncode, (process.stderr or process.stdout or "")[-400:]
            )
        )
    _CACHE[key] = caps
    return dict(caps)


def clear_capability_cache() -> None:
    _CACHE.clear()


__all__ = [
    "BACKENDS",
    "PRECISIONS",
    "clear_capability_cache",
    "find_sph",
    "parse_capabilities",
    "plugin_binary_candidates",
    "probe_capabilities",
    "release_binary",
    "resolve_distro",
]
