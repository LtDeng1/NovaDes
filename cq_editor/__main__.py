import os
import sys
import argparse

from PySide6.QtWidgets import QApplication

NAME = "NovaDes"

# Reorder QT_QPA_PLATFORM so Qt reaches a Wayland plugin only after everything
# else has failed to load, defaulting to xcb. OCCT does not yet support Wayland.
if sys.platform == "linux":
    # Desktops such as COSMIC export QT_QPA_PLATFORM="wayland;xcb" session-wide,
    # we want to respect this config as far as possible, without using wayland.
    plugins = (os.environ.get("QT_QPA_PLATFORM") or "xcb").split(";")
    os.environ["QT_QPA_PLATFORM"] = ";".join(
        sorted(plugins, key=lambda plugin: plugin.startswith("wayland"))
    )

# Windows groups taskbar buttons by AppUserModelID. Set it before the first
# window exists, or Explorer may keep the python.exe icon on the button. Bump
# the string if Explorer's cached icon for the old id keeps coming back.
if sys.platform == "win32":
    import ctypes

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
        "NovaDes.Desktop"
    )

# need to initialize QApp here, otherwise svg icons do not work on windows
app = QApplication.instance()
if app is None:
    app = QApplication(sys.argv, applicationName=NAME)

if sys.platform == "win32":
    from PySide6.QtGui import QFontDatabase, QFont
    for font_file in ["C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhbd.ttc"]:
        if os.path.exists(font_file):
            QFontDatabase.addApplicationFont(font_file)
    app.setFont(QFont("Microsoft YaHei", 9))

from .icons import icon

app.setWindowIcon(icon("app"))

from .main_window import MainWindow


def main():

    parser = argparse.ArgumentParser(description=NAME)
    parser.add_argument("filename", nargs="?", default=None)

    args = parser.parse_args(app.arguments()[1:])

    exit_code = 0
    try:
        win = MainWindow(filename=args.filename if args.filename else None)
        win.show()
        # Re-apply once the native window exists, so Explorer refreshes the
        # taskbar button instead of reusing its cached generic icon.
        win.setWindowIcon(icon("app"))
        app.exec_()
    except Exception as e:
        import traceback

        traceback.print_exc()
        exit_code = 1
    finally:
        # PySide6 can crash while destroying dynamically created qtawesome
        # icons after QApplication is gone. All state was saved in closeEvent,
        # so bypass the faulty interpreter teardown instead of crashing on quit.
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        finally:
            os._exit(exit_code)


if __name__ == "__main__":

    main()
