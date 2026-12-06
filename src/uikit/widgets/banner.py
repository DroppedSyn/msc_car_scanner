"""Dismissable notification banners (§15.7)."""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from uikit.theme import banner_css

_TINT = {"info", "warn", "error"}
_ICON = {
    "info": QStyle.StandardPixmap.SP_MessageBoxInformation,
    "warn": QStyle.StandardPixmap.SP_MessageBoxWarning,
    "error": QStyle.StandardPixmap.SP_MessageBoxCritical,
}

Action = tuple[str, Callable[[], None]]


class Banner(QFrame):
    """One message with a level tint, up to two action buttons and a close button."""

    def __init__(
        self,
        level: str,
        text: str,
        actions: list[Action] | None = None,
        on_close: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.level = level if level in _TINT else "info"
        self.setObjectName("banner")
        self.setStyleSheet(banner_css(self.level))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 4, 4)
        icon = QLabel()
        size = self.style().pixelMetric(QStyle.PixelMetric.PM_SmallIconSize)
        icon.setPixmap(self.style().standardIcon(_ICON[self.level]).pixmap(size, size))
        lay.addWidget(icon)
        self.label = QLabel(text)
        self.label.setWordWrap(True)
        self.label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.label, 1)
        self.buttons: list[QPushButton] = []
        for caption, cb in (actions or [])[:2]:
            b = QPushButton(caption)
            b.clicked.connect(lambda _checked=False, cb=cb: cb())  # drop 'checked'
            lay.addWidget(b)
            self.buttons.append(b)
        self.close_button = QToolButton()
        self.close_button.setAutoRaise(True)
        self.close_button.setText("✕")
        self.close_button.setToolTip("Dismiss for this session")
        lay.addWidget(self.close_button)
        self._on_close = on_close
        self.close_button.clicked.connect(self._close)

    def text(self) -> str:
        """The banner message."""
        return self.label.text()

    def _close(self) -> None:
        if self._on_close is not None:
            self._on_close()


class BannerArea(QWidget):
    """A vertical stack of banners keyed by id. Dismissed keys stay hidden for the session."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(6, 4, 6, 0)
        self._lay.setSpacing(4)
        self._banners: dict[str, Banner] = {}
        self._dismissed: set[str] = set()
        self.setVisible(False)

    def set(self, key: str, level: str, text: str, actions: list[Action] | None = None) -> None:
        """Show (or replace) the banner for key, unless the user dismissed it this session."""
        if key in self._dismissed:
            return
        old = self._banners.get(key)
        if old is not None and old.text() == text and old.level == level:
            return
        self.remove(key)
        b = Banner(level, text, actions, on_close=lambda: self.dismiss(key))
        self._banners[key] = b
        self._lay.addWidget(b)
        self.setVisible(True)

    def remove(self, key: str) -> None:
        """Remove a banner (it may come back later)."""
        b = self._banners.pop(key, None)
        if b is not None:
            self._lay.removeWidget(b)
            b.deleteLater()
        self.setVisible(bool(self._banners))

    def dismiss(self, key: str) -> None:
        """Remove and keep hidden for the rest of the session."""
        self._dismissed.add(key)
        self.remove(key)

    def visible_keys(self) -> list[str]:
        """Keys of visible banners."""
        return list(self._banners)

    def banner(self, key: str) -> Banner | None:
        """The banner for key, if shown."""
        return self._banners.get(key)
