"""Tuning baseline: settings that ran well, so a scan can say when one has moved since.

The baseline is a small TOML file the user owns (the scanner only reads it):

    # values that ran well
    [tuning]
    timing = 12.6         # distributor spark angle
    carb_mixture = 14.2   # stock carburettor idle/mixture screw

Default location: `$MSC_SCANNER_BASELINE`, else `$XDG_CONFIG_HOME/msc_scanner/baseline.toml`
(`~/.config/...`). `--print-baseline` prints one made from the current save; the user redirects it
into that file (the scanner itself never writes files).
"""

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from msc_scanner.save import SaveData


@dataclass(frozen=True, slots=True)
class Setting:
    key: str  # name in the baseline file
    code: str  # trouble code when the save differs
    system: str
    label: str
    part: str  # part base name in the save
    field: str  # field of that part
    tolerance: float  # differences up to this are "the same"
    advice: str


SETTINGS: tuple[Setting, ...] = (
    Setting(
        "timing",
        "I05",
        "Ignition",
        "ignition timing",
        "distributor",
        "SparkAngle",
        0.5,
        "Loosen the distributor, turn it back towards the baseline value and tighten it again.",
    ),
    Setting(
        "carb_mixture",
        "F06",
        "Fuel",
        "carburettor mixture screw",
        "carburator",
        "IdleAdjust",
        0.5,
        "Turn the carburettor's idle/mixture screw back towards the baseline value.",
    ),
    Setting(
        "twin_carb_mixture",
        "F06",
        "Fuel",
        "twin carburettor mixture screw",
        "twin carburators",
        "IdleAdjust",
        0.5,
        "Turn the twin carburettors' mixture screw back towards the baseline value.",
    ),
    *(
        Setting(
            f"racing_carb_{n}",
            "F06",
            "Fuel",
            f"racing carburettor {n} adjustment",
            "racing carburators",
            f"Adjust{n}",
            0.5,
            f"Turn racing carburettor {n} back towards the baseline value.",
        )
        for n in range(1, 5)
    ),
)
BY_KEY = {st.key: st for st in SETTINGS}


@dataclass(slots=True)
class Baseline:
    path: Path | None = None
    values: dict[str, float] = field(default_factory=dict)  # setting key -> value
    error: str = ""  # the file exists but can't be used


def default_path() -> Path:
    env = os.environ.get("MSC_SCANNER_BASELINE")
    if env:
        return Path(env).expanduser()
    config = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(config) / "msc_scanner" / "baseline.toml"


def load_baseline(path: Path | None = None) -> Baseline:
    """Read the baseline file. No file: an empty baseline. A bad file: `error` says why."""
    path = path or default_path()
    if not path.is_file():
        return Baseline()
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        return Baseline(path, error=str(e))
    tuning = data.get("tuning", {})
    if not isinstance(tuning, dict):
        return Baseline(path, error="[tuning] must be a table")
    values: dict[str, float] = {}
    bad: list[str] = []
    for key, value in tuning.items():
        if key not in BY_KEY or isinstance(value, bool) or not isinstance(value, int | float):
            bad.append(key)
        else:
            values[key] = float(value)
    bad += [f"{key} (outside [tuning])" for key in data if key != "tuning"]
    error = f"unknown or non-numeric settings: {', '.join(bad)}" if bad else ""
    return Baseline(path, values, error)


def current_value(s: SaveData, st: Setting) -> float | None:
    """The setting's value in the save, if that part is installed."""
    p = s.part(st.part)
    if p is None or not p.installed:
        return None
    v = p.fields.get(st.field)
    return float(v) if isinstance(v, int | float) and not isinstance(v, bool) else None


def baseline_toml(s: SaveData) -> str:
    """A baseline file made from the save's current tuning (for --print-baseline)."""
    lines = [
        "# My Summer Car scanner: tuning baseline (values that ran well).",
        "# The scanner compares each scan against these. Edit freely; remove a line to stop",
        "# checking it.",
        "",
        "[tuning]",
    ]
    for st in SETTINGS:
        v = current_value(s, st)
        if v is not None:
            lines.append(f"{st.key} = {round(v, 2)}  # {st.label} ({st.part} {st.field})")
    return "\n".join(lines) + "\n"
