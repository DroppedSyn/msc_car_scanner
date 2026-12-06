"""Page headings: a large title with a muted subtitle, and rich one-line status lines."""

import html

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QWidget

from uikit import theme


class TitleBar(QWidget):
    """Big bold `title` followed by a muted, wrapping `subtitle` on the same baseline."""

    def __init__(self, parent: QWidget | None = None, scale: float = 1.6) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel()
        theme.style_font(self.title, scale=scale, weight=QFont.Weight.Bold)
        row.addWidget(self.title)
        self.subtitle = QLabel()
        self.subtitle.setWordWrap(True)
        self.subtitle.setMinimumWidth(40)
        self.subtitle.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        theme.make_muted(self.subtitle)
        row.addWidget(self.subtitle, 1, Qt.AlignmentFlag.AlignBottom)

    def set_text(self, title: str, subtitle: str = "") -> None:
        """Set both labels."""
        self.title.setText(title)
        self.subtitle.setText(subtitle)


class StatusLine(QLabel):
    """One wrapping line: an emphasised part, then an optional muted ' · detail'.

    Text is plain (HTML-escaped). Hidden until `show_line` is called; `clear_line` hides it.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setWordWrap(True)
        self.setMinimumWidth(40)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setVisible(False)

    def show_line(
        self,
        text: str,
        detail: str = "",
        *,
        color: QColor | None = None,
        bold: bool = False,
        tooltip: str = "",
    ) -> None:
        """Show `text` (optionally coloured/bold) and a muted `detail`."""
        style = []
        if color is not None:
            style.append(f"color:{theme.hex_(color)}")
        if bold:
            style.append("font-weight:600")
        main = html.escape(text)
        if style:
            main = f'<span style="{"; ".join(style)}">{main}</span>'
        if detail:
            main += (
                f'<span style="color:{theme.hex_(theme.muted())}"> · {html.escape(detail)}</span>'
            )
        self.setText(main)
        self.setToolTip(tooltip)
        self.setVisible(True)

    def clear_line(self) -> None:
        """Empty and hide the line."""
        self.setText("")
        self.setToolTip("")
        self.setVisible(False)
