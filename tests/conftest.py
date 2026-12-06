"""Test isolation: never look at the real Steam folders or save; Qt runs offscreen."""

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _isolate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point Steam detection at an empty scratch folder and drop any save-dir override."""
    monkeypatch.setenv("MSC_SCANNER_STEAM_ROOTS", str(tmp_path / "no-steam"))
    monkeypatch.delenv("MSC_SCANNER_SAVE_DIR", raising=False)
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
