"""Head gasket wear (N41) and comparing two saves (N42 wear, C22 coolant loss, N43 leak)."""

from msc_scanner.__main__ import main
from msc_scanner.rules import Severity, scan
from msc_scanner.save import load_save
from tests.builders.car import make_car_save


def save(tmp_path, name, **main):
    return load_save(make_car_save(tmp_path / name, main=main))


def find(findings, code):
    return [f for f in findings if f.code == code]


def test_gasket_wear_levels(tmp_path) -> None:
    assert not find(scan(save(tmp_path, "new")), "N41")  # healthy car: 90
    [worn] = find(scan(save(tmp_path, "worn", WearHeadgasket=8.1)), "N41")
    assert worn.severity == Severity.WARNING and "badly worn (8.1)" in worn.title
    [dead] = find(scan(save(tmp_path, "dead", WearHeadgasket=6.1)), "N41")
    assert dead.severity == Severity.FAULT and "likely leaking" in dead.title
    assert ("WearHeadgasket", "6.1") in dead.evidence
    removed = save(tmp_path, "out", WearHeadgasket=3.0, **{"head gasket(Clone)Installed": False})
    assert not find(scan(removed), "N41")  # no gasket fitted: the required-parts rule says so


def test_todays_drive_coolant_burning(tmp_path) -> None:
    """The real sequence: 13:36 save before a drive, 13:59 after it smoked."""
    before = save(
        tmp_path, "before", WearHeadgasket=8.1, WearWaterpump=16.1, **{"radiator(Clone)Water": 4.7}
    )
    after = save(
        tmp_path,
        "after",
        WearHeadgasket=6.1,
        WearWaterpump=14.5,
        **{"radiator(Clone)Water": 3.8525},
    )
    findings = scan(after, previous=before)
    [wear] = find(findings, "N42")
    assert wear.title.startswith("Wear since the previous save: head gasket -2.0, water pump -1.6")
    assert ("WearHeadgasket", "8.1 -> 6.1") in wear.evidence
    [loss] = find(findings, "C22")
    assert loss.severity == Severity.WARNING and "(4.7 -> 3.9)" in loss.title
    assert "burning inside the engine" in loss.detail
    [leak] = find(findings, "N43")
    assert leak.severity == Severity.FAULT and leak.title == "Head gasket is leaking coolant"
    assert findings[0].severity == Severity.FAULT  # sorted first
    assert not find(findings, "N41")  # the leak replaces "worn out"


def test_coolant_loss_with_a_loose_hose_points_at_the_hose(tmp_path) -> None:
    before = save(tmp_path, "b", WearHeadgasket=6.0, **{"radiator(Clone)Water": 5.0})
    after = save(
        tmp_path,
        "a",
        WearHeadgasket=6.0,
        **{"radiator(Clone)Water": 4.0, "radiator hose2(Clone)Bolted": False},
    )
    findings = scan(after, previous=before)
    [loss] = find(findings, "C22")
    assert "radiator hose2" in loss.detail and "radiator hose2(Clone)Bolted" in dict(loss.evidence)
    assert not find(findings, "N43")


def test_refill_or_no_change_is_quiet(tmp_path) -> None:
    before = save(tmp_path, "b", **{"radiator(Clone)Water": 3.0})
    after = save(tmp_path, "a", **{"radiator(Clone)Water": 5.0})
    findings = scan(after, previous=before)
    assert not find(findings, "C22") and not find(findings, "N42")
    assert not find(scan(after), "N42")  # nothing to compare with


def test_cli_compare(tmp_path, capsys) -> None:
    b = make_car_save(tmp_path / "b", main={"WearHeadgasket": 8.1, "radiator(Clone)Water": 4.7})
    a = make_car_save(tmp_path / "a", main={"WearHeadgasket": 6.1, "radiator(Clone)Water": 3.8})
    assert main(["--report", "--save-dir", str(a), "--compare", str(b)]) == 0
    out = capsys.readouterr().out
    assert f"Compared with: {b}" in out and "✖ N43 [Engine] Head gasket is leaking coolant" in out
    (tmp_path / "empty").mkdir()
    assert main(["--report", "--save-dir", str(a), "--compare", str(tmp_path / "empty")]) == 1
