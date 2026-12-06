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


# ---- regressions from the second code review ---------------------------------------------------


def _with_lists(tmp_path, lists: dict[str, list[str]], **kw):
    from tests.builders.es2_builder import ES2Writer

    d = make_car_save(tmp_path / "save", **kw)
    w = ES2Writer()
    for key, items in lists.items():
        w.string_list(key, items)
    (d / "defaultES2File.txt").write_bytes((d / "defaultES2File.txt").read_bytes() + w.to_bytes())
    return load_save(d)


def codes_of(s):
    return [(f.code, f.title) for f in scan(s) if f.severity > Severity.INFO]


def test_fully_unbolted_headlight_and_cable_get_a_code(tmp_path) -> None:
    s = _with_lists(
        tmp_path,
        {"HeadlightLeft1Bolts": ["int(0)", "int(0)"], "WiringBatteryPlusBolts": ["int(0)"]},
    )
    got = codes_of(s)
    assert ("E15", "Lights: left headlight bolt 1, 2 of 2 not tight") in got
    assert ("E10", "Power supply: battery + terminal bolt 1 of 1 not tight") in got
    assert not any(c.startswith("T") for c, _t in got)  # reported once, by the circuit


def test_damaged_headlight_is_reported(tmp_path) -> None:
    got = codes_of(load(tmp_path, main={"headlight left(Clone)Damaged": True}))
    assert got == [("E15", "Lights: left headlight damaged")]


def test_ignition_wire_reported_once(tmp_path) -> None:
    got = codes_of(load(tmp_path, main={"wiring_ignition(xxxxx)Installed": False}))
    assert got == [("E11", "Starting (cranking): ignition switch wire not connected")]


@pytest.mark.parametrize(
    ("main", "expected"),
    [
        (
            {"StarterTightness": 0.0, "starter(Clone)Bolted": False},
            [("E11", "Starting (cranking): starter motor not bolted down")],
        ),
        (
            {"WiringStarterTightness": 4.0},
            [("E11", "Starting (cranking): starter cable tightness 4 of 8")],
        ),
    ],
)
def test_no_double_report_without_bolt_lists(tmp_path, main, expected) -> None:
    assert codes_of(load(tmp_path, main=main)) == expected


def test_missing_keys_are_no_data_not_faults(tmp_path) -> None:
    s = load(tmp_path, drop=("starter(Clone)Installed", "fuseholder03Fuse"))
    assert codes_of(s) == []
    cs = by_key(s)
    assert cs["starting"].status == Status.UNKNOWN and "starter motor" in cs["starting"].verdict
    assert cs["fuses"].verdict == "No data: fuse 3"


def test_no_t03_when_per_bolt_data_exists(tmp_path) -> None:
    s = _with_lists(
        tmp_path,
        {"Fender_LeftBolts": ["int(8)"] * 4 + ["int(0)"], "Fender_RightBolts": ["int(8)"] * 5},
        main={"Fender_LeftTightness": 32.0},
    )
    got = codes_of(s)
    assert ("T02", "fender left: 1 of 5 bolts not tight (bolt 5)") in got
    assert not any(c == "T03" for c, _t in got)


def test_empty_bolt_list_is_not_untightened(tmp_path) -> None:
    s = _with_lists(tmp_path, {"AirfilterBolts": []})
    assert "Airfilter" not in s.bolts and codes_of(s) == []


def test_partial_save_has_no_circuits(tmp_path) -> None:
    d = make_car_save(tmp_path / "save")
    data = (d / "defaultES2File.txt").read_bytes()
    (d / "defaultES2File.txt").write_bytes(data[: len(data) // 2])
    assert circuits(load_save(d)) == []


def test_missing_items_file_is_not_ok(tmp_path) -> None:
    d = make_car_save(tmp_path / "save")
    (d / "items.txt").unlink()
    cs = by_key(load_save(d))
    assert cs["power"].status == Status.UNKNOWN and cs["power"].verdict == "No data: battery"
    assert cs["fuses"].status == Status.UNKNOWN


def test_wires_with_another_tag_are_found(tmp_path) -> None:
    s = load(
        tmp_path,
        main={"wiring_coil(Clone)Installed": False},
        drop=("wiring_coil(xxxxx)Installed", "wiring_coil(xxxxx)Bolted"),
    )
    assert ("E12", "Ignition (spark): ignition coil wire not connected") in codes_of(s)
