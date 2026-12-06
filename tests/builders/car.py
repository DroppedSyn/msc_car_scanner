"""A synthetic, healthy Satsuma save. Tests break one thing at a time via `overrides`."""

from pathlib import Path

from msc_scanner.rules import REQUIRED
from tests.builders.es2_builder import ES2Writer

SIDES = {
    "strut": "fl fr",
    "spindle": "fl fr",
    "steering rod": "fl fr",
    "discbrake": "fl fr",
    "shock absorber": "rl rr",
    "coil spring": "rl rr",
    "trail arm": "rl rr",
    "drumbrake": "rl rr",
}
TAGGED_SIDE = {"shock absorber", "coil spring", "discbrake"}  # side lives in the tag: (rlxxx)
BARE = {"halfshaft", "wishbone"}  # no tag at all: halfshaft_flInstalled, IK_wishbone_frBolted
WIRES = (
    "battery_harness", "starter", "ignition", "coil", "ground", "alternator", "regulator",
    "radiatorfan", "radio", "dash1", "dash2", "switch_light", "harness_headlights",
    "headlights_left", "headlights_right", "rearlights_left", "rearlights_right", "fueltank",
)  # fmt: skip
OPTIONAL_WIRES = (
    "amp_power", "amp_audio", "subwoofer_left", "subwoofer_right", "marker_left", "marker_right",
    "gauge_extra", "gauge_afr",
)  # fmt: skip
ELECTRIC_PARTS = ("electrics", "alternator", "starter", "dashboard", "dashboard meters",
                  "clock gauge")  # fmt: skip
TIGHTNESS = {  # <Name>Tightness values of a healthy car (multiples of 8)
    "CylinderheadTightness": 80.0,
    "FuelpumpTightness": 16.0,
    "Discbrake_FLTightness": 8.0,
    "Discbrake_FRTightness": 8.0,
    "HeadlightLeft1Tightness": 16.0,
    "HeadlightRight1Tightness": 16.0,
    "GrilleTightness": 16.0,
    "Fender_LeftTightness": 40.0,
    "Fender_RightTightness": 40.0,
}


def part_keys(base: str) -> list[tuple[str, str]]:
    """(key prefix, side) for every instance of a required part, in the save's naming style."""
    if base in BARE:
        prefix = "IK_wishbone" if base == "wishbone" else base
        return [(f"{prefix}_{s}", s) for s in ("fl", "fr")]
    sides = SIDES.get(base, "").split()
    if not sides:
        return [(f"{base}(Clone)", "")]
    if base in TAGGED_SIDE:
        return [(f"{base}({s}xxx)", s) for s in sides]
    return [(f"{base} {s}(xxxxx)", s) for s in sides]


