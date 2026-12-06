"""Theme icons with QStyle fallbacks."""

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QStyle, QWidget


def theme_icon(
    name: str, fallback: QStyle.StandardPixmap | None = None, widget: QWidget | None = None
) -> QIcon:
    """The desktop theme's icon `name`, else the style's standard pixmap `fallback`."""
    if fallback is None:
        return QIcon.fromTheme(name)
    style = widget.style() if widget is not None else QApplication.style()
    return QIcon.fromTheme(name, style.standardIcon(fallback))
