# -*- coding: utf-8 -*-
"""Post-processing: frames.csv and the energy history into checks/findings.

The solver writes results under <case base name>/: a frame index
(frames.csv, schema=1), legacy ASCII VTK frames and whitespace-separated
history logs.  VTK text precision is limited, so numeric judgement uses the
full-precision energy history, not the animation files.
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

FRAMES_HEADER = (
    "run_id", "segment_id", "step", "physical_time",
    "stage_id", "process_id", "file", "particles",
)


def read_frames(path: str | Path) -> list[dict[str, Any]]:
    """Reads the frame index; Fortran E+000 floats parse with float()."""
    target = Path(path)
    if not target.is_file():
        return []
    rows: list[dict[str, Any]] = []
    with target.open(encoding="utf-8", errors="replace", newline="") as handle:
        lines = [line for line in handle if not line.lstrip().startswith("#")]
    if not lines:
        return []
    reader = csv.DictReader(lines)
    for raw in reader:
        try:
            rows.append(
                {
                    "step": int(raw["step"]),
                    "physical_time": float(raw["physical_time"]),
                    "file": str(raw["file"]).strip(),
                    "particles": int(raw["particles"]),
                    "segment_id": int(raw.get("segment_id") or 0),
                }
            )
        except (KeyError, TypeError, ValueError):
            continue
    return rows


def read_energy(path: str | Path) -> dict[str, Any]:
    """Energy history summary with a scale-relative conservation drift.

    ``total_energy`` can sit near zero when the potential-energy reference
    cancels the kinetic/internal terms (e.g. a body centred on the gravity
    origin), so a drift relative to the *first* total alone divides by ~0
    and reports a spurious 100%.  The drift is instead the worst deviation
    of total energy from its initial value, relative to the largest active
    energy component over the run -- a meaningful conservation error even
    when the conserved total is ~0.  A wholly static run (scale ~ 0) has no
    measurable drift (None).
    """
    target = Path(path)
    empty = {"found": False, "rows": 0}
    if not target.is_file():
        return empty
    lines = [
        line.split()
        for line in target.read_text(encoding="utf-8", errors="replace").splitlines()
        if line.strip()
    ]
    if len(lines) < 2:
        return empty
    header = lines[0]
    index = {name: position for position, name in enumerate(header)}
    try:
        total_col = index["total_energy"]
        active_col = index["active_particles"]
        time_col = index["time"]
    except KeyError:
        return empty
    component_cols = [
        index[name]
        for name in ("kinetic_energy", "internal_energy", "potential_energy")
        if name in index
    ]

    def row_values(tokens: list[str]) -> dict[str, float] | None:
        try:
            return {
                "total": float(tokens[total_col]),
                "active": float(tokens[active_col]),
                "time": float(tokens[time_col]),
            }
        except (IndexError, ValueError):
            return None

    first = row_values(lines[1])
    last = row_values(lines[-1])
    if first is None or last is None:
        return empty
    scale = 0.0
    max_deviation = 0.0
    for tokens in lines[1:]:
        try:
            total = float(tokens[total_col])
        except (IndexError, ValueError):
            continue
        max_deviation = max(max_deviation, abs(total - first["total"]))
        scale = max(scale, abs(total))
        for col in component_cols:
            try:
                scale = max(scale, abs(float(tokens[col])))
            except (IndexError, ValueError):
                continue
    drift = None
    if scale > 1e-30:
        drift = max_deviation / scale * 100.0
    return {
        "found": True,
        "rows": len(lines) - 1,
        "first": first,
        "last": last,
        "energy_scale": scale,
        "max_total_deviation": max_deviation,
        "drift_pct": drift,
    }


def check_record(
    kind: str, label: str, value: float, limit: float
) -> dict[str, Any]:
    ratio = value / limit if limit > 0 else 0.0
    status = "passes" if ratio <= 0.9 else "close" if ratio <= 1.0 else "fails"
    return {
        "kind": kind,
        "label": label,
        "value": round(float(value), 6),
        "limit": round(float(limit), 6),
        "ratio": round(float(ratio), 6),
        "status": status,
    }


def _check_limits(checks: Any) -> dict[str, float]:
    limits = {"energy_drift": 2.0}
    for item in checks or ():
        if isinstance(item, dict) and item.get("kind") in limits:
            try:
                limit = float(item.get("limit_pct", limits[item["kind"]]))
            except (TypeError, ValueError):
                continue
            if limit > 0:
                limits[item["kind"]] = limit
    return limits


def build_summary(
    case_dir: str | Path,
    case_name: str = "case",
    checks: Any = None,
) -> dict[str, Any]:
    """Frames + energy history -> structured summary, checks and findings."""
    directory = Path(case_dir)
    frames = read_frames(directory / "frames.csv")
    energy = read_energy(directory / "{}_energy_history.log".format(case_name))
    limits = _check_limits(checks)
    records: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []

    if frames:
        # Existence check, not a ratio: one or more frames is a pass.
        records.append(
            {
                "kind": "frames",
                "label": "存在输出帧",
                "value": len(frames),
                "limit": 1,
                "status": "passes",
            }
        )
    else:
        findings.append(
            {"severity": "error", "code": "no_frames",
             "message": "没有输出帧（frames.csv 缺失或为空）"}
        )
    if energy["found"]:
        drift = energy.get("drift_pct")
        if drift is not None:
            records.append(
                check_record("energy_drift", "总能量漂移 %", drift, limits["energy_drift"])
            )
        if energy["first"]["active"] != energy["last"]["active"]:
            findings.append(
                {"severity": "warning", "code": "particle_count_changed",
                 "message": "活跃粒子数从 {:.0f} 变为 {:.0f}（侵蚀或删除）".format(
                     energy["first"]["active"], energy["last"]["active"]
                 )}
            )
    else:
        findings.append(
            {"severity": "error", "code": "no_energy_history",
             "message": "能量历史日志缺失，无法判断能量守恒"}
        )
    for record in records:
        if record["status"] == "fails":
            findings.append(
                {"severity": "error", "code": record["kind"] + "_exceeded",
                 "message": "{} 为 {:.6g}，超过限值 {:.6g}".format(
                     record["label"], record["value"], record["limit"]
                 )}
            )
        elif record["status"] == "close":
            findings.append(
                {"severity": "warning", "code": record["kind"] + "_close",
                 "message": "{} 接近限值（{:.6g} / {:.6g}）".format(
                     record["label"], record["value"], record["limit"]
                 )}
            )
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


__all__ = ["FRAMES_HEADER", "build_summary", "check_record", "read_energy", "read_frames"]