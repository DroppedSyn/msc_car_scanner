import pytest

from msc_scanner.electrical import Status, circuits
from msc_scanner.rules import Severity, scan
from msc_scanner.save import load_save
from tests.builders.car import make_car_save


def load(tmp_path, **kw):
    return load_save(make_car_save(tmp_path / "save", **kw))


def by_key(s):
    return {c.key: c for c in circuits(s)}


def problems(s):
    return {(f.code, f.title) for f in scan(s) if f.severity > Severity.INFO}


def test_healthy_car_all_circuits_ok(tmp_path) -> None:
    cs = by_key(load(tmp_path))
    for key in ("power", "starting", "ignition", "fuses", "charging", "lights", "dash", "fan"):
        assert cs[key].status == Status.OK, (
            key,
            cs[key].verdict,
            [(lk.label, lk.status, lk.detail) for lk in cs[key].links],
        )
    assert cs["extras"].first_problem is None  # radio connected, other extras not fitted
    assert {lk.status for lk in cs["extras"].links} == {Status.OK, Status.OPTIONAL}


def test_broken_link_breaks_downstream_circuits(tmp_path) -> None:
    cs = by_key(load(tmp_path, main={"wiring_ground(xxxxx)Installed": False}))
    assert cs["power"].verdict == "Broken at: ground (earth) wire"
    # starting and ignition depend on the power supply
    assert cs["starting"].verdict == "Broken at: power supply"
    assert cs["ignition"].verdict == "Broken at: power supply"
    got = problems(load(tmp_path, main={"wiring_ground(xxxxx)Installed": False}))
    assert ("E10", "Power supply: ground (earth) wire not connected") in got
    assert not any(c in ("E11", "E12") for c, _t in got)  # reported once, at the source


@pytest.mark.parametrize(
    ("items", "status", "text"),
    [
        ({"fuseholder03Fuse": 0}, Status.BROKEN, "fuse 3 no fuse"),
        ({"fuseholder05Fuse": 2}, Status.CHECK, "fuse 5 unusual fuse value 2 (blown?)"),
        ({"fuseholder02Tightness": 0.0}, Status.LOOSE, "fuse 2 fuse not pushed in fully"),
    ],
)
def test_fuses(tmp_path, items, status, text) -> None:
    s = load(tmp_path, items=items)
    fuses = by_key(s)["fuses"]
    assert fuses.status == status
    assert any(f"Fuse box: {text}" == t for _c, t in problems(s))


def test_missing_fuse_holder(tmp_path) -> None:
    s = load(tmp_path, drop=("fuseholder07Fuse", "fuseholder07SlotID", "fuseholder07Tightness"))
    assert ("E13", "Fuse box: fuse 7 fuse holder missing from the save") in problems(s)


def test_charging_lights_dash(tmp_path) -> None:
    s = load(
        tmp_path,
        main={"wiring_regulator(xxxxx)Installed": False, "wiring_dash2(xxxxx)Installed": False},
        items={"alternator belt1Installed": False, "light bulb2Installed": False},
    )
    got = problems(s)
    assert ("E14", "Charging: alternator belt not fitted") in got
    assert ("E14", "Charging: voltage regulator wire not connected") in got
    assert ("E15", "Lights: headlight bulbs 1 of 2 fitted") in got
    assert ("E16", "Dashboard & gauges: dash wire 2 not connected") in got
    sev = {f.code: f.severity for f in scan(s) if f.code in ("E14", "E16")}
    assert sev == {"E14": Severity.WARNING, "E16": Severity.CHECK}


def test_per_bolt_cable_and_part_detail(tmp_path) -> None:
    # real saves store one entry per bolt; the builder writes lists through ES2Writer below
    from tests.builders.es2_builder import ES2Writer

    d = make_car_save(tmp_path / "save")
    extra = (
        ES2Writer()
        .string_list("WiringBatteryPlusBolts", ["int(0)"])
        .string_list("RadiatorBolts", ["int(8)", "int(8)", "int(0)", "int(8)"])
        .to_bytes()
    )
    (d / "defaultES2File.txt").write_bytes((d / "defaultES2File.txt").read_bytes() + extra)
    s = load_save(d)
    assert s.bolts["Radiator"] == [8, 8, 0, 8]
    power = by_key(s)["power"]
    plus = next(lk for lk in power.links if lk.label == "battery + terminal")
    assert plus.status == Status.LOOSE and plus.detail == "bolt 1 of 1 not tight"
    got = problems(s)
    assert ("T02", "radiator: 1 of 4 bolts not tight (bolt 3)") in got


def test_optional_extras_never_flagged(tmp_path) -> None:
    s = load(tmp_path, main={"wiring_radio(xxxxx)Installed": False})
    assert not any("radio" in t or "subwoofer" in t for _c, t in problems(s))


def test_no_electrical_data_is_no_data(tmp_path) -> None:
    d = tmp_path / "empty"
    d.mkdir()
    for c in circuits(load_save(d)):
        assert not c.first_problem, c.verdict
