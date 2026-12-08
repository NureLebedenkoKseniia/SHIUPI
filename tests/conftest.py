"""Спільні фікстури: кожен тест отримує власний файл SQLite у tmp_path (NFR-L02)."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


def valid_body(**overrides) -> dict:
    body = {
        "applicant_name": "Олена Коваль",
        "applicant_phone": "+380501234567",
        "applicant_email": "olena@example.com",
        "applicant_address": "м. Харків, вул. Сумська, 1",
        "animal_care_experience": "CATS",
        "has_other_pets": False,
    }
    body.update(overrides)
    return body


@pytest.fixture
def db_path(tmp_path):
    return str(tmp_path / "test.db")


@pytest.fixture
def client(db_path):
    return TestClient(create_app(db_path))


@pytest.fixture
def make_app(client):
    """Створює заявку; кожен виклик — нова адреса пошти, щоб не порушувати BR-01."""
    counter = {"n": 0}

    def _make(**overrides) -> dict:
        counter["n"] += 1
        overrides.setdefault("applicant_email", f"user{counter['n']}@example.com")
        resp = client.post("/applications", json=valid_body(**overrides))
        assert resp.status_code == 201, resp.text
        return resp.json()

    return _make
