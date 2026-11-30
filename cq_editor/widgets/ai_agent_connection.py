# -*- coding: utf-8 -*-
"""Background connectivity check for the agent settings dialog."""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal

from ..agent.contracts import ProviderConfig
from ..agent.provider import ProviderDelta, ProviderDone, ProviderError
from ..agent.providers.openai_compat import OpenAICompatibleProvider


class ConnectionTester(QObject):
    finished = Signal(bool, str)

    def __init__(self, config: ProviderConfig, parent=None):
        super().__init__(parent)
        self.config = config

    def run(self) -> None:
        try:
            provider = OpenAICompatibleProvider()
            events = list(
                provider.stream(
                    [{"role": "user", "content": "请只回复：连接成功"}],
                    [],
                    self.config,
                    threading.Event(),
                )
            )
            if not any(isinstance(event, ProviderDone) for event in events):
                self.finished.emit(False, "接口已响应，但没有返回完成标记。")
                return
            text = "".join(
                event.text for event in events if isinstance(event, ProviderDelta)
            ).strip()
            detail = "，模型回复：{}".format(text[:80]) if text else ""
            self.finished.emit(True, "连接成功{}".format(detail))
        except ProviderError as exc:
            self.finished.emit(False, str(exc))
        except Exception as exc:  # noqa: BLE001 - test boundary
            self.finished.emit(False, "连接测试失败：{}".format(exc))
