# My Summer Car scanner

A read-only "OBD2 scanner" for **My Summer Car** saves (Steam/Proton on Linux). It reads your save
and lists trouble codes for the Satsuma: fuel, electrics, ignition, engine, cooling, drivetrain,
steering & suspension, brakes, wheels and body. **It never changes the save.**

Built with the same tech as [Saver](../project_saver) (PySide6 + a vendored copy of `uikit`).

## Use

```sh
./setup.sh                      # once: creates .venv (PySide6, pytest, ruff)
./setup.sh --desktop            # optional: add it (with its icon) to your application menu
./mysummercar_scanner.sh        # GUI
./mysummercar_scanner.sh --report [-v]      # text report (-v: with evidence)
./mysummercar_scanner.sh --json             # machine-readable
./mysummercar_scanner.sh --save-dir PATH    # scan another folder (e.g. a copy)
```

The save folder is found via Steam (`libraryfolders.vdf` → `compatdata/516750/pfx/…/AppData/
LocalLow/Amistech/My Summer Car`). Env overrides: `MSC_SCANNER_SAVE_DIR`, `MSC_SCANNER_STEAM_ROOTS`.

### The window

- **System pills** (Fuel, Electrical, …): the dot shows the worst problem in that system
  (red fault, orange warning, blue check, green OK). Click one to filter the codes.
- **Trouble codes**: most severe first. Select one to see what it means, what to do, how sure the
  scanner is, and the exact save values (*evidence*) it is based on. Untick *Show readings* to hide
  plain readings (fuel level, battery %, oil, timing…).
- **Electrical**: the car's circuits as chains of links from the battery: *Power supply*,
  *Starting (cranking)*, *Ignition (spark)*, *Fuse box* (7 fuses), *Charging* (alternator, belt,
  regulator), *Lights* (switch, harness, headlights, bulbs, rear lights), *Dashboard & gauges*,
  *Radiator fan* and optional *Accessories*. Each circuit says **where it is broken** (the first
  bad link) and what fails because of it; select a link to see the save values behind it.
- **Parts**: every car part with installed / bolted / damaged and its other values (filterable).
- **Live data**: every value in the save files, filterable (try `Tightness`, `Wear`, `battery`).
- **Copy report** (Ctrl+Shift+C) copies a text report with evidence, handy for asking for help.
- The scanner **rescans by itself** when the game saves. While the game runs, it shows the state of
  the *last save* (My Summer Car only writes the files when you save or quit).

## How sure are the codes?

Each code states its confidence:

| Confidence | Meaning |
|---|---|
| `save` | The save says exactly this (a part is not installed, a value is 0). |
| `community` | Meaning or threshold from player reports / wikis, not verified. |
| `guess` | A heuristic threshold; treat it as a hint. |

Severities: **Fault** (stops the car or breaks something), **Warning** (likely a problem),
**Check** (maybe nothing, have a look), **Info** (a reading).

Things the scanner deliberately does *not* flag: `Bolted = no` on wiring (every wire reports it, even
when it works) and on parts without bolts (timing chain, coil springs). Values whose meaning isn't
known (wear, tyre wear, ignition timing, idle screw) are shown as readings, not judged. The save
has no voltages, so an electrical "bad connection" means missing, not connected, loose or damaged;
which fuse feeds which circuit isn't recorded, and fuse values other than 1 are flagged as *check*.

### What it checks

| Codes | Checks |
|---|---|
| F | Fuel tank level, fuel in the carburettor, carb dirt, fuel parts, fuel tank pipe |
| E | Battery fitted, charge % and lost capacity of the battery in the car (spare batteries are shown as readings) |
| E10–E16 | Electrical circuits (see the Electrical tab): every link that is missing, not connected, loose (per-bolt), damaged, a missing/unusual fuse, missing bulbs or alternator belt. A broken link is reported once, in the circuit it belongs to |
| I | Spark plugs (count, tightness, duplicate socket), distributor timing reading |
| N | Engine parts, oil level, oil filter, valve clearances, wear readings |
| C | Radiator, hoses, water pump, coolant level, radiator fan wiring |
| D / S / B | Drivetrain, steering & suspension, brakes & clutch parts, fluids, wheel alignment |
| W | A wheel on every corner (from the save's `Corner` values), loose wheel nuts, tyre wear spread |
| T | Bolt tightness: installed parts with no bolt or screw tightened, exactly which bolts are loose (from the save's per-bolt lists), left/right sides that don't match |
| X | Windshield, inspection, headlights |
| Z | Save file incomplete (the game was still writing it): no other checks run, to avoid false faults |

Every check skips values the save doesn't have, so a different game version gives fewer codes, never
false ones. A folder without save files is reported as such, not as a healthy car.

## Develop

```sh
.venv/bin/ruff format . && .venv/bin/ruff check . && .venv/bin/pytest
```

See [AGENTS.md](AGENTS.md) for the rules (read-only, no real save bytes in tests, vendored uikit).
