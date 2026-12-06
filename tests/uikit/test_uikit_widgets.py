"""uikit widget and action tests (no Saver imports)."""

import pytest
from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QListView,
    QMainWindow,
    QMenu,
    QStyle,
    QStyleOptionViewItem,
    QTableView,
    QToolBar,
)

from uikit.actions import SEPARATOR, ActionRegistry, ActionSpec
from uikit.icons import theme_icon
from uikit.widgets import BannerArea, EmptyState, PillGroup, SectionTitle, TwoLineDelegate

pytestmark = pytest.mark.gui


def test_section_title(qtbot) -> None:
    t = SectionTitle("Files")
    qtbot.addWidget(t)
    assert (t.text() == "FILES" and t.font().bold()) or t.font().weight() >= 600


def test_pill_group(qtbot) -> None:
    g = PillGroup()
    qtbot.addWidget(g)
    g.add("all", "All")
    g.add("starred", "Starred")
    assert g.current() == "all"
    seen = []
    g.changed.connect(seen.append)
    g.buttons["starred"].click()
    assert seen == ["starred"] and g.current() == "starred"
    g.set_current("all")  # programmatic: no signal
    assert seen == ["starred"] and g.current() == "all"


def test_banner_area(qtbot) -> None:
    area = BannerArea()
    qtbot.addWidget(area)
    assert area.isHidden()
    clicked = []
    area.set("k", "warn", "Hello", [("Do", lambda: clicked.append(1))])
    assert area.visible_keys() == ["k"] and not area.isHidden()
    b = area.banner("k")
    assert b.text() == "Hello" and b.level == "warn"
    b.buttons[0].click()
    assert clicked == [1]
    area.set("k", "warn", "Hello")  # identical → kept
    assert area.banner("k") is b
    area.set("k", "error", "Changed")
    assert area.banner("k").level == "error"
    area.banner("k").close_button.click()
    assert area.visible_keys() == [] and area.isHidden()
    area.set("k", "info", "again")  # dismissed for the session
    assert area.visible_keys() == []
    area.set("other", "bogus-level", "x")
    assert area.banner("other").level == "info"


def test_empty_state(qtbot) -> None:
    view = QTableView()
    qtbot.addWidget(view)
    view.resize(400, 300)
    view.show()
    qtbot.waitExposed(view)
    e = EmptyState(view)
    e.set_message("Nothing here")
    assert e.isVisible() and e.text() == "Nothing here"
    assert e.width() == view.viewport().width()
    view.resize(600, 300)
    qtbot.waitUntil(lambda: e.width() == view.viewport().width(), timeout=1000)
    e.set_message(None)
    assert not e.isVisible()


def test_two_line_delegate(qtbot) -> None:
    SUB, DOT, SUBC = (
        Qt.ItemDataRole.UserRole + 1,
        Qt.ItemDataRole.UserRole + 2,
        Qt.ItemDataRole.UserRole + 3,
    )
    model = QStandardItemModel()
    item = QStandardItem("Title")
    item.setData("subtitle", SUB)
    item.setData(QColor("#27ae60"), DOT)
    item.setData(QColor("#f67400"), SUBC)
    model.appendRow(item)
    view = QListView()
    qtbot.addWidget(view)
    view.setModel(model)
    d = TwoLineDelegate(view, subtitle_role=SUB, dot_color_role=DOT, subtitle_color_role=SUBC)
    view.setItemDelegate(d)
    opt = QStyleOptionViewItem()
    opt.initFrom(view)
    opt.rect = view.rect()
    idx = model.index(0, 0)
    assert d.sizeHint(opt, idx).height() >= 2 * view.fontMetrics().height()
    img = QImage(300, 60, QImage.Format.Format_ARGB32)
    img.fill(0)
    p = QPainter(img)
    opt.rect = img.rect()
    d.paint(p, opt, idx)
    opt.state |= QStyle.StateFlag.State_Selected
    d.paint(p, opt, idx)
    d.paint(p, opt, QModelIndex())  # invalid index: must not crash
    p.end()
    assert any(img.pixelColor(x, y).alpha() for x in range(0, 300, 3) for y in range(0, 60, 3))


