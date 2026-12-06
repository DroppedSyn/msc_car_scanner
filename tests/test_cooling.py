"""Overheating causes (C31) and parts running out of wear (C30, E30, F30, D30, N44)."""

from msc_scanner.rules import Severity, scan, system_status
from msc_scanner.save import load_save
from tests.builders.car import make_car_save


def run(tmp_path, main=None, items=None):
    return scan(load_save(make_car_save(tmp_path / "save", main=main, items=items)))


def find(findings, code):
    return [f for f in findings if f.code == code]


def test_healthy_car_has_no_overheating_risk(tmp_path) -> None:
    findings = run(tmp_path)
    assert not find(findings, "C31") and not find(findings, "C30")


def test_todays_blown_engine(tmp_path) -> None:
    """The real 18:33 save: gasket blown, oil gone, water pump worn, coolant still 3.9."""
    findings = run(
        tmp_path,
        main={
            "head gasket(Clone)Damaged": True,
            "WearHeadgasket": -1.516,
            "oilpan(Clone)OilLevel": 0.01,
            "WearWaterpump": 7.769,
            "radiator(Clone)Water": 3.861,
        },
    )
    [c31] = find(findings, "C31")
    assert c31.severity == Severity.FAULT and c31.system == "Cooling"
    assert c31.title == (
        "Overheating risk: head gasket blown (burns coolant), engine oil almost empty (0.01), "
        "water pump worn (7.8)"
    )
    assert ("head gasket(Clone)Damaged", "True") in c31.evidence
    assert system_status(findings)["Cooling"] == Severity.FAULT
    [pump] = find(findings, "C30")
    assert pump.severity == Severity.WARNING and pump.title == "Water pump nearly worn out (7.8)"
    assert not find(findings, "N41")  # damaged gasket: N14 says it once


def test_each_cause_alone(tmp_path) -> None:
    cases = {
        "coolant low (2.0)": ({"radiator(Clone)Water": 2.0}, None),
        "head gasket worn (8.0)": ({"WearHeadgasket": 8.0}, None),
        "engine oil low (1.5)": ({"oilpan(Clone)OilLevel": 1.5}, None),
        "water pump not bolted": ({"water pump(Clone)Bolted": False}, None),
        "radiator hose2 missing": ({"radiator hose2(Clone)Installed": False}, None),
        "no fan belt (it drives the water pump)": (None, {"alternator belt1Installed": False}),
    }
    for i, (text, (main, items)) in enumerate(cases.items()):
        [c31] = find(run(tmp_path / str(i), main=main, items=items), "C31")
        assert c31.title == f"Overheating risk: {text}", text


def test_worn_parts_by_system(tmp_path) -> None:
    findings = run(
        tmp_path,
        main={"WearStarter": 9.0, "WearGearbox": -0.5, "WearPiston1Stock": 10.5},
    )
    [starter] = find(findings, "E30")
    assert starter.system == "Electrical" and starter.severity == Severity.WARNING
    [gearbox] = find(findings, "D30")
    assert gearbox.severity == Severity.FAULT and "worn out (-0.5)" in gearbox.title
    assert not find(findings, "N44")  # 10.5: above the line
