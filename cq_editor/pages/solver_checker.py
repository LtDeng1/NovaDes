# -*- coding: utf-8 -*-
"""Background solver check for the 「导入本地求解器」 wizard.

``check_solver`` may start WSL, which can take seconds; the wizard runs it
here so the dialog stays responsive, same as the model settings' connection
test.
"""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal

from ..plugins.solver_check import check_solver


class SolverChecker(QObject):
    """Runs ``check_solver(kind, fields)`` off the UI thread."""

    finished = Signal(dict)

    def start(self, kind: str, fields: dict) -> None:
        # The thread gets its own copies: the user may keep typing, and a
        # second check may start, while this one is still running.
        frozen = (kind, dict(fields))

        def run():
            # check_solver never raises; it reports.
            result = check_solver(*frozen)
            try:
                self.finished.emit(result)
            except RuntimeError:
                # The dialog was closed while the check was still running,
                # so the C++ object behind the signal is already gone.
                pass

        threading.Thread(target=run, name="novades-solver-check", daemon=True).start()


__all__ = ["SolverChecker"]
