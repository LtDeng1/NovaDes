# -*- coding: utf-8 -*-
"""Isolated script runner for the CAD agent.

Executed as ``python -m cq_editor.agent.cad_worker request.json response.json``
in a child process, mirroring the Debugger's injection rules (``show_object``,
``show``, ``debug``, ``rand_color``, ``log``, ``bd``/``build123d`` names, seed,
script directory on ``sys.path``).  Geometry is exported as BREP so the parent
only imports shapes and updates the viewport.

A watchdog thread polls ``cancel_path``; when the parent requests a stop the
worker writes a cancelled manifest and exits without touching the UI.
"""
from __future__ import annotations

import json
import linecache
import os
import sys
import threading
import time
import traceback
from contextlib import suppress
from pathlib import Path
from random import seed
from types import ModuleType

import build123d as bd

from .script_env import RANDOM_SEED, inject_cad_namespace, rand_color

DUMMY_FILE = "<novades-string>"
_RANDOM_SEED = RANDOM_SEED
_MAX_OBJECTS = 2_000
_MAX_LOCALS = 100
_MAX_LOCAL_CHARS = 200


def _write(path: str | Path, payload: dict) -> None:
    target = Path(path)
    temp = target.with_suffix(target.suffix + ".tmp")
    try:
        temp.write_text(
            json.dumps(payload, ensure_ascii=False, default=str), encoding="utf-8"
        )
        os.replace(temp, target)
    except OSError:
        pass


def _watch_cancel(done: threading.Event, cancel_path: Path, response_path: str) -> None:
    while not done.wait(0.05):
        if cancel_path.is_file():
            _write(
                response_path,
                {
                    "ok": False,
                    "cancelled": True,
                    "duration_ms": 0,
                    "error": {
                        "type": "Cancelled",
                        "message": "用户已停止脚本执行。",
                        "line": 0,
                        "text": "",
                        "traceback": "",
                    },
                },
            )
            os._exit(0)


_rand_color = rand_color


def _inject(module: ModuleType, drawn: dict) -> set[str]:
    def _on_show(obj, name, opts):
        drawn[str(name)[:200]] = (obj, opts)

    return inject_cad_namespace(module.__dict__, on_show=_on_show, bd_mod=bd)


def _shape_of(value):
    if isinstance(value, bd.Builder):
        inner = (
            value._output_obj()
            or getattr(value, "part", None)
            or getattr(value, "sketch", None)
            or getattr(value, "line", None)
        )
        return _shape_of(inner)
    if isinstance(value, bd.Shape):
        return value
    if isinstance(value, (list, tuple)):
        shapes = [_shape_of(item) for item in value]
        shapes = [shape for shape in shapes if shape is not None]
        if shapes:
            try:
                return bd.Compound(shapes)
            except Exception:  # noqa: BLE001 - not every sequence is a compound
                return None
    return None


def _fallback(module: ModuleType, injected: set[str]) -> dict:
    drawn = {}
    for name, value in module.__dict__.items():
        if name.startswith("__") or name in injected:
            continue
        shape = _shape_of(value)
        if shape is not None:
            drawn[name[:200]] = (shape, {})
    return drawn


def _export(drawn: dict, objects_dir: Path) -> list[dict]:
    exported = []
    for index, (name, (value, options)) in enumerate(drawn.items()):
        if index >= _MAX_OBJECTS:
            break
        shape = _shape_of(value)
        entry = {"name": name, "options": options}
        if shape is None:
            entry["error"] = "对象不是可显示的 build123d 形状。"
            exported.append(entry)
            continue
        target = objects_dir / "{:04d}.brep".format(index)
        try:
            bd.export_brep(shape, str(target))
            entry["brep"] = str(target)
        except Exception as exc:  # noqa: BLE001 - report per object
            entry["error"] = "BREP 导出失败：{}".format(exc)
        exported.append(entry)
    return exported


def _locals_view(module: ModuleType, injected: set[str]) -> dict[str, str]:
    view = {}
    for name, value in module.__dict__.items():
        if name.startswith("__") or name in injected:
            continue
        if len(view) >= _MAX_LOCALS:
            break
        try:
            view[name[:100]] = repr(value)[:_MAX_LOCAL_CHARS]
        except Exception:  # noqa: BLE001 - repr is best-effort
            view[name[:100]] = "<无法显示>"
    return view


def _user_frame(exc: BaseException) -> tuple[int, str]:
    line, text = 0, ""
    for frame in traceback.extract_tb(exc.__traceback__):
        if DUMMY_FILE in frame.filename:
            line = frame.lineno or 0
            text = (frame.line or "").strip()
    if isinstance(exc, SyntaxError):
        line = exc.lineno or line
        text = (exc.text or text).strip()
    return line, text


def _error_payload(exc: BaseException) -> dict:
    line, text = _user_frame(exc)
    message = str(exc)
    if isinstance(exc, SyntaxError):
        message = exc.msg or message
    return {
        "type": type(exc).__name__,
        "message": message,
        "line": line,
        "text": text,
        "traceback": "".join(
            traceback.format_exception(type(exc), exc, exc.__traceback__)
        )[-20_000:],
    }


def _execute(request: dict) -> dict:
    code = str(request.get("code") or "")
    filename = request.get("filename") or ""
    workspace = request.get("workspace") or ""
    directory = (
        Path(filename).expanduser().resolve().parent
        if filename
        else Path(workspace).expanduser().resolve()
    )
    if directory.is_dir():
        sys.path.insert(0, str(directory))
        os.chdir(directory)

    module = ModuleType("__cq_main__")
    if filename:
        module.__dict__["__file__"] = str(Path(filename).expanduser().resolve())
    # Make traceback.extract_tb() able to show the offending source line.
    linecache.cache[DUMMY_FILE] = (
        len(code),
        None,
        code.splitlines(True),
        DUMMY_FILE,
    )
    compiled = compile(code, DUMMY_FILE, "exec")
    seed(_RANDOM_SEED)

    drawn: dict = {}
    injected = _inject(module, drawn)
    exec(compiled, module.__dict__, module.__dict__)
    for name in injected:
        module.__dict__.pop(name, None)
    if not drawn:
        drawn = _fallback(module, injected)

    objects_dir = Path(request["objects_dir"])
    objects_dir.mkdir(parents=True, exist_ok=True)
    return {
        "objects": _export(drawn, objects_dir),
        "objects_truncated": len(drawn) > _MAX_OBJECTS,
        "locals": _locals_view(module, injected),
    }


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) < 2:
        print("usage: cad_worker REQUEST.json RESPONSE.json", file=sys.stderr)
        return 2
    request_path, response_path = args[0], args[1]
    try:
        request = json.loads(Path(request_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        _write(response_path, {"ok": False, "error": {"type": "WorkerError", "message": str(exc)}})
        return 1

    done = threading.Event()
    cancel_path = request.get("cancel_path")
    if cancel_path:
        threading.Thread(
            target=_watch_cancel,
            args=(done, Path(cancel_path), response_path),
            name="novades-cad-cancel",
            daemon=True,
        ).start()

    started = time.perf_counter()
    try:
        result = _execute(request)
        result["ok"] = True
    except SystemExit as exc:
        result = {"ok": False, "error": _error_payload(exc)}
    except BaseException as exc:  # noqa: BLE001 - the manifest is the boundary
        result = {"ok": False, "error": _error_payload(exc)}
    finally:
        done.set()
    result["duration_ms"] = int((time.perf_counter() - started) * 1000)
    _write(response_path, result)
    return 0


if __name__ == "__main__":
    sys.exit(main())