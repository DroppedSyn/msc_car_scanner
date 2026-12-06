from pathlib import Path

from msc_scanner.steam import APP_ID, SAVE_SUBDIR, find_save_dir, game_running, library_paths


def make_steam(tmp_path: Path, compat_in_second: bool = False) -> tuple[Path, Path]:
    root = tmp_path / "Steam"
    lib2 = tmp_path / "SteamLibrary"
    for lib in (root, lib2):
        (lib / "steamapps").mkdir(parents=True)
    (root / "steamapps" / "libraryfolders.vdf").write_text(
        f'"libraryfolders"\n{{\n "0" {{ "path" "{root}" }}\n "1" {{ "path" "{lib2}" }}\n}}\n'
    )
    (lib2 / "steamapps" / f"appmanifest_{APP_ID}.acf").write_text('"AppState" { }')
    compat_lib = lib2 if compat_in_second else root
    user = compat_lib / "steamapps/compatdata" / str(APP_ID) / "pfx/drive_c/users/steamuser"
    user.mkdir(parents=True)
    return root, user / SAVE_SUBDIR


def test_finds_save_via_libraryfolders(tmp_path, monkeypatch) -> None:
    root, save = make_steam(tmp_path, compat_in_second=True)
    monkeypatch.setenv("MSC_SCANNER_STEAM_ROOTS", str(root))
    assert len(library_paths([root])) == 2
    assert find_save_dir() == save


def test_compatdata_in_other_library(tmp_path, monkeypatch) -> None:
    root, save = make_steam(tmp_path, compat_in_second=False)
    monkeypatch.setenv("MSC_SCANNER_STEAM_ROOTS", str(root))
    assert find_save_dir() == save


def test_override_and_not_found(tmp_path, monkeypatch) -> None:
    assert find_save_dir() is None  # conftest points at an empty folder
    monkeypatch.setenv("MSC_SCANNER_SAVE_DIR", str(tmp_path / "x"))
    assert find_save_dir() == tmp_path / "x"


def test_bad_vdf_is_tolerated(tmp_path, monkeypatch) -> None:
    root = tmp_path / "Steam"
    (root / "steamapps").mkdir(parents=True)
    (root / "steamapps" / "libraryfolders.vdf").write_text('"libraryfolders" { "0" ')
    monkeypatch.setenv("MSC_SCANNER_STEAM_ROOTS", str(root))
    assert library_paths([root]) == [root] and find_save_dir() is None


def test_game_running(tmp_path) -> None:
    proc = tmp_path / "proc"
    (proc / "123").mkdir(parents=True)
    (proc / "123" / "cmdline").write_bytes(b"bash\0")
    (proc / "self").mkdir()
    assert not game_running(proc)
    (proc / "456").mkdir()
    (proc / "456" / "cmdline").write_bytes(
        b"S:\\steamapps\\common\\My Summer Car\\MySummerCar.exe\0"
    )
    assert game_running(proc)
    assert not game_running(tmp_path / "missing")
