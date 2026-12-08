"""Зріз B: статуси, каскад ADOPTED, скасування (US-04, US-05; сценарії T08–T11)."""

import itertools

import pytest

from tests.conftest import valid_body

STATUSES = ["SUBMITTED", "INTERVIEW", "APPROVED", "ADOPTED", "REJECTED", "CANCELLED"]
ALLOWED = {
    ("SUBMITTED", "INTERVIEW"), ("SUBMITTED", "REJECTED"), ("SUBMITTED", "CANCELLED"),
    ("INTERVIEW", "APPROVED"), ("INTERVIEW", "REJECTED"), ("INTERVIEW", "CANCELLED"),
    ("APPROVED", "ADOPTED"), ("APPROVED", "REJECTED"),
}
# Найкоротший шлях до кожного статусу від SUBMITTED.
PATH = {
    "SUBMITTED": [],
    "INTERVIEW": ["INTERVIEW"],
    "APPROVED": ["INTERVIEW", "APPROVED"],
    "ADOPTED": ["INTERVIEW", "APPROVED", "ADOPTED"],
    "REJECTED": ["REJECTED"],
    "CANCELLED": ["CANCELLED"],
}


def set_status(client, app_id, status, actor_id=1, **extra):
    body = {"status": status, **extra}
    if status != "CANCELLED":
        body["actor_id"] = actor_id
    return client.patch(f"/applications/{app_id}/status", json=body)


def bring_to(client, app_id, status):
    for step in PATH[status]:
        assert set_status(client, app_id, step).status_code == 200


def events(client, app_id):
    return client.get(f"/applications/{app_id}/history").json()


# T08 / AC-04-01
def test_allowed_transition_writes_history(client, make_app):
    app = make_app()
    resp = set_status(client, app["id"], "INTERVIEW")
    assert resp.status_code == 200
    assert resp.json()["status"] == "INTERVIEW"
    hist = events(client, app["id"])
    assert [(e["old_value"], e["new_value"], e["source"]) for e in hist] == [
        (None, "SUBMITTED", "APPLICANT"),
        ("SUBMITTED", "INTERVIEW", "VOLUNTEER"),
    ]
    assert "actor_id" not in hist[0]


# T09 / AC-04-02, AC-04-04, AC-05-02 — усі 36 клітинок матриці §4.1
@pytest.mark.parametrize("current,target", list(itertools.product(STATUSES, STATUSES)))
def test_transition_matrix_all_36_cells(client, make_app, current, target):
    app = make_app(cat_id=1) if current == "ADOPTED" or target == "ADOPTED" else make_app()
    bring_to(client, app["id"], current)
    before = client.get(f"/applications/{app['id']}").json()
    n_events = len(events(client, app["id"]))
    resp = set_status(client, app["id"], target)
    after = client.get(f"/applications/{app['id']}").json()
    if current == target:
        assert resp.status_code == 200
        assert after == before
        assert len(events(client, app["id"])) == n_events
    elif (current, target) in ALLOWED:
        assert resp.status_code == 200
        assert after["status"] == target
        assert len(events(client, app["id"])) == n_events + 1
    else:
        assert resp.status_code == 409
        assert resp.json()["detail"]["code"] == "INVALID_TRANSITION"
        assert after == before
        assert len(events(client, app["id"])) == n_events


# T10 / AC-04-02
def test_rejected_cannot_return_to_submitted_409(client, make_app):
    app = make_app()
    set_status(client, app["id"], "REJECTED", reason="Не підходить")
    resp = set_status(client, app["id"], "SUBMITTED")
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "INVALID_TRANSITION"
    got = client.get(f"/applications/{app['id']}").json()
    assert got["status"] == "REJECTED"
    assert got["rejection_reason"] == "Не підходить"


def test_same_status_is_noop_without_history(client, make_app):
    app = make_app()
    set_status(client, app["id"], "INTERVIEW")
    before = client.get(f"/applications/{app['id']}").json()
    assert set_status(client, app["id"], "INTERVIEW").status_code == 200
    assert client.get(f"/applications/{app['id']}").json() == before
    assert len(events(client, app["id"])) == 2


# T10 / AC-04-03, AC-04-07
def test_other_volunteer_cannot_change_status_403(client, make_app):
    app = make_app()
    client.post(f"/applications/{app['id']}/take", json={"actor_id": 2})
    resp = set_status(client, app["id"], "REJECTED", actor_id=1)
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "ACTOR_NOT_ALLOWED"
    assert client.get(f"/applications/{app['id']}").json()["status"] == "SUBMITTED"
    assert set_status(client, app["id"], "INTERVIEW", actor_id=2).status_code == 200


