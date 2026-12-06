# uikit

Small, app-independent building blocks for PySide6 desktop apps. Extracted from Saver.

- **No app imports.** `uikit` depends only on PySide6 and the standard library. Saver's test suite
  enforces this (`tests/test_layering.py`).
- **Palette-driven.** Every colour derives from the running palette, so light and dark themes (e.g.
  KDE Breeze / Breeze Dark) both stay readable. Accents are used for text, outlines and light tints,
  not large solid fills.

## What's inside

| Module | What it gives you |
|---|---|
| `uikit.theme` | `apply_app_theme(app)` (desktop font, avoids Qt's "Sans Serif 9" fallback); colour tokens `accent()`, `text()`, `base()`, `muted()`, `faint()`, `soft_accent()`, `WARN`, `DANGER`, `SUCCESS`, `STAR`; helpers `mix`, `tint`, `css`, `hex_`, `set_color`, `make_muted`, `style_font`, `apply_soft_selection(view)`; style snippets `primary_button_css`, `pill_css`, `banner_css`, `indicator_css` |
| `uikit.workers` | `run_in_background(parent, fn, *args, on_done=, on_error=None, busy_text=, **kwargs)`: runs `fn` in the thread pool and calls back **on the UI thread**. Calls `parent.begin_busy/end_busy/show_error` if present |
| `uikit.busy` | `BusyIndicator(status_bar)`: re-entrant busy counter + status text + indeterminate progress; `changed(bool)` signal |
| `uikit.prompt` | `Prompter` protocol (`message(kind, title, text)`, `ask(title, text) -> bool`), `QtPrompter` (QMessageBox), `RecordingPrompter` (test double) |
| `uikit.state` | `WindowState(ini_path)`: save/restore window geometry, splitters, header layouts, small values |
| `uikit.actions` | `ActionSpec` + `ActionRegistry`: declare each action once (text, icon, shortcut, tip, `enabled_when`), then `build_menu_bar`, `fill_toolbar(primary=…)`, `context_menu`, `update()` |
| `uikit.icons` | `theme_icon(name, fallback, widget)`: desktop theme icon with a QStyle fallback |
| `uikit.formatting` | `human_size`, `local_time` ("1 Nov 2026, 05:30"), `short_time`, `local_date`, `relative`, `truncate`, `parse_iso` |
| `uikit.widgets` | `BannerArea`/`Banner` (dismissable tinted notices with ≤2 actions), `SectionTitle`, `PillGroup` (exclusive toggle pills), `EmptyState` (centred message over an item view), `TwoLineDelegate` (dot + bold title + muted subtitle rows), `PathList` (editable folder list with Add…/Remove; you pass the picker), `TitleBar` (big title + muted subtitle), `StatusLine` (one rich line: emphasised text + muted ` · detail`, plain text in, hidden when cleared) |
| `uikit.dialogs` | `CheckListDialog(title, [CheckItem(key, label, value, description)], heading=, note=, blocked=, ok_text=)`: on/off options; `changes()` returns only flipped keys; `value=None` = unavailable; `blocked` disables everything and shows a warning |

## Minimal example

```python
import sys

from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QVBoxLayout, QWidget

from uikit import theme
from uikit.actions import ActionRegistry, ActionSpec
from uikit.busy import BusyIndicator
from uikit.prompt import QtPrompter
from uikit.widgets import BannerArea, PillGroup, SectionTitle
from uikit.workers import run_in_background


class Demo(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.prompter = QtPrompter(self)
        self.status = BusyIndicator(self.statusBar())
        body = QWidget()
        lay = QVBoxLayout(body)
        self.banners = BannerArea()
        lay.addWidget(self.banners)
        lay.addWidget(SectionTitle("Items"))
        self.pills = PillGroup()
        for key, caption in (("all", "All"), ("new", "New")):
            self.pills.add(key, caption)
        lay.addWidget(self.pills)
        lay.addWidget(QLabel("Hello"), 1)
        self.setCentralWidget(body)

        self.actions = ActionRegistry(self)
        self.actions.add(
            ActionSpec("work", "&Do work", "system-run", shortcut="Ctrl+W",
                       enabled_when=lambda: not self.status.busy),
            self.do_work,
        )
        self.actions.build_menu_bar(self.menuBar(), [("&File", ["work"])])
        self.status.changed.connect(lambda _busy: self.actions.update())

    # hooks used by run_in_background
    def begin_busy(self, text: str) -> None:
        self.status.begin(text)

    def end_busy(self) -> None:
        self.status.end()

    def show_error(self, exc: BaseException) -> None:
        self.prompter.message("warning", "Demo", str(exc))

    def do_work(self) -> None:
        run_in_background(self, sum, range(10_000_000), busy_text="Summing…",
                          on_done=lambda n: self.banners.set("done", "info", f"Sum: {n}"))


app = QApplication(sys.argv)
theme.apply_app_theme(app)
win = Demo()
win.show()
sys.exit(app.exec())
```

## Rules of thumb

- Keep app logic out of widgets: pass plain data and callables in (see Saver's `RestoreDialog(plan,
  game_name, is_running=…)`), and route message boxes through a `Prompter` so flows are testable.
- Call `theme.apply_soft_selection(view)` on item views for calm selection colours.
- Use one `primary` action per window (`fill_toolbar(…, primary="…")`).

## Using it in an app

uikit lives in its own repo (`ai_core/uikit`). Apps vendor a copy of `src/uikit/` and its tests so
they stay self-contained; Saver refreshes its copy with `scripts/sync-uikit.sh` (the commit it came
from is in `src/uikit/VENDORED`). Change uikit in its repo, bump `__version__`, add a CHANGELOG entry,
commit, then sync into each app.
