# -*- coding: utf-8 -*-
"""Provider connection test and projection helpers for model settings."""
from __future__ import annotations

import threading

from ...agent.contracts import ProviderConfig
from ..ai_agent_connection import ConnectionTester


class ConnectionEditingMixin:
    """Builds a test connection from a profile and runs it off the UI thread."""

    @staticmethod
    def _provider_config(profile, stream=False, timeout=15.0) -> ProviderConfig:
        options = profile.options_for(profile.current_model)
        return ProviderConfig(
            base_url=profile.base_url,
            api_key=profile.api_key,
            model=profile.current_model,
            max_tokens=options.max_tokens,
            context_window_tokens=options.context_window,
            supports_vision=options.supports_vision,
            stream=stream,
            timeout=timeout,
        )

    def _test_connection(self) -> None:
        self.detail.commit_pending()
        profile = self.selected_profile()
        if profile is None or not profile.ready:
            return
        provider = self._provider_config(profile)
        self.detail.btn_test.setEnabled(False)
        self.detail.set_status(None, "正在连接 {} …".format(profile.base_url))
        self._tester = ConnectionTester(provider)
        self._tester.finished.connect(self._on_test_finished)
        threading.Thread(
            target=self._tester.run, name="agent-test", daemon=True
        ).start()

    def _on_test_finished(self, ok: bool, message: str) -> None:
        self.detail.btn_test.setEnabled(True)
        self.detail.set_status(ok, message)


__all__ = ["ConnectionEditingMixin"]