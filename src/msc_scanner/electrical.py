"""The Satsuma's electrics as circuits: chains of links from the battery to what they power.

Each link reads only what the save records: a part or wire is connected or not, how tight its
bolts are, fuse holders, bulbs, the alternator belt. The save has no voltages or resistances, so
"bad connection" here means missing, not connected, loose, damaged or (for fuses) an unusual value.

The circuit layout comes from the game's wiring guides (main harness connector → battery, starter,
fuse box → ignition, dash and lights) and from real saves; which fuse feeds what is not recorded.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum

from msc_scanner.save import SaveData

BOLT = 8  # a fully tightened bolt
# <Name>Bolts / <Name>Tightness entries the circuits report on; rules.bolts skips these.
CIRCUIT_BOLT_NAMES = frozenset(
    {"Electrics", "Starter", "Alternator", "Dashboard", "DashboardMeters", "GaugeClock",
     "HeadlightLeft1", "HeadlightRight1", "WiringBatteryPlus", "WiringBatteryMinus",
     "WiringStarter"}
)  # fmt: skip
# Part base names the circuits report on (not bolted, damaged, ...); rules.unbolted skips these.
CIRCUIT_PARTS = frozenset(
    {"electrics", "starter", "distributor", "alternator", "headlight left", "headlight right",
     "dashboard", "dashboard meters", "clock gauge", "rpm gauge", "battery_terminal_plus",
     "battery_terminal_minus"}
)  # fmt: skip
FUSE_HOLDERS = 7
FUSE_OK = 1  # every fuse in a car whose electrics work reads 1; other values are unexplained


class Status(Enum):
    OK = "OK"
    BROKEN = "Broken"  # missing / not connected / damaged
    LOOSE = "Loose"  # connected, but bolts not tight
    WEAK = "Weak"  # e.g. low battery
    CHECK = "Check"  # unusual value we can't explain
    OPTIONAL = "Not fitted"  # optional extra that isn't installed
    UNKNOWN = "No data"  # the save doesn't have it

    @property
    def is_problem(self) -> bool:
        return self in (Status.BROKEN, Status.LOOSE, Status.WEAK, Status.CHECK)


@dataclass(slots=True)
class Link:
    label: str
    status: Status
    detail: str = ""
    evidence: list[tuple[str, str]] = field(default_factory=list)
    confidence: str = "save"
    reported_elsewhere: bool = False  # another rule already makes a finding for this


@dataclass(slots=True)
class Circuit:
    key: str  # "power", "starting", …
    name: str
    purpose: str  # what fails when it is broken
    links: list[Link]
    severity: int  # rules.Severity value when a link is broken (kept as int: no import cycle)
    system: str = "Electrical"

    @property
    def first_problem(self) -> Link | None:
        return next((lk for lk in self.links if lk.status.is_problem), None)

    @property
    def status(self) -> Status:
        problems = [lk.status for lk in self.links if lk.status.is_problem]
        for st in (Status.BROKEN, Status.LOOSE, Status.WEAK, Status.CHECK):
            if st in problems:
                return st
        if self.links and all(lk.status == Status.OPTIONAL for lk in self.links):
            return Status.OPTIONAL
        if any(lk.status == Status.UNKNOWN for lk in self.links):
            return Status.UNKNOWN  # can't call it OK without the data
        return Status.OK

    @property
    def verdict(self) -> str:
        p = self.first_problem
        if p is None:
            if self.status == Status.UNKNOWN:
                missing = [lk.label for lk in self.links if lk.status == Status.UNKNOWN]
                return f"No data: {', '.join(missing)}"
            return "Not fitted" if self.status == Status.OPTIONAL else "OK"
        word = "Broken at" if p.status == Status.BROKEN else p.status.value
        return f"{word}: {p.label}"


# ---- link builders -----------------------------------------------------------------------------


def _bolt_text(bolts: list[int]) -> str:
    loose = [str(i + 1) for i, b in enumerate(bolts) if b < BOLT]
    return f"bolt {', '.join(loose)} of {len(bolts)} not tight" if loose else "all bolts tight"


def _part_link(
    s: SaveData,
    label: str,
    name: str,
    bolts_key: str | None = None,
    optional: bool = False,
    elsewhere: bool = False,
) -> Link:
    """A car part: installed? damaged? bolted (per-bolt list if the save has one)?"""
    p = s.part(name)
    bolts = s.bolts.get(bolts_key) if bolts_key else None
    if p is None:
        return Link(label, Status.UNKNOWN, "not in this save")
    ev = [(f"{p.key}{k}", str(v)) for k, v in sorted(p.fields.items()) if not isinstance(v, str)]
    if bolts is not None:
        ev.append((f"{bolts_key}Bolts", " ".join(map(str, bolts))))
    if p.installed is None:
        return Link(label, Status.UNKNOWN, "the save doesn't say if it is installed", ev)
    if not p.installed:
        if optional:
            return Link(label, Status.OPTIONAL, "optional, not fitted", ev)
        return Link(label, Status.BROKEN, "not installed", ev, reported_elsewhere=elsewhere)
    if p.damaged:
        return Link(label, Status.BROKEN, "damaged", ev, reported_elsewhere=elsewhere)
    if bolts is not None and any(b < BOLT for b in bolts):
        return Link(label, Status.LOOSE, _bolt_text(bolts), ev, reported_elsewhere=elsewhere)
    if bolts is None and p.bolted is False:
        return Link(label, Status.LOOSE, "not bolted down", ev, reported_elsewhere=elsewhere)
    return Link(label, Status.OK, _bolt_text(bolts) if bolts else "fitted", ev)


def _tagged(s: SaveData, name: str):  # -> Part | None
    """The part saved as '<name>(<any tag>)'."""
    return next((p for p in s.parts.values() if p.key.startswith(f"{name}(")), None)


def _wire_link(s: SaveData, label: str, wire: str, optional: bool = False) -> Link:
    """A wire (wiring_<name>): connected or not. Wires have no bolts (Bolted is always False)."""
    p = _tagged(s, wire)
    if p is None or p.installed is None:
        return Link(label, Status.UNKNOWN, "not in this save")
    ev = [(f"{p.key}Installed", str(p.installed))]
    if p.installed:
        return Link(label, Status.OK, "connected", ev)
    if optional:
        return Link(label, Status.OPTIONAL, "optional, not connected", ev)
    return Link(label, Status.BROKEN, "not connected", ev)


def _cable_link(s: SaveData, label: str, terminal: str | None, cable: str) -> Link:
    """A battery/starter cable: its terminal part (if any) plus the cable's own bolt(s)."""
    bolts = s.bolts.get(cable)
    tight = s.number(f"{cable}Tightness")
    ev: list[tuple[str, str]] = []
    if bolts is not None:
        ev.append((f"{cable}Bolts", " ".join(map(str, bolts))))
    if tight is not None:
        ev.append((f"{cable}Tightness", f"{tight:g}"))
    if terminal is not None:
        t = _tagged(s, terminal)
        if t is not None:
            ev = [(f"{t.key}{k}", str(v)) for k, v in sorted(t.fields.items())] + ev
            if t.installed is False:
                return Link(label, Status.BROKEN, "not connected", ev)
            if t.bolted is False:
                return Link(label, Status.LOOSE, "connected but not tightened", ev)
    elif (w := _tagged(s, f"wiring_{cable.removeprefix('Wiring').lower()}")) is not None:
        ev = [(f"{w.key}Installed", str(w.installed)), *ev]
        if w.installed is False:
            return Link(label, Status.BROKEN, "not connected", ev)
    if bolts is not None and any(b < BOLT for b in bolts):
        return Link(label, Status.LOOSE, _bolt_text(bolts), ev)
    if bolts is None and tight is not None and tight < BOLT:
        return Link(label, Status.LOOSE, f"tightness {tight:g} of {BOLT}", ev)
    if not ev:
        return Link(label, Status.UNKNOWN, "not in this save")
    return Link(label, Status.OK, "connected and tight", ev)


