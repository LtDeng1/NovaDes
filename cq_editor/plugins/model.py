# -*- coding: utf-8 -*-
"""Plugin records for the marketplace page.

A plugin is a local capability pack: it may ship with NovaDes (builtin), or be
discovered in a user-added marketplace folder that contains a ``plugin.json``
manifest.  Nothing here reaches the network.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

CATEGORY_KERNEL = "kernel"
CATEGORY_PARTS = "parts"
CATEGORY_IO = "io"
CATEGORY_ANALYSIS = "analysis"
CATEGORY_RENDER = "render"

CATEGORY_LABELS = {
    CATEGORY_KERNEL: "建模内核",
    CATEGORY_PARTS: "零件库",
    CATEGORY_IO: "导入导出",
    CATEGORY_ANALYSIS: "分析校验",
    CATEGORY_RENDER: "渲染",
}

SEGMENT_PUBLIC = "public"
SEGMENT_COMMUNITY = "community"
SEGMENT_PERSONAL = "personal"

SOURCE_OFFICIAL = "official"
SOURCE_LOCAL = "local"

KIND_FEA_SOLVER = "fea_solver"
FEA_SOLVER_API_VERSION = 1
KIND_SPH_SOLVER = "sph_solver"
SPH_SOLVER_API_VERSION = 1
KIND_WORKSPACE_APP = "workspace_app"
WORKSPACE_APP_API_VERSION = 1


def normalize_api_version(value):
    """Keeps a malformed API version incompatible instead of guessing."""
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return 0


@dataclass
class PluginRecord:
    plugin_id: str
    name: str
    description: str = ""
    category: str = CATEGORY_PARTS
    version: str = "1.0.0"
    source: str = SOURCE_OFFICIAL
    source_name: str = ""
    source_path: str = ""
    builtin: bool = False
    locked: bool = False
    installed: bool = False
    enabled: bool = False
    install_size: str = ""
    tags: list = field(default_factory=list)
    # Declarative adapters and standalone applications.
    kind: str = ""
    api_version: int = FEA_SOLVER_API_VERSION
    executable: str = ""
    env_var: str = ""
    capabilities: list = field(default_factory=list)
    entry: str = ""
    runtime: str = ""
    solver_root: str = ""
    # The WSL distribution a solver plugin names; empty = the environment's.
    wsl_distro: str = ""
    local_executable: str = ""

    # ------------------------------------------------------------------
    def to_dict(self):
        return {
            "plugin_id": self.plugin_id,
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "version": self.version,
            "source": self.source,
            "source_name": self.source_name,
            "source_path": self.source_path,
            "builtin": self.builtin,
            "locked": self.locked,
            "installed": self.installed,
            "enabled": self.enabled,
            "install_size": self.install_size,
            "tags": list(self.tags),
            "kind": self.kind,
            "api_version": self.api_version,
            "executable": self.executable,
            "env_var": self.env_var,
            "capabilities": list(self.capabilities),
            "entry": self.entry,
            "runtime": self.runtime,
            "solver_root": self.solver_root,
            "wsl_distro": self.wsl_distro,
            "local_executable": self.local_executable,
        }

    @classmethod
    def from_dict(cls, payload):
        if not isinstance(payload, dict) or not payload.get("plugin_id"):
            return None
        category = str(payload.get("category") or CATEGORY_PARTS)
        if category not in CATEGORY_LABELS:
            category = CATEGORY_PARTS
        return cls(
            plugin_id=str(payload["plugin_id"]),
            name=str(payload.get("name") or payload["plugin_id"]),
            description=str(payload.get("description") or ""),
            category=category,
            version=str(payload.get("version") or "1.0.0"),
            source=str(payload.get("source") or SOURCE_OFFICIAL),
            source_name=str(payload.get("source_name") or ""),
            source_path=str(payload.get("source_path") or ""),
            builtin=bool(payload.get("builtin")),
            locked=bool(payload.get("locked")),
            installed=bool(payload.get("installed")),
            enabled=bool(payload.get("enabled")),
            install_size=str(payload.get("install_size") or ""),
            tags=[str(tag) for tag in payload.get("tags") or []],
            kind=str(payload.get("kind") or "").strip().lower(),
            api_version=normalize_api_version(
                payload.get("api_version", FEA_SOLVER_API_VERSION)
            ),
            executable=str(payload.get("executable") or ""),
            env_var=str(payload.get("env_var") or ""),
            capabilities=[
                str(item) for item in payload.get("capabilities") or []
            ],
            entry=str(payload.get("entry") or ""),
            runtime=str(payload.get("runtime") or "").strip().lower(),
            solver_root=str(payload.get("solver_root") or ""),
            wsl_distro=str(payload.get("wsl_distro") or "").strip(),
            local_executable=str(payload.get("local_executable") or ""),
        )

    def segment(self):
        if self.source == SOURCE_LOCAL:
            return SEGMENT_PERSONAL
        return SEGMENT_PUBLIC

    def category_label(self):
        return CATEGORY_LABELS.get(self.category, self.category)

    def state_label(self):
        if not self.installed:
            return "未安装"
        return "已启用" if self.enabled else "已停用"

    def initial(self):
        return (self.name or "?")[:1].upper()

    @property
    def is_fea_solver(self):
        return self.kind == KIND_FEA_SOLVER

    @property
    def is_sph_solver(self):
        return self.kind == KIND_SPH_SOLVER

    @property
    def is_workspace_app(self):
        return self.kind == KIND_WORKSPACE_APP

    @property
    def solver_compatible(self):
        return (
            self.is_fea_solver
            and self.api_version == FEA_SOLVER_API_VERSION
            and self.runtime in ("", "native", "wsl")
        ) or (
            self.is_sph_solver
            and self.api_version == SPH_SOLVER_API_VERSION
            and self.runtime in ("", "wsl")
        )

    def solver_config(self):
        """Returns the JSON-ready discovery config consumed by the CAD host."""
        config = {
            "plugin_id": self.plugin_id,
            "name": self.name,
            "version": self.version,
            "executable": self.executable,
            "env_var": self.env_var,
            "capabilities": list(self.capabilities),
        }
        if self.runtime:
            config["runtime"] = self.runtime
        if self.solver_root:
            config["solver_root"] = self.solver_root
        if self.wsl_distro:
            config["wsl_distro"] = self.wsl_distro
        if self.local_executable and self.source_path:
            root = Path(self.source_path).resolve()
            try:
                local = (root / self.local_executable).resolve()
                if local.is_relative_to(root) and local.is_file():
                    config["fallback_executable"] = str(local)
            except (OSError, ValueError, RuntimeError):
                pass
        return config


@dataclass
class MarketplaceSource:
    """A user-added folder that holds one or more plugin manifests."""

    source_id: str
    name: str
    path: str
    added_at: float = field(default_factory=time.time)

    def to_dict(self):
        return {
            "source_id": self.source_id,
            "name": self.name,
            "path": self.path,
            "added_at": self.added_at,
        }

    @classmethod
    def from_dict(cls, payload):
        if not isinstance(payload, dict) or not payload.get("source_id"):
            return None
        return cls(
            source_id=str(payload["source_id"]),
            name=str(payload.get("name") or payload["source_id"]),
            path=str(payload.get("path") or ""),
            added_at=float(payload.get("added_at") or time.time()),
        )


def read_manifest(path):
    """Reads ``plugin.json`` next to ``path``; returns None when unreadable."""
    manifest = Path(path) / "plugin.json"
    if not manifest.is_file():
        return None
    try:
        payload = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict) or not payload.get("id"):
        return None
    return payload
