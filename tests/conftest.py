"""Test isolation: never look at the real Steam folders or save; Qt runs offscreen."""

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _isolate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Empty scratch Steam folder, no save-dir override, no tuning baseline file."""
    monkeypatch.setenv("MSC_SCANNER_STEAM_ROOTS", str(tmp_path / "no-steam"))
    monkeypatch.delenv("MSC_SCANNER_SAVE_DIR", raising=False)
    monkeypatch.setenv("MSC_SCANNER_BASELINE", str(tmp_path / "no-baseline.toml"))
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
