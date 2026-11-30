# -*- coding: utf-8 -*-
"""Checkpoint discovery and restart-card rewriting for SPH cases.

Both backends restart through the same ``%start 1, interval, step`` card.
The serial solver saves ``<case>/<name><step:08d>.rst``; the MPI solver saves
sharded ``mpi_checkpoint_<step>.manifest`` (+ ``_rank_<r>.bin``) and reads them
back on restart (repartitioning if the rank count changed).  A restart reuses
the same case directory; only the %start data line changes.  Resuming from the
last checkpoint avoids re-committing an existing checkpoint generation.
"""
from __future__ import annotations

from pathlib import Path

from .common import SphError

# Default checkpoint save interval (steps).  Small enough that a cancelled
# or timed-out run loses little work, large enough to keep I/O negligible.
DEFAULT_CHECKPOINT_INTERVAL = 500
_MPI_PREFIX = "mpi_checkpoint_"


def _serial_checkpoint(output: Path, case_name: str) -> int | None:
    best = None
    for path in output.glob("*.rst"):
        stem = path.stem
        if not stem.startswith(case_name):
            continue
        suffix = stem[len(case_name):]
        if suffix.isdigit():
            step = int(suffix)
            best = step if best is None else max(best, step)
    return best


def _mpi_checkpoint(output: Path) -> int | None:
    best = None
    for path in output.glob(_MPI_PREFIX + "*.manifest"):
        suffix = path.stem[len(_MPI_PREFIX):]
        if suffix.isdigit():
            step = int(suffix)
            best = step if best is None else max(best, step)
    return best


def last_checkpoint(
    case_dir: str | Path, case_name: str, backend: str = "cpu"
) -> int | None:
    """Highest saved restart step in the case output dir, or None."""
    output = Path(case_dir) / case_name
    if not output.is_dir():
        return None
    if backend == "mpi":
        return _mpi_checkpoint(output)
    return _serial_checkpoint(output, case_name)


def last_mpi_checkpoint(case_dir: str | Path, case_name: str) -> int | None:
    """Highest committed MPI checkpoint step (manifest), or None."""
    return last_checkpoint(case_dir, case_name, backend="mpi")


def _rewrite_start(deck_path: Path, data_line: str) -> None:
    text = deck_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.strip() == "%start":
            if index + 1 >= len(lines):
                raise SphError("%start 卡缺少数据行")
            lines[index + 1] = data_line
            deck_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return
    raise SphError("算例缺少 %start 卡，无法续算")


def enable_checkpoints(
    case_dir: str | Path, case_name: str, interval: int
) -> None:
    """Sets a new run to save checkpoints every ``interval`` steps."""
    deck = Path(case_dir) / "input" / "{}.in".format(case_name)
    _rewrite_start(deck, "0, {}, 0".format(max(1, int(interval))))


def apply_restart(
    case_dir: str | Path, case_name: str, step: int, interval: int,
    backend: str = "cpu",
) -> int:
    """Rewrites %start to restart from ``step`` (auto-detect if step<=0)."""
    directory = Path(case_dir)
    kind = "mpi_checkpoint_*.manifest" if backend == "mpi" else "{}.rst".format(case_name)
    if step is None or int(step) <= 0:
        detected = last_checkpoint(directory, case_name, backend)
        if detected is None:
            raise SphError(
                "没有可用检查点（{}）；无法续算，请先正常运行保存检查点".format(kind)
            )
        step = detected
    step = int(step)
    if last_checkpoint(directory, case_name, backend) is None:
        raise SphError("没有可用检查点；无法续算")
    deck = directory / "input" / "{}.in".format(case_name)
    _rewrite_start(deck, "1, {}, {}".format(max(1, int(interval)), step))
    return step


__all__ = [
    "DEFAULT_CHECKPOINT_INTERVAL",
    "apply_restart",
    "enable_checkpoints",
    "last_checkpoint",
    "last_mpi_checkpoint",
]