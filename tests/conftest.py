# -*- coding: utf-8 -*-
"""Keeps the test suite away from the user's real ``~/.novades``.

``PluginStore()`` and ``default_root()`` fall back to ``~/.novades`` whenever
a caller leaves the path out.  A test that forgets to pass ``tmp_path`` then
writes a plugin or a source into the real configuration.  Every test here
runs with ``NOVADES_PLUGINS_PATH`` pointing at its own temporary folder, so
the fallback lands in ``tmp_path`` instead.
"""
import pytest


@pytest.fixture(autouse=True)
def _isolated_novades_home(tmp_path, monkeypatch):
    monkeypatch.setenv("NOVADES_PLUGINS_PATH", str(tmp_path / "novades" / "plugins.json"))
    yield
