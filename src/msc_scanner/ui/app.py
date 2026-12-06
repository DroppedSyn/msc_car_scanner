"""Start the GUI."""

import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from msc_scanner.ui.window import ScannerWindow
from uikit import theme

ICON = Path(__file__).resolve().parents[1] / "assets" / "icon.svg"


def app_icon() -> QIcon:
    return QIcon(str(ICON))


def run_gui(folder: Path | None = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("My Summer Car scanner")
    app.setDesktopFileName("msc-scanner")  # matches the .desktop entry (taskbar icon on Wayland)
    app.setWindowIcon(app_icon())
    theme.apply_app_theme(app)
    win = ScannerWindow(folder)
    win.setWindowIcon(app_icon())
    win.show()
    return app.exec()
