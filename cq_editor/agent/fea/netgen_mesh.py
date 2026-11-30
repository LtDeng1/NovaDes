# -*- coding: utf-8 -*-
"""Run netgen out of process and turn its arrays into a volume mesh."""
from __future__ import annotations

import importlib.util
import os
import pickle
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from .c3d10 import straighten_inverted
from .faces import FaceTarget

INSTALL_HINT = (
    "完整零件 FEA 需要 netgen：安装 `netgen-mesher>=6.2.2607,<7` "
    "（Windows/macOS/Linux x86_64 有 wheel），或设置 NOVADES_NETGEN_PYTHON。"
)
MESH_TIMEOUT_S = 900.0


class MeshError(Exception):
    """Meshing failed; the message is user-facing."""


@dataclass
class VolumeMesh:
    nodes: Any
    tets: Any
    boundary: Any
    boundary_face: Any
    faces: dict[int, FaceTarget]
    max_h: float
    diagonal: float
    seconds: float
    straightened: int = 0
    domains: int = 1
    part_of: Any = None
    part_names: tuple[str, ...] = field(default_factory=tuple)

    @property
    def node_count(self) -> int:
        return int(len(self.nodes))

    @property
    def element_count(self) -> int:
        return int(len(self.tets))

    def face_ref(self, face_id: int) -> str:
        target = self.faces.get(int(face_id))
        return target.ref if target else ""


def netgen_available() -> bool:
    return importlib.util.find_spec("netgen") is not None


def require_netgen() -> None:
    if not netgen_available():
        raise MeshError(INSTALL_HINT)


def _python_executable() -> str:
    override = os.environ.get("NOVADES_NETGEN_PYTHON", "").strip()
    if override:
        return override
    if getattr(sys, "frozen", False):
        raise MeshError(
            "打包版需要设置 NOVADES_NETGEN_PYTHON 指向带 netgen 的 Python，"
            "或使用源码版运行完整 FEA。"
        )
    return sys.executable or "python"


def _write_brep(shape: Any, path: Path) -> None:
    from OCP.BRepTools import BRepTools

    if not BRepTools.Write_s(shape.wrapped, str(path)):
        raise MeshError("无法写入网格器读取的 BREP：{}".format(path))


def _run_child(job: dict, timeout: float) -> dict:
    worker = Path(__file__).resolve().with_name("netgen_worker.py")
    if not worker.is_file():
        raise MeshError("找不到 netgen 子进程脚本：{}".format(worker))
    with tempfile.TemporaryDirectory(prefix="novades-fea-") as tmp:
        job_path = Path(tmp) / "job.pickle"
        result_path = Path(tmp) / "result.pickle"
        job_path.write_bytes(pickle.dumps(job))
        env = dict(os.environ)
        # The worker imports only the standard library, numpy and netgen;
        # running its file directly keeps a frozen NovaDes independent of a
        # separate cq_editor installation in the chosen Python.
        env.pop("PYTHONPATH", None)
        env["PYTHONIOENCODING"] = "utf-8"
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        command = [
            _python_executable(),
            str(worker),
            str(job_path),
            str(result_path),
        ]
        try:
            process = subprocess.run(
                command,
                cwd=tmp,
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=max(1.0, float(timeout)),
                creationflags=flags,
            )
        except subprocess.TimeoutExpired as exc:
            raise MeshError("netgen 网格超过 {:.0f} 秒，已终止".format(timeout)) from exc
        except OSError as exc:
            raise MeshError("无法启动 netgen 网格进程：{}".format(exc)) from exc
        if not result_path.is_file():
            tail = (process.stderr or process.stdout or "").strip().splitlines()[-12:]
            raise MeshError(
                "netgen 网格进程退出（{}）且没有写结果{}".format(
                    process.returncode,
                    "\n" + "\n".join(tail) if tail else "",
                )
            )
        found = pickle.loads(result_path.read_bytes())
    if "error" in found:
        raise MeshError(found["error"])
    return found


def mesh_part(
    shape: Any,
    faces: Iterable[FaceTarget],
    max_h: float,
    *,
    timeout: float = MESH_TIMEOUT_S,
) -> VolumeMesh:
    """Meshes one closed solid, keeping netgen's boundary triangles and face ids."""
    import numpy as np

    require_netgen()
    face_list = list(faces)
    if not face_list:
        raise MeshError("模型没有可用的面")
    diagonal = float(shape.bounding_box().diagonal)
    if not diagonal > 0:
        raise MeshError("模型没有体积，无法划分网格")
    job = {
        "faces": [
            {
                "id": item.id,
                "ref": item.ref,
                "index": 0,
                "area": item.area,
                "center": list(item.center),
            }
            for item in face_list
        ],
        "diagonal": diagonal,
        "max_h": float(max_h),
    }
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="novades-fea-") as tmp:
        brep = Path(tmp) / "part.brep"
        _write_brep(shape, brep)
        job["brep"] = str(brep)
        found = _run_child(job, timeout)
    coordinates = np.asarray(found["coordinates"], dtype=float).copy()
    e3 = found["e3"]
    e2 = found["e2"]
    tets = np.ascontiguousarray(e3["nodes"][:, :10].astype(np.int64) - 1)
    boundary = np.ascontiguousarray(e2["nodes"][:, :6].astype(np.int64) - 1)
    mapping = {int(key): int(value) for key, value in found["mapping"].items()}
    boundary_face = np.asarray(
        [mapping.get(int(index) - 1, -1) for index in e2["index"]],
        dtype=np.int64,
    )
    if (boundary_face < 0).any():
        raise MeshError("网格器的边界三角形有未匹配的面")
    straightened = straighten_inverted(coordinates, tets)
    return VolumeMesh(
        nodes=coordinates,
        tets=tets,
        boundary=boundary,
        boundary_face=boundary_face,
        faces={item.id: item for item in face_list},
        max_h=float(max_h),
        diagonal=diagonal,
        seconds=time.perf_counter() - started,
        straightened=straightened,
        domains=int(found.get("domains") or 1),
    )


__all__ = [
    "INSTALL_HINT",
    "MESH_TIMEOUT_S",
    "MeshError",
    "VolumeMesh",
    "mesh_part",
    "netgen_available",
    "require_netgen",
]