"""Diagnostic rules: turn a SaveData into trouble codes, like an OBD2 scanner.

Ground rules (learned the hard way, see README "How sure are the codes?"):
- Only report what the save actually says. Each finding carries its evidence (key = value).
- Each finding states its confidence:
    "save"       the save says exactly this (e.g. a part is not installed)
    "community"  meaning or threshold from player reports / wikis, not verified by us
    "guess"      a heuristic we picked; treat it as a hint
- Don't flag known noise: every `wiring_*` part reports Bolted=False even when it works (wires clip
  on), and parts without bolts (timing chain, coil springs, fuel tank pipe, AFR gauge) report it
  too (`NO_BOLTS`).
- Missing keys mean "this save/game version doesn't have it": skip, never invent a fault.
"""

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from enum import IntEnum

from msc_scanner.baseline import SETTINGS, Baseline, current_value, load_baseline
from msc_scanner.electrical import CIRCUIT_BOLT_NAMES, CIRCUIT_PARTS, Status, circuits
from msc_scanner.save import MAIN, Part, SaveData, normalize

FUEL = "Fuel"
ELECTRICAL = "Electrical"
IGNITION = "Ignition"
ENGINE = "Engine"
COOLING = "Cooling"
DRIVETRAIN = "Drivetrain"
CHASSIS = "Steering & suspension"
BRAKES = "Brakes & clutch"
WHEELS = "Wheels & tyres"
BODY = "Body & inspection"
SYSTEMS = (FUEL, ELECTRICAL, IGNITION, ENGINE, COOLING, DRIVETRAIN, CHASSIS, BRAKES, WHEELS, BODY)


class Severity(IntEnum):
    INFO = 0  # a reading worth knowing
    CHECK = 1  # maybe nothing; have a look
    WARNING = 2  # likely a problem
    FAULT = 3  # this stops the car or breaks something

    @property
    def label(self) -> str:
        return self.name.capitalize()


@dataclass(slots=True)
class Finding:
    code: str  # e.g. "F02"
    system: str
    severity: Severity
    title: str
    detail: str  # what it means and what to do
    confidence: str  # "save" | "community" | "guess"
    evidence: list[tuple[str, str]] = field(default_factory=list)  # (key, value)


def fmt(v: object) -> str:
    """Short, stable text for a save value."""
    if isinstance(v, float):
        return f"{v:.3f}".rstrip("0").rstrip(".") if abs(v) < 1e6 else f"{v:.3g}"
    return str(v)


def pretty(key: str) -> str:
    """'HeadlightLeft1' -> 'headlight left 1', 'Discbrake_FL' -> 'discbrake FL'."""
    text = re.sub(r"(?<=[a-z])(?=[A-Z0-9])", " ", key.replace("_", " "))
    text = re.sub(r"\s+", " ", text).strip().lower()
    return re.sub(r"\b(fl|fr|rl|rr)\b", lambda m: m[1].upper(), text)


def _num(v: object) -> float | None:
    return float(v) if isinstance(v, int | float) and not isinstance(v, bool) else None


def _ev(p: Part) -> list[tuple[str, str]]:
    return [(f"{p.key}{k}", fmt(v)) for k, v in sorted(p.fields.items())]


# ---- what the car needs ----------------------------------------------------------------------
# Each entry: (system, code, label, alternatives). A requirement is met when any alternative is
# installed. Names are part base names as in the save (without (Clone)/(xxxxx) and side).
# Sided parts (discbrake fl/fr, …) are checked per side.

