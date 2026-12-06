"""The scanner window: system overview, trouble codes, parts and live data. Read-only."""

from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QCloseEvent, QColor, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QSplitter,
    QStyle,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QToolBar,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from msc_scanner import __version__
from msc_scanner.baseline import Baseline, load_baseline
from msc_scanner.electrical import Circuit, Link, Status, circuits
from msc_scanner.report import summary_line, text_report
from msc_scanner.rules import SYSTEMS, Finding, Severity, fmt, scan, system_status
from msc_scanner.save import SaveData, load_save
from msc_scanner.steam import find_save_dir, game_running
from uikit import theme
from uikit.actions import SEPARATOR, ActionRegistry, ActionSpec
from uikit.busy import BusyIndicator
from uikit.prompt import Prompter, QtPrompter
from uikit.widgets import BannerArea, EmptyState, PillGroup, TitleBar

SP = QStyle.StandardPixmap
ALL = "all"
RESCAN_DELAY_MS = 1500  # the game writes several files when saving; wait for it to finish
CONFIDENCE = {
    "save": "The save file says exactly this.",
    "community": "Meaning or threshold from player reports and wikis; not verified.",
    "guess": "A heuristic; treat it as a hint.",
}


def severity_color(sev: Severity | None) -> QColor:
    """Subtle, palette-friendly colour per severity (None: OK)."""
    if sev is None:
        return theme.SUCCESS
    return {
        Severity.FAULT: theme.DANGER,
        Severity.WARNING: theme.WARN,
        Severity.CHECK: theme.accent(),
        Severity.INFO: theme.muted(),
    }[sev]


@dataclass(slots=True)
class ScanResult:
    folder: Path | None
    save: SaveData | None
    findings: list[Finding]
    running: bool
    circuits: list[Circuit] = field(default_factory=list)
    baseline: Baseline | None = None
    previous: SaveData | None = None  # the earlier save this one was compared with


def do_scan(
    folder: Path | None, last: SaveData | None = None, before_last: SaveData | None = None
) -> ScanResult:
    """Find (if needed) and read the save, then run the rules. Runs off the UI thread.

    `last` is the save the window showed before, `before_last` what that one was compared with.
    The new save is compared with `last` if the game has saved since, else with `before_last`, so
    a rescan without a new save keeps showing the changes since the save before.
    """
    folder = folder or find_save_dir()
    running = game_running()
    if folder is None or not folder.is_dir():
        return ScanResult(folder, None, [], running)
    s = load_save(folder)
    if not s.is_save:  # wrong folder: say so instead of showing a healthy car
        return ScanResult(folder, None, [], running)
    baseline = load_baseline()  # re-read each scan: edits to the file show on the next scan
    previous = None
    if last is not None and last.folder == s.folder:
        previous = last if last.modified != s.modified else before_last
    if previous is not None and previous.folder != s.folder:
        previous = None
    findings = scan(s, baseline, previous)
    return ScanResult(folder, s, findings, running, circuits(s), baseline, previous)


