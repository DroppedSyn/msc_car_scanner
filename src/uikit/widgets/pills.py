"""A row of mutually exclusive, rounded toggle buttons ('pills')."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QWidget

from uikit import theme


class PillGroup(QWidget):
    """Emits changed(key) when the user picks a pill."""

    changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(6)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self.buttons: dict[str, QPushButton] = {}

    def add(self, key: str, caption: str) -> QPushButton:
        """Append a pill. The first one added starts checked."""
        b = QPushButton(caption)
        b.setCheckable(True)
        b.setStyleSheet(theme.pill_css())
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        self._group.addButton(b)
        self.buttons[key] = b
        self._lay.addWidget(b)
        b.clicked.connect(lambda _checked=False, k=key: self.changed.emit(k))
        if len(self.buttons) == 1:
            b.setChecked(True)
        return b

    def current(self) -> str | None:
        """Key of the checked pill."""
        return next((k for k, b in self.buttons.items() if b.isChecked()), None)

    def set_current(self, key: str) -> None:
        """Check a pill programmatically (doesn't emit changed)."""
        self.buttons[key].setChecked(True)
