import pytest

from msc_scanner.rules import SYSTEMS, Severity, pretty, scan, system_status
from msc_scanner.save import load_save
from tests.builders.car import make_car_save


def run(tmp_path, **kw):
    return scan(load_save(make_car_save(tmp_path / "save", **kw)))


def problems(findings):
    return {(f.code, f.title) for f in findings if f.severity > Severity.INFO}


def codes(findings, minimum=Severity.CHECK):
    return {f.code for f in findings if f.severity >= minimum}


def test_healthy_car_has_no_problems(tmp_path) -> None:
    findings = run(tmp_path)
    assert problems(findings) == set()
    assert all(v is None for v in system_status(findings).values())
    assert {"F00", "E02", "I03", "N30", "C20", "W03", "N40"} <= {f.code for f in findings}


def test_every_finding_has_evidence_or_reason(tmp_path) -> None:
    findings = run(
        tmp_path,
        main={
            "CarbChamberLevel": 0.0,
            "fuel tank(Clone)FuelLevel": 0.5,
            "gearbox(Clone)Damaged": True,
        },
    )
    for f in findings:
        assert f.system in SYSTEMS and f.confidence in {"save", "community", "guess"}
        assert f.evidence or f.code in {"F03", "N31"}, f


def test_no_fuel(tmp_path) -> None:
    findings = run(tmp_path, main={"CarbChamberLevel": -0.03, "fuel tank(Clone)FuelLevel": 2.15})
    f02 = next(f for f in findings if f.code == "F02")
    assert f02.severity == Severity.FAULT and "fill it" in f02.detail
    assert ("CarbChamberLevel", "-0.03") in f02.evidence
    f01 = next(f for f in findings if f.code == "F01")
    assert f01.severity == Severity.WARNING
    empty = run(tmp_path, main={"fuel tank(Clone)FuelLevel": 0.2})
    assert next(f for f in empty if f.code == "F01").severity == Severity.FAULT
    # fuel in the tank but none in the carb points at the pump/line instead
    pump = next(f for f in run(tmp_path, main={"CarbChamberLevel": 0.0}) if f.code == "F02")
    assert "fuel pump" in pump.detail


def test_required_part_missing_damaged_loose(tmp_path) -> None:
    findings = run(
        tmp_path,
        main={
            "fuel pump(Clone)Installed": False,
            "gearbox(Clone)Damaged": True,
            "starter(Clone)Bolted": False,
            "discbrake(frxxx)Installed": False,
        },
    )
    got = problems(findings)
    assert ("F11", "fuel pump: not installed") in got
    assert ("D12", "gearbox: damaged") in got
    assert ("E11", "Starting (cranking): starter motor not bolted down") in got
    assert ("B11", "front disc brakes (front right): not installed") in got
    assert not any("discbrake" in t and "front left" in t for _c, t in got)


def test_alternatives_and_known_noise(tmp_path) -> None:
    # twin carbs instead of the stock one is fine; wires and the timing chain report Bolted=False
    findings = run(
        tmp_path,
        main={
            "carburator(Clone)Installed": False,
            "twin carburators(Clone)Installed": True,
            "twin carburators(Clone)Bolted": True,
        },
    )
    assert problems(findings) == set()
    assert not any("wiring" in f.title or "timing chain" in f.title for f in findings)


def test_missing_keys_are_skipped_not_faulted(tmp_path) -> None:
    findings = run(
        tmp_path,
        drop=(
            "CarbChamberLevel",
            "fuel tank(Clone)FuelLevel",
            "gearbox(Clone)Installed",
            "gearbox(Clone)Bolted",
            "gearbox(Clone)Damaged",
        ),
    )
    assert problems(findings) == set()
    assert "F02" not in codes(findings) and "F00" not in {f.code for f in findings}


@pytest.mark.parametrize(
    ("items", "code", "severity"),
    [
        ({"battery1Charge": 10.0}, "E02", Severity.FAULT),
        ({"battery1Charge": 80.0}, "E02", Severity.WARNING),
        ({"battery1Installed": False}, "E01", Severity.FAULT),
        ({"battery1ChargeMax": 90.0, "battery1Charge": 85.0}, "E05", Severity.CHECK),
    ],
)
def test_battery(tmp_path, items, code, severity) -> None:
    f = next(f for f in run(tmp_path, items=items) if f.code == code and f.severity > Severity.INFO)
    assert f.severity == severity


