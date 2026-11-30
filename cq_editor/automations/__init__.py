# -*- coding: utf-8 -*-
"""Persistent scheduled automations for NovaDes (ZCode's 「自动化」 page)."""

from .model import (
    KIND_DAILY,
    KIND_INTERVAL,
    KIND_WEEKLY,
    LIFECYCLE_ACTIVE,
    LIFECYCLE_COMPLETED,
    LIFECYCLE_FAILED,
    LIFECYCLE_PAUSED,
    AutomationRecord,
    Schedule,
)
from .store import AutomationStore, default_automations_path
from .templates import TEMPLATES, AutomationTemplate, template_for

__all__ = [
    "KIND_DAILY",
    "KIND_INTERVAL",
    "KIND_WEEKLY",
    "LIFECYCLE_ACTIVE",
    "LIFECYCLE_COMPLETED",
    "LIFECYCLE_FAILED",
    "LIFECYCLE_PAUSED",
    "TEMPLATES",
    "AutomationRecord",
    "AutomationStore",
    "AutomationTemplate",
    "Schedule",
    "default_automations_path",
    "template_for",
]
