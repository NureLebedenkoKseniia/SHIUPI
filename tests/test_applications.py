"""Зріз A: створення й читання (US-01, AC-02-05; сценарії T01–T03, T16)."""

from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import valid_body


def history(client, app_id):
    return client.get(f"/applications/{app_id}/history").json()


# T01 / AC-01-01, AC-01-02
def test_create_for_available_cat_defaults_and_history(client):
    resp = client.post("/applications", json=valid_body(cat_id=1, applicant_name="  Олена Коваль "))
    assert resp.status_code == 201
    app = resp.json()
    assert app["code"] == "APP-001"
    assert app["status"] == "SUBMITTED"
    assert app["priority"] == "NORMAL"
    assert app["assigned_volunteer_id"] is None
    assert app["cat_id"] == 1
    assert app["applicant_name"] == "Олена Коваль"
    assert app["applicant_comment"] == ""
    assert app["rejection_reason"] is None and app["cancellation_reason"] is None
    assert app["created_at"].endswith("Z") and app["updated_at"] == app["created_at"]
    assert client.get(f"/applications/{app['id']}").json() == app


def test_create_general_application_cat_null(client):
    resp = client.post("/applications", json=valid_body())
    assert resp.status_code == 201
    assert resp.json()["cat_id"] is None


def test_email_is_normalized(client):
    resp = client.post("/applications", json=valid_body(applicant_email=" Olena@Example.COM "))
    assert resp.json()["applicant_email"] == "olena@example.com"


# T02 / AC-01-03
def test_create_unavailable_cat_409_nothing_created(client):
    resp = client.post("/applications", json=valid_body(cat_id=3))
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "CAT_UNAVAILABLE"
    assert client.get("/applications/1").status_code == 404


def test_create_unknown_cat_422(client):
    resp = client.post("/applications", json=valid_body(cat_id=99))
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"][-1] == "cat_id"


# T02 / AC-01-04
def test_second_active_application_same_email_409(client):
    client.post("/applications", json=valid_body())
    resp = client.post("/applications", json=valid_body(applicant_email=" Olena@Example.com "))
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "ACTIVE_APPLICATION_EXISTS"
    assert client.get("/applications/2").status_code == 404


# T03 / AC-01-05
def test_applicant_name_boundaries_1_2_100_101(client):
    cases = [("А", 422), ("Ая", 201), ("Я" * 100, 201), ("Я" * 101, 422), ("  Я  ", 422)]
    for i, (name, expected) in enumerate(cases):
        body = valid_body(applicant_name=name, applicant_email=f"n{i}@example.com")
        assert client.post("/applications", json=body).status_code == expected, name


# T03 / AC-01-06
def test_create_rejects_priority_and_status_fields(client):
    for extra in ({"priority": "HIGH"}, {"status": "APPROVED"}, {"id": 5}):
        resp = client.post("/applications", json=valid_body(**extra))
        assert resp.status_code == 422
        assert resp.json()["detail"][0]["type"] == "extra_forbidden"
    assert client.get("/applications/1").status_code == 404


def test_create_field_validation(client):
    bad = [
        {"applicant_phone": "050-123"},
        {"applicant_email": "not-an-email"},
        {"applicant_address": "abc"},
        {"animal_care_experience": "cats"},
        {"has_other_pets": "false"},
        {"cat_id": "1"},
        {"has_other_pets": False, "other_pets_details": "Пес"},
    ]
    for override in bad:
        assert client.post("/applications", json=valid_body(**override)).status_code == 422, override
    body = valid_body()
    del body["applicant_phone"]
    assert client.post("/applications", json=body).status_code == 422


def test_other_pets_details_allowed_when_has_pets(client):
    resp = client.post(
        "/applications", json=valid_body(has_other_pets=True, other_pets_details="Пес, 5 років")
    )
    assert resp.status_code == 201
    assert resp.json()["other_pets_details"] == "Пес, 5 років"


# AC-02-05
def test_get_unknown_application_404(client):
    resp = client.get("/applications/999")
    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "APPLICATION_NOT_FOUND"
    assert client.get("/applications/abc").status_code == 422


def test_reference_endpoints(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert [v["id"] for v in client.get("/volunteers").json()] == [1, 2]
    cats = client.get("/cats").json()
    assert [(c["code"], c["availability"]) for c in cats] == [
        ("CAT-001", "AVAILABLE"),
        ("CAT-002", "AVAILABLE"),
        ("CAT-003", "UNAVAILABLE"),
        ("CAT-004", "UNAVAILABLE"),
    ]


# T16 / AC-01-07, NFR-L02
def test_data_survives_app_restart(db_path):
    first = TestClient(create_app(db_path))
    created = first.post("/applications", json=valid_body()).json()
    second = TestClient(create_app(db_path))
    assert second.get(f"/applications/{created['id']}").json() == created
    assert len(second.get("/volunteers").json()) == 2


def test_apostrophe_name_round_trip(client):
    resp = client.post("/applications", json=valid_body(applicant_name="O'Brien"))
    assert resp.status_code == 201
    assert client.get(f"/applications/{resp.json()['id']}").json()["applicant_name"] == "O'Brien"


# NFR-L02: тести не створюють і не змінюють робочу базу
def test_tests_do_not_touch_working_db(client):
    import os

    from app.main import DEFAULT_DB

    before = os.path.getmtime(DEFAULT_DB) if os.path.exists(DEFAULT_DB) else None
    client.post("/applications", json=valid_body())
    after = os.path.getmtime(DEFAULT_DB) if os.path.exists(DEFAULT_DB) else None
    assert before == after
