"""Architecture and safety rules, checked on the source."""

import ast
import re
from pathlib import Path

from tests.conftest import REPO

SRC = REPO / "src"


def _imports(path: Path) -> set[str]:
    mods: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            mods |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    return mods


def test_only_the_ui_imports_qt() -> None:
    for p in (SRC / "msc_scanner").rglob("*.py"):
        if "ui" in p.relative_to(SRC / "msc_scanner").parts:
            continue
        assert "PySide6" not in _imports(p), p


def test_uikit_does_not_import_the_scanner() -> None:
    for p in (SRC / "uikit").rglob("*.py"):
        assert "msc_scanner" not in _imports(p), p


WRITES = re.compile(
    r"write_(text|bytes)|\.unlink\(|\.rename\(|\.replace\(\s*[a-zA-Z_]+\s*\)|shutil\.|os\.remove|"
    r"\.mkdir\(|open\([^)]*['\"][wax+]"
)


def test_scanner_never_writes_files() -> None:
    """The scanner is read-only: no file-writing calls anywhere in its code."""
    for p in (SRC / "msc_scanner").rglob("*.py"):
        for n, line in enumerate(p.read_text().splitlines(), 1):
            assert not WRITES.search(line), f"{p.name}:{n}: {line.strip()}"
