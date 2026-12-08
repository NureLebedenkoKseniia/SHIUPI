"""ЛР3: тести для прогалин T0 (див. reports/lr3/t-ai-draft.txt)."""

import threading

import pytest
from fastapi.testclient import TestClient

from app import services
from app.main import create_app
from tests.conftest import valid_body


def to_status(client, app_id, *steps):
    for s in steps:
        body = {"status": s} if s == "CANCELLED" else {"status": s, "actor_id": 1}
        assert client.patch(f"/applications/{app_id}/status", json=body).status_code == 200


# AC-05-01, §3.1: причина з самих пробілів зберігається як null
def test_blank_reason_is_stored_as_null(client, make_app):
    app = make_app()
    resp = client.patch(f"/applications/{app['id']}/status",
                        json={"status": "REJECTED", "actor_id": 1, "reason": "   "})
    assert resp.status_code == 200
    assert client.get(f"/applications/{app['id']}").json()["rejection_reason"] is None
    assert client.get(f"/applications/{app['id']}/history").json()[-1]["details"] is None


# §4.4: контакти завершеної заявки не редагуються
@pytest.mark.parametrize("steps", [("REJECTED",), ("INTERVIEW", "APPROVED", "ADOPTED")])
def test_contacts_locked_for_finished(client, make_app, steps):
    app = make_app(cat_id=1)
    to_status(client, app["id"], *steps)
    before = client.get(f"/applications/{app['id']}").json()
    resp = client.patch(f"/applications/{app['id']}", json={"applicant_address": "м. Київ, вул. Хрещатик, 1"})
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "CONTACTS_LOCKED"
    assert client.get(f"/applications/{app['id']}").json() == before


# §4.4: для завершеної заявки, призначеної іншому, take дає ALREADY_ASSIGNED
def test_take_finished_assigned_to_other_reports_already_assigned(client, make_app):
    app = make_app()
    client.post(f"/applications/{app['id']}/take", json={"actor_id": 2})
    client.patch(f"/applications/{app['id']}/status", json={"status": "REJECTED", "actor_id": 2})
    resp = client.post(f"/applications/{app['id']}/take", json={"actor_id": 1})
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "ALREADY_ASSIGNED"
    assert client.get(f"/applications/{app['id']}").json()["assigned_volunteer_id"] == 2


# NFR-L05, FR-45: паралельні подання з тією самою поштою -> не більше однієї активної
def test_concurrent_create_same_email_one_active(db_path):
    results = []
    barrier = threading.Barrier(2)

    def worker():
        c = TestClient(create_app(db_path))
        barrier.wait()
        results.append(c.post("/applications", json=valid_body()).status_code)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [201, 409]
    active = TestClient(create_app(db_path)).get("/applications?group=active").json()
    assert len(active) == 1


# NFR-L04, §4.3: збій посеред каскаду відкочує всю операцію
def test_adoption_cascade_failure_rolls_back_everything(client, make_app, monkeypatch):
    a = make_app(cat_id=1)
    b = make_app(cat_id=1)
    to_status(client, a["id"], "INTERVIEW", "APPROVED")
    a_before = client.get(f"/applications/{a['id']}").json()
    b_before = client.get(f"/applications/{b['id']}").json()
    n_events = len(client.get(f"/applications/{a['id']}/history").json())

    original = services._history

    def failing(conn, app_id, event_type, source, *args, **kwargs):
        if source == "SYSTEM":
            raise RuntimeError("simulated failure")
        return original(conn, app_id, event_type, source, *args, **kwargs)

    monkeypatch.setattr(services, "_history", failing)
    safe = TestClient(client.app, raise_server_exceptions=False)
    resp = safe.patch(f"/applications/{a['id']}/status", json={"status": "ADOPTED", "actor_id": 1})
    assert resp.status_code == 500
    monkeypatch.undo()
    assert client.get(f"/applications/{a['id']}").json() == a_before
    assert client.get(f"/applications/{b['id']}").json() == b_before
    assert client.get("/cats").json()[0]["availability"] == "AVAILABLE"
    assert len(client.get(f"/applications/{a['id']}/history").json()) == n_events


# ЛР2 крок 4: 500 без traceback, SQL і шляхів
def test_internal_error_has_no_traceback(client, monkeypatch):
    def boom(*_):
        raise RuntimeError("SELECT * FROM applications /tmp/secret/path.db")

    monkeypatch.setattr(services, "get_application", boom)
    resp = TestClient(client.app, raise_server_exceptions=False).get("/applications/1")
    assert resp.status_code == 500
    assert resp.json() == {"detail": "Internal server error"}
    assert "SELECT" not in resp.text and "Traceback" not in resp.text


# NFR-L06: апостроф в адресі та коментарі зберігається точно
def test_apostrophe_in_address_and_comment_round_trip(client, make_app):
    app = make_app(applicant_address="вул. О'Коннора, 5")
    assert client.get(f"/applications/{app['id']}").json()["applicant_address"] == "вул. О'Коннора, 5"
    client.post(f"/applications/{app['id']}/take", json={"actor_id": 1})
    client.post(f"/applications/{app['id']}/comments", json={"author_id": 1, "text": "Заявник O'Brien'; --"})
    assert client.get(f"/applications/{app['id']}/comments").json()[0]["text"] == "Заявник O'Brien'; --"