Req = tuple[str, str, str, tuple[str, ...]]
REQUIRED: tuple[Req, ...] = (
    (FUEL, "F10", "fuel tank", ("fuel tank",)),
    (FUEL, "F11", "fuel pump", ("fuel pump",)),
    (FUEL, "F12", "fuel line", ("fuel line",)),
    (FUEL, "F13", "fuel strainer", ("fuel strainer",)),
    (FUEL, "F14", "carburettor", ("carburator", "twin carburators", "racing carburators")),
    (FUEL, "F15", "air filter", ("airfilter",)),
    (IGNITION, "I10", "distributor", ("distributor",)),
    (ENGINE, "N10", "engine block", ("block",)),
    (ENGINE, "N11", "crankshaft", ("crankshaft",)),
    (ENGINE, "N12", "main bearing 1", ("main bearing1",)),
    (ENGINE, "N12", "main bearing 2", ("main bearing2",)),
    (ENGINE, "N12", "main bearing 3", ("main bearing3",)),
    (ENGINE, "N13", "piston 1", ("piston1",)),
    (ENGINE, "N13", "piston 2", ("piston2",)),
    (ENGINE, "N13", "piston 3", ("piston3",)),
    (ENGINE, "N13", "piston 4", ("piston4",)),
    (ENGINE, "N14", "head gasket", ("head gasket",)),
    (ENGINE, "N15", "cylinder head", ("cylinder head",)),
    (ENGINE, "N16", "camshaft", ("camshaft",)),
    (ENGINE, "N16", "camshaft gear", ("camshaft gear",)),
    (ENGINE, "N16", "timing chain", ("timing chain",)),
    (ENGINE, "N16", "timing cover", ("timing cover",)),
    (ENGINE, "N17", "rocker shaft", ("rocker shaft",)),
    (ENGINE, "N17", "rocker cover", ("rocker cover", "rocker cover gt")),
    (ENGINE, "N18", "oil pan", ("oilpan",)),
    (ENGINE, "N18", "crankshaft pulley", ("crankshaft pulley",)),
    (ENGINE, "N19", "exhaust headers", ("headers", "steel headers")),
    (ENGINE, "N19", "exhaust pipe", ("exhaust pipe", "racing exhaust")),
    (ENGINE, "N19", "exhaust muffler", ("exhaust muffler", "racing muffler")),
    (COOLING, "C10", "radiator", ("radiator", "racing radiator")),
    (COOLING, "C11", "radiator hose 1", ("radiator hose1",)),
    (COOLING, "C11", "radiator hose 2", ("radiator hose2",)),
    (COOLING, "C11", "radiator hose 3", ("radiator hose3",)),
    (COOLING, "C12", "water pump", ("water pump",)),
    (COOLING, "C12", "water pump pulley", ("water pump pulley",)),
    (DRIVETRAIN, "D10", "flywheel", ("flywheel", "racing flywheel")),
    (DRIVETRAIN, "D11", "clutch disc", ("clutch disc",)),
    (DRIVETRAIN, "D11", "clutch pressure plate", ("clutch pressure plate",)),
    (DRIVETRAIN, "D11", "clutch cover plate", ("clutch cover plate",)),
    (DRIVETRAIN, "D12", "gearbox", ("gearbox",)),
    (DRIVETRAIN, "D12", "drive gear", ("drive gear",)),
    (DRIVETRAIN, "D13", "gear linkage", ("gear linkage",)),
    (DRIVETRAIN, "D13", "gear stick", ("gear stick",)),
    (DRIVETRAIN, "D14", "half shafts", ("halfshaft",)),
    (DRIVETRAIN, "D15", "engine plate", ("engine plate",)),
    (CHASSIS, "S10", "sub frame", ("sub frame",)),
    (CHASSIS, "S11", "steering rack", ("steering rack",)),
    (CHASSIS, "S11", "steering column", ("steering column",)),
    (CHASSIS, "S11", "steering rods", ("steering rod",)),
    (
        CHASSIS,
        "S11",
        "steering wheel",
        (
            "stock steering wheel",
            "sport steering wheel",
            "rally steering wheel",
            "gt steering wheel",
        ),
    ),
    (CHASSIS, "S12", "front struts", ("strut", "strut rally")),
    (CHASSIS, "S12", "spindles", ("spindle",)),
    (CHASSIS, "S12", "wishbones", ("wishbone",)),
    (CHASSIS, "S13", "rear shock absorbers", ("shock absorber", "shock absorber rally")),
    (CHASSIS, "S13", "rear coil springs", ("coil spring", "long coil spring", "coil spring rally")),
    (CHASSIS, "S13", "trail arms", ("trail arm",)),
    (BRAKES, "B10", "brake master cylinder", ("brake master cylinder",)),
    (BRAKES, "B10", "brake lining", ("brake lining",)),
    (BRAKES, "B11", "front disc brakes", ("discbrake",)),
    (BRAKES, "B11", "rear drum brakes", ("drumbrake",)),
    (BRAKES, "B12", "handbrake", ("handbrake",)),
    (BRAKES, "B13", "clutch master cylinder", ("clutch master cylinder",)),
    (BRAKES, "B13", "clutch lining", ("clutch lining",)),
)
# Parts that report Bolted=False although they have no bolts (seen in a working car's save, or
# confirmed by the player in the game).
NO_BOLTS = {
    "timing chain",
    "coil spring",
    "long coil spring",
    "coil spring rally",
    "fuel tank pipe",  # the filler pipe: no fasteners
    "fuel mixture gauge",  # the AFR gauge: no fasteners
}
IGNORED_BOLT_LISTS = {"MotorHoist"}  # garage tools, not car parts
BOLT = 8.0  # one fully tightened bolt adds 8 to a part's <Name>Tightness value


def _groups(s: SaveData, alternatives: tuple[str, ...]) -> dict[str, list[Part]]:
    """Parts of these alternatives, grouped by side ('' for unsided parts)."""
    out: dict[str, list[Part]] = {}
    for base in alternatives:
        for p in s.parts_named(base):
            out.setdefault(p.side, []).append(p)
    return out


def required_parts(s: SaveData) -> Iterator[Finding]:
    for system, code, label, alternatives in REQUIRED:
        for side, parts in sorted(_groups(s, alternatives).items()):
            where = f" ({parts[0].name.split('(')[-1]}" if side else ""
            what = f"{label}{where}"
            fitted = [p for p in parts if p.installed]
            if not fitted:
                if all(p.installed is None for p in parts):
                    continue  # save doesn't say
                yield Finding(
                    f"{code}",
                    system,
                    Severity.FAULT,
                    f"{what}: not installed",
                    f"The car needs the {label}. Fit it and tighten all its bolts.",
                    "save",
                    [ev for p in parts for ev in _ev(p)],
                )
                continue
            for p in fitted:
                if p.damaged:
                    yield Finding(
                        f"{code}",
                        system,
                        Severity.FAULT,
                        f"{p.name}: damaged",
                        f"Replace or repair the {p.name}.",
                        "save",
                        _ev(p),
                    )
                if p.bolted is False and (p.base or p.name) not in NO_BOLTS:
                    yield Finding(
                        f"{code}",
                        system,
                        Severity.WARNING,
                        f"{p.name}: not fully bolted",
                        f"The save marks the {p.name} as not bolted down. Go over every bolt "
                        "with the ratchet until it stops turning.",
                        "save",
                        _ev(p),
                    )


# ---- bolt tightness --------------------------------------------------------------------------

_SYSTEM_KEYWORDS = (  # first match wins; for Tightness keys without a matching required part
    (FUEL, ("fuel", "carb")),
    (IGNITION, ("distributor", "sparkplug")),
    (
        ELECTRICAL,
        ("alternator", "starter", "wiring", "electrics", "battery", "light", "radio", "gauge"),
    ),
    (COOLING, ("radiator", "waterpump")),
    (BRAKES, ("brake", "drum", "disc", "handbrake", "clutchmaster", "clutchlining")),
    (DRIVETRAIN, ("gear", "halfshaft", "flywheel", "clutch")),
    (CHASSIS, ("shock", "strut", "spindle", "steering", "wishbone", "trailarm", "subframe")),
    (
        ENGINE,
        (
            "crank",
            "piston",
            "block",
            "valvecover",
            "camshaft",
            "cylinder",
            "oilpan",
            "rocker",
            "timing",
            "headers",
            "exhaust",
            "engine",
            "airfilter",
        ),
    ),
)


def system_by_keyword(name: str) -> str:
    n = normalize(name)
    return next((sys for sys, words in _SYSTEM_KEYWORDS if any(w in n for w in words)), BODY)


_TIGHT = re.compile(r"^(?P<name>.+)Tightness$")
_SIDE_SWAP = (("Left", "Right"), ("_FL", "_FR"), ("_RL", "_RR"), (" FL", " FR"), (" RL", " RR"))