def test_volunteer_cannot_cancel_403(client, make_app):
    app = make_app()
    body = {"status": "CANCELLED", "actor_id": 1}
    resp = client.patch(f"/applications/{app['id']}/status", json=body)
    assert resp.status_code == 403
    assert client.get(f"/applications/{app['id']}").json()["status"] == "SUBMITTED"


def test_status_body_validation_422(client, make_app):
    app = make_app()
    url = f"/applications/{app['id']}/status"
    for body in (
        {"status": "INTERVIEW"},                                  # бракує actor_id
        {"status": "interview", "actor_id": 1},                   # регістр
        {"status": "INTERVIEW", "actor_id": 3},                   # невідомий волонтер
        {"status": "INTERVIEW", "actor_id": 1, "reason": "x"},    # reason не для INTERVIEW
        {"status": "INTERVIEW", "actor_id": 1, "note": "x"},      # невідоме поле
    ):
        assert client.patch(url, json=body).status_code == 422, body
    assert client.patch("/applications/999/status", json={"status": "CANCELLED"}).status_code == 404


# AC-05-01, AC-05-02
def test_applicant_cancels_with_reason(client, make_app):
    app = make_app()
    set_status(client, app["id"], "INTERVIEW")
    resp = set_status(client, app["id"], "CANCELLED", reason="  Переїжджаю  ")
    assert resp.status_code == 200
    assert resp.json()["cancellation_reason"] == "Переїжджаю"
    last = events(client, app["id"])[-1]
    assert (last["new_value"], last["source"], last["details"]) == (
        "CANCELLED", "APPLICANT", "Переїжджаю")


def test_applicant_cannot_cancel_approved_409(client, make_app):
    app = make_app()
    bring_to(client, app["id"], "APPROVED")
    assert set_status(client, app["id"], "CANCELLED").status_code == 409
    assert client.get(f"/applications/{app['id']}").json()["status"] == "APPROVED"


def test_resubmit_after_cancel(client):
    first = client.post("/applications", json=valid_body()).json()
    assert client.post("/applications", json=valid_body()).status_code == 409
    set_status(client, first["id"], "CANCELLED")
    assert client.post("/applications", json=valid_body()).status_code == 201


# T11 / AC-04-05
def test_adopted_cascade_cat_unavailable_others_rejected(client, make_app):
    a = make_app(cat_id=1)
    b = make_app(cat_id=1)
    c = make_app(cat_id=2)
    general = make_app()
    client.post(f"/applications/{b['id']}/take", json={"actor_id": 2})
    bring_to(client, a["id"], "ADOPTED")
    assert client.get(f"/applications/{a['id']}").json()["status"] == "ADOPTED"
    cats = {x["id"]: x["availability"] for x in client.get("/cats").json()}
    assert cats[1] == "UNAVAILABLE" and cats[2] == "AVAILABLE"
    b_after = client.get(f"/applications/{b['id']}").json()
    assert b_after["status"] == "REJECTED"
    assert b_after["assigned_volunteer_id"] == 2
    assert "CAT-001" in b_after["rejection_reason"] and "APP-001" in b_after["rejection_reason"]
    last = events(client, b["id"])[-1]
    assert (last["source"], last["old_value"], last["new_value"]) == (
        "SYSTEM", "SUBMITTED", "REJECTED")
    assert client.get(f"/applications/{c['id']}").json()["status"] == "SUBMITTED"
    assert client.get(f"/applications/{general['id']}").json()["status"] == "SUBMITTED"
    # нова заявка на прилаштованого кота неможлива
    resp = client.post("/applications", json=valid_body(applicant_email="new@example.com", cat_id=1))
    assert resp.status_code == 409 and resp.json()["detail"]["code"] == "CAT_UNAVAILABLE"


# AC-04-06
def test_adopted_without_cat_409(client, make_app):
    app = make_app()
    bring_to(client, app["id"], "APPROVED")
    resp = set_status(client, app["id"], "ADOPTED")
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "CAT_REQUIRED"
    assert client.get(f"/applications/{app['id']}").json()["status"] == "APPROVED"


# R-07 / FR-121: невдала операція не залишає події в історії
def test_failed_operation_leaves_no_history_event(client, make_app):
    app = make_app()
    client.post(f"/applications/{app['id']}/take", json={"actor_id": 2})
    n = len(events(client, app["id"]))
    assert set_status(client, app["id"], "APPROVED", actor_id=2).status_code == 409
    assert set_status(client, app["id"], "INTERVIEW", actor_id=1).status_code == 403
    assert client.patch(f"/applications/{app['id']}/priority",
                        json={"priority": "HIGH", "actor_id": 1}).status_code == 403
    assert len(events(client, app["id"])) == n
