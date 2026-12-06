import json

from msc_scanner.__main__ import main
from tests.builders.car import make_car_save


def test_report_and_json(tmp_path, capsys) -> None:
    d = make_car_save(tmp_path / "save", main={"CarbChamberLevel": 0.0})
    assert main(["--report", "-v", "--save-dir", str(d)]) == 0
    out = capsys.readouterr().out
    assert "✖ F02 [Fuel] No fuel in the carburettor" in out
    assert "CarbChamberLevel = 0" in out and "Fuel: Fault" in out and "day 5" in out
    assert main(["--json", "--save-dir", str(d)]) == 0
    data = json.loads(capsys.readouterr().out)
    f02 = next(f for f in data["findings"] if f["code"] == "F02")
    assert f02["severity"] == "fault" and f02["evidence"] == {"CarbChamberLevel": "0"}


def test_env_override_and_not_found(tmp_path, capsys, monkeypatch) -> None:
    assert main(["--report"]) == 1
    assert "not found" in capsys.readouterr().err
    monkeypatch.setenv("MSC_SCANNER_SAVE_DIR", str(make_car_save(tmp_path / "s")))
    assert main(["--report"]) == 0
    assert "0 faults · 0 warnings · 0 checks" in capsys.readouterr().out


def test_folder_without_save_files_is_not_a_healthy_car(tmp_path, capsys) -> None:
    (tmp_path / "Downloads").mkdir()
    assert main(["--report", "--save-dir", str(tmp_path / "Downloads")]) == 1
    assert "No My Summer Car save files" in capsys.readouterr().err
