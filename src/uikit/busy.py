"""Status-bar message + indeterminate progress, with a re-entrant busy counter."""

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QLabel, QProgressBar, QStatusBar

from uikit import theme


class BusyIndicator(QObject):
    """Owns a status label and a progress bar in a QStatusBar. Emits changed(busy)."""

    changed = Signal(bool)

    def __init__(self, status_bar: QStatusBar) -> None:
        super().__init__(status_bar)
        self._count = 0
        self.label = QLabel()
        theme.make_muted(self.label)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setMaximumWidth(160)
        self.progress.setVisible(False)
        status_bar.addWidget(self.label, 1)
        status_bar.addPermanentWidget(self.progress)

    @property
    def busy(self) -> bool:
        """True while at least one operation runs."""
        return self._count > 0

    def begin(self, text: str = "Working…") -> None:
        """Start an operation: show text and the progress bar."""
        self._count += 1
        self.label.setText(text)
        self.progress.setVisible(True)
        self.changed.emit(True)

    def end(self) -> None:
        """Finish an operation (hides progress when the last one ends)."""
        self._count = max(0, self._count - 1)
        if not self._count:
            self.progress.setVisible(False)
        self.changed.emit(self.busy)

    def set_message(self, text: str) -> None:
        """Status text."""
        self.label.setText(text)

    def message(self) -> str:
        """Current status text."""
        return self.label.text()
