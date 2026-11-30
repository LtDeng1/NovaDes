"""Verify the packaged CAD and geometry worker entry points."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

from cq_editor.agent.worker_entry import CAD_WORKER, GEOMETRY_WORKER


def _request(command, module, payload, folder):
    request = folder / "request.json"
    response = folder / "response.json"
    request.write_text(json.dumps(payload), encoding="utf-8")
    response.unlink(missing_ok=True)
    subprocess.run(
        [*command, "--novades-worker", module, str(request), str(response)],
        check=True, timeout=120,
        env={**os.environ, "PYINSTALLER_SUPPRESS_SPLASH": "1"},
    )
    result = json.loads(response.read_text(encoding="utf-8"))
    if not result["ok"]:
        raise RuntimeError(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="+")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="novades-frozen-smoke-") as directory:
        folder = Path(directory)
        output = _request(args.command, CAD_WORKER, {
            "code": "from build123d import Box\nshow_object(Box(10,20,30), name='box')",
            "workspace": directory,
            "objects_dir": str(folder / "objects"),
        }, folder)
        objects = output["objects"]
        if len(objects) != 1 or not Path(objects[0]["brep"]).is_file():
            raise RuntimeError(output)
        checked = _request(args.command, GEOMETRY_WORKER, {
            "objects": objects, "checks": ["sound", "topology"],
        }, folder)
        if checked.get("has_findings") or len(checked["objects"]) != 1:
            raise RuntimeError(checked)
    print("CAD and geometry workers passed.")


if __name__ == "__main__":
    main()
