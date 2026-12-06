from PySide6.QtGui import QGuiApplication

from msc_scanner.rules import Severity
from msc_scanner.ui.window import ALL, ScannerWindow, do_scan
from tests.builders.car import make_car_save
from uikit.prompt import RecordingPrompter


def make(qtbot, folder):
    w = ScannerWindow(folder, prompter=RecordingPrompter())
    qtbot.addWidget(w)
    qtbot.waitUntil(lambda: w.result is not None and not w.status.busy, timeout=5000)
    return w


def test_scan_shows_codes_parts_and_live_data(qtbot, tmp_path) -> None:
    d = make_car_save(tmp_path / "save", main={"CarbChamberLevel": 0.0, "GrilleTightness": 0.0})
    w = make(qtbot, d)
    first = w.codes.topLevelItem(0)
    assert (first.text(0), first.text(1)) == ("Fault", "F02")
    assert "CarbChamberLevel" in w.detail.toPlainText()
    assert "1 faults" in w.title.subtitle.text()
    assert w.systems.buttons["Fuel"].toolTip() == "Fuel: Fault"
    assert w.systems.buttons["Brakes & clutch"].text() == "● Brakes && clutch"
    assert w.parts.rowCount() > 50 and w.live.rowCount() > 100
    w.live_filter.setText("CarbChamber")
    assert w.live.rowCount() == 1
    w.parts_filter.setText("fuel pump")
    assert w.parts.rowCount() == 1


def test_filters(qtbot, tmp_path) -> None:
    w = make(qtbot, make_car_save(tmp_path / "save", main={"CarbChamberLevel": 0.0}))
    all_count = w.codes.topLevelItemCount()
    w.show_info.setChecked(False)
    assert all(f.severity > Severity.INFO for f in w.visible_findings())
    assert w.codes.topLevelItemCount() < all_count
    w.show_info.setChecked(True)
    w.systems.set_current("Ignition")
    w.systems.changed.emit("Ignition")
    assert {w.codes.topLevelItem(i).text(2) for i in range(w.codes.topLevelItemCount())} == {
        "Ignition"
    }
    w.systems.set_current(ALL)
    w.systems.changed.emit(ALL)
    assert w.codes.topLevelItemCount() == all_count


def test_copy_report(qtbot, tmp_path) -> None:
    w = make(qtbot, make_car_save(tmp_path / "save", main={"CarbChamberLevel": 0.0}))
    w.actions["copy"].trigger()
    text = QGuiApplication.clipboard().text()
    assert "F02" in text and "CarbChamberLevel = 0" in text


def test_not_found_banner(qtbot, tmp_path) -> None:
    w = make(qtbot, None)  # conftest: no Steam
    assert "notfound" in w.banners.visible_keys()
    assert not w.actions["copy"].isEnabled()


def test_rescans_when_the_save_changes(qtbot, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("msc_scanner.ui.window.RESCAN_DELAY_MS", 50)
    d = make_car_save(tmp_path / "save")
    w = make(qtbot, d)
    w._rescan_timer.setInterval(50)
    assert w.codes.topLevelItem(0).text(0) != "Fault"
    make_car_save(d, main={"CarbChamberLevel": 0.0})  # "the game saved"
    qtbot.waitUntil(lambda: w.codes.topLevelItem(0).text(1) == "F02", timeout=5000)


def test_do_scan_missing_folder(tmp_path) -> None:
    res = do_scan(tmp_path / "nope")
    assert res.save is None and res.findings == []


def test_wrong_folder_clears_the_previous_result(qtbot, tmp_path) -> None:
    w = make(qtbot, make_car_save(tmp_path / "save", main={"CarbChamberLevel": 0.0}))
    assert w.systems.buttons["Fuel"].toolTip() == "Fuel: Fault"
    (tmp_path / "empty").mkdir()
    w.chosen_folder = tmp_path / "empty"
    w.rescan()
    qtbot.waitUntil(lambda: "notfound" in w.banners.visible_keys(), timeout=5000)
    assert "No My Summer Car save files" in w.banners.banner("notfound").text()
    assert w.systems.buttons["Fuel"].toolTip() == "" and w.codes.topLevelItemCount() == 0


def test_icon_loads() -> None:
    from msc_scanner.ui.app import ICON, app_icon

    assert ICON.is_file()
    assert not app_icon().isNull() and not app_icon().pixmap(32, 32).isNull()


def test_electrical_tab(qtbot, tmp_path) -> None:
    w = make(qtbot, make_car_save(tmp_path / "save", main={"wiring_coil(xxxxx)Installed": False}))
    tree = w.circuit_tree
    tops = {
        tree.topLevelItem(i).text(0): tree.topLevelItem(i) for i in range(tree.topLevelItemCount())
    }
    assert tops["Ignition (spark)"].text(2) == "Broken at: ignition coil wire"
    assert tops["Power supply"].text(1) == "OK"
    coil = next(
        tops["Ignition (spark)"].child(i)
        for i in range(tops["Ignition (spark)"].childCount())
        if tops["Ignition (spark)"].child(i).text(0) == "ignition coil wire"
    )
    tree.setCurrentItem(coil)
    assert "wiring_coil(xxxxx)Installed" in w.link_detail.toPlainText()


def test_rescan_compares_with_the_previous_save(qtbot, tmp_path) -> None:
    import os

    d = make_car_save(tmp_path / "save", main={"WearHeadgasket": 8.1, "radiator(Clone)Water": 4.7})
    w = make(qtbot, d)
    assert w.result.previous is None
    first = w.result.save
    # the game saves again: rewrite the files with a newer mtime
    make_car_save(d, main={"WearHeadgasket": 6.1, "radiator(Clone)Water": 3.8})
    for f in d.iterdir():
        os.utime(f, (f.stat().st_atime, f.stat().st_mtime + 60))
    w.rescan()
    qtbot.waitUntil(lambda: w.result.save is not first and not w.status.busy, timeout=5000)
    assert w.result.previous is first
    assert {"N42", "C22", "N43"} <= {f.code for f in w.result.findings}
    assert "compared with the save of" in w.title.subtitle.text()
    # a rescan without a new save keeps comparing with the same earlier save
    second = w.result.save
    w.rescan()
    qtbot.waitUntil(lambda: w.result.save is not second and not w.status.busy, timeout=5000)
    assert w.result.previous is first
