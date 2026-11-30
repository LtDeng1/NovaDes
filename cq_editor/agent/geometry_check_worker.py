# -*- coding: utf-8 -*-
"""Child process that runs deep geometry checks on exported BREP files.

The parent (:mod:`geometry_check_process`) kills this process at a hard
deadline, so a pathological BOP check cannot block the application.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import traceback
from pathlib import Path


def _load_items(
    entries: list[dict],
) -> tuple[list[dict], list[dict]]:
    from build123d import import_brep

    items = []
    errors = []
    for entry in entries:
        name = str(entry.get("name") or "?")
        item = {
            "name": name,
            "type": str(entry.get("type") or "Shape"),
            "shape": None,
        }
        if entry.get("error"):
            errors.append(
                {"object": name, "check": "load", "error": str(entry["error"])}
            )
        elif entry.get("brep"):
            try:
                item["shape"] = import_brep(str(entry["brep"]))
            except Exception as exc:  # noqa: BLE001 - report per object
                errors.append(
                    {
                        "object": name,
                        "check": "load",
                        "error": "BREP 导入失败：{}".format(exc),
                    }
                )
        items.append(item)
    return items, errors


def main(request_path: str, response_path: str) -> int:
    try:
        request = json.loads(
            Path(request_path).read_text(encoding="utf-8")
        )
        timeout = max(1.0, float(request.get("timeout") or 90.0))
        # The parent normally kills this process at the deadline.  This timer
        # is the backstop when the parent itself exited or crashed: an OCC BOP
        # check must never outlive the check request indefinitely.
        timer = threading.Timer(timeout + 5.0, lambda: os._exit(3))
        timer.daemon = True
        timer.start()
        items, load_errors = _load_items(request.get("objects") or [])
        from cq_editor.agent.exact_report import check_objects

        checks = request.get("checks") or ["sound", "topology"]
        response = check_objects(items, checks)
        response["ok"] = True
        response["errors"] = list(response.get("errors") or []) + load_errors
        response["has_findings"] = bool(
            response.get("has_findings") or load_errors
        )
    except BaseException as exc:  # noqa: BLE001 - always write a response
        response = {
            "ok": False,
            "error": type(exc).__name__,
            "message": str(exc),
            "traceback": "".join(
                traceback.format_exception(type(exc), exc, exc.__traceback__)
            )[-20_000:],
            "objects": [],
            "errors": [],
        }
    try:
        Path(response_path).write_text(
            json.dumps(response, ensure_ascii=False, default=str),
            encoding="utf-8",
        )
    except OSError:
        return 1
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(
            "usage: geometry_check_worker request.json response.json"
        )
    raise SystemExit(main(sys.argv[1], sys.argv[2]))