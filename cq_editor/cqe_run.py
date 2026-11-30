import os, sys, asyncio

os.environ.setdefault("QT_API", "pyside6")
os.environ.setdefault("QT_LIB", "PySide6")

if "CASROOT" in os.environ:
    del os.environ["CASROOT"]

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from cq_editor.__main__ import main

if __name__ == "__main__":
    main()
