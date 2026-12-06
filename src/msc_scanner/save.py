"""Load a My Summer Car save (read-only) into plain data the rules and the UI work on."""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from msc_scanner import es2

MAIN = "defaultES2File.txt"  # world, player and car parts
ITEMS = "items.txt"  # loose items: batteries, spark plugs, oil filter, fluids…
FILES = (MAIN, ITEMS)

# Tagged part keys, e.g. fuel pump(Clone)Installed or coil spring(rlxxx)Bolted
_PART_KEY = re.compile(r"^(?P<name>.+?)\((?P<tag>[^()]*)\)(?P<field>[A-Za-z][A-Za-z0-9]*)$")
# "halfshaft_flInstalled", "IK_wishbone_frBolted", "hubcap2Installed" (parts without a tag)
_BARE_PART_KEY = re.compile(
    r"^(?P<name>[A-Za-z][A-Za-z0-9_]*?)(?P<field>Installed|Bolted|Damaged)$"
)
_BARE_SIDE = re.compile(r"^(?P<base>.+?)_(?P<side>fl|fr|rl|rr)$")
# "spark plug3Installed", "battery1Charge", "oil filter1Dirt"
_ITEM_KEY = re.compile(r"^(?P<name>[a-z][a-z ]*?)(?P<num>\d+)(?P<field>[A-Z][A-Za-z0-9]*)$")
_SIDES = {"fl": "front left", "fr": "front right", "rl": "rear left", "rr": "rear right"}
# Sides only ever found in a tag, padded to 5 with x: 'rearlight(leftx)', 'rearlight(right)'.
# (Not matched as words: 'headlight left' is a part name of its own.)
_TAG_SIDES = {"left": "left", "right": "right"}
_SIDE_NAMES = _SIDES | _TAG_SIDES


@dataclass(slots=True)
class Part:
    """One car part from the main save file, e.g. 'fuel pump' with Installed/Bolted/Damaged."""

    key: str  # "fuel pump(Clone)", unique; the prefix of its keys in the save
    name: str  # "fuel pump", "coil spring (rear left)"
    base: str = ""  # name without the side: "coil spring"
    side: str = ""  # "fl" / "fr" / "rl" / "rr" / "left" / "right" or ""
    fields: dict[str, es2.Scalar] = field(default_factory=dict)

    @property
    def norm(self) -> str:
        """Letters/digits only, lowercase, plus the side: matches '<Name>Tightness' keys."""
        return normalize(self.base or self.name) + self.side

    @property
    def installed(self) -> bool | None:
        v = self.fields.get("Installed")
        return v if isinstance(v, bool) else None

    @property
    def bolted(self) -> bool | None:
        v = self.fields.get("Bolted")
        return v if isinstance(v, bool) else None

    @property
    def damaged(self) -> bool | None:
        v = self.fields.get("Damaged")
        return v if isinstance(v, bool) else None


@dataclass(slots=True)
class Item:
    """One numbered loose item from items.txt, e.g. battery 1 or spark plug 3."""

    kind: str  # "battery", "spark plug"
    number: int
    fields: dict[str, es2.Scalar] = field(default_factory=dict)

    def get(self, name: str) -> es2.Scalar | None:
        return self.fields.get(name)


@dataclass(slots=True)
class SaveData:
    folder: Path
    values: dict[str, dict[str, es2.Scalar]]  # file name -> key -> scalar
    modified: dict[str, datetime]  # file name -> last write time (local)
    missing: list[str]  # expected files that aren't there
    partial: list[str]  # files that don't parse to the end (truncated/garbled: game mid-save?)
    bolts: dict[str, list[int]]  # "<Name>Bolts" lists: name -> tightness of each bolt (8 = tight)
    parts: dict[str, Part]  # part key -> Part
    items: dict[str, list[Item]]  # item kind -> items, by number
    cache: dict = field(default_factory=dict)  # derived data (e.g. circuits), computed once

    @property
    def is_save(self) -> bool:
        """False if neither save file is there (wrong folder)."""
        return len(self.missing) < len(FILES)

    def main(self, key: str) -> es2.Scalar | None:
        """A value from the main save file."""
        return self.values.get(MAIN, {}).get(key)

    def part(self, name: str) -> Part | None:
        """The first part whose name is exactly `name` (tags like (Clone) are ignored)."""
        return next((p for p in self.parts.values() if p.name == name), None)

    def parts_named(self, base: str) -> list[Part]:
        """All parts with this base name (e.g. every 'discbrake' side)."""
        return [p for p in self.parts.values() if (p.base or p.name) == base]

    def number(self, key: str) -> float | None:
        v = self.main(key)
        return float(v) if isinstance(v, int | float) and not isinstance(v, bool) else None


