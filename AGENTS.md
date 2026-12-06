# AGENTS.md: working on the My Summer Car scanner

## Hard rules

1. **Read-only.** The scanner never writes, moves or deletes anything in a save folder (or anywhere
   else). `tests/test_layering.py::test_scanner_never_writes_files` enforces this on the source.
   The tuning baseline (`~/.config/msc_scanner/baseline.toml`) is only read; `--print-baseline`
   prints to stdout and the user redirects it. Tests point `MSC_SCANNER_BASELINE` at nothing.
2. **Venv only:** `.venv/bin/python`, `.venv/bin/pytest`, `.venv/bin/ruff`, `./mysummercar_scanner.sh`.
   Broken/missing venv: `./setup.sh` (or `--recreate`). Dependencies: runtime PySide6 only; dev
   pytest, pytest-qt, ruff. Adding anything needs the user's OK.
3. **No real save bytes in the repo.** Tests build saves in code (`tests/builders/car.py`: a healthy
   car; each test breaks one thing via `main=` / `items=` / `drop=`). Tests never read real paths
   (`tests/conftest.py` points Steam detection at an empty scratch folder).
4. **Layering:** only `src/msc_scanner/ui/` imports Qt; `src/uikit/` never imports the scanner.
5. **uikit is vendored** from `../uikit`: never edit `src/uikit/` or `tests/uikit/` here. Change
   uikit in its repo, commit, then run `scripts/sync-uikit.sh`.
6. **Before every commit:** `.venv/bin/ruff format . && .venv/bin/ruff check . && .venv/bin/pytest`.
   Conventional Commits; work on branches and merge with `--no-ff` once `main` exists.

## Layout

| Path | Role |
|---|---|
| `src/msc_scanner/es2.py` | Tolerant, read-only Easy Save 2 reader (copied from Saver, writers removed) |
| `src/msc_scanner/steam.py`, `vdf.py` | Find the save via Steam libraries and the Proton prefix; `/proc` game check |
| `src/msc_scanner/save.py` | `load_save()` → `SaveData`: raw values per file, `Part`s (from `name(tag)Field` and bare `name_flField` keys, with side), numbered `Item`s from items.txt |
| `src/msc_scanner/electrical.py` | Circuits (power, starting, ignition, fuses, charging, lights, dash, fan, extras) as ordered `Link`s with a `Status`; `rules.electrical_circuits` turns problem links into findings (links marked `reported_elsewhere` are skipped) |
| `src/msc_scanner/rules.py` | Every check. `REQUIRED` table + per-system rule functions → `Finding`s; `scan(s, baseline)` |
| `src/msc_scanner/baseline.py` | Tuning baseline: `SETTINGS` (timing, carburettors), `load_baseline` (TOML, never raises), `baseline_toml` |
| `src/msc_scanner/report.py` | Text / JSON reports (CLI, Copy report) |
| `src/msc_scanner/ui/` | The window (`window.py`); scans run off the UI thread via `uikit.workers` |

## Writing a rule

- Base it on values you have seen in a real save (inspect a **copy** of the save, read-only).
- Give every `Finding` its evidence (exact keys and values) and an honest `confidence`
  (`save` / `community` / `guess`). Unknown meaning → show it as `Severity.INFO`, don't judge.
- Missing keys → skip silently. Never flag known noise (see the module docstring in `rules.py`).
- Add a test in `tests/test_rules.py` that breaks exactly that thing in the healthy car and checks
  the healthy car still has no problems.

Lessons so far: `wiring_*` parts always report `Bolted=False`, and so do parts with no fasteners
(`NO_BOLTS` in `rules.py`: timing chain, coil springs, fuel tank pipe, AFR gauge; the last two
confirmed by the player in the game); rear lights use word tags (`rearlight(leftx)`, `(right)`);
`Wear*` values count down as parts wear (a knocking engine took `WearHeadgasket` 10.8 → 8.1 in
~20 minutes; at 6.1 the cheap stock gasket burned coolant: white smoke, radiator `Water` 4.7 →
3.9 in one drive, so N41 warns at ≤ 10 and faults at ≤ 7, and `rules.compare` flags the coolant
loss); the save has no usable clock (only `WorldDay`/`WorldTime` hours), so wear is compared
save-to-save, not per hour; the gasket then went `Damaged=True` at wear -1.5 and the oil went
3.0 → 0.01 in one drive (filter, pan and rocker cover all tight), so other wear parts are treated
as worn out at ≤ 0 and nearly at ≤ 10 (`WEAR_SYSTEMS`); `C31` collects every overheating cause; the battery charger's gauge is easy to
misread, so trust `batteryNCharge / batteryNChargeMax`; `<Name>Tightness` adds 8 per tightened bolt and `<Name>Bolts` lists each bolt (`int(8)` = tight); fuse
holders read `Fuse = 1` when fine; wear scale unknown beyond "down = worn" (new plugs ~100, but a
new alternator belt reads 0).