def test_spare_battery_is_only_a_reading(tmp_path) -> None:
    findings = run(
        tmp_path,
        items={"battery2Installed": False, "battery2Charge": 5.0, "battery2ChargeMax": 90.0},
    )
    f = next(f for f in findings if "Battery 2" in f.title or "battery 2" in f.title)
    assert (f.code, f.severity) == ("E06", Severity.INFO) and "not in the car" in f.title
    assert system_status(findings)["Electrical"] is None  # a flat spare doesn't flag the car


def test_terminals_and_wiring(tmp_path) -> None:
    findings = run(
        tmp_path,
        main={
            "battery_terminal_minus(xxxxx)Bolted": False,
            "battery_terminal_plus(xxxxx)Installed": False,
            "wiring_coil(xxxxx)Installed": False,
            "wiring_radio(xxxxx)Installed": False,  # optional
        },
    )
    got = problems(findings)
    assert ("E10", "Power supply: battery - terminal connected but not tightened") in got
    assert ("E10", "Power supply: battery + terminal not connected") in got
    assert ("E12", "Ignition (spark): ignition coil wire not connected") in got
    assert not any("radio" in t for _c, t in got)


def test_spark_plugs(tmp_path) -> None:
    got = problems(
        run(
            tmp_path,
            items={
                "spark plug2Installed": False,
                "spark plug3Tightness": 4.0,
                "spark plug4TriggerID": 1,
            },
        )
    )
    assert ("I01", "Only 3 of 4 spark plugs installed") in got
    assert ("I02", "Spark plug 3 not fully tightened") in got
    assert any(c == "I04" for c, _t in got)


def test_engine_oil_filter_valves(tmp_path) -> None:
    findings = run(
        tmp_path,
        main={"oilpan(Clone)OilLevel": 0.2, "rocker shaft(Clone)Cyl3Intake": 9.0},
        items={"oil filter1Installed": False},
    )
    got = problems(findings)
    assert ("N30", "Almost no engine oil") in got
    assert ("N31", "No oil filter installed") in got
    assert ("N33", "Uneven intake valve clearances") in got


def test_cooling_and_brakes(tmp_path) -> None:
    got = problems(
        run(
            tmp_path,
            main={
                "radiator(Clone)Water": 0.5,
                "wiring_radiatorfan(xxxxx)Installed": False,
                "brake master cylinder(Clone)FluidLevelR": 0.1,
            },
        )
    )
    assert ("C20", "Radiator is (nearly) empty") in got
    assert ("C21", "Radiator fan: radiator fan wire not connected") in got
    assert ("B20", "brake master cylinder: fluid low (FluidLevelR)") in got


def test_bolt_tightness(tmp_path) -> None:
    findings = run(
        tmp_path,
        main={
            "GrilleTightness": 0.0,  # installed, nothing tightened
            "FuelpumpTightness": 12.0,  # a bolt half-way
            "Fender_LeftTightness": 32.0,  # right side is 40
        },
    )
    got = problems(findings)
    assert ("T01", "grille: installed but no bolt or screw tightened") in got
    assert ("T02", "fuel pump: a bolt is only partly tightened") in got
    assert ("T03", "fender left: fewer bolts tightened than the other side") in got
    t02 = next(f for f in findings if f.code == "T02")
    assert t02.system == "Fuel"  # mapped to the part's system


def test_wheels(tmp_path) -> None:
    findings = run(
        tmp_path,
        main={
            "wheel_steel4Tightness": 0.0,
            "wheel_steel2Tightness": 16.0,
            "wheel_steel1TireWear": 1.0,
            "wheel_steel3TireWear": 67.0,
        },
    )
    got = problems(findings)
    assert ("W01", "Only 3 wheels have tightened nuts") in got
    assert ("W02", "Wheel steel 2: loose wheel nuts") in got
    assert ("W03", "Tyre wear differs a lot between wheels") in got


def test_chassis_and_body(tmp_path) -> None:
    got = problems(
        run(
            tmp_path,
            main={
                "steering rod fl(xxxxx)Alignment": 1.2,
                "WindshieldBroken": True,
                "headlight left(Clone)Installed": False,
            },
        )
    )
    assert any(c == "S20" for c, _t in got)
    assert ("X01", "Windshield is broken") in got
    assert ("E15", "Lights: left headlight not installed") in got


def test_empty_save_does_not_crash(tmp_path) -> None:
    d = tmp_path / "empty"
    d.mkdir()
    assert scan(load_save(d)) == []


def test_sorted_most_severe_first(tmp_path) -> None:
    findings = run(tmp_path, main={"CarbChamberLevel": 0.0, "GrilleTightness": 4.0})
    sev = [f.severity for f in findings]
    assert sev == sorted(sev, reverse=True)


