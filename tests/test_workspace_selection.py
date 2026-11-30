# -*- coding: utf-8 -*-
"""The selected workspace drives the composer and the agent's root folder."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from cq_editor.projects import (  # noqa: E402
    KIND_WORKSPACE,
    ProjectStore,
    default_workspace_path,
)
from cq_editor.widgets.ai_cad_host import NovadesCadHost  # noqa: E402
from cq_editor.widgets.task_sidebar_footer import FAKE_ACCOUNT_NAME  # noqa: E402

from task_flow_fakes import make_sidebar  # noqa: E402

_APP = None


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    yield _APP


def _system_dir():
    if os.name == "nt":
        return Path(os.environ.get("SystemRoot", r"C:\Windows")) / "system32"
    return Path("/usr/bin")


def test_default_workspace_avoids_a_system_launch_folder(tmp_path):
    user = tmp_path / "user_ws"
    user.mkdir()
    assert default_workspace_path(cwd=user, home=tmp_path) == user
    assert default_workspace_path(cwd=_system_dir(), home=tmp_path) == tmp_path


def test_selected_workspace_is_persisted(tmp_path):
    path = tmp_path / "projects.json"
    store = ProjectStore(path)
    store.create("system", str(_system_dir()), KIND_WORKSPACE)
    design = store.create("design", str(tmp_path / "design"), KIND_WORKSPACE)

    store.set_active(design.project_id)
    reloaded = ProjectStore(path)
    assert reloaded.active_id == design.project_id
    assert reloaded.active().project_id == design.project_id


def test_unset_selection_prefers_a_user_workspace(tmp_path):
    store = ProjectStore(tmp_path / "projects.json")
    store.create("system", str(_system_dir()), KIND_WORKSPACE)
    design = store.create("design", str(tmp_path / "design"), KIND_WORKSPACE)

    # Older projects.json files have no active_project_id.
    assert store.active().project_id == design.project_id


def test_sidebar_selection_updates_composer_and_store(tmp_path):
    sidebar, _window, panel, _store = make_sidebar(tmp_path)
    folder = tmp_path / "my_ws"
    folder.mkdir()
    record = sidebar.add_project_path(str(folder))

    sidebar._on_project_clicked(sidebar.workspace_items[record.project_id])

    assert panel.selected_project == "my_ws"
    assert sidebar.selected_project_record().project_id == record.project_id
    assert sidebar.footer.name_label.full_text() == FAKE_ACCOUNT_NAME
    assert sidebar.project_store.active_id == record.project_id
    sidebar.deleteLater()


def test_host_uses_the_selected_workspace(tmp_path):
    folder = tmp_path / "agent_ws"
    folder.mkdir()
    sidebar = SimpleNamespace(
        selected_project_record=lambda: SimpleNamespace(path=str(folder))
    )
    window = SimpleNamespace(
        area_left=sidebar,
        components={"editor": SimpleNamespace(filename="")},
    )
    host = NovadesCadHost(window)

    assert host.workspace_root() == str(folder.resolve())


def test_host_falls_back_to_the_editor_file_folder(tmp_path):
    folder = tmp_path / "scripts"
    folder.mkdir()
    filename = folder / "model.py"
    filename.write_text("", encoding="utf-8")
    window = SimpleNamespace(
        components={"editor": SimpleNamespace(filename=str(filename))}
    )
    host = NovadesCadHost(window)

    assert host.workspace_root() == str(folder.resolve())