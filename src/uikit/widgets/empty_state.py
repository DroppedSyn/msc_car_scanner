"""A centred, muted message drawn over an item view's viewport when it has nothing to show."""

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QAbstractItemView, QLabel

from uikit import theme


class EmptyState(QLabel):
    def __init__(self, view: QAbstractItemView) -> None:
        super().__init__(view.viewport())
        self._view = view
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        theme.set_color(self, theme.faint())
        self.hide()
        view.viewport().installEventFilter(self)

    def set_message(self, text: str | None) -> None:
        """Show text over the view, or hide when text is None/empty."""
        if not text:
            self.hide()
            return
        self.setText(text)
        self._fit()
        self.show()

    def _fit(self) -> None:
        vp = self._view.viewport()
        self.setGeometry(0, 0, vp.width(), vp.height())

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Resize and self.isVisible():
            self._fit()
        return False
