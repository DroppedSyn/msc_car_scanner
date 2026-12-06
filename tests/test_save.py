from pathlib import Path

from msc_scanner.save import load_save
from tests.builders.car import make_car_save


def _snapshot(d: Path) -> dict[str, tuple[bytes, int]]:
    return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in d.iterdir()}


def test_parts_items_and_sides(tmp_path) -> None:
    s = load_save(make_car_save(tmp_path / "save"))
    assert s.missing == []
    pump = s.part("fuel pump")
    assert pump is not None and pump.installed and pump.bolted and pump.damaged is False
    shock = s.parts["shock absorber(rlxxx)"]
    assert (shock.name, shock.base, shock.side) == (
        "shock absorber (rear left)",
        "shock absorber",
        "rl",
    )
    strut = s.parts["strut fr(xxxxx)"]
    assert (strut.base, strut.side, strut.norm) == ("strut", "fr", "strutfr")
    wish = s.parts["IK_wishbone_fl"]
    assert (wish.base, wish.side, wish.installed) == ("wishbone", "fl", True)
    assert len(s.parts_named("halfshaft")) == 2
    assert [b.number for b in s.items["battery"]] == [1]
    assert len(s.items["spark plug"]) == 4 and s.items["spark plug"][0].get("TriggerID") == 1
    assert s.number("StatsDaysPassed") == 5 and s.number("WindshieldBroken") is None


def test_reading_never_changes_the_save(tmp_path) -> None:
    d = make_car_save(tmp_path / "save")
    before = _snapshot(d)
    load_save(d)
    assert _snapshot(d) == before


def test_missing_and_garbage_files(tmp_path) -> None:
    d = tmp_path / "save"
    d.mkdir()
    s = load_save(d)
    assert s.missing == ["defaultES2File.txt", "items.txt"] and s.parts == {} and s.items == {}
    (d / "defaultES2File.txt").write_bytes(b"\x00garbage\xff" * 50)
    (d / "items.txt").write_bytes(b"")
    s = load_save(d)
    assert s.missing == [] and s.parts == {}


def test_side_in_a_word_tag(tmp_path) -> None:
    from msc_scanner.save import build_parts

    parts = build_parts(
        {
            "rearlight(leftx)Installed": True,
            "rearlight(right)Installed": True,
            "headlight left(Clone)Installed": True,
        }
    )
    assert parts["rearlight(leftx)"].name == "rearlight (left)"
    assert parts["rearlight(right)"].side == "right"
    assert parts["headlight left(Clone)"].base == "headlight left"  # a name, not a side
