# -*- coding: utf-8 -*-
"""Post-processing for the MPI backend's distributed output.

The MPI solver writes into <case base name>/ a frames.csv whose aggregate
rows (process_id=-1) point at parallel ``s<seg>output_<frame>.pvtu`` files,
plus a per-segment ``s<seg>mpi_energy.csv`` (step,time,mass,px,py,pz,kinetic,
internal,total).  Unlike the serial history this energy log has no potential
term and no active-particle count, so the drift is measured over kinetic +
internal + total only; a gravity-driven case therefore shows apparent drift
because potential energy is not bookkept here.  The latest segment is used
(a restart appends a new segment).
"""
from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

from .post import check_record

_SEGMENT = re.compile(r"^s(\d+)mpi_energy\.csv$")


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", errors="replace", newline="") as handle:
        lines = [line for line in handle if not line.lstrip().startswith("#")]
    if not lines:
        return []
    return list(csv.DictReader(lines))


def read_mpi_frames(directory: str | Path) -> list[dict[str, Any]]:
    """Aggregate (process_id=-1) frames of the latest segment."""
    rows = _rows(Path(directory) / "frames.csv")
    aggregate = []
    for raw in rows:
        try:
            if int(raw["process_id"]) != -1:
                continue
            aggregate.append({
                "step": int(raw["step"]),
                "physical_time": float(raw["physical_time"]),
                "file": str(raw["file"]).strip(),
                "particles": int(raw["particles"]),
                "segment_id": int(raw.get("segment_id") or 0),
            })
        except (KeyError, TypeError, ValueError):
            continue
    if not aggregate:
        return []
    latest = max(item["segment_id"] for item in aggregate)
    return [item for item in aggregate if item["segment_id"] == latest]


def _latest_energy_file(directory: Path) -> Path | None:
    best = None
    best_seg = -1
    for path in directory.glob("*mpi_energy.csv"):
        found = _SEGMENT.match(path.name)
        if not found:
            continue
        seg = int(found.group(1))
        if seg > best_seg:
            best_seg, best = seg, path
    return best


def read_mpi_energy(directory: str | Path) -> dict[str, Any]:
    """Scale-relative conservation drift over the MPI energy log."""
    empty = {"found": False, "rows": 0}
    path = _latest_energy_file(Path(directory))
    if path is None:
        return empty
    rows = _rows(path)
    if len(rows) < 1:
        return empty

    def values(raw: dict[str, str]) -> dict[str, float] | None:
        try:
            return {
                "total": float(raw["total"]),
                "kinetic": float(raw["kinetic"]),
                "internal": float(raw["internal"]),
                "time": float(raw["time"]),
            }
        except (KeyError, TypeError, ValueError):
            return None

    parsed = [values(raw) for raw in rows]
    parsed = [item for item in parsed if item is not None]
    if not parsed:
        return empty
    first, last = parsed[0], parsed[-1]
    scale = 0.0
    max_deviation = 0.0
    for item in parsed:
        max_deviation = max(max_deviation, abs(item["total"] - first["total"]))
        scale = max(scale, abs(item["total"]), abs(item["kinetic"]), abs(item["internal"]))
    drift = max_deviation / scale * 100.0 if scale > 1e-30 else None
    return {
        "found": True,
        "rows": len(parsed),
        "first": {"total": first["total"], "time": first["time"]},
        "last": {"total": last["total"], "time": last["time"]},
        "energy_scale": scale,
        "max_total_deviation": max_deviation,
        "drift_pct": drift,
        "potential_energy_bookkept": False,
    }


def build_summary_mpi(
    case_dir: str | Path, case_name: str = "case", checks: Any = None
) -> dict[str, Any]:
    """MPI frames + energy -> summary, checks and findings (serial shape).

    ``case_dir`` is the solver output directory (``<case>/<name>``), matching
    :func:`post.build_summary`; ``case_name`` is kept for signature parity.
    """
    directory = Path(case_dir)
    frames = read_mpi_frames(directory)
    energy = read_mpi_energy(directory)
    limits = {"energy_drift": 2.0}
    for item in checks or ():
        if isinstance(item, dict) and item.get("kind") == "energy_drift":
            try:
                limit = float(item.get("limit_pct", 2.0))
            except (TypeError, ValueError):
                continue
            if limit > 0:
                limits["energy_drift"] = limit
    records: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    if frames:
        records.append({"kind": "frames", "label": "存在输出帧",
                        "value": len(frames), "limit": 1, "status": "passes"})
    else:
        findings.append({"severity": "error", "code": "no_frames",
                         "message": "没有 MPI 输出帧（frames.csv 缺失或无聚合行）"})
    if energy["found"]:
        drift = energy.get("drift_pct")
        if drift is not None:
            records.append(check_record("energy_drift", "总能量漂移 %", drift, limits["energy_drift"]))
        findings.append({"severity": "info", "code": "mpi_energy_no_potential",
                         "message": "MPI 能量日志不含势能项；重力驱动的算例漂移会偏大。"})
    else:
        findings.append({"severity": "error", "code": "no_energy_history",
                         "message": "MPI 能量日志缺失，无法判断能量守恒"})
    for record in records:
        if record["status"] == "fails":
            findings.append({"severity": "error", "code": record["kind"] + "_exceeded",
                             "message": "{} 为 {:.6g}，超过限值 {:.6g}".format(
                                 record["label"], record["value"], record["limit"])})
        elif record["status"] == "close":
            findings.append({"severity": "warning", "code": record["kind"] + "_close",
                             "message": "{} 接近限值（{:.6g} / {:.6g}）".format(
                                 record["label"], record["value"], record["limit"])})
    return {
        "frames": {
            "count": len(frames),
            "first_time": frames[0]["physical_time"] if frames else None,
            "last_time": frames[-1]["physical_time"] if frames else None,
            "particles": frames[-1]["particles"] if frames else None,
            "first_file": frames[0]["file"] if frames else "",
            "last_file": frames[-1]["file"] if frames else "",
        },
        "energy": energy,
        "checks": records,
        "findings": findings,
    }


__all__ = ["build_summary_mpi", "read_mpi_energy", "read_mpi_frames"]