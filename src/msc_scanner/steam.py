"""Find My Summer Car's save folder: Steam roots → libraries → Proton prefix (read-only).

Adapted from Saver (saver/platform/steam.py + linux.py).
"""

import logging
import os
from pathlib import Path

from msc_scanner.vdf import parse_vdf

log = logging.getLogger("msc_scanner.steam")

APP_ID = 516750
SAVE_SUBDIR = Path("AppData/LocalLow/Amistech/My Summer Car")
ENV_ROOTS = "MSC_SCANNER_STEAM_ROOTS"  # ':'-separated, replaces root detection (tests, odd setups)
ENV_SAVE_DIR = "MSC_SCANNER_SAVE_DIR"  # use this save folder directly


def _dedupe_existing(paths: list[Path]) -> list[Path]:
    out: list[Path] = []
    seen: set[Path] = set()
    for p in paths:
        try:
            if not (p / "steamapps").is_dir():
                continue
            r = p.resolve()
        except OSError:
            continue
        if r not in seen:
            seen.add(r)
            out.append(p)
    return out


def steam_roots(home: Path | None = None) -> list[Path]:
    """Existing Steam roots (native and Flatpak), or those in $MSC_SCANNER_STEAM_ROOTS."""
    env = os.environ.get(ENV_ROOTS)
    if env is not None:
        return _dedupe_existing([Path(p).expanduser() for p in env.split(":") if p])
    home = home or Path.home()
    return _dedupe_existing(
        [
            home / ".local/share/Steam",
            home / ".steam/steam",
            home / ".steam/root",
            home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
        ]
    )


def _libraries_from_vdf(root: Path) -> list[Path]:
    vdf = root / "steamapps" / "libraryfolders.vdf"
    try:
        data = parse_vdf(vdf.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError) as e:
        log.info("cannot read %s (%s); using the Steam root only", vdf, e)
        return []
    folders = next((v for k, v in data.items() if k.lower() == "libraryfolders"), None)
    if not isinstance(folders, dict):
        return []
    libs: list[Path] = []
    for value in folders.values():
        if isinstance(value, dict) and isinstance(value.get("path"), str):
            libs.append(Path(value["path"]))
        elif isinstance(value, str) and "/" in value:  # old format: "1" "/path"
            libs.append(Path(value))
    return libs


def library_paths(roots: list[Path]) -> list[Path]:
    """All Steam library folders (each root plus those in its libraryfolders.vdf), deduped."""
    candidates: list[Path] = []
    for root in roots:
        candidates.append(root)
        candidates.extend(_libraries_from_vdf(root))
    return _dedupe_existing(candidates)


def _compatdata(libs: list[Path]) -> Path | None:
    hits = [
        lib / "steamapps" / "compatdata" / str(APP_ID)
        for lib in libs
        if (lib / "steamapps" / "compatdata" / str(APP_ID) / "pfx").is_dir()
    ]
    if not hits:
        return None
    for lib in libs:  # prefer the library the game is installed in
        if (lib / "steamapps" / f"appmanifest_{APP_ID}.acf").is_file():
            for h in hits:
                if h.parents[2].resolve() == lib.resolve():
                    return h
    return hits[0]


def find_save_dir(home: Path | None = None) -> Path | None:
    """The My Summer Car save folder ($MSC_SCANNER_SAVE_DIR wins), or None if not found."""
    env = os.environ.get(ENV_SAVE_DIR)
    if env:
        return Path(env).expanduser()
    cd = _compatdata(library_paths(steam_roots(home)))
    if cd is None:
        return None
    return cd / "pfx" / "drive_c" / "users" / "steamuser" / SAVE_SUBDIR


def game_running(proc_root: Path = Path("/proc")) -> bool:
    """True if mysummercar.exe is running (Proton shows it as a Windows path in cmdline)."""
    try:
        entries = list(proc_root.iterdir())
    except OSError:
        return False
    for d in entries:
        if not d.name.isdigit():
            continue
        try:
            raw = (d / "cmdline").read_bytes()
        except OSError:
            continue
        for arg in raw.split(b"\0"):
            name = arg.decode("utf-8", "replace").replace("\\", "/").rsplit("/", 1)[-1]
            if name.lower() == "mysummercar.exe":
                return True
    return False