def _tightness(s: SaveData) -> dict[str, float]:
    """'<Name>Tightness' values from the main file (not wheels/items), by key name."""
    out: dict[str, float] = {}
    for k, v in s.values.get(MAIN, {}).items():
        m = _TIGHT.match(k)
        n = _num(v)
        if m and n is not None and not k.startswith("wheel_"):
            out[m["name"]] = n
    return out


def bolts(s: SaveData) -> Iterator[Finding]:
    tight = _tightness(s)
    by_norm = {p.norm: p for p in s.parts.values() if p.norm}
    system_of = {
        normalize(alt): system for system, _c, _l, alts in REQUIRED for alt in alts
    }  # base name -> system (for nicer grouping)

    def owner(name: str) -> tuple[Part | None, str]:
        p = by_norm.get(normalize(name))
        if p is not None and normalize(p.base or p.name) in system_of:
            return p, system_of[normalize(p.base or p.name)]
        return p, system_by_keyword(name)

    names = sorted((set(tight) | set(s.bolts)) - IGNORED_BOLT_LISTS - CIRCUIT_BOLT_NAMES)
    for name in names:
        if name.startswith("wheel_"):
            continue  # the wheels rule handles wheel nuts
        part, system = owner(name)
        label = part.name if part else pretty(name)
        per_bolt = s.bolts.get(name)
        value = tight.get(name, float(sum(per_bolt)) if per_bolt else 0.0)
        ev = [(f"{name}Tightness", fmt(value))] if name in tight else []
        if per_bolt is not None:
            ev.append((f"{name}Bolts", " ".join(str(b) for b in per_bolt)))
        nothing_tight = value == 0 and (per_bolt is None or not any(per_bolt))
        if part is not None and part.installed and nothing_tight:
            yield Finding(
                "T01",
                system,
                Severity.WARNING,
                f"{label}: installed but no bolt or screw tightened",
                "The part sits in place but none of its fasteners are tightened. Tighten them with "
                "the ratchet (bolts) or the screwdriver (screws, e.g. grille, lights, trim).",
                "save",
                ev,
            )
            continue
        if per_bolt and any(per_bolt) and not all(b >= BOLT for b in per_bolt):
            loose = [i + 1 for i, b in enumerate(per_bolt) if b < BOLT]
            which = ", ".join(str(i) for i in loose)
            yield Finding(
                "T02",
                system,
                Severity.WARNING,
                f"{label}: {len(loose)} of {len(per_bolt)} bolts not tight (bolt {which})",
                "Some fasteners on this part are tightened and some are not. Go over every one "
                "until it stops turning (bolt numbers are the order the game stores them in).",
                "save",
                ev,
            )
        elif per_bolt is None and value > 0 and value % BOLT:
            yield Finding(
                "T02",
                system,
                Severity.CHECK,
                f"{label}: a bolt is only partly tightened",
                f"Bolt tightness adds up in steps of {BOLT:g} per bolt; {fmt(value)} means one "
                "bolt is not fully tight. Go over the bolts again.",
                "guess",
                ev,
            )
    pairs: set[frozenset[str]] = set()
    for name, value in sorted(tight.items()):
        for left, right in _SIDE_SWAP:
            if left not in name:
                continue
            other = name.replace(left, right)
            pair = frozenset((name, other))
            if other not in tight or pair in pairs or pair & CIRCUIT_BOLT_NAMES:
                continue
            if name in s.bolts or other in s.bolts:
                continue  # per-bolt data: T01/T02 already name the loose bolts
            pairs.add(pair)
            ov = tight[other]
            if value != ov:
                part, system = owner(name)
                loose = pretty(name if value < ov else other)
                yield Finding(
                    "T03",
                    system,
                    Severity.CHECK,
                    f"{loose}: fewer bolts tightened than the other side",
                    f"{pretty(name)} = {fmt(value)} but {pretty(other)} = {fmt(ov)}. Both sides "
                    "normally match; "
                    f"check the bolts on {loose}.",
                    "guess",
                    [(f"{name}Tightness", fmt(value)), (f"{other}Tightness", fmt(ov))],
                )


def unbolted(s: SaveData) -> Iterator[Finding]:
    """Any other installed part the save marks as not bolted down (T04).

    Skips: required parts (checked by `required_parts`), parts with bolt data (T01/T02 are more
    precise), electrical circuit parts (the circuit scan reports them), wires and `NO_BOLTS`.
    """
    required = {normalize(alt) for _sys, _c, _l, alts in REQUIRED for alt in alts}
    with_bolt_data = {normalize(n) for n in set(_tightness(s)) | set(s.bolts)}
    skip = required | {normalize(n) for n in NO_BOLTS | CIRCUIT_PARTS}
    for p in sorted(s.parts.values(), key=lambda p: p.key):
        base = p.base or p.name
        if not p.installed or p.bolted is not False or base.startswith("wiring_"):
            continue
        if normalize(base) in skip or p.norm in with_bolt_data or normalize(base) in with_bolt_data:
            continue
        yield Finding(
            "T04",
            system_by_keyword(base),
            Severity.CHECK,
            f"{p.name}: not bolted down",
            "The save marks this part as installed but not bolted. Tighten its bolts or screws. "
            "If it has none (it just clips on), it's noise: please report it so the scanner can "
            "ignore it.",
            "save",
            _ev(p),
        )


# ---- fuel --------------------------------------------------------------------------------------


