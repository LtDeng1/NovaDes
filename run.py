import os
import sys
import faulthandler

os.environ.setdefault("QT_API", "pyside6")
os.environ.setdefault("QT_LIB", "PySide6")

# PyInstaller with console=False sets sys.stdout/stderr to None on Windows
if sys.stdout is None:
    sys.stdout = open("nul", "w")
if sys.stderr is None:
    sys.stderr = open("nul", "w")

try:
    faulthandler.enable()
except Exception:
    pass

if __name__ == "__main__":
    from cq_editor.agent.worker_entry import dispatch

    worker_exit = dispatch(sys.argv[1:])
    if worker_exit is not None:
        raise SystemExit(worker_exit)
    from cq_editor.cqe_run import main

    main()
