"""Declare actions once; place them in menus, toolbars and context menus from that declaration."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import QMenu, QMenuBar, QStyle, QToolBar, QWidget

from uikit import theme
from uikit.icons import theme_icon

SEPARATOR = None


@dataclass(frozen=True, slots=True)
class ActionSpec:
    id: str
    text: str
    icon: str | None = None
    fallback: QStyle.StandardPixmap | None = None
    shortcut: str | None = None
    tip: str = ""
    checkable: bool = False
    group: str | None = None  # exclusive group name (checkable actions)
    enabled_when: Callable[[], bool] | None = None


class ActionRegistry(QObject):
    """Owns QActions keyed by id; update() re-evaluates every enabled_when predicate."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._widget = parent
        self._actions: dict[str, QAction] = {}
        self._specs: dict[str, ActionSpec] = {}
        self._groups: dict[str, QActionGroup] = {}

    def add(self, spec: ActionSpec, on_trigger: Callable[[], None] | None = None) -> QAction:
        """Create the QAction for spec and connect it (the 'checked' argument is dropped)."""
        if spec.id in self._actions:
            raise ValueError(f"duplicate action id {spec.id!r}")
        a = QAction(spec.text, self._widget)
        if spec.icon:
            a.setIcon(theme_icon(spec.icon, spec.fallback, self._widget))
        if spec.shortcut:
            a.setShortcut(QKeySequence(spec.shortcut))
        tip = spec.tip or spec.text.replace("&", "")
        a.setToolTip(f"{tip} ({spec.shortcut})" if spec.shortcut else tip)
        a.setStatusTip(tip)
        a.setCheckable(spec.checkable)
        if spec.group:
            group = self._groups.get(spec.group)
            if group is None:
                group = self._groups[spec.group] = QActionGroup(self)
                group.setExclusive(True)
            group.addAction(a)
        if on_trigger is not None:
            a.triggered.connect(lambda _checked=False, cb=on_trigger: cb())
        self._widget.addAction(a)  # shortcuts work even when the action isn't in a menu
        self._actions[spec.id] = a
        self._specs[spec.id] = spec
        return a

    def __getitem__(self, action_id: str) -> QAction:
        return self._actions[action_id]

    def __contains__(self, action_id: object) -> bool:
        return action_id in self._actions

    def ids(self) -> list[str]:
        """All action ids in creation order."""
        return list(self._actions)

    def fill_menu(self, menu: QMenu, ids: Sequence[str | None]) -> QMenu:
        """Add actions (None = separator) to a menu."""
        for i in ids:
            if i is SEPARATOR:
                menu.addSeparator()
            else:
                menu.addAction(self._actions[i])
        return menu

    def build_menu_bar(
        self, bar: QMenuBar, layout: Sequence[tuple[str, Sequence[str | None]]]
    ) -> None:
        """layout: [(menu title, [ids…]), …]."""
        for title, ids in layout:
            self.fill_menu(bar.addMenu(title), ids)

    def context_menu(self, ids: Sequence[str | None], parent: QWidget | None = None) -> QMenu:
        """A fresh QMenu with the given actions."""
        return self.fill_menu(QMenu(parent or self._widget), ids)

    def fill_toolbar(
        self,
        toolbar: QToolBar,
        ids: Sequence[str | None],
        *,
        icon_only: Sequence[str] = (),
        primary: str | None = None,
    ) -> None:
        """Add actions to a toolbar; `primary` gets the accent call-to-action style."""
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        for i in ids:
            if i is SEPARATOR:
                toolbar.addSeparator()
                continue
            toolbar.addAction(self._actions[i])
            btn = toolbar.widgetForAction(self._actions[i])
            if btn is None:
                continue
            if i in icon_only:
                btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            if i == primary:
                btn.setObjectName("primaryAction")
                btn.setStyleSheet(theme.primary_button_css("QToolButton#primaryAction"))

    def update(self) -> None:
        """Re-evaluate every enabled_when predicate."""
        for action_id, spec in self._specs.items():
            if spec.enabled_when is not None:
                self._actions[action_id].setEnabled(bool(spec.enabled_when()))
