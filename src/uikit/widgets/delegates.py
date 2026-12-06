"""Two-line list rows: optional status dot, bold title, muted subtitle."""

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPalette
from PySide6.QtWidgets import QApplication, QStyle, QStyledItemDelegate, QStyleOptionViewItem

from uikit import theme

Index = QModelIndex | QPersistentModelIndex


class TwoLineDelegate(QStyledItemDelegate):
    """Title = DisplayRole. Subtitle, dot colour and subtitle colour come from the given roles."""

    PAD = 8
    DOT = 9

    def __init__(
        self,
        parent: object = None,
        *,
        subtitle_role: int,
        dot_color_role: int | None = None,
        subtitle_color_role: int | None = None,
    ) -> None:
        super().__init__(parent)
        self.subtitle_role = subtitle_role
        self.dot_color_role = dot_color_role
        self.subtitle_color_role = subtitle_color_role

    def sizeHint(self, option: QStyleOptionViewItem, index: Index) -> QSize:
        fm = option.fontMetrics
        return QSize(option.rect.width(), fm.height() * 2 + self.PAD * 2 + 2)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: Index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        style = opt.widget.style() if opt.widget else QApplication.style()
        opt.text = ""
        opt.icon = QIcon()
        style.drawPrimitive(QStyle.PrimitiveElement.PE_PanelItemViewItem, opt, painter, opt.widget)
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        r = opt.rect.adjusted(self.PAD, self.PAD, -self.PAD, -self.PAD)
        fm = opt.fontMetrics
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        x = r.left()
        dot = index.data(self.dot_color_role) if self.dot_color_role is not None else None
        if dot is not None:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(dot))
            cy = r.top() + fm.height() // 2
            painter.drawEllipse(x, cy - self.DOT // 2, self.DOT, self.DOT)
            x += self.DOT + self.PAD
        width = r.right() - x
        fg = opt.palette.color(
            QPalette.ColorRole.HighlightedText if selected else QPalette.ColorRole.Text
        )
        title_font = QFont(opt.font)
        title_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(title_font)
        painter.setPen(fg)
        align = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        title = QFontMetrics(title_font).elidedText(
            str(index.data() or ""), Qt.TextElideMode.ElideRight, width
        )
        painter.drawText(x, r.top(), width, fm.height(), align, title)
        sub = str(index.data(self.subtitle_role) or "")
        if selected:
            sub_color = QColor(fg)
            sub_color.setAlpha(210)
        else:
            custom = (
                index.data(self.subtitle_color_role)
                if self.subtitle_color_role is not None
                else None
            )
            sub_color = QColor(custom) if custom is not None else theme.muted()
        painter.setFont(opt.font)
        painter.setPen(sub_color)
        painter.drawText(
            x,
            r.top() + fm.height() + 2,
            width,
            fm.height(),
            align,
            fm.elidedText(sub, Qt.TextElideMode.ElideRight, width),
        )
        painter.restore()
