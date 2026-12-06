"""Small, bold, letter-spaced, muted section headings ('GAMES', 'FILES', …)."""

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QLabel, QWidget

from uikit import theme


class SectionTitle(QLabel):
    def __init__(self, caption: str, parent: QWidget | None = None) -> None:
        super().__init__(caption.upper(), parent)
        f = QFont(self.font())
        f.setPointSizeF(max(6.0, f.pointSizeF() * 0.82))
        f.setWeight(QFont.Weight.DemiBold)
        f.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 108)
        self.setFont(f)
        theme.set_color(self, theme.faint())
