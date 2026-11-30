# -*- coding: utf-8 -*-
"""Small modal forms for the model settings page.

ZCode opens a metadata dialog to add a model and a template picker to add a
provider.  NovaDes needs the same two moments: a provider compact form and the
model form that can fetch the endpoint's catalogue.
"""
from __future__ import annotations

from .form_base import _FormDialog


class NewProviderDialog(_FormDialog):
    """Name, Base URL and first model for a custom endpoint."""

    def __init__(self, parent=None):
        super(NewProviderDialog, self).__init__(
            parent,
            "新建供应商",
            "填写任意 OpenAI 兼容端点；模型可以之后再添加。",
        )
        self.name_field = self.add_field("名称", "例如：公司内网模型")
        self.url_field = self.add_field("Base URL", "https://api.example.com/v1")
        self.model_field = self.add_field("模型名称", "例如：qwen2.5-coder:7b")
        self.apply_theme(self._theme)

    def values(self):
        return (
            self.name_field.text().strip(),
            self.url_field.text().strip(),
            self.model_field.text().strip(),
        )

    def is_valid(self) -> bool:
        name, url, _model = self.values()
        return bool(name and url.startswith(("http://", "https://")))


# Kept here as a compatibility re-export: callers used to import both forms
# from this module.  The implementation lives in ``model_dialog`` so fetching
# the provider catalogue does not make this file grow past the line limit.
from .model_dialog import AddModelDialog, ModelSettingsDialog  # noqa: E402

__all__ = ["AddModelDialog", "ModelSettingsDialog", "NewProviderDialog"]