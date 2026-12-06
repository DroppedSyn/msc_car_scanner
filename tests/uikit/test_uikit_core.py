"""uikit unit tests (no Saver imports)."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from PySide6.QtCore import QThreadPool
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QHeaderView, QMainWindow, QSplitter, QTableWidget, QWidget

from uikit import formatting, theme
from uikit.busy import BusyIndicator
from uikit.prompt import QtPrompter, RecordingPrompter
from uikit.state import WindowState
from uikit.workers import run_in_background

pytestmark = pytest.mark.gui


# ---- formatting (pure) -----------------------------------------------------------------------


def test_formatting() -> None:
    tz = timezone(timedelta(hours=1))
    assert formatting.human_size(0) == "0 B"
    assert formatting.human_size(1536) == "1.5 KiB"
    assert formatting.human_size(5 * 1024**4) == "5.0 TiB"
    assert formatting.size_pair(1024, 2048) == "1.0 KiB of 2.0 KiB"
    assert formatting.local_time("2026-11-01T04:30:00Z", tz) == "1 Nov 2026, 05:30"
    assert formatting.short_time("2026-11-01T04:30:00+00:00", tz) == "1 Nov, 05:30"
    assert formatting.local_date("2026-12-30T19:30:00Z", tz) == "30 Dec 2026"
    assert formatting.local_time(None) == ""
    now = datetime(2026, 11, 1, 12, tzinfo=UTC)
    assert formatting.relative("2026-10-30T12:00:00Z", now) == "2 days ago"
    assert formatting.relative("2026-11-01T15:00:00Z", now) == "in 3 hours"
    assert formatting.truncate("a  b\nc", 10) == "a b c"
    assert formatting.truncate("abcdefghij", 5) == "abcd…"
    with pytest.raises(ValueError):
        formatting.parse_iso("2026-01-01T00:00:00")


# ---- theme -----------------------------------------------------------------------------------


def test_theme_colors_follow_palette(qapp) -> None:
    old = qapp.palette()
    try:
        pal = QPalette()
        pal.setColor(QPalette.ColorRole.Window, QColor("#202326"))
        pal.setColor(QPalette.ColorRole.Base, QColor("#141618"))
        pal.setColor(QPalette.ColorRole.Text, QColor("#fcfcfc"))
        pal.setColor(QPalette.ColorRole.Highlight, QColor("#3daee9"))
        qapp.setPalette(pal)
        assert theme.is_dark()
        assert theme.accent().name() == "#3daee9"
        m, f = theme.muted(), theme.faint()
        assert theme.base().lightness() < f.lightness() < m.lightness() < theme.text().lightness()
        soft = theme.soft_accent()
        assert theme.base().lightness() < soft.lightness() < theme.accent().lightness()
        assert theme.mix(QColor("#000000"), QColor("#ffffff"), 0.5).name() == "#808080"
        assert theme.css(theme.tint(QColor("#102030"), 40)) == "rgba(16, 32, 48, 40)"
        for css in (
            theme.primary_button_css(),
            theme.pill_css(),
            theme.banner_css("warn"),
            theme.indicator_css(),
        ):
            assert "{" in css and css.count("{") == css.count("}")
        assert "check.svg" in theme.indicator_css() and theme.ASSETS.joinpath("check.svg").is_file()
        w = QWidget()
        theme.apply_soft_selection(w)
        assert w.palette().color(QPalette.ColorRole.Highlight) == soft
        theme.set_color(w, theme.WARN)
        assert w.palette().color(QPalette.ColorRole.WindowText) == theme.WARN
    finally:
        qapp.setPalette(old)


def test_apply_app_theme_font(qapp, tmp_path, monkeypatch) -> None:
    old = qapp.font()
    try:
        monkeypatch.setenv("HOME", str(tmp_path / "home"))  # self-contained: no real kdeglobals
        cfg = tmp_path / "home" / ".config"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "kdeglobals").write_text("[General]\nfont=DejaVu Sans,11,-1,5,400,0,0,0,0,0\n")
        theme.apply_app_theme(qapp)
        assert qapp.font().family() == "DejaVu Sans" and qapp.font().pointSize() == 11
        (cfg / "kdeglobals").write_text("[General]\n")
        theme.apply_app_theme(qapp)
        assert qapp.font().pointSizeF() >= theme.DEFAULT_POINT_SIZE
    finally:
        qapp.setFont(old)


# ---- prompter / busy / state / workers -------------------------------------------------------


def test_recording_prompter() -> None:
    p = RecordingPrompter([True])
    assert p.ask("q", "1?") is True
    assert p.ask("q", "2?") is False  # queue empty → No
    p.message("info", "t", "x")
    assert p.messages == [("info", "t", "x")] and len(p.questions) == 2
    assert QtPrompter(None).parent is None


def test_busy_indicator(qtbot) -> None:
    win = QMainWindow()
    qtbot.addWidget(win)
    b = BusyIndicator(win.statusBar())
    seen = []
    b.changed.connect(seen.append)
    assert not b.busy
    b.begin("A")
    b.begin("B")
    assert b.busy and b.message() == "B" and not b.progress.isHidden()
    b.end()
    assert b.busy
    b.end()
    b.end()  # extra end is harmless
    assert not b.busy and b.progress.isHidden()
    b.set_message("done")
    assert b.message() == "done" and seen[:2] == [True, True] and seen[-1] is False


def test_window_state_roundtrip(qtbot, tmp_path) -> None:
    path = tmp_path / "ui.ini"
    win = QMainWindow()
    qtbot.addWidget(win)
    split = QSplitter()
    split.addWidget(QWidget())
    split.addWidget(QWidget())
    table = QTableWidget(1, 3)
    win.setCentralWidget(split)
    st = WindowState(path)
    assert st.restore_window(win, default_size=(800, 500)) is False
    assert (win.width(), win.height()) == (800, 500)
    assert st.restore_header(table.horizontalHeader(), "t/h") is False
    table.horizontalHeader().resizeSection(1, 222)
    st.save_window(win)
    st.save_splitter(split, "s")
    st.save_header(table.horizontalHeader(), "t/h")
    st.set_value("sel", "x/y")
    st.sync()
    st2 = WindowState(path)
    t2 = QTableWidget(1, 3)
    assert st2.restore_header(t2.horizontalHeader(), "t/h") is True
    assert t2.horizontalHeader().sectionSize(1) == 222
    assert st2.value("sel", "", str) == "x/y" and st2.value("missing", "d") == "d"
    s2 = QSplitter()
    s2.addWidget(QWidget())
    s2.addWidget(QWidget())
    assert st2.restore_splitter(s2, "s") is True
    assert isinstance(t2.horizontalHeader(), QHeaderView)


class _Host(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.events: list[str] = []
        self.errors: list[BaseException] = []

    def begin_busy(self, text: str) -> None:
        self.events.append(f"begin:{text}")

    def end_busy(self) -> None:
        self.events.append("end")

    def show_error(self, exc: BaseException) -> None:
        self.errors.append(exc)


def test_run_in_background(qtbot) -> None:
    import threading

    host = _Host()
    qtbot.addWidget(host)
    results: list[object] = []
    main = threading.get_ident()
    run_in_background(
        host,
        lambda a, b=0: (a + b, threading.get_ident()),
        2,
        b=3,
        on_done=lambda r: results.append((r, threading.get_ident())),
        busy_text="X",
    )
    qtbot.waitUntil(lambda: bool(results), timeout=3000)
    (value, worker_thread), callback_thread = results[0]
    assert value == 5 and worker_thread != main and callback_thread == main
    assert host.events == ["begin:X", "end"]

    def boom() -> None:
        raise ValueError("nope")

    run_in_background(host, boom, on_done=lambda r: None)
    qtbot.waitUntil(lambda: bool(host.errors), timeout=3000)
    assert isinstance(host.errors[0], ValueError)
    QThreadPool.globalInstance().waitForDone(2000)