def _battery_link(s: SaveData) -> Link:
    batteries = s.items.get("battery", [])
    fitted = [b for b in batteries if b.get("Installed") is True and b.get("Consumed") is not True]
    if not batteries:
        return Link("battery", Status.UNKNOWN, "not in this save")
    if not fitted:
        return Link("battery", Status.BROKEN, "no battery in the car", reported_elsewhere=True)
    b = fitted[0]
    charge, cap = b.get("Charge"), b.get("ChargeMax")
    ev = [(f"battery{b.number}Charge", f"{charge}"), (f"battery{b.number}ChargeMax", f"{cap}")]
    if isinstance(charge, float) and isinstance(cap, float) and cap > 0:
        share = charge / cap
        if share < 0.75:
            return Link("battery", Status.WEAK, f"{share:.0%} charged", ev, reported_elsewhere=True)
        return Link("battery", Status.OK, f"battery {b.number}, {share:.0%} charged", ev)
    return Link("battery", Status.OK, f"battery {b.number} fitted", ev)


def _fuse_links(s: SaveData) -> list[Link]:
    holders = {}
    for item in s.items.get("fuseholder", []):
        holders[item.number] = item
    if not holders:
        return [Link("fuses", Status.UNKNOWN, "no fuse data in this save")]
    links = []
    for n in range(1, FUSE_HOLDERS + 1):
        h = holders.get(n)
        label = f"fuse {n}"
        if h is None:
            links.append(
                Link(label, Status.CHECK, "fuse holder missing from the save", confidence="guess")
            )
            continue
        fuse, tight, slot = h.get("Fuse"), h.get("Tightness"), h.get("SlotID")
        ev = [
            (f"fuseholder{n:02d}Fuse", f"{fuse}"),
            (f"fuseholder{n:02d}Tightness", f"{tight}"),
            (f"fuseholder{n:02d}SlotID", f"{slot}"),
        ]
        if fuse is None:
            links.append(Link(label, Status.UNKNOWN, "no fuse value in the save", ev))
        elif fuse == 0:
            links.append(Link(label, Status.BROKEN, "no fuse", ev, confidence="guess"))
        elif fuse != FUSE_OK:
            links.append(
                Link(label, Status.CHECK, f"unusual fuse value {fuse} (blown?)", ev, "guess")
            )
        elif isinstance(tight, float) and tight < BOLT:
            links.append(Link(label, Status.LOOSE, "fuse not pushed in fully", ev, "guess"))
        else:
            links.append(Link(label, Status.OK, f"fuse in slot {slot}", ev))
    return links


