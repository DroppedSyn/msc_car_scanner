# My Summer Car Scanner

An **OBD2-style diagnostic scanner for [My Summer Car](https://store.steampowered.com/app/516750/My_Summer_Car/) saves.**
It reads your save and tells you what's wrong with the Satsuma: an empty carburettor, a loose
battery terminal, a missing fuse, an untightened bolt on the radiator, a wheel with loose nuts…
with the exact save values behind every finding.

It is **strictly read-only**: it never changes, moves or deletes anything in your save folder.

- **Trouble codes** for 10 systems: fuel, electrical, ignition, engine, cooling, drivetrain,
  steering & suspension, brakes & clutch, wheels & tyres, body & inspection.
- **Electrical circuit scan**: power supply, starting, ignition, fuse box, charging, lights, dash
  & gauges and radiator fan, each as a chain of links from the battery, showing *where* a circuit
  is broken.
- **Per-bolt checks**: finds the one bolt you forgot ("radiator: bolt 3 of 4 not tight"), and
  lists every other fitted part the save marks as not bolted down.
- **Tuning baseline**: remembers the ignition timing and carburettor settings that ran well and
  tells you when one has moved.
- **Save-to-save comparison**: what wore since your last save, and coolant disappearing without a
  leak (a blown head gasket).
- **Parts** and **Live data** views of everything in the save, searchable.
- **Auto-rescan** whenever the game saves; a text/JSON report for the terminal or for asking for
  help.

## Requirements

- Linux, with My Summer Car installed through Steam (Proton). The save folder is found
  automatically from your Steam libraries; any other folder can be picked by hand.
- Python 3.14 (the setup script creates a private virtual environment; nothing is installed
  system-wide). The only runtime dependency is PySide6.

## Install

```sh
git clone https://github.com/DroppedSyn/msc_car_scanner.git
cd msc_car_scanner
./setup.sh                 # creates .venv with PySide6 (+ pytest, pytest-qt, ruff for development)
./setup.sh --desktop       # optional: adds "My Summer Car scanner" to your application menu
```

`./setup.sh --no-dev` skips the development tools, `--recreate` rebuilds the environment and
`--uninstall-desktop` removes the menu entry.

## Use

```sh
./mysummercar_scanner.sh                     # the scanner window
./mysummercar_scanner.sh --report            # text report in the terminal
./mysummercar_scanner.sh --report -v         # … with the save values behind each finding
./mysummercar_scanner.sh --json              # machine-readable findings
./mysummercar_scanner.sh --save-dir PATH     # scan another folder (e.g. a copy of a save)
./mysummercar_scanner.sh --print-baseline    # tuning baseline from the current save (see below)
./mysummercar_scanner.sh --report --compare OLD_DIR   # also compare with an earlier save
```

My Summer Car only writes its save files when you **save or quit**, so the scanner always shows
the state of your last save. With the window open, it rescans by itself after each save and
compares the new save with the one before: keep it open while you play to see what wore on each
drive. In the terminal, `--compare` does the same with a copy of an earlier save (for example one
restored from a backup).

### The window

| Part | What it shows |
|---|---|
| System pills | One per system; the dot shows its worst problem (red fault, orange warning, blue check, green OK). Click to filter. |
| Trouble codes | Most severe first. Select one for what it means, what to do, how sure the scanner is and the save values it is based on. |
| Electrical | Every circuit, link by link, with the first broken link as the verdict. |
| Parts | Every car part: installed, bolted, damaged and its other values. |
| Live data | Every value in the save files (try filtering for `Tightness`, `Bolts`, `fuse`, `battery`). |
| Copy report | Puts a full text report with evidence on the clipboard. |

### Tuning baseline

Once the engine runs well (no knocking, air/fuel ratio in the green), save the game and store its
tuning as your baseline:

```sh
mkdir -p ~/.config/msc_scanner
./mysummercar_scanner.sh --print-baseline > ~/.config/msc_scanner/baseline.toml
```

The file is plain text you can edit:

```toml
[tuning]
timing = 12.6        # distributor spark angle
carb_mixture = 14.2  # carburettor idle/mixture screw
```

Every scan then compares the save with it: **I05** (timing) and **F06** (carburettor) say
"matches your baseline" or "moved from your baseline: 18.6 (baseline 12.6)". Settings for twin or
racing carburettors (`twin_carb_mixture`, `racing_carb_1` … `racing_carb_4`) are checked when
those carburettors are fitted. Use `--baseline PATH` or `MSC_SCANNER_BASELINE` for another file. The
scanner only reads this file; it never writes it.

## How far can you trust a code?

Every finding says how it knows:

| Confidence | Meaning |
|---|---|
| `save` | The save says exactly this (a part is not installed, a bolt reads 0). |
| `community` | Meaning or threshold taken from player reports and guides, not verified. |
| `guess` | A heuristic; treat it as a hint. |

Severities: **Fault** (stops the car or breaks something), **Warning** (likely a problem),
**Check** (have a look; may be nothing), **Info** (a reading).

Some deliberate limits:

- The save has no voltages or resistances. An electrical "bad connection" means missing, not
  connected, loose or damaged. Which fuse feeds which circuit isn't recorded.
- Values whose scale is unknown (tyre wear, ignition timing, idle screw) are shown as readings,
  never judged; compare timing and carburettor against your own baseline instead. Part wear
  readings count down as parts wear, but their scale isn't known either.
- Known noise is ignored: every wire reports "not bolted" even when it works, and parts without
  bolts (timing chain, coil springs, fuel tank pipe, air/fuel ratio gauge) report it too. A part
  that clips on but isn't on that list yet shows up as a **T04** check: please report it.
- Values a save or game version doesn't have are skipped: you get fewer codes, never invented ones.
  A save file caught half-written while the game is saving is reported as such, with no other
  checks run.

Found a wrong code? [Open an issue](https://github.com/DroppedSyn/msc_car_scanner/issues) with the
code, what you saw in the game, and (if you like) the `--report -v` output.

## Codes at a glance

| Codes | What is checked |
|---|---|
| F | Fuel tank level, fuel in the carburettor, carburettor dirt, fuel system parts; F06 carburettor vs your baseline |
| E, E10–E16 | Battery in the car (charge, capacity), then each electrical circuit: terminals and cables (per bolt), wires, starter, alternator, belt, regulator, 7 fuses, headlights and bulbs, rear lights, dashboard and gauges |
| I | Spark plugs (count, tightness, duplicate socket), distributor, timing reading; I05 timing vs your baseline |
| N | Engine parts, oil level, oil filter, valve clearances, wear readings; N41 head gasket worn, N42 wear since the previous save, N43 head gasket leaking coolant, N44 pistons/crankshaft/rocker shaft nearly worn out |
| E30, F30, D30 | Starter / alternator, fuel pump, clutch / gearbox nearly worn out (wear ≤ 10) or worn out (≤ 0) |
| C | Radiator, hoses, water pump, coolant level, radiator fan; C22 coolant lost since the previous save; C30 water pump wear; C31 overheating risk (every cause in one line: coolant, head gasket, oil, water pump, hoses, fan belt, fan) |
| D, S, B | Drivetrain, steering & suspension (incl. wheel alignment), brakes & clutch and their fluids |
| W | A wheel on every corner, loose wheel nuts, tyre wear spread |
| T | Fasteners: installed parts with nothing tightened, exactly which bolts are loose, left/right mismatches, T04 any other part not bolted down |
| X | Windshield, inspection |
| Z | Save file incomplete (caught mid-save), Z02 tuning baseline file unreadable |

## Development

```sh
.venv/bin/ruff format . && .venv/bin/ruff check . && .venv/bin/pytest
```

- `src/msc_scanner/`: `save.py` reads the Easy Save 2 files, `rules.py` holds the checks,
  `electrical.py` the circuit model, `baseline.py` the tuning baseline, `ui/` the PySide6 window
  (the only code that imports Qt).
- Tests build synthetic saves in code (`tests/builders/car.py`: a healthy car that each test
  breaks in one specific way). **No real save files are ever committed.**
- `tests/test_layering.py` enforces the architecture and that the scanner contains no
  file-writing code.
- See [AGENTS.md](AGENTS.md) for the contributor rules and how to write a new check.

`src/uikit/` is a vendored copy of a small PySide6 widget kit shared with
[Saver](https://github.com/DroppedSyn/Saver), a backup tool for game saves by the same author; the
Easy Save 2 reader also comes from Saver. Don't edit `src/uikit/` here (maintainers sync it with
`scripts/sync-uikit.sh`).

## License

Licensed under the [Apache License, Version 2.0](LICENSE).

My Summer Car is a game by Amistech Games. This is an unofficial fan tool, not affiliated with or
endorsed by Amistech. It contains no game files or assets.
