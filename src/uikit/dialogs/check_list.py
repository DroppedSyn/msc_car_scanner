"""A dialog of on/off options; `changes()` returns only what the user flipped."""

from dataclasses import dataclass

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from uikit import theme
from uikit.widgets import SectionTitle


@dataclass(frozen=True)
class CheckItem:
    """One option. value=None means 'not available' (shown disabled, never in changes())."""

    key: str
    label: str
    value: bool | None
    description: str = ""


class CheckListDialog(QDialog):
    """Checkboxes with descriptions, an optional note and an optional blocking warning.

    While `blocked` is set every box and the OK button are disabled and the warning is shown.
    OK is enabled only when at least one box differs from its item's value.
    """

    def __init__(
        self,
        title: str,
        items: list[CheckItem],
        *,
        heading: str = "",
        note: str = "",
        blocked: str = "",
        ok_text: str = "Apply",
        unavailable_text: str = "not available",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(460)
        self.setStyleSheet(theme.indicator_css())
        self._items = items
        self._blocked = bool(blocked)
        lay = QVBoxLayout(self)
        if heading:
            lay.addWidget(SectionTitle(heading))
        self.boxes: dict[str, QCheckBox] = {}
        for it in items:
            text = it.label if it.value is not None else f"{it.label} ({unavailable_text})"
            box = QCheckBox(text)
            box.setChecked(bool(it.value))
            box.setEnabled(it.value is not None and not self._blocked)
            box.setToolTip(it.description)
            box.toggled.connect(lambda _checked=False: self._update())
            lay.addWidget(box)
            self.boxes[it.key] = box
            if it.description:
                desc = QLabel(it.description)
                desc.setWordWrap(True)
                desc.setContentsMargins(24, 0, 0, 4)
                theme.make_muted(desc)
                lay.addWidget(desc)
        lay.addSpacing(6)
        self.note_label = QLabel(note)
        self.note_label.setWordWrap(True)
        theme.make_muted(self.note_label)
        self.note_label.setVisible(bool(note))
        lay.addWidget(self.note_label)
        self.blocked_label = QLabel(f"⚠ {blocked}" if blocked else "")
        self.blocked_label.setWordWrap(True)
        theme.set_color(self.blocked_label, theme.WARN)
        self.blocked_label.setVisible(self._blocked)
        lay.addWidget(self.blocked_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText(ok_text)
        ok.setObjectName("primaryAction")
        ok.setStyleSheet(theme.primary_button_css("QPushButton#primaryAction"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.ok_button = ok
        self._update()

    def changes(self) -> dict[str, bool]:
        """Keys whose checkbox differs from the item's value."""
        return {
            it.key: self.boxes[it.key].isChecked()
            for it in self._items
            if it.value is not None and self.boxes[it.key].isChecked() != it.value
        }

    def _update(self) -> None:
        self.ok_button.setEnabled(bool(self.changes()) and not self._blocked)