def test_action_registry(qtbot) -> None:
    win = QMainWindow()
    qtbot.addWidget(win)
    reg = ActionRegistry(win)
    state = {"ok": False, "hits": []}
    a = reg.add(
        ActionSpec(
            "go",
            "&Go",
            "go-next",
            QStyle.StandardPixmap.SP_ArrowRight,
            "Ctrl+G",
            "Go somewhere",
            enabled_when=lambda: state["ok"],
        ),
        lambda: state["hits"].append("go"),
    )
    reg.add(ActionSpec("plain", "Plain"))
    m1 = reg.add(
        ActionSpec("m1", "One", checkable=True, group="g"), lambda: state["hits"].append(1)
    )
    m2 = reg.add(ActionSpec("m2", "Two", checkable=True, group="g"))
    with pytest.raises(ValueError):
        reg.add(ActionSpec("go", "dup"))
    assert reg["go"] is a and "go" in reg and reg.ids() == ["go", "plain", "m1", "m2"]
    assert a.shortcut().toString() == "Ctrl+G" and a.toolTip() == "Go somewhere (Ctrl+G)"
    assert reg["plain"].toolTip() == "Plain"
    reg.update()
    assert not a.isEnabled()
    state["ok"] = True
    reg.update()
    assert a.isEnabled()
    a.trigger()
    m1.trigger()
    m2.trigger()
    assert state["hits"] == ["go", 1] and m2.isChecked() and not m1.isChecked()
    reg.build_menu_bar(win.menuBar(), [("&File", ["go", SEPARATOR, "plain"])])
    file_menu = win.menuBar().actions()[0].menu()
    assert [x.text() for x in file_menu.actions() if not x.isSeparator()] == ["&Go", "Plain"]
    assert sum(x.isSeparator() for x in file_menu.actions()) == 1
    ctx = reg.context_menu(["plain", SEPARATOR, "go"])
    assert isinstance(ctx, QMenu) and len(ctx.actions()) == 3
    tb = QToolBar()
    win.addToolBar(tb)
    reg.fill_toolbar(tb, ["go", SEPARATOR, "plain"], icon_only=("plain",), primary="go")
    assert tb.widgetForAction(a).objectName() == "primaryAction"
    assert (
        tb.widgetForAction(reg["plain"]).toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
    )
    assert not theme_icon("go-next", QStyle.StandardPixmap.SP_ArrowRight, win).isNull()


def test_path_list(qtbot) -> None:
    from uikit.widgets import PathList

    picks = ["/a", None, "/a", "/b"]
    p = PathList(["/x"], lambda: picks.pop(0))
    qtbot.addWidget(p)
    seen = []
    p.changed.connect(lambda: seen.append(1))
    for _ in range(4):
        p.add_button.click()
    assert p.values() == ["/x", "/a", "/b"] and len(seen) == 2  # None and duplicate ignored
    p.list.setCurrentRow(0)
    p.remove_button.click()
    assert p.values() == ["/a", "/b"] and len(seen) == 3
    p.list.clearSelection()
    p.remove_button.click()  # nothing selected: no change, no signal
    assert len(seen) == 3


def test_title_bar_and_status_line(qtbot) -> None:
    from PySide6.QtGui import QTextDocumentFragment

    from uikit import theme
    from uikit.widgets import StatusLine, TitleBar

    t = TitleBar()
    qtbot.addWidget(t)
    t.set_text("Game", "slot 1")
    assert (t.title.text(), t.subtitle.text()) == ("Game", "slot 1")
    assert t.title.font().bold() or t.title.font().weight() >= 600

    s = StatusLine()
    qtbot.addWidget(s)
    assert s.isHidden()
    s.show_line("Left: <3>", "more info", color=theme.WARN, bold=True, tooltip="tip")
    plain = QTextDocumentFragment.fromHtml(s.text()).toPlainText()
    assert plain == "Left: <3> · more info" and "&lt;3&gt;" in s.text()
    assert "font-weight:600" in s.text() and s.toolTip() == "tip" and not s.isHidden()
    s.clear_line()
    assert s.isHidden() and s.text() == "" and s.toolTip() == ""


def test_check_list_dialog(qtbot) -> None:
    from uikit.dialogs import CheckItem, CheckListDialog

    items = [
        CheckItem("a", "Alpha", True, "first"),
        CheckItem("b", "Beta", False),
        CheckItem("c", "Gamma", None),
    ]
    d = CheckListDialog("T", items, heading="Options", note="a note", ok_text="Go")
    qtbot.addWidget(d)
    assert d.ok_button.text() == "Go" and not d.ok_button.isEnabled() and d.changes() == {}
    assert not d.note_label.isHidden() and d.blocked_label.isHidden()
    assert not d.boxes["c"].isEnabled() and "(not available)" in d.boxes["c"].text()
    d.boxes["b"].setChecked(True)
    assert d.changes() == {"b": True} and d.ok_button.isEnabled()
    d.boxes["c"].setChecked(True)  # unavailable items never count
    assert d.changes() == {"b": True}

    blocked = CheckListDialog("T", items, blocked="Close the app first.")
    qtbot.addWidget(blocked)
    assert blocked.note_label.isHidden() and not blocked.blocked_label.isHidden()
    assert blocked.blocked_label.text() == "⚠ Close the app first."
    assert not any(b.isEnabled() for b in blocked.boxes.values())
    assert not blocked.ok_button.isEnabled()
