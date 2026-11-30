# -*- coding: utf-8 -*-
"""Marketplace source ids stay unique after a source is removed."""

import json

from cq_editor.plugins import PluginStore


def _market(root, name, plugin_id):
    folder = root / name
    folder.mkdir()
    (folder / "plugin.json").write_text(
        json.dumps({"id": plugin_id, "name": name}), encoding="utf-8"
    )
    return folder


def _personal(store):
    return [
        record for record in store.plugins if record.plugin_id.startswith("mkt_")
    ]


def test_a_new_source_never_reuses_the_id_of_a_removed_one(tmp_path):
    store = PluginStore(tmp_path / "plugins.json")
    first = store.add_source(str(_market(tmp_path, "alpha", "kit")))
    second = store.add_source(str(_market(tmp_path, "beta", "kit")))
    assert (first.source_id, second.source_id) == ("mkt_1", "mkt_2")

    assert store.remove_source(first.source_id)
    third = store.add_source(str(_market(tmp_path, "gamma", "kit")))
    assert third.source_id == "mkt_3"


def test_sources_added_after_a_removal_keep_their_own_plugins(tmp_path):
    store = PluginStore(tmp_path / "plugins.json")
    first = store.add_source(str(_market(tmp_path, "alpha", "kit")))
    store.add_source(str(_market(tmp_path, "beta", "kit")))
    store.remove_source(first.source_id)
    store.add_source(str(_market(tmp_path, "gamma", "kit")))

    # Both survivors must be listed; a shared id used to drop the later one.
    assert sorted(record.source_name for record in _personal(store)) == [
        "beta", "gamma",
    ]


def test_removing_one_source_keeps_the_install_state_of_the_others(tmp_path):
    store = PluginStore(tmp_path / "plugins.json")
    first = store.add_source(str(_market(tmp_path, "alpha", "kit_a")))
    store.add_source(str(_market(tmp_path, "beta", "kit_b")))
    store.remove_source(first.source_id)
    third = store.add_source(str(_market(tmp_path, "gamma", "kit_c")))
    for record in _personal(store):
        assert store.install(record.plugin_id)

    assert store.remove_source(third.source_id)
    assert store.get("mkt_2.kit_b").installed is True

    reloaded = PluginStore(store.path)
    assert reloaded.get("mkt_2.kit_b").installed is True
    assert reloaded.get("mkt_3.kit_c") is None
