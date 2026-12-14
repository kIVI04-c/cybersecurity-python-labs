"""Спільні фікстури тестів ЛР №4."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

SAMPLE_PATH = Path(__file__).resolve().parent.parent / "data" / "nvd_sample.json"


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch):
    """Видалити успадкований ключ і заборонити справжні запити Requests."""
    monkeypatch.delenv("NVD_API_KEY", raising=False)
    monkeypatch.delattr("requests.sessions.Session.request")


@pytest.fixture(scope="session")
def _sample_original() -> dict[str, Any]:
    """Прочитати синтетичну відповідь один раз за сесію."""
    return json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))


@pytest.fixture
def sample_payload(_sample_original) -> dict[str, Any]:
    """Глибока копія синтетичної відповіді для кожного тесту."""
    return copy.deepcopy(_sample_original)
