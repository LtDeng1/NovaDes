# -*- coding: utf-8 -*-
"""Turn a locally installed CalculiX or src2 solver into a plugin.

Only these two solvers can be imported: the input files NovaDes writes and
the result files it reads are specific to them.  A plugin here names where
the solver is and how it is launched; it never carries solver code.

The manifest is written under ``~/.novades/solvers/<id>/`` and that folder
is registered as a plugin source, so the user never has to place a
``plugin.json`` by hand.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from ..agent.wsl import wsl_path

SOLVERS_DIR = Path(".novades") / "solvers"
KINDS = (
    (
        "calculix",
        "CalculiX",
        "fea_solver",
        "结构分析（应力、位移、安全系数），run_fea 的 part 模式使用。",
        "ccx",
    ),
    (
        "sph",
        "NovaSim",
        "sph_solver",
        "src2 的流体、冲击类显式动力学求解器，run_sph 使用。",
        "",
    ),
)
KIND_BY_ID = {item[0]: item for item in KINDS}
RUNTIMES = (("wsl", "WSL（Linux 可执行文件）"), ("native", "本机（Windows 可执行文件）"))


class SolverImportError(Exception):
    """The wizard cannot import; the message is shown to the user."""


def _text(value) -> str:
    return str(value or "").strip()


def default_root(home: str | None = None) -> Path:
    """Where imported solvers go: ``solvers`` beside the plugin state file.

    ``home`` wins when given; else the folder named by ``NOVADES_PLUGINS_PATH``,
    so the solvers sit next to the file that registers them; else ``~/.novades``.
    """
    if home:
        return Path(home).expanduser() / ".novades" / "solvers"
    override = os.environ.get("NOVADES_PLUGINS_PATH")
    if override:
        return Path(override).expanduser().parent / "solvers"
    return Path.home() / ".novades" / "solvers"


def build_manifest(kind: str, fields: dict) -> dict:
    """Validates the form and returns the ``plugin.json`` payload."""
    if kind not in KIND_BY_ID:
        raise SolverImportError("未知的求解器类型：{}".format(kind or "(空)"))
    _, label, plugin_kind, description, default_executable = KIND_BY_ID[kind]
    name = _text(fields.get("name")) or label
    runtime = _text(fields.get("runtime")) or "wsl"
    if runtime not in dict(RUNTIMES):
        raise SolverImportError("运行方式必须是 wsl 或 native。")

    manifest = {
        "id": _plugin_id(kind),
        "name": name,
        "description": description,
        "category": "analysis",
        "version": _text(fields.get("version")) or "本地版本",
        "kind": plugin_kind,
        "api_version": 1,
        "runtime": runtime,
        "capabilities": ["imported"],
        "tags": [label, "本地导入"],
    }
    if kind == "calculix":
        executable = _text(fields.get("executable")) or default_executable
        _check_executable(executable, runtime)
        manifest["executable"] = executable
        manifest["env_var"] = "NOVADES_CCX"
    else:
        # src2 ships Linux binaries only; a ``native`` record would never
        # pass ``solver_compatible`` and would silently not be a solver.
        if runtime != "wsl":
            raise SolverImportError("src2 只有 Linux 可执行文件，运行方式必须是 WSL。")
        # The wizard registers the chosen ``sph`` binary itself.  A
        # hand-written manifest may still use ``solver_root`` to let one
        # plugin cover every ``release/<backend>/<precision>`` build.
        executable = _text(fields.get("executable"))
        if not executable:
            raise SolverImportError("请选择 sph 可执行文件。")
        _check_executable(executable, runtime)
        manifest["executable"] = executable
        manifest["env_var"] = "NOVADES_SPH"
    distro = _text(fields.get("distro"))
    if runtime == "wsl" and distro:
        manifest["wsl_distro"] = distro
    return manifest


def _plugin_id(kind: str) -> str:
    """The id follows the solver kind only.

    The display name is free text: if it shaped the id, renaming a solver on
    re-import would create a second plugin and folder instead of updating
    the existing one.
    """
    if kind not in KIND_BY_ID:
        raise SolverImportError("未知的求解器类型：{}".format(kind or "(空)"))
    return kind


def _check_executable(executable: str, runtime: str):
    if runtime == "wsl" and executable.lower().endswith(".exe"):
        raise SolverImportError("WSL 运行方式不能用 .exe，请改选「本机」。")
    if runtime == "native" and executable.startswith("/"):
        raise SolverImportError("本机运行方式的路径应以盘符开头，例如 C:\\tools\\ccx.exe。")


def write_plugin(root: Path, manifest: dict) -> Path:
    """Writes ``<root>/<id>/plugin.json`` and returns the source folder."""
    folder = Path(root).expanduser() / manifest["id"]
    try:
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / "plugin.json"
        target.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    except OSError as exc:
        raise SolverImportError("无法写入插件清单：{}".format(exc)) from exc
    return folder


def wsl_target(runtime: str, path: str) -> str:
    """The path as WSL sees it; native paths are used unchanged."""
    if runtime != "wsl":
        return path
    try:
        return wsl_path(path)
    except ValueError as exc:
        raise SolverImportError(str(exc)) from exc


def import_solver(store, kind: str, fields: dict, home: str | None = None) -> dict:
    """Writes the plugin, registers its folder and installs it.

    Other enabled plugins of the same family are disabled first when
    ``disable_others`` is set: the solvers are consulted in catalogue order,
    so with two enabled the one listed earlier silently wins.
    """
    manifest = build_manifest(kind, fields)
    root = default_root(home)
    write_plugin(root, manifest)
    # ``add_source`` returns an already-registered folder without rescanning
    # it, so the manifest just written is not in the catalogue until rebuild.
    source = store.add_source(str(root), name="本地求解器")
    store.rebuild()
    record = store.get("{}.{}".format(source.source_id, manifest["id"]))
    if record is None:
        raise SolverImportError("插件清单已写入，但没有出现在插件列表中。")
    disabled = []
    if fields.get("disable_others"):
        disabled = _disable_others(store, record)
    record.installed = True
    record.enabled = True
    store._remember(record)
    store.save()
    return {
        "record": record,
        "folder": Path(root).expanduser() / manifest["id"],
        "disabled": disabled,
    }


def _disable_others(store, record):
    disabled = []
    for other in store.plugins:
        if other.plugin_id == record.plugin_id or other.kind != record.kind:
            continue
        if other.installed and other.enabled:
            store.set_enabled(other.plugin_id, False)
            disabled.append(other.name)
    return disabled
