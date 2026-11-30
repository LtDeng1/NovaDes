# -*- coding: utf-8 -*-
"""A local plugin source with one enabled solver of each family.

The wizard's same-family option needs another enabled CalculiX or src2 in
the store.  Bundled solver plugins no longer exist, so the tests build one.
"""
import json

OTHER = {
    "calculix": {
        "id": "calculix", "name": "其它 CalculiX", "kind": "fea_solver",
        "api_version": 1, "runtime": "wsl", "executable": "ccx",
    },
    "sph": {
        "id": "sph", "name": "其它 NovaSim", "kind": "sph_solver",
        "api_version": 1, "runtime": "wsl", "solver_root": "D:/other/src2",
    },
}


def install_other_family(store, tmp_path, name="其它求解器"):
    """Writes two manifests, registers the source and installs both."""
    market = tmp_path / "market"
    for plugin, manifest in OTHER.items():
        folder = market / plugin
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "plugin.json").write_text(
            json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
        )
    source = store.add_source(str(market), name=name)
    for plugin in OTHER:
        store.install("{}.{}".format(source.source_id, plugin))
    return source.source_id