def fuel(s: SaveData) -> Iterator[Finding]:
    tank = s.part("fuel tank")
    level = _num(tank.fields.get("FuelLevel")) if tank else None
    if level is not None:
        ev = [(f"{tank.key}FuelLevel", fmt(level))]
        if level <= 1:
            yield Finding(
                "F01",
                FUEL,
                Severity.FAULT,
                "Fuel tank is empty",
                "Fill up (jerry can from the gas station; the shop is closed on Sundays). The "
                "fuel pump can't pick up fuel from an almost empty tank.",
                "community",
                ev,
            )
        elif level < 5:
            yield Finding(
                "F01",
                FUEL,
                Severity.WARNING,
                f"Fuel tank nearly empty ({level:.1f})",
                "Fill up. With very little fuel the pump may not feed the carburettor.",
                "guess",
                ev,
            )
        else:
            yield Finding("F00", FUEL, Severity.INFO, f"Fuel in tank: {level:.1f}", "", "save", ev)
    stock_carb = s.part("carburator")
    chamber = s.number("CarbChamberLevel")  # the stock carburettor's float chamber
    if chamber is not None and chamber <= 0.05 and stock_carb is not None and stock_carb.installed:
        low_tank = level is not None and level < 5
        yield Finding(
            "F02",
            FUEL,
            Severity.FAULT,
            "No fuel in the carburettor",
            "The carburettor's fuel chamber is empty, so the engine can crank but won't fire. "
            + (
                "The tank is (nearly) empty: fill it, then crank in a few longer bursts so the "
                "mechanical fuel pump fills the carburettor."
                if low_tank
                else "There is fuel in the tank: crank in longer bursts, then check the fuel "
                "pump, fuel line and fuel strainer."
            ),
            "save",
            [("CarbChamberLevel", fmt(chamber))],
        )
    carb = next(
        (p for n in ("carburator", "twin carburators") if (p := s.part(n)) and p.installed), None
    )
    if carb is not None:
        dirt = _num(carb.fields.get("Dirt"))
        if dirt is not None and dirt > 50:
            yield Finding(
                "F03",
                FUEL,
                Severity.WARNING,
                f"Carburettor is dirty ({dirt:.0f})",
                "A dirty carburettor runs badly or not at all. Clean or replace it.",
                "guess",
                [(f"{carb.key}Dirt", fmt(dirt))],
            )
        idle = _num(carb.fields.get("IdleAdjust"))
        if idle is not None:
            yield Finding(
                "F05",
                FUEL,
                Severity.INFO,
                f"Carburettor idle/mixture screw: {idle:.1f}",
                "Adjust with a screwdriver if it idles badly. The scanner doesn't know the ideal.",
                "save",
                [(f"{carb.key}IdleAdjust", fmt(idle))],
            )


# ---- electrical ------------------------------------------------------------------------------


def electrical(s: SaveData) -> Iterator[Finding]:
    batteries = s.items.get("battery", [])
    fitted = [b for b in batteries if b.get("Installed") is True and b.get("Consumed") is not True]
    if batteries and not fitted:
        yield Finding(
            "E01",
            ELECTRICAL,
            Severity.FAULT,
            "No battery in the car",
            "Fit a battery and tighten both terminals.",
            "save",
            [(f"battery{b.number}Installed", fmt(b.get("Installed"))) for b in batteries],
        )
    for b in batteries:
        charge, cap = _num(b.get("Charge")), _num(b.get("ChargeMax"))
        if charge is None or cap is None or cap <= 0 or b.get("Consumed") is True:
            continue
        share = charge / cap
        ev = [
            (f"battery{b.number}Charge", fmt(charge)),
            (f"battery{b.number}ChargeMax", fmt(cap)),
            (f"battery{b.number}Installed", fmt(b.get("Installed"))),
        ]
        if b not in fitted:
            yield Finding(
                "E06",
                ELECTRICAL,
                Severity.INFO,
                f"Battery {b.number} (not in the car): {share:.0%} charged"
                + (f", max {cap:.0f}" if cap < 100 else ""),
                "Not in the car right now (a spare, or out for charging), so it doesn't affect "
                "starting. Charge it before putting it in.",
                "save",
                ev,
            )
            continue
        if share < 0.25:
            yield Finding(
                "E02",
                ELECTRICAL,
                Severity.FAULT,
                f"Battery {b.number} (in the car) is flat: {share:.0%}",
                "Charge it (charger in the garage, or swap it into a running car so the "
                "alternator charges it). Players say Charge/ChargeMax is roughly volts x 10.",
                "community",
                ev,
            )
        elif share < 0.75:
            yield Finding(
                "E02",
                ELECTRICAL,
                Severity.WARNING,
                f"Battery {b.number} (in the car) is low: {share:.0%}",
                "It may struggle to crank. Charge it.",
                "guess",
                ev,
            )
        else:
            yield Finding(
                "E02",
                ELECTRICAL,
                Severity.INFO,
                f"Battery {b.number} (in the car): {share:.0%} charged",
                "Charge looks fine in the save. (The charger's gauge is easy to read the "
                "wrong way round.)",
                "save",
                ev,
            )
        if cap < 100:
            yield Finding(
                "E05",
                ELECTRICAL,
                Severity.CHECK,
                f"Battery {b.number} has lost capacity (max {cap:.0f})",
                "New batteries hold about 130-145. Deep discharges reduce the maximum; an old "
                "battery may never hold enough charge to crank well.",
                "community",
                ev,
            )


# ---- ignition ----------------------------------------------------------------------------------


def ignition(s: SaveData) -> Iterator[Finding]:
    all_plugs = s.items.get("spark plug", [])
    plugs = [p for p in all_plugs if p.get("Installed") is True and p.get("Consumed") is not True]
    if all_plugs and len(plugs) < 4:
        yield Finding(
            "I01",
            IGNITION,
            Severity.FAULT,
            f"Only {len(plugs)} of 4 spark plugs installed",
            "Every cylinder needs a spark plug. Fit the missing ones and tighten them.",
            "save",
            [(f"spark plug{p.number}Installed", fmt(p.get("Installed"))) for p in all_plugs],
        )
    slots = [p.get("TriggerID") for p in plugs if isinstance(p.get("TriggerID"), int)]
    if len(slots) != len(set(slots)):
        yield Finding(
            "I04",
            IGNITION,
            Severity.CHECK,
            "Two spark plugs report the same cylinder",
            "The save lists the same plug socket twice. Check that every cylinder has a plug.",
            "guess",
            [(f"spark plug{p.number}TriggerID", fmt(p.get("TriggerID"))) for p in plugs],
        )
    for p in plugs:
        t = _num(p.get("Tightness"))
        if t is not None and t < BOLT:
            yield Finding(
                "I02",
                IGNITION,
                Severity.WARNING,
                f"Spark plug {p.number} not fully tightened",
                "Tighten it with the spark plug socket (a tight plug reads 8).",
                "guess",
                [(f"spark plug{p.number}Tightness", fmt(t))],
            )
    dist = s.part("distributor")
    angle = _num(dist.fields.get("SparkAngle")) if dist else None
    if angle is not None:
        yield Finding(
            "I03",
            IGNITION,
            Severity.INFO,
            f"Ignition timing (distributor spark angle): {angle:.1f}",
            "If the engine has fuel (no F02) and spark plugs but won't fire, loosen the "
            "distributor and turn it in small steps between start attempts. The scanner doesn't "
            "know the correct value.",
            "save",
            [(f"{dist.key}SparkAngle", fmt(angle))],
        )


