"""Start the GUI."""

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from msc_scanner.ui.window import ScannerWindow
from uikit import theme


def run_gui(folder: Path | None = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("My Summer Car scanner")
    theme.apply_app_theme(app)
    win = ScannerWindow(folder)
    win.show()
    return app.exec()