def healthy_values() -> tuple[dict, dict]:
    """(main file values, items file values) for a car with nothing wrong."""
    main: dict = {}
    for _system, _code, _label, alternatives in REQUIRED:
        for prefix, _side in part_keys(alternatives[0]):
            main[f"{prefix}Installed"] = True
            main[f"{prefix}Bolted"] = True
            main[f"{prefix}Damaged"] = False
    for alt in ("twin carburators(Clone)", "racing carburators(Clone)", "rocker cover gt(Clone)"):
        main[f"{alt}Installed"] = False
        main[f"{alt}Bolted"] = False
    main["timing chain(Clone)Bolted"] = False  # boltless part: the game reports this
    main["fuel tank(Clone)FuelLevel"] = 30.0
    main["CarbChamberLevel"] = 1.0
    main["carburator(Clone)Dirt"] = 0.0
    main["carburator(Clone)IdleAdjust"] = 21.0
    main["oilpan(Clone)OilLevel"] = 3.0
    main["radiator(Clone)Water"] = 5.0
    main["brake master cylinder(Clone)FluidLevelF"] = 1.0
    main["brake master cylinder(Clone)FluidLevelR"] = 1.0
    main["clutch master cylinder(Clone)FluidLevel"] = 0.5
    main["distributor(Clone)SparkAngle"] = 14.0
    main["steering rod fl(xxxxx)Alignment"] = 0.0
    main["steering rod fr(xxxxx)Alignment"] = 0.1
    for cyl in range(1, 5):
        main[f"rocker shaft(Clone)Cyl{cyl}Intake"] = 7.9
        main[f"rocker shaft(Clone)Cyl{cyl}Exhaust"] = 6.9
    for term in ("battery_terminal_plus", "battery_terminal_minus"):
        main[f"{term}(xxxxx)Installed"] = True
        main[f"{term}(xxxxx)Bolted"] = True
    for wire in WIRES:
        main[f"wiring_{wire}(xxxxx)Installed"] = True
        main[f"wiring_{wire}(xxxxx)Bolted"] = False  # wires always report this
    for wire in OPTIONAL_WIRES:
        main[f"wiring_{wire}(xxxxx)Installed"] = False
        main[f"wiring_{wire}(xxxxx)Bolted"] = False
    for name in ELECTRIC_PARTS:
        main[f"{name}(Clone)Installed"] = True
        main[f"{name}(Clone)Bolted"] = True
        main[f"{name}(Clone)Damaged"] = False
    main["rpm gauge(Clone)Installed"] = False
    main["WiringBatteryPlusTightness"] = 8.0
    main["WiringBatteryMinusTightness"] = 8.0
    main["WiringStarterTightness"] = 8.0
    main["fuel tank pipe(xxxxx)Installed"] = True
    main["fuel tank pipe(xxxxx)Bolted"] = True
    main["headlight left(Clone)Installed"] = True
    main["headlight right(Clone)Installed"] = True
    main["grille(Clone)Installed"] = True
    main.update(TIGHTNESS)
    for n in range(1, 6):
        main[f"wheel_steel{n}Tightness"] = 32.0 if n <= 4 else 0.0  # wheel 5 = spare
        main[f"wheel_steel{n}TireWear"] = 50.0
    main["WearHeadgasket"] = 90.0
    main["WearStarter"] = 85.0
    main["WindshieldBroken"] = False
    main["CarInspected"] = True
    main["StatsDaysPassed"] = 5
    main["PlayerMoney"] = 1000.0
    items: dict = {
        "battery1Installed": True,
        "battery1Consumed": False,
        "battery1Charge": 130.0,
        "battery1ChargeMax": 140.0,
        "batteryID": 1,
    }
    for n in range(1, 5):
        items[f"spark plug{n}Installed"] = True
        items[f"spark plug{n}Consumed"] = False
        items[f"spark plug{n}TriggerID"] = n
        items[f"spark plug{n}Tightness"] = 8.0
    for n in range(1, 8):
        items[f"fuseholder{n:02d}Fuse"] = 1
        items[f"fuseholder{n:02d}SlotID"] = n - 1
        items[f"fuseholder{n:02d}Tightness"] = 8.0
    for n in (1, 2):
        items[f"light bulb{n}Installed"] = True
        items[f"light bulb{n}Consumed"] = False
        items[f"light bulb{n}TriggerID"] = n
        items[f"light bulb{n}Wear"] = 93.0
    items["alternator belt1Installed"] = True
    items["alternator belt1Wear"] = 0.0
    items["oil filter1Installed"] = True
    items["oil filter1Consumed"] = False
    items["oil filter1Tightness"] = 8.0
    return main, items


def _write(path: Path, values: dict) -> None:
    w = ES2Writer()
    for k, v in values.items():
        if isinstance(v, bool):
            w.bool(k, v)
        elif isinstance(v, int):
            w.int(k, v)
        elif isinstance(v, float):
            w.float(k, v)
        else:
            w.string(k, str(v))
    path.write_bytes(w.to_bytes())


def make_car_save(
    d: Path, main: dict | None = None, items: dict | None = None, drop: tuple[str, ...] = ()
) -> Path:
    """Write a save folder. `main`/`items` override keys; keys in `drop` are removed."""
    d.mkdir(parents=True, exist_ok=True)
    m, i = healthy_values()
    m.update(main or {})
    i.update(items or {})
    for k in drop:
        m.pop(k, None)
        i.pop(k, None)
    _write(d / "defaultES2File.txt", m)
    _write(d / "items.txt", i)
    return d
