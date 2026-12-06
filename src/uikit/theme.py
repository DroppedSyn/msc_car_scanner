"""Visual theme: font, palette-derived colours and a few small widget styles.

Everything is derived from the running palette (Breeze Dark / light / whatever the desktop
provides), so contrast holds in both light and dark schemes. Only a handful of widgets get a
local stylesheet; the rest keeps the native Fusion/Breeze look.
"""

import re
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication, QWidget

# Breeze palette accents (readable on both dark and light backgrounds).
WARN = QColor("#f67400")
DANGER = QColor("#e5505f")
SUCCESS = QColor("#27ae60")
STAR = QColor("#f0a30a")
DEFAULT_POINT_SIZE = 10.0


def _palette() -> QPalette:
    return QGuiApplication.palette()


def accent() -> QColor:
    """The desktop highlight colour (Breeze blue #3daee9 by default)."""
    return _palette().color(QPalette.ColorRole.Highlight)


def text() -> QColor:
    """Normal text colour."""
    return _palette().color(QPalette.ColorRole.Text)


def base() -> QColor:
    """View background colour."""
    return _palette().color(QPalette.ColorRole.Base)


def is_dark() -> bool:
    """True if the palette is a dark scheme."""
    return _palette().color(QPalette.ColorRole.Window).lightness() < 128


def mix(a: QColor, b: QColor, t: float) -> QColor:
    """Blend a → b by t (0..1)."""
    return QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
    )


def muted() -> QColor:
    """Secondary text: readable but clearly quieter than normal text."""
    return mix(text(), base(), 0.40)


def faint() -> QColor:
    """Tertiary text (captions, hints)."""
    return mix(text(), base(), 0.55)


def tint(color: QColor, alpha: int) -> QColor:
    """color with alpha (0..255) for subtle backgrounds."""
    c = QColor(color)
    c.setAlpha(alpha)
    return c


def css(color: QColor) -> str:
    """CSS rgba() for a colour."""
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {color.alpha()})"


def hex_(color: QColor) -> str:
    """#rrggbb for rich-text spans."""
    return color.name()


# ---- fonts -----------------------------------------------------------------------------------


def _kde_font() -> QFont | None:
    """The KDE 'General' font from kdeglobals, if configured."""
    for f in (Path.home() / ".config/kdeglobals", Path.home() / ".config/kdedefaults/kdeglobals"):
        try:
            m = re.search(r"^font=([^,\n]+),([\d.]+)", f.read_text(errors="replace"), re.M)
        except OSError:
            continue
        if m:
            return QFont(m.group(1), round(float(m.group(2))))
    return None


def apply_app_theme(app: QApplication) -> None:
    """Use the desktop's font (Qt's bundled build otherwise falls back to 'Sans Serif 9')."""
    font = _kde_font()
    if font is None and "Noto Sans" in QFontDatabase.families():
        font = QFont("Noto Sans", round(DEFAULT_POINT_SIZE))
    if font is None:
        font = QFont(app.font())
        if font.pointSizeF() < DEFAULT_POINT_SIZE:
            font.setPointSizeF(DEFAULT_POINT_SIZE)
    app.setFont(font)


def style_font(w: QWidget, *, scale: float = 1.0, weight: QFont.Weight | None = None) -> None:
    """Scale and/or re-weight a widget's font."""
    f = QFont(w.font())
    if scale != 1.0:
        f.setPointSizeF(max(6.0, f.pointSizeF() * scale))
    if weight is not None:
        f.setWeight(weight)
    w.setFont(f)


def set_color(w: QWidget, color: QColor) -> None:
    """Set a widget's text colour via its palette (no stylesheet)."""
    pal = w.palette()
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text):
        pal.setColor(role, color)
    w.setPalette(pal)


def make_muted(w: QWidget) -> QWidget:
    """Secondary-text colour."""
    set_color(w, muted())
    return w


# ---- widget styles ---------------------------------------------------------------------------


def soft_accent() -> QColor:
    """A calm selection colour: the accent blended mostly into the background."""
    return mix(base(), accent(), 0.30)


def apply_soft_selection(view: QWidget) -> None:
    """Replace the saturated highlight with soft_accent() + normal text in a view's palette."""
    pal = view.palette()
    for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
        pal.setColor(group, QPalette.ColorRole.Highlight, soft_accent())
        pal.setColor(group, QPalette.ColorRole.HighlightedText, text())
    view.setPalette(pal)


def primary_button_css(selector: str = "QToolButton") -> str:
    """The main call to action: a light accent tint with an accent outline (no solid fill)."""
    a = accent()
    return (
        f"{selector} {{ background: {css(tint(a, 46))}; color: {css(text())};"
        f" border: 1px solid {css(tint(a, 150))}; border-radius: 5px; padding: 4px 12px;"
        " font-weight: 600; }"
        f"{selector}:hover {{ background: {css(tint(a, 72))}; border-color: {css(a)}; }}"
        f"{selector}:pressed {{ background: {css(tint(a, 100))}; }}"
        f"{selector}:disabled {{ background: transparent; color: {css(faint())};"
        f" border-color: {css(tint(muted(), 80))}; }}"
    )


def pill_css() -> str:
    """Rounded toggle 'pills' for the filter buttons; checked = accent."""
    a = accent()
    border = tint(muted(), 110)
    return (
        "QPushButton { border-radius: 11px; padding: 3px 12px;"
        f" border: 1px solid {css(border)}; background: transparent; color: {css(muted())}; }}"
        f"QPushButton:hover {{ border-color: {css(a)}; color: {css(text())}; }}"
        f"QPushButton:checked {{ background: {css(tint(a, 42))}; border-color: {css(tint(a, 150))};"
        f" color: {css(text())}; font-weight: 600; }}"
    )


def banner_css(level: str) -> str:
    """Tinted banner with a coloured left edge."""
    color = {"info": accent(), "warn": WARN, "error": DANGER}.get(level, accent())
    return (
        f"QFrame#banner {{ background: {css(tint(color, 38))}; border: none;"
        f" border-left: 3px solid {css(color)}; border-radius: 3px; }}"
    )


ASSETS = Path(__file__).parent / "assets"


def indicator_css() -> str:
    """Checkbox indicators with a visible outline in dark themes; accent + white check when ticked.

    Apply to a dialog/container: it cascades to every QCheckBox and checkable item view inside.
    """
    check = (ASSETS / "check.svg").as_posix()
    sel = "QCheckBox::indicator, QAbstractItemView::indicator"

    def each(state: str) -> str:
        return ", ".join(f"{s.strip()}{state}" for s in sel.split(","))

    return (
        f"{sel} {{ width: 14px; height: 14px; border-radius: 3px;"
        f" border: 1px solid {css(muted())}; background: {css(base())}; }}"
        f"{each(':hover')} {{ border-color: {css(accent())}; }}"
        f"{each(':checked')} {{ background: {css(accent())}; border-color: {css(accent())};"
        f" image: url({check}); }}"
        f"{each(':disabled')} {{ border-color: {css(tint(muted(), 90))};"
        f" background: transparent; }}"
        f"{each(':checked:disabled')} {{ background: {css(tint(muted(), 120))};"
        f" border-color: transparent; }}"
    )
