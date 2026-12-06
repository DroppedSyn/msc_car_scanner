"""An editable list of folders/files with Add…/Remove buttons."""

from collections.abc import Callable

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class PathList(QWidget):
    """`pick()` is called by Add… and returns a path or None (e.g. a QFileDialog wrapper).

    Emits `changed` after an add or remove.
    """

    changed = Signal()

    def __init__(
        self,
        values: list[str],
        pick: Callable[[], str | None],
        parent: QWidget | None = None,
        max_height: int = 110,
    ) -> None:
        super().__init__(parent)
        self._pick = pick
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.list = QListWidget()
        self.list.addItems(values)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setMaximumHeight(max_height)
        lay.addWidget(self.list, 1)
        col = QVBoxLayout()
        self.add_button = QPushButton("Add…")
        self.remove_button = QPushButton("Remove")
        self.add_button.clicked.connect(lambda _checked=False: self._add())
        self.remove_button.clicked.connect(lambda _checked=False: self._remove())
        col.addWidget(self.add_button)
        col.addWidget(self.remove_button)
        col.addStretch(1)
        lay.addLayout(col)

    def values(self) -> list[str]:
        """Entries in the list, in order."""
        return [self.list.item(i).text() for i in range(self.list.count())]

    def add(self, path: str) -> None:
        """Append an entry (no duplicates, no empty strings)."""
        if path and path not in self.values():
            self.list.addItem(path)
            self.changed.emit()

    def _add(self) -> None:
        path = self._pick()
        if path:
            self.add(path)

    def _remove(self) -> None:
        items = self.list.selectedItems()
        for item in items:
            self.list.takeItem(self.list.row(item))
        if items:
            self.changed.emit()
