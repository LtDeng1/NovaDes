"""Opaque binding between a context projection and the active model."""
import hashlib
import json


def context_model_key(provider):
    fields = (
        str(getattr(provider, "base_url", "") or "").rstrip("/"),
        str(getattr(provider, "model", "") or ""),
        str(getattr(provider, "protocol", "") or ""),
        int(getattr(provider, "context_window_tokens", 0) or 0),
        bool(getattr(provider, "supports_vision", False)),
    )
    return hashlib.sha256(json.dumps(fields).encode("utf-8")).hexdigest()
