# -*- coding: utf-8 -*-
"""Named particle sets: parsing, UID selection and deck cards (unit)."""
from __future__ import annotations

import numpy as np
import pytest

from cq_editor.agent.sph.common import SphError
from cq_editor.agent.sph.node_sets import (
    node_set_cards,
    parse_node_sets,
    select_uids,
)


def _points():
    # 3x3x3 lattice, spacing 0.01 m, coords -0.01..0.01
    axes = [np.array([-0.01, 0.0, 0.01])] * 3
    grid = np.meshgrid(*axes, indexing="ij")
    return np.column_stack([g.ravel() for g in grid])


def _region_spec(**kw):
    base = {"name": "anchor", "region": {"min": [-0.02, -0.02, -0.02],
                                         "max": [0.02, -0.005, 0.02]}}
    base.update(kw)
    return base


def test_parse_none_is_empty():
    assert parse_node_sets(None) == []


def test_parse_non_list_raises():
    with pytest.raises(ValueError, match="数组"):
        parse_node_sets({"name": "x"})


def test_parse_requires_region_xor_ids():
    with pytest.raises(ValueError, match="region 或 ids"):
        parse_node_sets([{"name": "a"}])
    with pytest.raises(ValueError, match="region 或 ids"):
        parse_node_sets([{"name": "a", "region": {"min": [0, 0, 0], "max": [1, 1, 1]},
                          "ids": [1]}])


def test_parse_requires_name():
    with pytest.raises(ValueError, match="name"):
        parse_node_sets([{"region": {"min": [0, 0, 0], "max": [1, 1, 1]}}])


def test_parse_duplicate_names_raises():
    with pytest.raises(ValueError, match="重复"):
        parse_node_sets([_region_spec(), _region_spec()])


def test_parse_bad_kind_raises():
    with pytest.raises(ValueError, match="kind"):
        parse_node_sets([_region_spec(kind="bogus")])


def test_parse_bad_flag_raises():
    with pytest.raises(ValueError, match="flag"):
        parse_node_sets([_region_spec(flag=[1, 2, 1])])


def test_select_region_picks_bottom_layer():
    spec = parse_node_sets([_region_spec()])[0]
    uids = select_uids(_points(), spec)
    assert len(uids) == 9  # bottom y=-0.01 layer of 3x3x3
    assert uids == sorted(uids)


def test_select_explicit_ids():
    spec = parse_node_sets([{"name": "s", "ids": [3, 1, 2]}])[0]
    assert select_uids(_points(), spec) == [1, 2, 3]


def test_select_ids_out_of_range_raises():
    spec = parse_node_sets([{"name": "s", "ids": [999]}])[0]
    with pytest.raises(SphError, match="超出"):
        select_uids(_points(), spec)


def test_select_empty_region_raises():
    spec = parse_node_sets([_region_spec(region={"min": [5, 5, 5], "max": [6, 6, 6]})])[0]
    with pytest.raises(SphError, match="未选中"):
        select_uids(_points(), spec)


def test_cards_emit_node_set_and_spc():
    specs = parse_node_sets([_region_spec()])
    lines, info = node_set_cards(_points(), specs)
    assert "%node_set" in lines and "%boundary_spc" in lines
    assert "anchor 9" in lines
    assert "anchor 1 1 1 0 0 0" in lines
    assert info["node_set_count"] == 1
    assert info["constrained_particles"] == 9
    assert info["node_sets"] == [{"name": "anchor", "count": 9, "kind": "spc"}]


def test_cards_velocity_kind():
    specs = parse_node_sets([_region_spec(kind="velocity", value=[0, -1, 0])])
    lines, _ = node_set_cards(_points(), specs)
    assert "%boundary_velocity" in lines
    assert "anchor 1 1 1 0 -1 0" in lines


def test_cards_empty_specs():
    lines, info = node_set_cards(_points(), [])
    assert lines == []
    assert info["node_set_count"] == 0


def test_cards_wrap_large_id_lists():
    points = np.column_stack([np.arange(300) * 0.001, np.zeros(300), np.zeros(300)])
    spec = parse_node_sets([{"name": "all", "region": {"min": [-1, -1, -1],
                                                       "max": [10, 1, 1]}}])[0]
    lines, info = node_set_cards(points, [spec])
    assert info["constrained_particles"] == 300
    id_lines = [l for l in lines if l and l[0].isdigit() and " " in l and "%" not in l]
    joined = " ".join(id_lines).split()
    assert len(joined) == 300
    assert all(len(l) <= 240 for l in id_lines)