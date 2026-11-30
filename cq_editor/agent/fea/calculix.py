# -*- coding: utf-8 -*-
"""Optional CalculiX integration (no import-time dependency)."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Iterable

from .wsl_calculix import WslCalculix, find_wsl_calculix, run_wsl_calculix

SOLVER_NAMES = ("ccx", "ccx_2.22", "ccx_2.21", "ccx_2.20", "calculix")
_NUMBER_ROW = re.compile(r"^[+\-\d.eEdD\s]+$")
_TAIL = 4_000


class FeaError(Exception):
    """FEA setup or execution failed; the message is user-facing."""


def plugin_solver_candidates(
    plugins: Iterable[dict[str, Any]] = (),
) -> list[str]:
    """Turns declarative solver plugins into executable candidates.

    A plugin may name an environment variable and/or an executable.  The
    environment value wins so a user can point an installed plugin at a
    non-standard ccx build without editing the manifest.  No plugin code is
    imported or executed here.
    """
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
        fallback = str(plugin.get("fallback_executable") or "").strip()
        if fallback:
            candidates.append(fallback)
    return candidates


def find_solver(
    explicit: str = "",
    plugins: Iterable[dict[str, Any]] = (),
) -> str | WslCalculix:
    """Returns a usable CalculiX executable, or an empty string."""
    plugins = tuple(item for item in plugins or () if isinstance(item, dict))
    env = os.environ.get("NOVADES_CCX", "").strip()
    wsl_preferred = any(plugin.get("runtime") == "wsl" for plugin in plugins)
    candidates: list[tuple[str, bool]] = []
    # First plugin to name a candidate decides its distribution, like the
    # order that decides which candidate is probed at all.
    distros: dict[str, str] = {}
    if explicit:
        if (wsl_preferred and not Path(explicit).drive) or (
            os.name == "nt" and explicit.startswith("/")
        ):
            candidates.append((explicit, True))
        candidates.append((explicit, False))
    for plugin in plugins:
        wsl = plugin.get("runtime") == "wsl"
        candidates.extend((candidate, wsl) for candidate in plugin_solver_candidates((plugin,)))
        distro = str(plugin.get("wsl_distro") or "").strip()
        if wsl and distro:
            for candidate in plugin_solver_candidates((plugin,)):
                distros.setdefault(candidate, distro)
    if not wsl_preferred:
        if env:
            candidates.append((env, os.name == "nt" and env.startswith("/")))
        candidates.extend((name, False) for name in SOLVER_NAMES)
    for candidate, wsl in dict.fromkeys(candidates):
        if wsl:
            # An explicit argument carries no plugin, so it uses the
            # environment's distribution; a plugin uses the one it names.
            found_wsl = find_wsl_calculix(candidate, distros.get(candidate, ""))
            if found_wsl is not None:
                return found_wsl
            continue
        found = shutil.which(candidate)
        if found:
            return found
        path = Path(candidate).expanduser()
        if path.is_file():
            return str(path.resolve())
    return ""


def _number(token: str) -> float:
    return float(token.replace("D", "E").replace("d", "e"))


def parse_dat(path: str | Path) -> dict[str, Any]:
    """Reads max displacement and von Mises stress from a CalculiX ``.dat``."""
    target = Path(path)
    if not target.is_file():
        return {
            "found": False,
            "max_displacement_mm": None,
            "max_von_mises_mpa": None,
            "node_count": 0,
            "stress_samples": 0,
        }
    mode = ""
    max_u = 0.0
    max_vm = 0.0
    nodes = 0
    stresses = 0
    for raw in target.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        low = line.lower()
        if low.startswith("displacements"):
            mode = "u"
            continue
        if low.startswith("stresses"):
            mode = "s"
            continue
        if not mode or not line:
            continue
        if not _NUMBER_ROW.match(line):
            mode = ""
            continue
        try:
            values = [_number(token) for token in line.split()]
        except ValueError:
            continue
        if mode == "u" and len(values) >= 4:
            nodes += 1
            ux, uy, uz = values[-3], values[-2], values[-1]
            max_u = max(max_u, (ux * ux + uy * uy + uz * uz) ** 0.5)
        elif mode == "s" and len(values) >= 8:
            stresses += 1
            sxx, syy, szz, sxy, sxz, syz = values[-6:]
            vm = (
                0.5
                * (
                    (sxx - syy) ** 2
                    + (syy - szz) ** 2
                    + (szz - sxx) ** 2
                )
                + 3.0 * (sxy * sxy + sxz * sxz + syz * syz)
            ) ** 0.5
            max_vm = max(max_vm, vm)
    return {
        "found": nodes > 0 or stresses > 0,
        "max_displacement_mm": round(max_u, 6),
        "max_von_mises_mpa": round(max_vm, 6),
        "node_count": nodes,
        "stress_samples": stresses,
    }


def run_deck(
    solver: str | WslCalculix,
    deck_path: str | Path,
    cwd: str | Path | None = None,
    timeout: float = 300.0,
    cancel: Any = None,
) -> dict[str, Any]:
    """Runs CalculiX on an existing deck and parses its ``.dat`` file."""
    if cancel is not None and getattr(cancel, "is_set", lambda: False)():
        raise FeaError("求解已取消")
    deck = Path(deck_path)
    if not deck.is_file():
        raise FeaError("求解输入文件不存在：{}".format(deck))
    workdir = Path(cwd) if cwd else deck.parent
    deadline = max(1.0, float(timeout))
    try:
        if isinstance(solver, WslCalculix):
            process = run_wsl_calculix(solver, deck, workdir, deadline, cancel)
        else:
            process = subprocess.run(
                [solver, "-i", str(deck.with_suffix(""))], cwd=str(workdir),
                capture_output=True, text=True, timeout=deadline,
            )
    except InterruptedError as exc:
        raise FeaError("求解已取消") from exc
    except subprocess.TimeoutExpired as exc:
        raise FeaError("CalculiX 超过 {:.0f} 秒，已终止。".format(timeout)) from exc
    except (OSError, ValueError) as exc:
        raise FeaError("无法启动 CalculiX：{}".format(exc)) from exc
    if cancel is not None and getattr(cancel, "is_set", lambda: False)():
        raise FeaError("求解已取消")
    result = parse_dat(deck.with_suffix(".dat"))
    result.update(
        {
            "ok": process.returncode == 0 and result["found"],
            "returncode": process.returncode,
            "solver": str(solver),
            "stdout_tail": (process.stdout or "")[-_TAIL:],
            "stderr_tail": (process.stderr or "")[-_TAIL:],
        }
    )
    return result


__all__ = ["FeaError", "find_solver", "parse_dat", "run_deck"]