def normalize(text: str) -> str:
    """'Cylinder head' / 'Cylinderhead' / 'Discbrake_FL' -> 'cylinderhead' / 'discbrakefl'."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _split_side(name: str, tag: str) -> tuple[str, str]:
    """(base, side) from a name and its tag: 'strut fl'+'xxxxx' or 'shock absorber'+'rlxxx'."""
    if tag.endswith("xxx") and tag[:2] in _SIDES:
        return name, tag[:2]
    if tag.rstrip("x") in _TAG_SIDES:
        return name, tag.rstrip("x")
    words = name.split(" ")
    sides = [w for w in words if w in _SIDES]
    if len(sides) == 1:  # "strut fl" or "strut fl rally"
        return " ".join(w for w in words if w != sides[0]), sides[0]
    return name, ""


def build_parts(values: dict[str, es2.Scalar]) -> dict[str, Part]:
    parts: dict[str, Part] = {}

    def get(pkey: str, base: str, side: str) -> Part:
        part = parts.get(pkey)
        if part is None:
            name = f"{base} ({_SIDE_NAMES[side]})" if side else base
            part = parts[pkey] = Part(pkey, name, base, side)
        return part

    for key, value in values.items():
        m = _PART_KEY.match(key)
        if m:
            base, side = _split_side(m["name"], m["tag"])
            get(f"{m['name']}({m['tag']})", base, side).fields[m["field"]] = value
            continue
        m = _BARE_PART_KEY.match(key)
        if m:
            raw = m["name"].removeprefix("IK_")
            sm = _BARE_SIDE.match(raw)
            base, side = (sm["base"], sm["side"]) if sm else (raw, "")
            get(m["name"], base.replace("_", " "), side).fields[m["field"]] = value
    return parts


def build_items(values: dict[str, es2.Scalar]) -> dict[str, list[Item]]:
    found: dict[tuple[str, int], Item] = {}
    for key, value in values.items():
        m = _ITEM_KEY.match(key)
        if not m:
            continue
        k = (m["name"].strip(), int(m["num"]))
        item = found.get(k)
        if item is None:
            item = found[k] = Item(k[0], k[1])
        item.fields[m["field"]] = value
    out: dict[str, list[Item]] = {}
    for (kind, _num), item in sorted(found.items()):
        out.setdefault(kind, []).append(item)
    return out


_BOLT = re.compile(r"^int\((-?\d+)\)$")


def read_bolts(data: bytes) -> dict[str, list[int]]:
    """Per-bolt tightness from '<Name>Bolts' entries (lists of 'int(8)' strings)."""
    out: dict[str, list[int]] = {}
    for e in es2.iter_entries(data):
        if not e.key.endswith("Bolts") or e.key in ("Bolts",):
            continue
        items = es2.read_string_list(e.payload)
        if items is None:
            continue
        vals = [int(m[1]) for it in items if (m := _BOLT.match(it))]
        if items and len(vals) == len(items):  # empty list: no fasteners, nothing to check
            out[e.key[: -len("Bolts")]] = vals
    return out


def load_save(folder: Path) -> SaveData:
    """Read the save files in folder. Never writes; missing or garbled files yield less data."""
    folder = Path(folder)
    values: dict[str, dict[str, es2.Scalar]] = {}
    modified: dict[str, datetime] = {}
    missing: list[str] = []
    partial: list[str] = []
    bolts: dict[str, list[int]] = {}
    for name in FILES:
        path = folder / name
        try:
            data = path.read_bytes()
            mtime = path.stat().st_mtime
        except OSError:
            missing.append(name)
            continue
        values[name] = es2.read_scalars(data)
        if not es2.parses_completely(data):
            partial.append(name)
        if name == MAIN:
            bolts = read_bolts(data)
        modified[name] = datetime.fromtimestamp(mtime, UTC).astimezone()
    return SaveData(
        folder=folder,
        values=values,
        modified=modified,
        missing=missing,
        partial=partial,
        bolts=bolts,
        parts=build_parts(values.get(MAIN, {})),
        items=build_items(values.get(ITEMS, {})),
    )
