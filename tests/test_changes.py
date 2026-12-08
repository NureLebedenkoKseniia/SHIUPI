"""Зріз B: PATCH контактів, take, пріоритет (US-03, US-06; сценарії T06, T07, T12, T13)."""

import threading

from fastapi.testclient import TestClient

from app.main import create_app


def get(client, app_id):
    return client.get(f"/applications/{app_id}").json()


# T06 / AC-03-01
def test_patch_phone_only_keeps_other_fields(client, make_app):
    app = make_app()
    resp = client.patch(f"/applications/{app['id']}", json={"applicant_phone": "+380671112233"})
    assert resp.status_code == 200
    after = get(client, app["id"])
    assert after["applicant_phone"] == "+380671112233"
    for key in app:
        if key not in ("applicant_phone", "updated_at"):
            assert after[key] == app[key], key
    assert len(client.get(f"/applications/{app['id']}/history").json()) == 1


# T06 / AC-03-02
def test_patch_contacts_in_approved_409_unchanged(client, make_app):
    app = make_app()
    for status in ("INTERVIEW", "APPROVED"):
        client.patch(f"/applications/{app['id']}/status", json={"status": status, "actor_id": 1})
    resp = client.patch(f"/applications/{app['id']}", json={"applicant_phone": "+380671112233"})
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "CONTACTS_LOCKED"
    assert get(client, app["id"])["applicant_phone"] == app["applicant_phone"]


# T07 / AC-03-03
def test_patch_valid_and_null_is_atomic_422(client, make_app):
    app = make_app()
    body = {"applicant_phone": "+380671112233", "applicant_email": None}
    assert client.patch(f"/applications/{app['id']}", json=body).status_code == 422
    assert get(client, app["id"]) == app


# T07 / AC-03-04
def test_patch_empty_or_forbidden_field_422(client, make_app):
    app = make_app()
    for body in ({}, {"priority": "HIGH"}, {"status": "CANCELLED"},
                 {"animal_care_experience": "NONE"}, {"applicant_name": "А"}):
        assert client.patch(f"/applications/{app['id']}", json=body).status_code == 422, body
    assert get(client, app["id"]) == app


def test_patch_email_taken_by_other_active_409(client, make_app):
    first = make_app()
    second = make_app()
    body = {"applicant_phone": "+380671112233", "applicant_email": first["applicant_email"]}
    resp = client.patch(f"/applications/{second['id']}", json=body)
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "ACTIVE_APPLICATION_EXISTS"
    assert get(client, second["id"]) == second


def test_patch_same_values_is_noop(client, make_app):
    app = make_app()
    resp = client.patch(f"/applications/{app['id']}", json={"applicant_name": app["applicant_name"]})
    assert resp.status_code == 200
    assert get(client, app["id"])["updated_at"] == app["updated_at"]


# T12 / AC-06-01, AC-06-02
def test_take_unassigned_sets_volunteer_and_history(client, make_app):
    app = make_app()
    resp = client.post(f"/applications/{app['id']}/take", json={"actor_id": 1})
    assert resp.status_code == 200
    assert resp.json()["assigned_volunteer_id"] == 1
    last = client.get(f"/applications/{app['id']}/history").json()[-1]
    assert (last["event_type"], last["new_value"]) == ("ASSIGNED", "1")
    again = client.post(f"/applications/{app['id']}/take", json={"actor_id": 1})
    assert again.status_code == 200
    assert len(client.get(f"/applications/{app['id']}/history").json()) == 2


def test_take_assigned_to_other_409(client, make_app):
    app = make_app()
    client.post(f"/applications/{app['id']}/take", json={"actor_id": 1})
    resp = client.post(f"/applications/{app['id']}/take", json={"actor_id": 2})
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "ALREADY_ASSIGNED"
    assert get(client, app["id"])["assigned_volunteer_id"] == 1


def test_take_finished_409(client, make_app):
    app = make_app()
    client.patch(f"/applications/{app['id']}/status", json={"status": "CANCELLED"})
    resp = client.post(f"/applications/{app['id']}/take", json={"actor_id": 1})
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "APPLICATION_FINISHED"


# T12 / AC-06-03, NFR-L05
def test_concurrent_take_exactly_one_wins(db_path, make_app):
    app = make_app()
    results = []
    barrier = threading.Barrier(2)

    def worker(actor):
        c = TestClient(create_app(db_path))
        barrier.wait()
        results.append(c.post(f"/applications/{app['id']}/take", json={"actor_id": actor}))

    threads = [threading.Thread(target=worker, args=(a,)) for a in (1, 2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    codes = sorted(r.status_code for r in results)
    assert codes == [200, 409]


# T13 / AC-06-04
def test_assigned_volunteer_sets_high_priority(client, make_app):
    app = make_app()
    client.post(f"/applications/{app['id']}/take", json={"actor_id": 1})
    resp = client.patch(f"/applications/{app['id']}/priority",
                        json={"priority": "HIGH", "actor_id": 1})
    assert resp.status_code == 200 and resp.json()["priority"] == "HIGH"
    last = client.get(f"/applications/{app['id']}/history").json()[-1]
    assert (last["event_type"], last["old_value"], last["new_value"]) == (
        "PRIORITY_CHANGED", "NORMAL", "HIGH")
    other = client.patch(f"/applications/{app['id']}/priority",
                         json={"priority": "NORMAL", "actor_id": 2})
    assert other.status_code == 403
    assert get(client, app["id"])["priority"] == "HIGH"


# T13 / AC-06-05
def test_priority_of_finished_application_409(client, make_app):
    app = make_app()
    client.patch(f"/applications/{app['id']}/status", json={"status": "CANCELLED"})
    resp = client.patch(f"/applications/{app['id']}/priority",
                        json={"priority": "HIGH", "actor_id": 1})
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "APPLICATION_FINISHED"
    same = client.patch(f"/applications/{app['id']}/priority",
                        json={"priority": "NORMAL", "actor_id": 1})
    assert same.status_code == 200


# T13 / AC-06-06
def test_priority_lowercase_or_unknown_actor_422(client, make_app):
    app = make_app()
    url = f"/applications/{app['id']}/priority"
    assert client.patch(url, json={"priority": "high", "actor_id": 1}).status_code == 422
    assert client.patch(url, json={"priority": "HIGH", "actor_id": 3}).status_code == 422
    assert client.patch(url, json={"priority": "HIGH", "actor_id": "1"}).status_code == 422
    assert get(client, app["id"])["priority"] == "NORMAL"