# ---- engine ------------------------------------------------------------------------------------

_VALVE = re.compile(r"^Cyl(?P<cyl>\d)(?P<kind>Intake|Exhaust)$")
WEAR_LABELS = {
    "WearPiston1Stock": "piston 1",
    "WearPiston2Stock": "piston 2",
    "WearPiston3Stock": "piston 3",
    "WearPiston4Stock": "piston 4",
    "WearCrankshaftStock": "crankshaft",
    "WearHeadgasket": "head gasket",
    "WearRockershaft": "rocker shaft",
    "WearStarter": "starter",
    "WearAlternator": "alternator",
    "WearFuelpump": "fuel pump",
    "WearWaterpump": "water pump",
    "WearClutch": "clutch",
    "WearGearbox": "gearbox",
}


# Head gasket wear (counts down). Seen in one game with the cheap stock gasket: 10.8 -> 8.1 in ~20
# minutes of a knocking engine, then at 6.1 it burned coolant (white smoke, coolant 4.7 -> 3.9).
GASKET_WORN = 10.0
GASKET_FAILING = 7.0
COOLANT_DROP = 0.3  # radiator Water lost between two saves that counts as "losing coolant"


def head_gasket(s: SaveData) -> Iterator[Finding]:
    w = s.number("WearHeadgasket")
    gasket = s.part("head gasket")
    if w is None or (gasket is not None and (gasket.installed is False or gasket.damaged)):
        return  # not fitted / already damaged: required_parts reports that
    ev = [("WearHeadgasket", fmt(w))]
    if w <= GASKET_FAILING:
        yield Finding(
            "N41",
            ENGINE,
            Severity.FAULT,
            f"Head gasket worn out ({w:.1f}): likely leaking",
            "A gasket this worn burns coolant: white smoke, coolant level dropping, overheating. "
            "Replace it (take off the cylinder head, fit a new gasket, bolt the head down evenly) "
            "and refill the coolant. Until then drive only short distances and keep topping up "
            "the coolant.",
            "guess",
            ev,
        )
    elif w <= GASKET_WORN:
        yield Finding(
            "N41",
            ENGINE,
            Severity.WARNING,
            f"Head gasket badly worn ({w:.1f})",
            "It is close to failing (around 6-7 one gasket started burning coolant). Plan a "
            "replacement, avoid knocking (retard the timing if the engine pings) and watch the "
            "coolant level.",
            "guess",
            ev,
        )


# Other wear readings: the head gasket was marked Damaged once its wear went below 0 (-1.5), so
# parts are treated as worn out at 0 and nearly worn out at 10 (same scale assumed).
PART_WORN = 10.0
PART_BROKEN = 0.0
WEAR_SYSTEMS = {  # wear key -> (system, code); the head gasket has its own rule (N41)
    "WearWaterpump": ("Cooling", "C30"),
    "WearStarter": ("Electrical", "E30"),
    "WearAlternator": ("Electrical", "E30"),
    "WearFuelpump": ("Fuel", "F30"),
    "WearClutch": ("Drivetrain", "D30"),
    "WearGearbox": ("Drivetrain", "D30"),
    "WearPiston1Stock": ("Engine", "N44"),
    "WearPiston2Stock": ("Engine", "N44"),
    "WearPiston3Stock": ("Engine", "N44"),
    "WearPiston4Stock": ("Engine", "N44"),
    "WearCrankshaftStock": ("Engine", "N44"),
    "WearRockershaft": ("Engine", "N44"),
}


def worn_parts(s: SaveData) -> Iterator[Finding]:
    for key, (system, code) in WEAR_SYSTEMS.items():
        w = s.number(key)
        if w is None or w > PART_WORN:
            continue
        label = WEAR_LABELS[key]
        broken = w <= PART_BROKEN
        yield Finding(
            code,
            system,
            Severity.FAULT if broken else Severity.WARNING,
            f"{label.capitalize()} {'worn out' if broken else 'nearly worn out'} ({w:.1f})",
            (
                f"The {label} has no wear left and will fail or already has. Replace it."
                if broken
                else f"Plan to replace the {label}. Wear counts down to 0; the head gasket in "
                "the same car started failing below about 7 and broke below 0."
            ),
            "guess",
            [(key, fmt(w))],
        )


