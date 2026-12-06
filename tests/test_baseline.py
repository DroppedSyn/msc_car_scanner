from msc_scanner.__main__ import main
from msc_scanner.baseline import Baseline, baseline_toml, load_baseline
from msc_scanner.rules import Severity, scan
from msc_scanner.save import load_save
from tests.builders.car import make_car_save

# the healthy car: distributor(Clone)SparkAngle = 14.0, carburator(Clone)IdleAdjust = 21.0


def by_code(findings, code):
    return [f for f in findings if f.code == code]


def test_no_baseline_file_means_no_tuning_findings(tmp_path) -> None:
    b = load_baseline(tmp_path / "missing.toml")
    assert b == Baseline()
    findings = scan(load_save(make_car_save(tmp_path / "save")), b)
    assert not by_code(findings, "I05") and not by_code(findings, "F06")


def test_matches_and_moved(tmp_path) -> None:
    f = tmp_path / "baseline.toml"
    f.write_text("[tuning]\ntiming = 14.3\ncarb_mixture = 14.2\n")
    b = load_baseline(f)
    assert b.values == {"timing": 14.3, "carb_mixture": 14.2} and not b.error
    findings = scan(load_save(make_car_save(tmp_path / "save")), b)
    [timing] = by_code(findings, "I05")
    assert timing.severity == Severity.INFO and "matches your baseline (14.3)" in timing.title
    [mix] = by_code(findings, "F06")
    assert mix.severity == Severity.CHECK
    assert mix.title == "Carburettor mixture screw moved from your baseline: 21.0 (baseline 14.2)"
    assert ("carburator(Clone)IdleAdjust", "21") in mix.evidence
    assert ("baseline carb_mixture", "14.2") in mix.evidence


def test_settings_of_parts_not_installed_are_skipped(tmp_path) -> None:
    f = tmp_path / "baseline.toml"
    f.write_text("[tuning]\ntwin_carb_mixture = 3.0\nracing_carb_1 = 2.0\n")
    findings = scan(load_save(make_car_save(tmp_path / "save")), load_baseline(f))
    assert not by_code(findings, "F06")


def test_bad_files_are_reported_not_fatal(tmp_path) -> None:
    f = tmp_path / "baseline.toml"
    f.write_text("[tuning\n")
    b = load_baseline(f)
    assert b.error and b.values == {}
    f.write_text('[tuning]\ntiming = 12.6\nspeed = 3\ncarb_mixture = "x"\n')
    b = load_baseline(f)
    assert b.values == {"timing": 12.6} and "speed" in b.error and "carb_mixture" in b.error
    findings = scan(load_save(make_car_save(tmp_path / "save")), b)
    [z] = by_code(findings, "Z02")
    assert z.severity == Severity.CHECK and ("baseline file", str(f)) in z.evidence
    assert by_code(findings, "I05")  # the good values are still used
    f.write_text("timing = 12.6\n")  # forgot the [tuning] header
    assert "timing (outside [tuning])" in load_baseline(f).error


def test_print_baseline_round_trips(tmp_path, capsys, monkeypatch) -> None:
    d = make_car_save(tmp_path / "save")
    assert main(["--print-baseline", "--save-dir", str(d)]) == 0
    text = capsys.readouterr().out
    assert "timing = 14.0" in text and "carb_mixture = 21.0" in text and "twin" not in text
    assert text == baseline_toml(load_save(d))
    f = tmp_path / "b.toml"
    f.write_text(text)
    assert load_baseline(f).values == {"timing": 14.0, "carb_mixture": 21.0}
    # --baseline picks the file; the default comes from MSC_SCANNER_BASELINE
    assert main(["--report", "--baseline", str(f), "--save-dir", str(d)]) == 0
    out = capsys.readouterr().out
    assert f"Tuning baseline: {f}" in out and "I05 [Ignition] Ignition timing matches" in out
    monkeypatch.setenv("MSC_SCANNER_BASELINE", str(f))
    assert main(["--report", "--save-dir", str(d)]) == 0
    assert "F06 [Fuel] Carburettor mixture screw matches" in capsys.readouterr().out
