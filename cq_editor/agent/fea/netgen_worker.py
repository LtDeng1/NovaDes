# -*- coding: utf-8 -*-
"""Child process: read a BREP with netgen, mesh it, return arrays.

This module imports netgen only.  netgen's bundled OpenCascade and NovaDes's
OCP are different builds, so the parent never imports both in one process.
"""
from __future__ import annotations

import pickle
import sys
import traceback
from pathlib import Path


def _match_faces(fingerprints, ng_faces, diagonal: float):
    import numpy as np

    ng = [
        (
            float(face.mass),
            np.array([face.center.x, face.center.y, face.center.z], dtype=float),
        )
        for face in ng_faces
    ]
    if len(ng) != len(fingerprints):
        raise RuntimeError(
            "网格器看到 {} 个面，模型有 {} 个；BREP 与模型不一致".format(
                len(ng), len(fingerprints)
            )
        )
    area_tol = 1e-4
    centre_tol = 1e-4 * max(float(diagonal), 1.0)
    mapping: dict[int, int] = {}
    unresolved = []
    used: set[int] = set()
    for fingerprint in fingerprints:
        index = int(fingerprint["index"]) - 1
        area = float(fingerprint["area"])
        centre = np.asarray(fingerprint["center"], dtype=float)
        if 0 <= index < len(ng) and index not in used:
            ng_area, ng_centre = ng[index]
            if (
                abs(ng_area - area) <= area_tol * max(area, 1.0)
                and np.linalg.norm(ng_centre - centre) <= centre_tol
            ):
                mapping[index] = int(fingerprint["id"])
                used.add(index)
                continue
        unresolved.append(fingerprint)
    for fingerprint in unresolved:
        area = float(fingerprint["area"])
        centre = np.asarray(fingerprint["center"], dtype=float)
        candidates = [
            i
            for i in range(len(ng))
            if i not in used
            and abs(ng[i][0] - area) <= area_tol * max(area, 1.0)
            and np.linalg.norm(ng[i][1] - centre) <= centre_tol
        ]
        if len(candidates) != 1:
            raise RuntimeError(
                "面 {}（面积 {:.4g} mm^2，中心 {}）在网格器中有 {} 个匹配；"
                "无法可靠地把载荷/约束放到该面".format(
                    fingerprint.get("ref"),
                    area,
                    tuple(round(float(v), 3) for v in centre),
                    len(candidates),
                )
            )
        index = candidates[0]
        mapping[index] = int(fingerprint["id"])
        used.add(index)
    if len(mapping) != len(ng):
        raise RuntimeError("网格器中存在未匹配的面")
    return mapping


def _mesh(job: dict) -> dict:
    import netgen.meshing as ngmesh
    import netgen.occ as ngocc
    import numpy as np

    try:
        ngmesh.SetMessageImportance(0)
    except Exception:  # noqa: BLE001 - older builds do not expose it
        pass
    geometry = ngocc.OCCGeometry(job["brep"])
    mapping = _match_faces(job["faces"], list(geometry.faces), job["diagonal"])
    mesh = geometry.GenerateMesh(
        maxh=float(job["max_h"],),
        curvaturesafety=1.5,
        grading=0.5,
    )
    mesh.SecondOrder()
    e3 = mesh.Elements3D().NumPy().copy()
    e2 = mesh.Elements2D().NumPy().copy()
    if len(e3) == 0:
        raise RuntimeError("网格器没有生成体单元；模型是否为闭合实体？")
    if e3["nodes"].shape[1] < 10 or not (e3["nodes"][:, :10] > 0).all():
        raise RuntimeError("网格器没有生成 10 节点四面体")
    return {
        "mapping": mapping,
        "coordinates": np.array(mesh.Coordinates(), dtype=float, copy=True),
        "e3": e3,
        "e2": e2,
        "domains": int(mesh.GetNDomains()) if hasattr(mesh, "GetNDomains") else 1,
    }


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        return 2
    job_path, result_path = Path(argv[0]), Path(argv[1])
    job = pickle.loads(job_path.read_bytes())
    try:
        found = _mesh(job)
    except Exception as error:  # noqa: BLE001 - the parent prints this
        found = {
            "error": "{}: {}".format(type(error).__name__, error),
            "traceback": traceback.format_exc(),
        }
    result_path.write_bytes(pickle.dumps(found))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))