def overheating(s: SaveData) -> Iterator[Finding]:
    """C31: everything in the save that makes the engine run hot, in one cooling verdict.

    The individual problems also have their own codes; this one ties them to the symptom
    (temperature gauge high, steam or smoke) so the Cooling system shows them.
    """
    causes: list[tuple[Severity, str, list[tuple[str, str]]]] = []
    rad, water = _coolant(s)
    if water is not None and water < 3:
        sev = Severity.FAULT if water < 1 else Severity.WARNING
        causes.append((sev, f"coolant low ({water:.1f})", [(f"{rad.key}Water", fmt(water))]))
    gasket = s.part("head gasket")
    gw = s.number("WearHeadgasket")
    if gasket is not None and gasket.installed and gasket.damaged:
        causes.append(
            (
                Severity.FAULT,
                "head gasket blown (burns coolant)",
                [(f"{gasket.key}Damaged", "True")],
            )
        )
    elif gw is not None and gw <= GASKET_WORN:
        sev = Severity.FAULT if gw <= GASKET_FAILING else Severity.WARNING
        causes.append((sev, f"head gasket worn ({gw:.1f})", [("WearHeadgasket", fmt(gw))]))
    pan = s.part("oilpan")
    oil = _num(pan.fields.get("OilLevel")) if pan else None
    if oil is not None and oil < 2:
        sev = Severity.FAULT if oil < 0.5 else Severity.WARNING
        what = "engine oil almost empty" if oil < 0.5 else "engine oil low"
        causes.append((sev, f"{what} ({fmt(oil)})", [(f"{pan.key}OilLevel", fmt(oil))]))
    for name in ("water pump", "water pump pulley", "radiator hose1", "radiator hose2",
                 "radiator hose3"):  # fmt: skip
        p = s.part(name)
        if p is None or p.installed is None:
            continue
        problem = (
            "missing"
            if not p.installed
            else "damaged"
            if p.damaged
            else "not bolted"
            if p.bolted is False
            else ""
        )
        if problem:
            causes.append((Severity.FAULT, f"{name} {problem}", _ev(p)))
    ww = s.number("WearWaterpump")
    if ww is not None and ww <= PART_WORN:
        sev = Severity.FAULT if ww <= PART_BROKEN else Severity.WARNING
        causes.append((sev, f"water pump worn ({ww:.1f})", [("WearWaterpump", fmt(ww))]))
    belts = s.items.get("alternator belt", [])
    if belts and not any(b.get("Installed") is True for b in belts):
        ev = [(f"alternator belt{b.number}Installed", fmt(b.get("Installed"))) for b in belts]
        causes.append((Severity.FAULT, "no fan belt (it drives the water pump)", ev))
    fan = s.part("wiring_radiatorfan")
    if fan is not None and fan.installed is False:
        ev = [("wiring_radiatorfanInstalled", "False")]
        causes.append((Severity.WARNING, "radiator fan not connected", ev))
    if not causes:
        return
    worst = max(sev for sev, _t, _e in causes)
    causes.sort(key=lambda c: -c[0])
    yield Finding(
        "C31",
        COOLING,
        worst,
        f"Overheating risk: {', '.join(text for _s, text, _e in causes)}",
        "Each of these makes the engine run hot (temperature gauge high, steam or smoke from "
        "the engine). Stop the engine before it overheats, fix them (see their own codes), "
        "then top up the coolant.",
        "community",
        [e for _s, _t, ev in causes for e in ev],
    )


def engine(s: SaveData) -> Iterator[Finding]:
    pan = s.part("oilpan")
    oil = _num(pan.fields.get("OilLevel")) if pan else None
    if oil is not None and pan.installed:
        ev = [(f"{pan.key}OilLevel", fmt(oil))]
        if oil < 0.5:
            yield Finding(
                "N30",
                ENGINE,
                Severity.FAULT,
                "Almost no engine oil",
                "Don't run the engine: top up motor oil first or it will seize.",
                "guess",
                ev,
            )
        elif oil < 2:
            yield Finding(
                "N30",
                ENGINE,
                Severity.WARNING,
                "Engine oil is low",
                "Top up motor oil.",
                "guess",
                ev,
            )
        else:
            yield Finding(
                "N30", ENGINE, Severity.INFO, f"Engine oil level: {oil:.1f}", "", "save", ev
            )
    filters = s.items.get("oil filter", []) + s.items.get("oilfilter", [])
    fitted = [f for f in filters if f.get("Installed") is True and f.get("Consumed") is not True]
    if filters and not fitted:
        yield Finding(
            "N31",
            ENGINE,
            Severity.FAULT,
            "No oil filter installed",
            "Fit an oil filter before running the engine.",
            "save",
            [],
        )
    for f in fitted:
        t = _num(f.get("Tightness"))
        if t is not None and t < BOLT:
            yield Finding(
                "N32",
                ENGINE,
                Severity.WARNING,
                "Oil filter not fully tightened",
                "Tighten it by hand until it stops, or it will leak oil.",
                "guess",
                [(f"{f.kind}{f.number}Tightness", fmt(t))],
            )
    rocker = s.part("rocker shaft")
    if rocker is not None and rocker.installed:
        valves: dict[str, dict[str, float]] = {"Intake": {}, "Exhaust": {}}
        for k, v in rocker.fields.items():
            m = _VALVE.match(k)
            n = _num(v)
            if m and n is not None:
                valves[m["kind"]][m["cyl"]] = n
        for kind, vals in valves.items():
            if len(vals) >= 2 and max(vals.values()) - min(vals.values()) > 0.5:
                yield Finding(
                    "N33",
                    ENGINE,
                    Severity.CHECK,
                    f"Uneven {kind.lower()} valve clearances",
                    "All cylinders are normally set the same. Re-adjust the valves on the "
                    "rocker shaft.",
                    "guess",
                    [(f"{rocker.key}Cyl{c}{kind}", fmt(v)) for c, v in sorted(vals.items())],
                )
    worn = []
    for key, label in WEAR_LABELS.items():
        w = s.number(key)
        if w is not None:
            worn.append((w, key, label))
    if worn:
        worn.sort()
        lowest = ", ".join(f"{label} {w:.0f}" for w, _k, label in worn[:4])
        yield Finding(
            "N40",
            ENGINE,
            Severity.INFO,
            f"Wear readings (lowest: {lowest})",
            "Raw wear values from the save. They count down as a part wears: in two saves 20 "
            "minutes of running apart every reading fell (a pinging engine took the head gasket "
            "from 10.8 to 8.1), and new spark plugs read about 100. The scale beyond that isn't "
            "known; watch for a part that drops fast between saves.",
            "community",
            [(k, fmt(w)) for w, k, _l in worn],
        )


# ---- cooling, brakes ---------------------------------------------------------------------------


def cooling(s: SaveData) -> Iterator[Finding]:
    rad, water = _coolant(s)
    if rad is not None and water is not None:
        ev = [(f"{rad.key}Water", fmt(water))]
        if water < 1:
            yield Finding(
                "C20",
                COOLING,
                Severity.FAULT,
                "Radiator is (nearly) empty",
                "Fill it with coolant or water, or the engine will overheat.",
                "guess",
                ev,
            )
        elif water < 3:
            yield Finding(
                "C20",
                COOLING,
                Severity.WARNING,
                "Coolant is low",
                "Top up the radiator.",
                "guess",
                ev,
            )
        else:
            yield Finding(
                "C20", COOLING, Severity.INFO, f"Coolant level: {water:.1f}", "", "save", ev
            )


