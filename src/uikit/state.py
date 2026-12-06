"""Persist window geometry, splitter positions, header layouts and small values (QSettings, INI)."""

from pathlib import Path
from typing import Any

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QHeaderView, QSplitter, QWidget


class WindowState:
    """Thin, explicit wrapper over an INI QSettings file."""

    def __init__(self, path: Path | str) -> None:
        self.settings = QSettings(str(path), QSettings.Format.IniFormat)

    def restore_window(
        self,
        window: QWidget,
        key: str = "window/geometry",
        default_size: tuple[int, int] = (1280, 780),
    ) -> bool:
        """Restore geometry; resize to default_size when nothing is stored."""
        geo = self.settings.value(key)
        if geo is not None and window.restoreGeometry(geo):
            return True
        window.resize(*default_size)
        return False

    def save_window(self, window: QWidget, key: str = "window/geometry") -> None:
        """Store geometry."""
        self.settings.setValue(key, window.saveGeometry())

    def restore_splitter(self, splitter: QSplitter, key: str) -> bool:
        """Restore splitter sizes."""
        st = self.settings.value(key)
        return st is not None and splitter.restoreState(st)

    def save_splitter(self, splitter: QSplitter, key: str) -> None:
        """Store splitter sizes."""
        self.settings.setValue(key, splitter.saveState())

    def restore_header(self, header: QHeaderView, key: str) -> bool:
        """Restore column widths/order/sort. False when nothing (valid) was stored."""
        st = self.settings.value(key)
        return st is not None and header.restoreState(st)

    def save_header(self, header: QHeaderView, key: str) -> None:
        """Store column widths/order/sort."""
        self.settings.setValue(key, header.saveState())

    def value(self, key: str, default: Any = None, type_: type | None = None) -> Any:
        """Read a stored value."""
        if type_ is None:
            return self.settings.value(key, default)
        return self.settings.value(key, default, type=type_)

    def set_value(self, key: str, value: Any) -> None:
        """Store a value."""
        self.settings.setValue(key, value)

    def sync(self) -> None:
        """Flush to disk."""
        self.settings.sync()