def _bulb_link(s: SaveData) -> Link:
    bulbs = [
        b
        for b in s.items.get("light bulb", [])
        if b.get("Installed") is True and b.get("Consumed") is not True
    ]
    if "light bulb" not in s.items:
        return Link("headlight bulbs", Status.UNKNOWN, "no bulb data in this save")
    ev = [
        (f"light bulb{b.number}Wear", f"{b.get('Wear')}")
        for b in bulbs
        if b.get("Wear") is not None
    ]
    if len(bulbs) < 2:
        return Link(
            "headlight bulbs",
            Status.BROKEN,
            f"{len(bulbs)} of 2 fitted",
            ev,
            confidence="guess",
        )
    return Link("headlight bulbs", Status.OK, f"{len(bulbs)} fitted", ev)


def _belt_link(s: SaveData) -> Link:
    belts = s.items.get("alternator belt", [])
    if not belts:
        return Link("alternator belt", Status.UNKNOWN, "no belt data in this save")
    fitted = [b for b in belts if b.get("Installed") is True]
    ev = [(f"alternator belt{b.number}Installed", f"{b.get('Installed')}") for b in belts]
    if not fitted:
        return Link("alternator belt", Status.BROKEN, "not fitted", ev)
    return Link("alternator belt", Status.OK, "fitted", ev)


def _elsewhere(link: Link) -> Link:
    """The same link shown in a second circuit: reported only in the first one."""
    link.reported_elsewhere = True
    return link


def _summary(label: str, circuit: Circuit) -> Link:
    """A link that stands for a whole upstream circuit (e.g. 'power supply' inside 'starting')."""
    p = circuit.first_problem
    if p is None:
        return Link(label, Status.OK, "see that circuit")
    return Link(label, p.status, f"{p.label}: {p.detail}", reported_elsewhere=True)


# ---- the car -----------------------------------------------------------------------------------

FAULT, WARNING, CHECK, INFO = 3, 2, 1, 0  # == rules.Severity values


def circuits(s: SaveData) -> list[Circuit]:
    """The car's circuits (computed once per SaveData; [] for an incomplete save)."""
    cached = s.cache.get("circuits")
    if cached is None:
        cached = s.cache["circuits"] = [] if s.partial else _build(s)
    return cached