class ScannerWindow(QMainWindow):
    def __init__(self, folder: Path | None = None, prompter: Prompter | None = None) -> None:
        super().__init__()
        self.setWindowTitle("My Summer Car scanner")
        self.resize(QSize(1100, 760))
        self.prompter = prompter or QtPrompter(self)
        self.status = BusyIndicator(self.statusBar())
        self.chosen_folder = folder  # None: find it via Steam on every scan
        self.result: ScanResult | None = None
        self._rescan_timer = QTimer(self, singleShot=True, interval=RESCAN_DELAY_MS)
        self._rescan_timer.timeout.connect(self.rescan)
        self.watcher = QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(self._on_disk_change)
        self.watcher.fileChanged.connect(self._on_disk_change)

        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(12, 10, 12, 6)
        self.title = TitleBar()
        lay.addWidget(self.title)
        self.path = QLabel()
        self.path.setWordWrap(True)
        self.path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        theme.make_muted(self.path)
        lay.addWidget(self.path)
        self.banners = BannerArea()
        lay.addWidget(self.banners)

        self.systems = PillGroup()
        self.systems.add(ALL, "All systems")
        for name in SYSTEMS:
            self.systems.add(name, name.replace("&", "&&"))
        self.systems.changed.connect(lambda _k: self._fill_codes())
        lay.addWidget(self.systems)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_codes_tab(), "Trouble codes")
        self.tabs.addTab(self._build_electrical_tab(), "Electrical")
        self.tabs.addTab(self._build_parts_tab(), "Parts")
        self.tabs.addTab(self._build_live_tab(), "Live data")
        lay.addWidget(self.tabs, 1)
        self.setCentralWidget(body)
        self._build_actions()
        self.status.changed.connect(lambda _busy: self.actions.update())
        self._show_empty()
        QTimer.singleShot(0, self.rescan)

    # ---- layout ----------------------------------------------------------------------------

    def _build_codes_tab(self) -> QWidget:
        split = QSplitter(Qt.Orientation.Vertical)
        self.codes = QTreeWidget()
        self.codes.setColumnCount(5)
        self.codes.setHeaderLabels(["Severity", "Code", "System", "Finding", "Confidence"])
        self.codes.setRootIsDecorated(False)
        self.codes.setUniformRowHeights(True)
        self.codes.setAlternatingRowColors(True)
        h = self.codes.header()
        for col in (0, 1, 2, 4):
            h.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        theme.apply_soft_selection(self.codes)
        self.codes.currentItemChanged.connect(lambda *_: self._show_detail())
        self.codes_empty = EmptyState(self.codes)
        self.show_info = QCheckBox("Show readings (info)")
        self.show_info.setChecked(True)
        self.show_info.toggled.connect(lambda _on: self._fill_codes())
        top = QWidget()
        tl = QVBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(self.show_info)
        tl.addWidget(self.codes, 1)
        self.detail = QTextBrowser()
        self.detail.setOpenExternalLinks(False)
        split.addWidget(top)
        split.addWidget(self.detail)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        return split

    def _table(self, headers: list[str]) -> QTableWidget:
        t = QTableWidget(0, len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        t.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        t.setAlternatingRowColors(True)
        t.setSortingEnabled(True)
        t.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        t.horizontalHeader().setStretchLastSection(True)
        theme.apply_soft_selection(t)
        return t

    def _build_electrical_tab(self) -> QWidget:
        split = QSplitter(Qt.Orientation.Vertical)
        self.circuit_tree = QTreeWidget()
        self.circuit_tree.setColumnCount(3)
        self.circuit_tree.setHeaderLabels(["Circuit / link", "Status", "Detail"])
        self.circuit_tree.setUniformRowHeights(True)
        self.circuit_tree.setAlternatingRowColors(True)
        h = self.circuit_tree.header()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        theme.apply_soft_selection(self.circuit_tree)
        self.circuit_tree.currentItemChanged.connect(lambda *_: self._show_link_detail())
        self.link_detail = QTextBrowser()
        split.addWidget(self.circuit_tree)
        split.addWidget(self.link_detail)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        return split

    def _build_parts_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        row = QHBoxLayout()
        self.parts_filter = QLineEdit(placeholderText="Filter parts…")
        self.parts_filter.setClearButtonEnabled(True)
        self.parts_filter.textChanged.connect(lambda _t: self._fill_parts())
        self.parts_fitted = QCheckBox("Installed only")
        self.parts_fitted.setChecked(True)
        self.parts_fitted.toggled.connect(lambda _on: self._fill_parts())
        row.addWidget(self.parts_filter, 1)
        row.addWidget(self.parts_fitted)
        lay.addLayout(row)
        self.parts = self._table(["Part", "Installed", "Bolted", "Damaged", "Other values"])
        lay.addWidget(self.parts, 1)
        return w

    def _build_live_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.live_filter = QLineEdit(
            placeholderText="Filter keys or values… (e.g. Tightness, fuel)"
        )
        self.live_filter.setClearButtonEnabled(True)
        self.live_filter.textChanged.connect(lambda _t: self._fill_live())
        lay.addWidget(self.live_filter)
        self.live = self._table(["File", "Key", "Value"])
        lay.addWidget(self.live, 1)
        return w

    def _build_actions(self) -> None:
        r = self.actions = ActionRegistry(self)
        idle = lambda: not self.status.busy  # noqa: E731
        have_save = lambda: self.result is not None and self.result.save is not None  # noqa: E731
        r.add(
            ActionSpec(
                "rescan",
                "&Scan",
                "view-refresh",
                SP.SP_BrowserReload,
                "F5",
                "Read the save again and re-run every check",
                enabled_when=idle,
            ),
            self.rescan,
        )
        r.add(
            ActionSpec(
                "copy",
                "&Copy report",
                "edit-copy",
                SP.SP_FileDialogContentsView,
                "Ctrl+Shift+C",
                "Copy a text report (with evidence) to the clipboard",
                enabled_when=have_save,
            ),
            self.copy_report,
        )
        r.add(
            ActionSpec(
                "choose",
                "C&hoose save folder…",
                "folder-open",
                SP.SP_DirOpenIcon,
                "Ctrl+O",
                "Scan a different folder (e.g. a copy of a save)",
                enabled_when=idle,
            ),
            self.choose_folder,
        )
        r.add(
            ActionSpec(
                "auto",
                "Find save &automatically",
                "edit-find",
                SP.SP_FileDialogStart,
                "",
                "Go back to the save folder found via Steam",
                enabled_when=lambda: idle() and self.chosen_folder is not None,
            ),
            self.use_auto_folder,
        )
        r.add(
            ActionSpec(
                "open",
                "&Open save folder",
                "document-open-folder",
                SP.SP_DirIcon,
                "",
                "Show the save folder in the file manager",
                enabled_when=have_save,
            ),
            self.open_folder,
        )
        r.add(
            ActionSpec("quit", "&Quit", "application-exit", SP.SP_DialogCloseButton, "Ctrl+Q", ""),
            self.close,
        )
        r.build_menu_bar(
            self.menuBar(),
            [
                (
                    "&Scanner",
                    ["rescan", "copy", SEPARATOR, "choose", "auto", "open", SEPARATOR, "quit"],
                )
            ],
        )
        tb = QToolBar("Main")
        tb.setObjectName("main_toolbar")
        tb.setMovable(False)
        r.fill_toolbar(tb, ["rescan", "copy", SEPARATOR, "choose", "open"], primary="rescan")
        tb.setStyleSheet("QToolBar { spacing: 6px; padding: 4px 6px; }")
        self.addToolBar(tb)

    # ---- hooks for uikit.workers.run_in_background -----------------------------------------

    def begin_busy(self, text: str) -> None:
        self.status.begin(text)

    def end_busy(self) -> None:
        self.status.end()

    def show_error(self, exc: BaseException) -> None:
        self.prompter.message("warning", "Scanner", f"The scan failed: {exc}")

    # ---- actions ---------------------------------------------------------------------------

    def rescan(self) -> None:
        if self.status.busy:
            self._rescan_timer.start()  # try again once the current scan is done
            return
        from uikit.workers import run_in_background

        last = self.result.save if self.result else None
        before_last = self.result.previous if self.result else None
        run_in_background(
            self,
            do_scan,
            self.chosen_folder,
            last,
            before_last,
            on_done=self.show_result,
            busy_text="Scanning the save…",
        )

    def copy_report(self) -> None:
        if self.result is None or self.result.save is None:
            return
        QGuiApplication.clipboard().setText(
            text_report(
                self.result.save,
                self.result.findings,
                verbose=True,
                baseline=self.result.baseline,
                previous=self.result.previous,
            )
        )
        self.statusBar().showMessage("Report copied to the clipboard", 4000)

    def choose_folder(self) -> None:
        start = str(self.result.folder) if self.result and self.result.folder else str(Path.home())
        d = QFileDialog.getExistingDirectory(self, "Choose a My Summer Car save folder", start)
        if d:
            self.chosen_folder = Path(d)
            self.rescan()

    def use_auto_folder(self) -> None:
        self.chosen_folder = None
        self.rescan()

    def open_folder(self) -> None:
        if self.result and self.result.folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.result.folder)))

    def _on_disk_change(self, _path: str) -> None:
        self._rescan_timer.start()  # debounce: the game writes several files in a row

    # ---- showing a result ------------------------------------------------------------------

    def _watch(self, folder: Path | None) -> None:
        old = self.watcher.directories() + self.watcher.files()
        if old:
            self.watcher.removePaths(old)
        if folder is not None and folder.is_dir():
            paths = [str(folder)] + [
                str(folder / n)
                for n in ("defaultES2File.txt", "items.txt")
                if (folder / n).exists()
            ]
            self.watcher.addPaths(paths)

    def show_result(self, res: ScanResult) -> None:
        self.result = res
        self._watch(res.folder)
        self.path.setText(f"Save folder: {res.folder}" if res.folder else "")
        if res.running:
            self.banners.set(
                "running",
                "info",
                "My Summer Car is running. The scan shows the state of the last save: save in "
                "the game (or quit) and the scanner updates by itself.",
            )
        else:
            self.banners.remove("running")
        if res.save is None:
            self.banners.remove("missing")
            self.banners.remove("partial")
            text = (
                f"No My Summer Car save files in {res.folder}. Use Choose save folder… to pick "
                "the right one."
                if res.folder is not None
                else "My Summer Car's save folder wasn't found. Use Choose save folder… to pick it."
            )
            self.banners.set("notfound", "warn", text, [("Choose…", self.choose_folder)])
            self._show_empty()
            self.actions.update()
            return
        self.banners.remove("notfound")
        if res.save.missing:
            self.banners.set(
                "missing",
                "warn",
                f"Missing save files: {', '.join(res.save.missing)} (new game, or not saved yet?)",
            )
        else:
            self.banners.remove("missing")
        if res.save.partial:
            self.banners.set(
                "partial",
                "warn",
                "The save looks incomplete (the game may still be writing it). The scanner "
                "rescans by itself when the game finishes; or press Scan in a moment.",
            )
        else:
            self.banners.remove("partial")
        when = (
            max(res.save.modified.values()).strftime("%a %d %b, %H:%M") if res.save.modified else ""
        )
        self.title.set_text(
            "My Summer Car scanner",
            f"{summary_line(res.save, res.findings)}"
            + (f" · saved {when}" if when else "")
            + (
                f" · compared with the save of {max(res.previous.modified.values()):%H:%M}"
                if res.previous is not None and res.previous.modified
                else ""
            )
            + f" · scanned {_now()}",
        )
        status = system_status(res.findings)
        for name in SYSTEMS:
            sev = status[name]
            b = self.systems.buttons[name]
            b.setText(f"● {name}".replace("&", "&&"))
            b.setToolTip(f"{name}: {sev.label if sev else 'OK'}")
            b.setStyleSheet(
                theme.pill_css() + f"QPushButton {{ color: {theme.css(severity_color(sev))}; }}"
            )
        self._fill_codes()
        self._fill_circuits()
        self._fill_parts()
        self._fill_live()
        self.actions.update()

    def _show_empty(self) -> None:
        self.title.set_text("My Summer Car scanner", f"Version {__version__} · read-only")
        for name in SYSTEMS:  # no stale colours from an earlier scan
            b = self.systems.buttons[name]
            b.setText(name.replace("&", "&&"))
            b.setToolTip("")
            b.setStyleSheet(theme.pill_css())
        self.codes.clear()
        self.codes_empty.set_message("No save scanned yet")
        self.detail.clear()
        self.parts.setRowCount(0)
        self.live.setRowCount(0)
        self.circuit_tree.clear()
        self.link_detail.clear()

    def visible_findings(self) -> list[Finding]:
        if self.result is None:
            return []
        system = self.systems.current()
        return [
            f
            for f in self.result.findings
            if (system in (None, ALL) or f.system == system)
            and (self.show_info.isChecked() or f.severity > Severity.INFO)
        ]

    def _fill_codes(self) -> None:
        self.codes.clear()
        findings = self.visible_findings()
        for f in findings:
            item = QTreeWidgetItem([f.severity.label, f.code, f.system, f.title, f.confidence])
            item.setForeground(0, severity_color(f.severity))
            if f.severity == Severity.INFO:
                for c in range(5):
                    item.setForeground(c, theme.muted())
                item.setForeground(0, severity_color(f.severity))
            item.setData(0, Qt.ItemDataRole.UserRole, f)
            self.codes.addTopLevelItem(item)
        if self.result and self.result.save is not None:
            self.codes_empty.set_message(None if findings else "No trouble codes here 🎉")
        if findings:
            self.codes.setCurrentItem(self.codes.topLevelItem(0))
        else:
            self.detail.clear()

    def _show_detail(self) -> None:
        item = self.codes.currentItem()
        f: Finding | None = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        if f is None:
            self.detail.clear()
            return
        color = theme.css(severity_color(f.severity))
        rows = "".join(
            f"<tr><td><code>{_esc(k)}</code></td><td>&nbsp;=&nbsp;<b>{_esc(v)}</b></td></tr>"
            for k, v in f.evidence
        )
        self.detail.setHtml(
            f"<h3 style='margin:0'><span style='color:{color}'>{f.severity.label}</span> · "
            f"{_esc(f.code)} · {_esc(f.title)}</h3>"
            f"<p>{_esc(f.detail) or '<i>Reading only.</i>'}</p>"
            f"<p style='color:{theme.css(theme.muted())}'>{_esc(f.system)} · confidence: "
            f"<b>{_esc(f.confidence)}</b>: {_esc(CONFIDENCE.get(f.confidence, ''))}</p>"
            + (f"<p><b>Evidence from the save</b></p><table>{rows}</table>" if rows else "")
        )

    def _fill_circuits(self) -> None:
        tree = self.circuit_tree
        tree.clear()
        if self.result is None or not self.result.circuits:
            return
        for c in self.result.circuits:
            top = QTreeWidgetItem([c.name, c.status.value, c.verdict])
            top.setData(0, Qt.ItemDataRole.UserRole, c)
            font = top.font(0)
            font.setBold(True)
            top.setFont(0, font)
            top.setForeground(1, status_color(c.status))
            tree.addTopLevelItem(top)
            for lk in c.links:
                child = QTreeWidgetItem([lk.label, lk.status.value, lk.detail])
                child.setData(0, Qt.ItemDataRole.UserRole, lk)
                child.setForeground(1, status_color(lk.status))
                if lk.status in (Status.OPTIONAL, Status.UNKNOWN):
                    for col in (0, 2):
                        child.setForeground(col, theme.muted())
                top.addChild(child)
            top.setExpanded(c.status not in (Status.OPTIONAL,) and c.key != "extras")
        tree.setCurrentItem(tree.topLevelItem(0))

    def _show_link_detail(self) -> None:
        item = self.circuit_tree.currentItem()
        obj = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        if isinstance(obj, Circuit):
            color = theme.css(status_color(obj.status))
            self.link_detail.setHtml(
                f"<h3 style='margin:0'>{_esc(obj.name)} · "
                f"<span style='color:{color}'>{_esc(obj.verdict)}</span></h3>"
                f"<p>If this circuit is broken: {_esc(obj.purpose)}</p>"
                "<p>The links run in order from the power source; the first broken link is "
                "where to look.</p>"
            )
        elif isinstance(obj, Link):
            color = theme.css(status_color(obj.status))
            rows = "".join(
                f"<tr><td><code>{_esc(k)}</code></td><td>&nbsp;=&nbsp;<b>{_esc(v)}</b></td></tr>"
                for k, v in obj.evidence
            )
            self.link_detail.setHtml(
                f"<h3 style='margin:0'>{_esc(obj.label)} · "
                f"<span style='color:{color}'>{_esc(obj.status.value)}</span></h3>"
                f"<p>{_esc(obj.detail)}</p>"
                f"<p style='color:{theme.css(theme.muted())}'>confidence: "
                f"<b>{_esc(obj.confidence)}</b>: {_esc(CONFIDENCE.get(obj.confidence, ''))}</p>"
                + (f"<p><b>Evidence from the save</b></p><table>{rows}</table>" if rows else "")
            )
        else:
            self.link_detail.clear()

    def _fill_parts(self) -> None:
        t = self.parts
        t.setSortingEnabled(False)
        t.setRowCount(0)
        if self.result is None or self.result.save is None:
            return
        needle = self.parts_filter.text().strip().lower()
        only_fitted = self.parts_fitted.isChecked()
        for p in sorted(self.result.save.parts.values(), key=lambda p: p.name):
            if only_fitted and not p.installed:
                continue
            others = ", ".join(
                f"{k} {fmt(v)}"
                for k, v in sorted(p.fields.items())
                if k not in ("Installed", "Bolted", "Damaged")
            )
            if needle and needle not in p.name.lower() and needle not in others.lower():
                continue
            row = t.rowCount()
            t.insertRow(row)
            cells = [p.name, _yn(p.installed), _yn(p.bolted), _yn(p.damaged), others]
            for col, text in enumerate(cells):
                it = QTableWidgetItem(text)
                if col == 3 and p.damaged:
                    it.setForeground(theme.DANGER)
                if col == 1 and p.installed is False:
                    it.setForeground(theme.muted())
                t.setItem(row, col, it)
        t.setSortingEnabled(True)
        t.resizeColumnsToContents()

    def _fill_live(self) -> None:
        t = self.live
        t.setSortingEnabled(False)
        t.setRowCount(0)
        if self.result is None or self.result.save is None:
            return
        needle = self.live_filter.text().strip().lower()
        rows = [
            (name, k, fmt(v))
            for name, values in self.result.save.values.items()
            for k, v in values.items()
        ]
        if needle:
            rows = [r for r in rows if needle in r[1].lower() or needle in r[2].lower()]
        t.setRowCount(len(rows))
        for i, (name, k, v) in enumerate(rows):
            for col, text in enumerate((name, k, v)):
                t.setItem(i, col, QTableWidgetItem(text))
        t.setSortingEnabled(True)
        t.resizeColumnsToContents()

    def closeEvent(self, event: QCloseEvent) -> None:
        self._rescan_timer.stop()
        super().closeEvent(event)


def status_color(st: Status) -> QColor:
    return {
        Status.OK: theme.SUCCESS,
        Status.BROKEN: theme.DANGER,
        Status.LOOSE: theme.WARN,
        Status.WEAK: theme.WARN,
        Status.CHECK: theme.accent(),
    }.get(st, theme.muted())


def _yn(v: bool | None) -> str:
    return "" if v is None else ("yes" if v else "no")


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _now() -> str:
    from datetime import datetime

    return datetime.now().strftime("%H:%M:%S")