@pytest.mark.parametrize(
    ("key", "text"),
    [
        ("HeadlightLeft1", "headlight left 1"),
        ("Discbrake_FL", "discbrake FL"),
        ("Bumper_Front", "bumper front"),
        ("Shock Rally RR", "shock rally RR"),
    ],
)
def test_pretty(key, text) -> None:
    assert pretty(key) == text


# ---- regressions from the code review ----------------------------------------------------------


def test_rally_struts_and_shocks_count_as_fitted(tmp_path) -> None:
    main = {}
    for side in ("fl", "fr"):
        main[f"strut {side}(xxxxx)Installed"] = False
        main[f"strut {side} rally(xxxxx)Installed"] = True
        main[f"strut {side} rally(xxxxx)Bolted"] = True
    for side in ("rl", "rr"):
        main[f"shock absorber({side}xxx)Installed"] = False
        main[f"shock absorber rally({side}xxx)Installed"] = True
        main[f"shock absorber rally({side}xxx)Bolted"] = True
    assert problems(run(tmp_path, main=main)) == set()


def test_incomplete_file_reports_only_that(tmp_path) -> None:
    d = make_car_save(tmp_path / "save", items={"battery1Installed": True})
    data = (d / "items.txt").read_bytes()
    (d / "items.txt").write_bytes(data[: len(data) // 2])  # the game was mid-write
    [f] = scan(load_save(d))
    assert (f.code, f.severity) == ("Z01", Severity.WARNING) and "items.txt" in f.title


def test_carb_chamber_ignored_without_the_stock_carb(tmp_path) -> None:
    findings = run(
        tmp_path,
        main={
            "CarbChamberLevel": 0.0,
            "carburator(Clone)Installed": False,
            "twin carburators(Clone)Installed": True,
            "twin carburators(Clone)Bolted": True,
        },
    )
    assert "F02" not in codes(findings) and problems(findings) == set()


def test_unmapped_tightness_lands_in_the_right_system(tmp_path) -> None:
    findings = run(
        tmp_path,
        main={
            "Shock_RLTightness": 16.0,
            "Shock_RRTightness": 24.0,
            "CrankBearing1Tightness": 12.0,
        },
    )
    by_code = {(f.code, f.system) for f in findings if f.severity > Severity.INFO}
    assert ("T03", "Steering & suspension") in by_code
    assert ("T02", "Engine") in by_code
    t03 = [f for f in findings if f.code == "T03"]
    assert len(t03) == 1  # one finding per left/right pair


def test_wheels_use_the_corner_the_save_records(tmp_path) -> None:
    corners = {1: "FL", 2: "RR", 3: "FR", 4: "RL", 5: ""}
    main = {f"wheel_steel{n}Corner": c for n, c in corners.items()}
    main["wheel_steel3Tightness"] = 0.0  # on the hub, nuts loose
    got = problems(run(tmp_path, main=main))
    assert ("W02", "Wheel steel 3 (FR): loose wheel nuts") in got
    assert not any(c == "W01" for c, _t in got)  # all 4 corners have a wheel
    main["wheel_steel4Corner"] = ""
    got = problems(run(tmp_path, main=main))
    assert ("W01", "Only 3 wheels on the car") in got


def test_unbolted_extra_parts(tmp_path) -> None:
    findings = run(
        tmp_path,
        main={
            "mudflap fl(xxxxx)Installed": True,
            "mudflap fl(xxxxx)Bolted": False,
            "radio(Clone)Installed": True,
            "radio(Clone)Bolted": True,
            "back panel(Clone)Installed": False,  # not fitted: not a problem
            "back panel(Clone)Bolted": False,
            # no fasteners at all (confirmed in the game): never flagged
            "fuel tank pipe(xxxxx)Bolted": False,
            "fuel mixture gauge(Clone)Installed": True,
            "fuel mixture gauge(Clone)Bolted": False,
            "wiring_gauge_afr(xxxxx)Installed": True,
            "wiring_gauge_afr(xxxxx)Bolted": False,
        },
    )
    t04 = [f for f in findings if f.code == "T04"]
    assert [(f.title, f.severity) for f in t04] == [
        ("mudflap (front left): not bolted down", Severity.CHECK)
    ]
    assert problems(findings) == {("T04", t04[0].title)}


def test_unbolted_skips_parts_with_bolt_data_or_circuits(tmp_path) -> None:
    findings = run(
        tmp_path,
        main={
            "grille(Clone)Installed": True,
            "grille(Clone)Bolted": False,  # GrilleTightness = 16 in the healthy car: bolts win
            "clock gauge(Clone)Installed": True,
            "clock gauge(Clone)Bolted": False,  # the dash circuit reports this one
        },
    )
    assert not [f for f in findings if f.code == "T04"]