def _build(s: SaveData) -> list[Circuit]:
    power = Circuit(
        "power",
        "Power supply",
        "Nothing electric works: no crank, no spark, no lights.",
        [
            _battery_link(s),
            _cable_link(s, "battery + terminal", "battery_terminal_plus", "WiringBatteryPlus"),
            _cable_link(s, "battery - terminal", "battery_terminal_minus", "WiringBatteryMinus"),
            _wire_link(s, "ground (earth) wire", "wiring_ground"),
            _wire_link(s, "battery harness → main harness", "wiring_battery_harness"),
        ],
        FAULT,
    )
    fuses = Circuit(
        "fuses",
        "Fuse box",
        "Circuits behind a missing or blown fuse are dead (which fuse feeds what isn't known).",
        [_part_link(s, "fuse box (electrics)", "electrics", "Electrics"), *_fuse_links(s)],
        FAULT,
    )
    starting = Circuit(
        "starting",
        "Starting (cranking)",
        "The engine won't crank when you turn the key.",
        [
            _summary("power supply", power),
            _cable_link(s, "starter cable", None, "WiringStarter"),
            _part_link(s, "starter motor", "starter", "Starter"),
            _wire_link(s, "ignition switch wire", "wiring_ignition"),
            _summary("fuse box", fuses),
        ],
        FAULT,
    )
    plugs = [
        p
        for p in s.items.get("spark plug", [])
        if p.get("Installed") is True and p.get("Consumed") is not True
    ]
    plug_link = (
        Link("spark plugs", Status.UNKNOWN, "no spark plug data")
        if "spark plug" not in s.items
        else Link(
            "spark plugs",
            Status.OK if len(plugs) >= 4 else Status.BROKEN,
            f"{len(plugs)} of 4 fitted",
            [(f"spark plug{p.number}Installed", "True") for p in plugs],
            reported_elsewhere=True,
        )
    )
    ignition = Circuit(
        "ignition",
        "Ignition (spark)",
        "The engine cranks but never fires.",
        [
            _summary("power supply", power),
            _summary("fuse box", fuses),
            _elsewhere(_wire_link(s, "ignition switch wire", "wiring_ignition")),  # see starting
            _wire_link(s, "ignition coil wire", "wiring_coil"),
            _part_link(s, "distributor", "distributor", "Distributor", elsewhere=True),
            plug_link,
        ],
        FAULT,
    )
    charging = Circuit(
        "charging",
        "Charging",
        "The engine runs, but the battery isn't recharged and slowly goes flat.",
        [
            _part_link(s, "alternator", "alternator", "Alternator"),
            _belt_link(s),
            _wire_link(s, "alternator wire", "wiring_alternator"),
            _wire_link(s, "voltage regulator wire", "wiring_regulator"),
        ],
        WARNING,
    )
    lights = Circuit(
        "lights",
        "Lights",
        "Headlights / rear lights don't work: needed at night and for the inspection.",
        [
            _wire_link(s, "light switch wire", "wiring_switch_light"),
            _wire_link(s, "headlight harness", "wiring_harness_headlights"),
            _wire_link(s, "left headlight wire", "wiring_headlights_left"),
            _wire_link(s, "right headlight wire", "wiring_headlights_right"),
            _part_link(s, "left headlight", "headlight left", "HeadlightLeft1"),
            _part_link(s, "right headlight", "headlight right", "HeadlightRight1"),
            _bulb_link(s),
            _wire_link(s, "left rear light wire", "wiring_rearlights_left"),
            _wire_link(s, "right rear light wire", "wiring_rearlights_right"),
        ],
        WARNING,
    )
    dash = Circuit(
        "dash",
        "Dashboard & gauges",
        "Gauges and warning lights stay dead (the car may still run).",
        [
            _wire_link(s, "dash wire 1", "wiring_dash1"),
            _wire_link(s, "dash wire 2", "wiring_dash2"),
            _part_link(s, "dashboard", "dashboard", "Dashboard"),
            _part_link(s, "dashboard meters", "dashboard meters", "DashboardMeters"),
            _wire_link(s, "fuel gauge sender wire", "wiring_fueltank"),
            _part_link(s, "clock gauge", "clock gauge", "GaugeClock", optional=True),
            _part_link(s, "rpm gauge", "rpm gauge", optional=True),
            _wire_link(s, "air/fuel gauge wire", "wiring_gauge_afr", optional=True),
            _wire_link(s, "extra gauges wire", "wiring_gauge_extra", optional=True),
        ],
        CHECK,
    )
    fan = Circuit(
        "fan",
        "Radiator fan",
        "The engine overheats when standing still or driving slowly.",
        [_wire_link(s, "radiator fan wire", "wiring_radiatorfan")],
        WARNING,
        system="Cooling",
    )
    extras = Circuit(
        "extras",
        "Accessories",
        "Optional extras only.",
        [
            _wire_link(s, "radio wire", "wiring_radio", optional=True),
            _wire_link(s, "amplifier power", "wiring_amp_power", optional=True),
            _wire_link(s, "amplifier audio", "wiring_amp_audio", optional=True),
            _wire_link(s, "left subwoofer", "wiring_subwoofer_left", optional=True),
            _wire_link(s, "right subwoofer", "wiring_subwoofer_right", optional=True),
            _wire_link(s, "left marker light", "wiring_marker_left", optional=True),
            _wire_link(s, "right marker light", "wiring_marker_right", optional=True),
        ],
        INFO,
    )
    return [power, starting, ignition, fuses, charging, lights, dash, fan, extras]


CircuitFn = Callable[[SaveData], list[Circuit]]
