# -*- coding: utf-8 -*-
"""Persistent workspace projects (folders and files) for the sidebar."""

from .store import (
    KIND_FILE,
    KIND_FOLDER,
    KIND_WORKSPACE,
    ProjectRecord,
    ProjectStore,
    default_projects_path,
    default_workspace_path,
)

__all__ = [
    "KIND_FILE",
    "KIND_FOLDER",
    "KIND_WORKSPACE",
    "ProjectRecord",
    "ProjectStore",
    "default_projects_path",
    "default_workspace_path",
]