def brakes(s: SaveData) -> Iterator[Finding]:
    for name, fields in (
        ("brake master cylinder", ("FluidLevelF", "FluidLevelR")),
        ("clutch master cylinder", ("FluidLevel",)),
    ):
        p = s.part(name)
        if p is None or not p.installed:
            continue
        for f in fields:
            v = _num(p.fields.get(f))
            if v is not None and v < 0.2:
                yield Finding(
                    "B20",
                    BRAKES,
                    Severity.WARNING,
                    f"{name}: fluid low ({f})",
                    "Top up brake/clutch fluid.",
                    "guess",
                    [(f"{p.key}{f}", fmt(v))],
                )


# ---- wheels ------------------------------------------------------------------------------------

_WHEEL = re.compile(r"^wheel_(?P<type>[a-z]+)(?P<num>\d+)(?P<field>[A-Z][A-Za-z]*)$")
WHEEL_NUTS = 4  # Satsuma wheels have 4 nuts; a fully tightened wheel reads 4 x 8 = 32


def wheels(s: SaveData) -> Iterator[Finding]:
    found: dict[str, dict[str, float]] = {}
    corner: dict[str, str] = {}
    for k, v in s.values.get(MAIN, {}).items():
        m = _WHEEL.match(k)
        if not m:
            continue
        w = f"{m['type']} {m['num']}"
        if m["field"] == "Corner" and isinstance(v, str):
            corner[w] = v
        elif (n := _num(v)) is not None:
            found.setdefault(w, {})[m["field"]] = n
    if not found and not corner:
        return
    if corner:  # the save says where each wheel is mounted ("FL", ...; "" = not on the car)
        mounted = {w: found.get(w, {}) for w, c in corner.items() if c}
        names = {w: f"{w} ({corner[w]})" for w in mounted}
        if len(mounted) < 4:
            yield Finding(
                "W01",
                WHEELS,
                Severity.FAULT,
                f"Only {len(mounted)} wheels on the car",
                "The car needs a wheel on every corner.",
                "save",
                [(f"wheel_{_wk(w)}Corner", c or "(none)") for w, c in sorted(corner.items())],
            )
    else:  # no Corner keys in this save: guess from the wheel nuts
        mounted = {w: f for w, f in found.items() if f.get("Tightness", 0) > 0}
        names = {w: w for w in mounted}
        if len(mounted) < 4:
            yield Finding(
                "W01",
                WHEELS,
                Severity.WARNING,
                f"Only {len(mounted)} wheels have tightened nuts",
                "The car needs 4 wheels with all nuts tightened.",
                "guess",
                [
                    (f"wheel_{_wk(w)}Tightness", fmt(f.get("Tightness", 0)))
                    for w, f in found.items()
                ],
            )
    for w, f in sorted(mounted.items()):
        t = f.get("Tightness")
        if t is not None and t < WHEEL_NUTS * BOLT:
            yield Finding(
                "W02",
                WHEELS,
                Severity.FAULT if t == 0 else Severity.WARNING,
                f"Wheel {names[w]}: loose wheel nuts",
                f"Tightness {fmt(t)} of {WHEEL_NUTS * BOLT:g}: tighten all {WHEEL_NUTS} nuts.",
                "guess",
                [(f"wheel_{_wk(w)}Tightness", fmt(t))],
            )
    wear = {w: f["TireWear"] for w, f in mounted.items() if "TireWear" in f}
    if wear:
        spread = max(wear.values()) - min(wear.values()) > 30
        yield Finding(
            "W03",
            WHEELS,
            Severity.CHECK if spread else Severity.INFO,
            "Tyre wear differs a lot between wheels" if spread else "Tyre wear readings",
            "Raw tyre wear of the mounted wheels. Whether low means new or worn isn't verified; "
            "a big spread means some tyres are in very different shape from others.",
            "guess",
            [(f"wheel_{_wk(w)}TireWear ({names[w]})", fmt(v)) for w, v in sorted(wear.items())],
        )


def _wk(w: str) -> str:
    """'steel 1' -> 'steel1' (as in the save keys)."""
    return w.replace(" ", "")


# ---- steering, body --------------------------------------------------------------------------


def chassis(s: SaveData) -> Iterator[Finding]:
    rods = [p for p in s.parts_named("steering rod") if p.installed]
    for p in rods:
        a = _num(p.fields.get("Alignment"))
        if a is not None and abs(a) > 0.5:
            yield Finding(
                "S20",
                CHASSIS,
                Severity.CHECK,
                f"{p.name}: wheel alignment off ({a:+.2f})",
                "The car may pull to one side. Adjust the steering rod (or get it aligned at the "
                "repair shop).",
                "guess",
                [(f"{p.key}Alignment", fmt(a))],
            )


def body(s: SaveData) -> Iterator[Finding]:
    if s.main("WindshieldBroken") is True:
        yield Finding(
            "X01",
            BODY,
            Severity.WARNING,
            "Windshield is broken",
            "Replace it (repair shop) before the inspection.",
            "save",
            [("WindshieldBroken", "True")],
        )
    if s.main("CarInspected") is False:
        yield Finding(
            "X02",
            BODY,
            Severity.INFO,
            "Car has not passed the inspection yet",
            "Needed to drive legally. Lights, brakes, wipers and a working car are checked.",
            "save",
            [("CarInspected", "False")],
        )


CIRCUIT_CODES = {
    "power": "E10",
    "starting": "E11",
    "ignition": "E12",
    "fuses": "E13",
    "charging": "E14",
    "lights": "E15",
    "dash": "E16",
    "fan": "C21",
}
_FIX = {
    Status.BROKEN: "Fit or connect it.",
    Status.LOOSE: "Tighten it.",
    Status.CHECK: "Have a look at it in the game.",
    Status.WEAK: "Charge it.",
}


def electrical_circuits(s: SaveData) -> Iterator[Finding]:
    """One finding per problem link in each circuit (skips links other rules already report)."""
    for c in circuits(s):
        code = CIRCUIT_CODES.get(c.key)
        if code is None or c.severity == Severity.INFO:
            continue
        for link in c.links:
            if not link.status.is_problem or link.reported_elsewhere:
                continue
            if link.status == Status.BROKEN:
                sev = Severity(c.severity)
            elif link.status == Status.CHECK:
                sev = Severity.CHECK
            else:
                sev = Severity(max(Severity.CHECK, min(Severity.WARNING, c.severity)))
            yield Finding(
                code,
                c.system,
                sev,
                f"{c.name}: {link.label} {link.detail}",
                f"{c.purpose} {_FIX[link.status]}",
                link.confidence,
                link.evidence,
            )


