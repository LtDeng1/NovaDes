# -*- coding: utf-8 -*-
"""JSON persistence for plugin install state and marketplace sources.

``~/.novades/plugins.json`` holds two things: the install/enable state of every
known plugin (keyed by plugin id) and the list of user-added marketplace
folders.  The catalogue itself is rebuilt at load time, so a new builtin shows
up even if the file predates it.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from .catalog import builtin_plugins, bundled_plugins
from .model import (
    KIND_FEA_SOLVER,
    KIND_SPH_SOLVER,
    SOURCE_LOCAL,
    MarketplaceSource,
    PluginRecord,
    normalize_api_version,
    read_manifest,
)

LOG = logging.getLogger(__name__)


def default_plugins_path():
    override = os.environ.get("NOVADES_PLUGINS_PATH")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".novades" / "plugins.json"


class PluginStore:
    """Catalogue + install state + marketplace sources."""

    def __init__(self, path=None):
        self.path = Path(path).expanduser() if path else default_plugins_path()
        self.plugins = []
        self.sources = []
        self._state = {}
        self.is_new = not self.path.is_file()
        self.load()

    # ------------------------------------------------------------------
    # Disk
    # ------------------------------------------------------------------
    def load(self):
        if self.path.is_file():
            try:
                payload = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                LOG.warning("Failed to load plugins: %s", exc)
                payload = None
            if isinstance(payload, dict):
                self._state = dict(payload.get("state") or {})
                self.sources = [
                    record
                    for record in (
                        MarketplaceSource.from_dict(item)
                        for item in payload.get("sources") or []
                    )
                    if record is not None
                ]
        self.rebuild()

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "version": 1,
                "state": self._state,
                "sources": [source.to_dict() for source in self.sources],
            }
            temp = self.path.with_suffix(self.path.suffix + ".tmp")
            temp.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            os.replace(temp, self.path)
            try:
                self.path.chmod(0o600)
            except OSError:
                pass
            self.is_new = False
            return True
        except OSError as exc:
            LOG.warning("Failed to save plugins: %s", exc)
            return False

    # ------------------------------------------------------------------
    # Catalogue
    # ------------------------------------------------------------------
    def rebuild(self):
        """Recomputes the catalogue: builtins first, then marketplace folders."""
        records = builtin_plugins() + bundled_plugins()
        seen = {record.plugin_id for record in records}
        for source in self.sources:
            for record in self._scan_source(source):
                if record.plugin_id in seen:
                    continue
                seen.add(record.plugin_id)
                records.append(record)
        for record in records:
            self._apply_state(record)
        self.plugins = records
        return records

    def _scan_source(self, source):
        root = Path(source.path)
        if not root.is_dir():
            return []
        candidates = [root] + sorted(
            path for path in root.iterdir() if path.is_dir()
        )
        records = []
        for folder in candidates:
            manifest = read_manifest(folder)
            if manifest is None:
                continue
            records.append(self._record_from_manifest(manifest, source, folder))
        return records

    def _record_from_manifest(self, manifest, source, folder):
        tags = manifest.get("tags") or []
        return PluginRecord(
            plugin_id="{}.{}".format(source.source_id, manifest["id"]),
            name=str(manifest.get("name") or manifest["id"]),
            description=str(manifest.get("description") or ""),
            category=str(manifest.get("category") or "parts"),
            version=str(manifest.get("version") or "1.0.0"),
            source=SOURCE_LOCAL,
            source_name=source.name,
            source_path=str(folder),
            installed=False,
            enabled=False,
            install_size=str(manifest.get("size") or ""),
            tags=[str(tag) for tag in tags if tag],
            kind=str(manifest.get("kind") or "").strip().lower(),
            api_version=normalize_api_version(
                    manifest.get("api_version", 1)
            ),
            executable=str(manifest.get("executable") or ""),
            env_var=str(manifest.get("env_var") or ""),
            capabilities=[
                str(item) for item in manifest.get("capabilities") or []
            ],
            entry=str(manifest.get("entry") or ""),
            runtime=str(manifest.get("runtime") or "").strip().lower(),
            solver_root=str(manifest.get("solver_root") or ""),
            wsl_distro=str(manifest.get("wsl_distro") or "").strip(),
            local_executable=str(manifest.get("local_executable") or ""),
        )

    def _apply_state(self, record):
        state = self._state.get(record.plugin_id) or {}
        if record.locked:
            return
        record.installed = bool(state.get("installed", record.installed))
        record.enabled = bool(state.get("enabled", record.enabled)) and record.installed

    def _remember(self, record):
        if record.locked:
            return
        self._state[record.plugin_id] = {
            "installed": bool(record.installed),
            "enabled": bool(record.enabled),
        }

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def get(self, plugin_id):
        return next(
            (record for record in self.plugins if record.plugin_id == plugin_id),
            None,
        )

    def installed_count(self):
        return sum(1 for record in self.plugins if record.installed)

    def enabled_count(self):
        return sum(1 for record in self.plugins if record.installed and record.enabled)

    def marketplace_plugins(self):
        """Records offered in the marketplace, excluding bundled core features."""
        return [record for record in self.plugins if not record.builtin]

    def marketplace_count(self):
        """Optional plugins available for installation."""
        return len(self.marketplace_plugins())

    def fea_solvers(self):
        """Enabled, compatible declarative solver adapters."""
        return self._solvers(KIND_FEA_SOLVER)

    def sph_solvers(self):
        return self._solvers(KIND_SPH_SOLVER)

    def _solvers(self, kind):
        return [
            record
            for record in self.plugins
            if record.kind == kind
            and record.solver_compatible
            and record.installed
            and record.enabled
        ]

    # ------------------------------------------------------------------
    # Mutations
    # ------------------------------------------------------------------
    def install(self, plugin_id):
        record = self.get(plugin_id)
        if record is None or record.locked or record.installed:
            return False
        record.installed = True
        record.enabled = True
        self._remember(record)
        return self.save()

    def uninstall(self, plugin_id):
        record = self.get(plugin_id)
        if record is None or record.locked or not record.installed:
            return False
        record.installed = False
        record.enabled = False
        self._remember(record)
        return self.save()

    def set_enabled(self, plugin_id, enabled):
        record = self.get(plugin_id)
        if record is None or not record.installed or record.locked:
            return False
        record.enabled = bool(enabled)
        self._remember(record)
        return self.save()

    # ------------------------------------------------------------------
    # Marketplace sources
    # ------------------------------------------------------------------
    def add_source(self, path, name=""):
        """Registers a local marketplace folder; deduplicated by path."""
        folder = Path(path).expanduser()
        key = os.path.normcase(os.path.abspath(str(folder)))
        for source in self.sources:
            if os.path.normcase(os.path.abspath(source.path)) == key:
                return source
        # ``len + 1`` would reuse the id of a removed source, and two sources
        # sharing an id merge their plugin ids and install state.
        source = MarketplaceSource(
            source_id=self._next_source_id(),
            name=name or folder.name or str(folder),
            path=str(folder),
        )
        self.sources.append(source)
        self.rebuild()
        self.save()
        return source

    def _next_source_id(self):
        """Lowest ``mkt_N`` that no current source uses."""
        taken = {source.source_id for source in self.sources}
        index = len(self.sources) + 1
        while "mkt_{}".format(index) in taken:
            index += 1
        return "mkt_{}".format(index)

    def remove_source(self, source_id):
        source = next(
            (item for item in self.sources if item.source_id == source_id), None
        )
        if source is None:
            return False
        self.sources.remove(source)
        prefix = source.source_id + "."
        for plugin_id in [key for key in self._state if key.startswith(prefix)]:
            self._state.pop(plugin_id, None)
        self.rebuild()
        return self.save()

    def refresh(self):
        """Rescans every marketplace folder (the page's refresh button)."""
        self.rebuild()
        return self.save()