def tuning(s: SaveData, baseline: Baseline) -> Iterator[Finding]:
    """Compare the tuning settings with the user's baseline file (I05 / F06, Z02)."""
    if baseline.error:
        yield Finding(
            "Z02",
            BODY,
            Severity.CHECK,
            "Tuning baseline file has a problem",
            f'{baseline.error}. Fix or recreate the file (see the README, "Tuning baseline").',
            "save",
            [("baseline file", str(baseline.path))],
        )
    for st in SETTINGS:
        want = baseline.values.get(st.key)
        have = current_value(s, st)
        if want is None or have is None:
            continue
        ev = [(f"{s.part(st.part).key}{st.field}", fmt(have)), (f"baseline {st.key}", fmt(want))]
        if abs(have - want) <= st.tolerance:
            yield Finding(
                st.code,
                st.system,
                Severity.INFO,
                f"{st.label.capitalize()} matches your baseline ({want:g})",
                "",
                "save",
                ev,
            )
        else:
            yield Finding(
                st.code,
                st.system,
                Severity.CHECK,
                f"{st.label.capitalize()} moved from your baseline: {have:.1f} (baseline {want:g})",
                f"{st.advice} If the new value runs better, update the baseline file.",
                "save",
                ev,
            )


def _coolant(s: SaveData) -> tuple[Part | None, float | None]:
    rad = next(
        (p for n in ("radiator", "racing radiator") if (p := s.part(n)) and p.installed), None
    )
    return rad, (_num(rad.fields.get("Water")) if rad else None)


def compare(prev: SaveData, s: SaveData) -> Iterator[Finding]:
    """Changes since an earlier save of the same game: wear (N42), coolant loss (C22, N43)."""
    drops = []
    for key, label in WEAR_LABELS.items():
        before, now = prev.number(key), s.number(key)
        if before is not None and now is not None and before - now >= 0.05:
            drops.append((before - now, key, label, before, now))
    if drops:
        drops.sort(reverse=True)
        top = ", ".join(f"{label} -{d:.1f}" for d, _k, label, _b, _n in drops[:4])
        yield Finding(
            "N42",
            ENGINE,
            Severity.INFO,
            f"Wear since the previous save: {top}",
            "How much each wear reading fell since the earlier save (lower = more worn). A part "
            "falling much faster than the rest is the one to watch.",
            "save",
            [(key, f"{fmt(b)} -> {fmt(n)}") for _d, key, _l, b, n in drops],
        )
    _r, before = _coolant(prev)
    rad, now = _coolant(s)
    if before is None or now is None or before - now < COOLANT_DROP:
        return
    leaks = [
        p
        for p in [rad, *(s.part(f"radiator hose{n}") for n in (1, 2, 3))]
        if p is not None and (not p.installed or p.bolted is False or p.damaged)
    ]
    ev = [(f"{rad.key}Water", f"{fmt(before)} -> {fmt(now)}")]
    ev += [e for p in leaks for e in _ev(p)]
    yield Finding(
        "C22",
        COOLING,
        Severity.WARNING,
        f"Coolant dropped since the previous save ({before:.1f} -> {now:.1f})",
        (
            f"Check the {', '.join(p.name for p in leaks)}: loose or damaged, so it may leak."
            if leaks
            else "The radiator and hoses are fitted, tight and undamaged, so the coolant is "
            "probably burning inside the engine (head gasket; white smoke from the exhaust)."
        ),
        "guess",
        ev,
    )
    gasket = s.number("WearHeadgasket")
    if not leaks and gasket is not None and gasket <= GASKET_WORN:
        yield Finding(
            "N43",
            ENGINE,
            Severity.FAULT,
            "Head gasket is leaking coolant",
            "Coolant is disappearing with no leak outside the engine, and the head gasket is "
            "worn. Replace the head gasket and refill the coolant; until then keep drives short "
            "and keep topping up.",
            "guess",
            [("WearHeadgasket", fmt(gasket)), *ev],
        )


RULES: tuple[Callable[[SaveData], Iterator[Finding]], ...] = (
    fuel,
    electrical,
    ignition,
    engine,
    head_gasket,
    worn_parts,
    cooling,
    overheating,
    brakes,
    wheels,
    chassis,
    body,
    required_parts,
    bolts,
    unbolted,
    electrical_circuits,
)


def scan(
    s: SaveData, baseline: Baseline | None = None, previous: SaveData | None = None
) -> list[Finding]:
    """All findings, most severe first, then by system order and code.

    `baseline` defaults to the user's baseline file (`baseline.load_baseline()`). `previous` is an
    earlier save of the same game to compare with (wear, coolant loss).

    A save file that doesn't parse to its end (the game was still writing it) would make missing
    keys look like missing parts, so only that is reported then.
    """
    if s.partial:
        return [
            Finding(
                "Z01",
                BODY,
                Severity.WARNING,
                f"Save file incomplete: {', '.join(s.partial)}",
                "The file ends early or is garbled (the game may still be saving it). Scan again "
                "in a moment. No other checks were run, to avoid false faults.",
                "save",
                [(name, "incomplete") for name in s.partial],
            )
        ]
    out = [f for rule in RULES for f in rule(s)]
    out += tuning(s, load_baseline() if baseline is None else baseline)
    if previous is not None and previous.is_save and not previous.partial:
        out += compare(previous, s)
        if any(f.code == "N43" for f in out):  # one code per problem: the leak says it all
            out = [f for f in out if f.code != "N41"]
    order = {name: i for i, name in enumerate(SYSTEMS)}
    out.sort(key=lambda f: (-f.severity, order.get(f.system, 99), f.code, f.title))
    return out


def system_status(findings: list[Finding]) -> dict[str, Severity | None]:
    """Worst non-info severity per system (None: nothing found)."""
    worst: dict[str, Severity | None] = dict.fromkeys(SYSTEMS)
    for f in findings:
        current = worst.get(f.system)
        if f.severity > Severity.INFO and (current is None or f.severity > current):
            worst[f.system] = f.severity
    return worst
